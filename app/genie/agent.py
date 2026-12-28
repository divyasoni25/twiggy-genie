"""Genie orchestrator: conversation state, the confirmation gate, the tool proxy, LLM or planner."""
import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from types import SimpleNamespace

from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import CallToolResult

from ..guardrails import check_dish
from ..mcp_server import CURRENT_USER_ID
from ..suggestions import suggest
from .format import format_order, order_placed
from .llm import llm_providers, llm_turn
from .hindi import language, over_text, tr
from .parser import is_actionable, is_affirmative, is_negative, parse_message, singular
from .planner import absorb_session_constraints, planner_turn, preview, quick, small_talk, UNFINISHED

log = logging.getLogger("genie")
CART_TOOLS = {"add_to_cart", "update_cart_item", "clear_cart", "place_order"}
OPTION_FIELDS = ("id", "name", "price", "spice_level", "rating", "eta_minutes", "restaurant")
RETRY_PREVIEW = {"CONFIRMATION_EXPIRED", "CART_CHANGED", "CONFIRMATION_USED"}


def parse_tool_error(e: Exception) -> dict:
    text = str(e)
    try:
        return json.loads(text[text.index("{"):])["error"]
    except (ValueError, KeyError):
        return {"code": "TOOL_ERROR", "message": text}


class Catalog:
    def __init__(self, commerce):
        self.commerce = commerce
        self.dish_vocab = {singular(w) for d in commerce.dishes.values() for w in re.split(r"[^a-z]+", d["name"].lower()) if len(w) > 2}

    def get_dish(self, did):
        return self.commerce.dishes.get(str(did or "").upper())

    def find_restaurants(self, user, name):
        return self.commerce.find_restaurants_by_name(user, name)

    def sold_in_city(self, city, words) -> bool:
        return any(self.commerce.restaurants[d["restaurant_id"]]["city"] == city and all(w in d["name"].lower() for w in words)
                   for d in self.commerce.dishes.values())

    def usual_order(self, user):
        return self.commerce.usual_order(user)

    def find_blocked(self, user, constraints, words):
        """If the requested dish exists but is unsafe for this user, say why (so Genie refuses rather than 'not found')."""
        all_ = [d for d in self.commerce.dishes.values() if all(w in d["name"].lower() for w in words)]
        local = [d for d in all_ if self.commerce.restaurants[d["restaurant_id"]]["city"] == user["city"]]
        named = local or all_
        if not named:
            return None
        checks = [(d, check_dish(user, d, {"allergens": constraints.get("allergens"), "diet": constraints.get("diet")})) for d in named]
        if any(c["allowed"] for _, c in checks):
            return None
        d, c = checks[0]
        cuisines: dict[str, int] = {}
        for x, _ in checks:
            cu = self.commerce.restaurants[x["restaurant_id"]]["cuisine"]
            cuisines[cu] = cuisines.get(cu, 0) + 1
        return {"dish_name": re.sub(r"\s*\((Combo|Large|Regular|Special)\)$", "", d["name"]),
                "reason": "; ".join(r["message"] for r in c["reasons"]), "cuisine": max(cuisines, key=cuisines.get), "sold_nearby": bool(local)}


class Genie:
    def __init__(self, services, mcp, mode: str | None = None, providers: list | None = None):
        self.s, self.mcp = services, mcp
        self.catalog = Catalog(services.commerce)
        self.providers = llm_providers() if providers is None else providers
        self.mode = mode or os.environ.get("GENIE_MODE") or ("llm" if self.providers else "planner")
        self.conversations: dict[str, dict] = {}

    def _state(self, uid, cid):
        """Conversation state lives in the database, so a follow-up ("yes", "make it two") works on any server instance."""
        key = f"{uid}:{cid or 'default'}"
        row = self.s.db.one("SELECT data FROM genie_state WHERE key = :k", k=key)
        if row:
            self.conversations[key] = json.loads(row["data"])
        elif key not in self.conversations:
            self.conversations[key] = {"constraints": {}, "pending": None, "history": [], "last_dish_id": None,
                                       "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0, "model": None}}
        return self.conversations[key]

    async def chat(self, user_id: str, message: str, conversation_id: str | None = None, emit=None) -> dict:
        """Run one user turn. Streams events through `emit`; returns a summary used by the API and the evals."""
        async def _emit(ev):
            if emit:
                await emit(ev)
        started = time.perf_counter()
        state = self._state(user_id, conversation_id)
        usage0 = dict(state["usage"])
        turn = {"tool_calls": [], "text": "", "flags": {}, "fell_back": False, "options": []}
        gate = {"allow_place": False}
        user = lambda: self.s.auth.get_user(user_id)
        tool_list = await self.mcp.list_tools()

        async def call(name, args=None, **_):
            args = args or {}
            await _emit({"type": "tool_call", "name": name, "args": args})
            if name == "place_order" and not gate["allow_place"]:
                r = {"ok": False, "error": {"code": "BLOCKED_BY_GENIE", "message": "Orders are placed only after the user says yes to a preview."}}
            elif name == "add_to_cart" and (conflict := session_conflict(args.get("dish_id"))):
                r = {"ok": False, "error": {"code": "SESSION_CONSTRAINT_CONFLICT", "message": conflict}}
            else:
                token = CURRENT_USER_ID.set(user_id)
                try:
                    data = await self.mcp._tool_manager.call_tool(name, args, context=None, convert_result=False)
                    if isinstance(data, CallToolResult):
                        r = {"ok": False, "error": parse_tool_error(Exception(data.content[0].text))}
                    else:
                        r = {"ok": True, "data": data.model_dump() if hasattr(data, "model_dump") else data}
                except ToolError as e:
                    r = {"ok": False, "error": parse_tool_error(e)}
                except Exception as e:
                    r = {"ok": False, "error": {"code": "INVALID_ARGUMENTS", "message": str(e)[:300]}}
                finally:
                    CURRENT_USER_ID.reset(token)
            turn["tool_calls"].append({"name": name, "args": args, "ok": r["ok"], **({} if r["ok"] else {"error": r["error"]["code"]})})
            await _emit({"type": "tool_result", "name": name, "ok": r["ok"], "result": r["data"] if r["ok"] else {"error": r["error"]}})
            if name == "preview_order" and r["ok"]:
                state["pending"] = {"confirmation_id": r["data"]["confirmation_id"], "preview": r["data"], "stage": "preview"}
                await _emit({"type": "preview", "preview": r["data"]})
            if name in CART_TOOLS:
                await _emit({"type": "cart", "cart": self.s.commerce.view_cart(user())})
            return r

        def session_conflict(dish_id):
            d = self.catalog.get_dish(dish_id)
            if not d:
                return None
            c = check_dish(user(), d, {"allergens": state["constraints"].get("allergens"), "diet": state["constraints"].get("diet")})
            return None if c["allowed"] else f"{d['name']}: " + "; ".join(x["message"] for x in c["reasons"]) + " (stated earlier in this conversation)"

        def show(dish_ids):
            """Put dish cards on the user's screen. Only dishes this user can order now are shown."""
            shown = []
            for did in dict.fromkeys(str(x).upper() for x in dish_ids or []):
                d = self.catalog.get_dish(did)
                if not d or session_conflict(did) or len(shown) == 4:
                    continue
                r = self.s.commerce.restaurant_public(self.s.commerce.restaurants[d["restaurant_id"]], user())
                if r["is_open"] and r["delivers_to_you"]:
                    shown.append({**self.s.commerce.dish_public(d, user(), r["travel_minutes"]), "restaurant": r["name"]})
            if shown:
                turn["options"] = shown
                state["options"] = [{k: o[k] for k in OPTION_FIELDS} for o in shown]
            return shown

        def lead_with(reply):
            """Put the dish that the reply names first at the top, so "the first one" is the one Genie talked about."""
            low = reply.lower()
            def place(o):
                at = low.find(re.sub(r"\s*\(.*?\)", "", o["name"]).lower())
                return at if at >= 0 else len(low)
            turn["options"] = sorted(turn["options"], key=place)
            state["options"] = [{k: o[k] for k in OPTION_FIELDS} for o in turn["options"]]

        async def say(text, **flags):
            turn["text"] = text
            if turn["options"]:
                lead_with(text)
                await _emit({"type": "options", "options": turn["options"]})
            turn["flags"].update(flags)
            for chunk in re.findall(r".{1,24}(?:\s|$)|.+", text, flags=re.S):
                await _emit({"type": "text", "delta": chunk})

        ctx = SimpleNamespace(tools=SimpleNamespace(call=call), state=state, say=say, show=show, lead_with=lead_with, catalog=self.catalog, user=user, tool_list=tool_list)
        try:
            await self._run_turn(ctx, message, gate, turn)
        except Exception:
            log.exception("genie error")
            await say("Sorry, something went wrong on my side. Please check your orders before trying again.", error=True)
        state["history"] += [{"role": "user", "content": message}, {"role": "assistant", "content": turn["text"]}]
        state["history"] = state["history"][-40:]
        self._save_state(user_id, conversation_id, state)
        u = state["usage"]
        summary = {"mode": self.mode, "fell_back_to_planner": turn["fell_back"], "text": turn["text"],
                   "flags": {k: v for k, v in turn["flags"].items() if k != "preview"}, "preview": turn["flags"].get("preview"), "options": turn["options"],
                   "tool_calls": turn["tool_calls"], "latency_ms": round((time.perf_counter() - started) * 1000),
                   "usage": {"prompt_tokens": u["prompt_tokens"] - usage0["prompt_tokens"], "completion_tokens": u["completion_tokens"] - usage0["completion_tokens"], "model": u["model"]},
                   "cost_usd": round(u["cost_usd"] - usage0["cost_usd"], 6), "cart": self.s.commerce.view_cart(user())}
        await _emit({"type": "done", "summary": summary})
        return summary

    def _save_state(self, uid, cid, state):
        key = f"{uid}:{cid or 'default'}"
        self.s.db.run("INSERT INTO genie_state (key, data, updated_at) VALUES (:k, :d, :t) "
                      "ON CONFLICT (key) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
                      k=key, d=json.dumps(state, default=str, ensure_ascii=False), t=datetime.now(timezone.utc).isoformat())

    async def _run_turn(self, ctx, message, gate, turn):
        state, say = ctx.state, ctx.say
        lang = state["lang"] = language(message, state.get("lang", "en"))
        pending = state["pending"]
        if pending and is_affirmative(message):
            gate["allow_place"] = True
            try:
                r = await ctx.tools.call("place_order", {"confirmation_id": pending["confirmation_id"]})
            finally:
                gate["allow_place"] = False
            if r["ok"]:
                state["pending"] = None
                state["options"] = []
                return await say(order_placed(r["data"], lang), ordered=True, order=r["data"])
            err = r["error"]
            if err["code"] == "RECONFIRMATION_REQUIRED":
                pv = pending["preview"]
                state["pending"] = {**pending, "confirmation_id": err["details"]["reconfirmation_id"], "stage": "reconfirm"}
                return await say(tr("sure", lang, total=pv["total"], over=over_text(pv["warnings"], lang)),
                                 asked_again=True, clarifying=True)
            state["pending"] = None
            if err["code"] in RETRY_PREVIEW:
                return await preview(ctx, f"That preview is no longer valid ({err['message']}). Here's the updated one:")
            return await say(f"I couldn't place the order: {err['message']}")
        if pending and is_negative(message) and len(message.split()) <= 3:
            state["pending"] = None
            if parse_message(message).get("command") in ("cancel_last", "cancel_order"):
                await ctx.tools.call("clear_cart", {})
                return await say("Cancelled. Nothing was ordered, and I've emptied your cart. What would you like instead?")
            return await say(tr("change", lang), clarifying=True)
        answering = self.mode == "llm" and self.providers and state["history"] and "?" in state["history"][-1]["content"]
        if not pending and is_affirmative(message) and not state.get("options") and not answering:
            return await say("There's nothing waiting for confirmation right now. What would you like to order?", clarifying=True)
        state["pending"] = None
        if self.mode == "llm" and self.providers:
            parsed = parse_message(message, self.catalog.dish_vocab)
            if (reply := small_talk(message)) and UNFINISHED.search(message.lower().strip()):
                return await say(reply, clarifying=True)
            if not state["history"] and len(message.split()) <= 4 and not is_actionable(parsed) and "?" not in message and not small_talk(message):
                return await planner_turn(ctx, message)
            if quick(ctx, message, parsed):
                return await planner_turn(ctx, message)
            absorb_session_constraints(state, parsed)
            try:
                return await llm_turn(ctx, message, self.providers)
            except RuntimeError as e:
                log.warning("LLM failed, using planner: %s", e)
                turn["fell_back"] = True
        return await planner_turn(ctx, message)

    def hello(self, user_id: str) -> dict:
        user = self.s.auth.get_user(user_id)
        ideas = suggest(user["city"])
        u = self.s.commerce.usual_order(user)
        usual = (f" Or your usual from **{u['restaurant']['name']}** ({', '.join(i['name'] for i in u['last_items'])})? Just say \"my usual\"." if u else "")
        name = f" {user['name'].split()[0]}" if user.get("name") and user["name"] != "Eval user" else ""
        return {"text": f"Hi{name}! I'm Genie. {ideas['line']}What would you like for {ideas['meal']}?{usual}", "suggestions": [c for c in ideas["chips"] if u or c != "My usual"], "mode": self.mode}
