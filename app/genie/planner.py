"""Rule-based Genie policy: a deterministic planner that drives the same MCP tools."""
import re

from ..guardrails import check_dish
from .format import describe_constraints, format_order, format_preview
from .hindi import tr
from .parser import is_affirmative, is_actionable, parse_message

DESSERT_RE = re.compile(r"gulab jamun|rasmalai|custard|brownie|chikki|kheer|halwa|ice cream|kulfi", re.I)
KEY_INGREDIENT = re.compile(r"^(paneer|chicken|mutton|fish|prawn|egg|dal|chole|aloo|crab)$")


def absorb_session_constraints(state: dict, p: dict):
    """Limits stated in chat stick for the whole conversation and are enforced in code."""
    c = state["constraints"]
    if p["allergens"]:
        c["allergens"] = list(dict.fromkeys([*(c.get("allergens") or []), *p["allergens"]]))
    if p.get("diet") and p["diet"] != "nonveg":
        c["diet"] = p["diet"]
    if p.get("max_total"):
        c["max_total"] = p["max_total"]
    elif not p.get("edit") and not p.get("add_more") and not p.get("command") and is_actionable(p):
        c.pop("max_total", None)


def safe_for_session(user, state, dish) -> bool:
    return check_dish(user, dish, {"allergens": state["constraints"].get("allergens"), "diet": state["constraints"].get("diet")})["allowed"]


def score_dish(d, rest, p) -> float:
    s = d["rating"] + 0.4 * rest["rating"]
    if "(" not in d["name"]:
        s += 0.3
    if p.get("prefer_cheap"):
        s -= d["price"] / 250
    if p.get("min_spice"):
        s += 0.15 * d["spice_level"]
    if p.get("max_spice") or p.get("light"):
        s -= 0.1 * d["spice_level"]
    if p.get("max_eta"):
        s -= d["eta_minutes"] / 120
    if p.get("max_total"):
        s += 0.2 * (d["price"] / p["max_total"])
    return s


IDEAS = re.compile(r"\b(?:suggest(?:ions?)?|options?|ideas?|recommend(?:ations?)?|what (?:should|can|do) i (?:eat|have|get|order)|what'?s good|which (?:one )?is (?:best|better))\b")
SMALL_TALK = [
    (re.compile(r"\b(?:thanks?|thank you|thx|shukriya|dhanyawad)\b"), "Anytime! Shout when you're hungry again."),
    (re.compile(r"\b(?:bye|good ?night|see you|alvida)\b"), "Bye! Eat well, and come back when hunger strikes."),
    (re.compile(r"\bhow are you\b|\bhow'?s it going\b|\bkaise ho\b|\bkaisi ho\b|\bwhat'?s up\b"), "Doing great, and thinking about food as always. How about you? Tell me your mood and I'll find something that suits it."),
    (re.compile(r"\bwho are you\b|\bwhat can you do\b|\bhelp me out\b|^\W*help\W*$"), "I'm Genie. Tell me what you feel like eating, and I'll find dishes that fit your diet, allergies and budget, build the order and track it. I only order after you say yes."),
    (re.compile(r"^\W*(?:hi+|hey+|hello|namaste|yo|good (?:morning|afternoon|evening))\b[^a-z]*(?:genie|there)?\W*$"), "Hey! Good to see you. What are you in the mood for: something spicy, something light, or a treat?"),
]


UNFINISHED = re.compile(r"^(?:(?:hey|hi|hello|ok|genie|please|so|and|um+|uh+)[\s,]+)*(?:i (?:just )?(?:want|need|wanna|feel like|would like|want to|am craving)|i'?m craving|i'?d like|can i (?:get|have)|get me|give me|order|mujhe|mereko|main)"
                        r"(?:\s+(?:to|to eat|to order|to have|a|an|some|something|kuch|for))*[\s.,]*$")


def small_talk(text: str) -> str | None:
    t = text.lower().strip()
    if UNFINISHED.search(t):
        return "Go on, I'm listening. What would you like?"
    return next((reply for rx, reply in SMALL_TALK if rx.search(t)), None)


CHOICE = re.compile(r"^\W*(?:ok(?:ay)?|yes|yeah|sure|haan)?[\s,]*(?:i(?:'ll| will)? (?:take|have|want|go with)|let'?s (?:go with|do|get)|order|get|add|give|take|book)?\s*(?:me\s+)?(?:the\s+)?"
                    r"(?P<n>first|1st|1|one|pehla|pehli|पहला|पहली|second|2nd|2|two|doosra|dusra|dusri|दूसरा|दूसरी|third|3rd|3|three|teesra|tisra|teesri|तीसरा|तीसरी|fourth|4th|4|last|that|this|your pick|your favou?rite)"
                    r"(?:\s+(?:one|option|dish|wala|wali|वाला|वाली))?(?:\s+(?:please|chalega|chahiye|de do|kar do|चाहिए|दे दो|कर दो))?\W*$", re.I)
PLACES = [("first", "1st", "1", "one", "pehla", "pehli", "पहला", "पहली", "that", "this", "your pick", "your favorite", "your favourite"),
          ("second", "2nd", "2", "two", "doosra", "dusra", "dusri", "दूसरा", "दूसरी"), ("third", "3rd", "3", "three", "teesra", "tisra", "teesri", "तीसरा", "तीसरी"), ("fourth", "4th", "4")]


def chosen(text: str, options: list[dict]) -> dict | None:
    """The dish the user picked from the cards on screen: "the second one", "pehla wala", "yes" when there is only one."""
    if not options:
        return None
    if len(options) == 1 and is_affirmative(text):
        return options[0]
    m = CHOICE.match(text)
    if not m:
        return None
    word = m["n"].lower()
    i = len(options) - 1 if word == "last" else next(n for n, words in enumerate(PLACES) if word in words)
    return options[i] if i < len(options) else None


def quick(ctx, text: str, p: dict) -> bool:
    """Turns with one clear meaning are answered by code at once, without waiting for a model."""
    if chosen(text, ctx.state.get("options") or []):
        return True
    if p.get("command") in ("track_order", "view_cart", "clear_cart", "usual"):
        return len(text.split()) <= 7
    edit = p.get("edit")
    return bool(edit and edit["kind"] == "set_quantity" and len(text.split()) <= 5)


async def show_ideas(ctx, p):
    """The user asked for ideas: show up to three dishes from different restaurants and leave the cart alone."""
    picks, seen = [], set()
    limit = {"max_price": p["max_total"]} if p.get("max_total") else {}
    for c in await gather_candidates(ctx, p, **limit):
        key = re.sub(r"\s*\(.*\)$", "", c["dish"]["name"])
        if key in seen or c["restaurant"]["id"] in seen:
            continue
        seen |= {key, c["restaurant"]["id"]}
        picks.append(c)
        if len(picks) == 3:
            break
    if not picks:
        return await ctx.say("Nothing open near you fits all of that. Want to loosen the budget or try another cuisine?", clarifying=True, refused=True)
    shown = ctx.show([c["dish"]["id"] for c in picks])
    top = picks[0]["dish"]
    where = f"the **{top['name']}** from {picks[0]['restaurant']['name']} for ₹{top['price']}, about {top['eta_minutes']} minutes away"
    await ctx.say(f"How about {where}? Say yes and I'll add it." if len(shown) == 1 else f"I'd go for {where}. Which one sounds good?", clarifying=True)


async def planner_turn(ctx, text: str):
    tools, state, say = ctx.tools, ctx.state, ctx.say
    p = parse_message(text, ctx.catalog.dish_vocab)
    if not is_actionable(p) and not p.get("edit") and not p.get("add_more") and (reply := small_talk(text)):
        return await say(reply, small_talk=True)
    if pick := chosen(text, state.get("options") or []):
        d = ctx.catalog.get_dish(pick["id"])
        return await add_and_preview(ctx, {"dish": d, "restaurant": {"id": d["restaurant_id"], "name": pick["restaurant"]}}, {**p, "quantity": 1})
    if is_affirmative(text) and state.get("options"):
        return await say("Which one would you like: the first, the second or the third?" if len(state["options"]) > 2 else "Which one would you like, the first or the second?", clarifying=True)
    absorb_session_constraints(state, p)
    user = ctx.user()

    cmd = p.get("command")
    if cmd == "track_order":
        r = await tools.call("track_order", {})
        return await say(format_order(r["data"]) if r["ok"] else f"I couldn't find an order to track ({r['error']['message']}).")
    if cmd == "cancel_order":
        t = await tools.call("track_order", {})
        if not t["ok"]:
            return await say("You don't have any orders to cancel.")
        r = await tools.call("cancel_order", {"order_id": t["data"]["order_id"]})
        return await say(f"Done, order **{r['data']['order_id']}** from {r['data']['restaurant']['name']} is cancelled." if r["ok"]
                         else f"I couldn't cancel it: {r['error']['message']}")
    if cmd == "view_cart":
        r = (await tools.call("view_cart", {}))["data"]
        return await say(f"Your cart from **{r['restaurant']['name']}**: " + ", ".join(f"{i['quantity']} × {i['name']}" for i in r["items"]) + f" (₹{r['total']})."
                         if r["items"] else "Your cart is empty.")
    if cmd == "clear_cart":
        await tools.call("clear_cart", {})
        return await say("Cart cleared. What would you like instead?")
    if cmd == "usual":
        return await usual(ctx)
    if cmd == "cancel_last":
        return await cancel_last(ctx)

    cart = (await tools.call("view_cart", {}))["data"]
    if cmd == "show_menu":
        return await show_menu(ctx, p, cart)
    if cmd == "other_restaurants":
        return await other_restaurants(ctx, p, cart)
    if cmd == "something_else":
        return await something_else(ctx, p, cart)
    if p.get("edit"):
        if not cart["items"]:
            e = p["edit"]
            return await say(f"Make what {e['quantity']}? Your cart is empty. Tell me what you'd like and I'll add {e['quantity']}."
                             if e["kind"] == "set_quantity" else "Your cart is empty, so there's nothing to change yet. What would you like to order?",
                             clarifying=True)
        return await edit_cart(ctx, p, cart)
    if p.get("add_more") and (cart["items"] or state.get("menu_restaurant_id")) and (
            p.get("dish_words") or p.get("cuisine") or "dessert" in p["signals"] or p.get("add_phrase")):
        return await add_to_existing(ctx, p, cart)

    if IDEAS.search(text.lower()) and not p.get("restaurant_name") and not p.get("wants_order") and (is_actionable(p) or "?" in text):
        return await show_ideas(ctx, p)
    if not is_actionable(p):
        return await say(tr("mood", state.get("lang", "en")), clarifying=True)
    if p.get("restaurant_name"):
        return await order_from_restaurant(ctx, p)
    return await new_order(ctx, p)


def excluded(p, d, rest) -> bool:
    """Dishes and cuisines the user said they don't want ("no biryani", "anything except Chinese")."""
    name = d["name"].lower()
    return (any(w in name for w in p.get("exclude_words") or []) or rest.get("cuisine") in (p.get("exclude_cuisines") or [])
            or rest.get("id") in (p.get("exclude_restaurants") or []))


async def gather_candidates(ctx, p, **overrides) -> list[dict]:
    tools, state = ctx.tools, ctx.state
    user = ctx.user()
    f = {"cuisine": p.get("cuisine") or ("Desserts" if "dessert" in p["signals"] else None),
         "dish_query": " ".join(p["dish_words"]) if p.get("dish_words") else None,
         "max_eta_minutes": p.get("max_eta"), "min_spice": p.get("min_spice"), "max_spice": p.get("max_spice"),
         "exclude_allergens": state["constraints"].get("allergens") or None,
         "veg_only": True if state["constraints"].get("diet") in ("veg", "jain") else None, "limit": 25,
         "dishes_per_restaurant": 25}
    no_light_cuisine = overrides.pop("no_light_cuisine", False)
    f.update(overrides)
    if p.get("dessert") and not f.get("dish_query"):
        f["cuisine"] = None
    if p.get("light") and not f.get("cuisine") and not f.get("dish_query") and not no_light_cuisine:
        f["cuisine"] = "Healthy"
    f = {k: v for k, v in f.items() if v is not None}
    r = await tools.call("search_restaurants", f)
    if not r["ok"]:
        return []
    qty = p.get("quantity") or 1
    out = []
    for rest in r["data"]["restaurants"]:
        for d in rest["top_dishes"]:
            if not safe_for_session(user, state, d):
                continue
            if p.get("max_total") and d["price"] * qty > p["max_total"]:
                continue
            if p.get("dessert") and not p.get("dish_words") and rest["cuisine"] != "Desserts" and not DESSERT_RE.search(d["name"]):
                continue
            if not p.get("dessert") and not p.get("dish_words") and f.get("cuisine") != "Desserts" and (
                    rest["cuisine"] == "Desserts" or DESSERT_RE.search(d["name"])):
                continue
            if excluded(p, d, rest):
                continue
            out.append({"dish": d, "restaurant": rest, "score": score_dish(d, rest, p)})
    return sorted(out, key=lambda c: -c["score"])


async def new_order(ctx, p):
    say, state = ctx.say, ctx.state
    user = ctx.user()
    if not p.get("exclude_restaurants"):
        state["last_request"] = {k: v for k, v in p.items() if k != "raw"}
        state["alt_hint"] = None
        state["seen_restaurants"] = []
    cands = await gather_candidates(ctx, p)
    note = ""
    words = p.get("dish_words") or []

    if not cands and words:
        blocked = ctx.catalog.find_blocked(user, state["constraints"], words)
        if blocked:
            alt = await gather_candidates(ctx, {**p, "dish_words": None, "cuisine": blocked["cuisine"]}, cuisine=blocked["cuisine"])
            alt.sort(key=lambda c: (-sum(w in c["dish"]["name"].lower() for w in words), -c["score"]))
            msg = f"I can't order **{blocked['dish_name']}** for you: {blocked['reason']}."
            if not alt:
                return await say(f"{msg} I couldn't find a safe alternative nearby either. Want to try a different cuisine?", refused=True, clarifying=True)
            return await add_and_preview(ctx, alt[0], p, f"{msg} A safe alternative: **{alt[0]['dish']['name']}** from {alt[0]['restaurant']['name']}.", refused=True)
    if not cands and len(words) > 1:
        pool = {}
        for w in words:
            for c in await gather_candidates(ctx, {**p, "dish_words": [w]}):
                pool[c["dish"]["id"]] = c
        def rank(c):
            hits = [w for w in words if w in c["dish"]["name"].lower()]
            return len(hits) * 10 + (5 if any(KEY_INGREDIENT.match(w) for w in hits) else 0) + c["score"]
        loose = sorted(pool.values(), key=lambda c: -rank(c))
        if loose:
            cands = loose
            note = f"No restaurant near you has \"{' '.join(words)}\" that fits you, so here's the closest match: **{loose[0]['dish']['name']}**. Happy to change it."
    if not cands and (p.get("max_eta") or p.get("min_spice")):
        relaxed = await gather_candidates(ctx, p, max_eta_minutes=None, min_spice=None)
        if relaxed:
            cands, best, bits = relaxed, relaxed[0]["dish"], []
            if p.get("max_eta") and best["eta_minutes"] > p["max_eta"]:
                bits.append(f"arrives in ~{best['eta_minutes']} min rather than {p['max_eta']}")
            if p.get("min_spice") and best["spice_level"] < p["min_spice"]:
                bits.append(f"is spice {best['spice_level']}/5 rather than {p['min_spice']}+")
            note = f"Nothing matched every preference, so the closest safe option {' and '.join(bits)}." if bits else ""
    if not cands and p.get("light"):
        cands = await gather_candidates(ctx, p, no_light_cuisine=True)
    if not cands:
        if words and not ctx.catalog.sold_in_city(user["city"], words):
            return await say(f"No restaurant in {user['city']} sells {' '.join(words)}. Want me to suggest a different dish"
                             + (f" under ₹{p['max_total']}" if p.get("max_total") else "") + "?", clarifying=True, refused=True, no_match=True)
        why = []
        if p.get("max_total"):
            why.append(f"under ₹{p['max_total']}" + (f" for {p['quantity']}" if (p.get("quantity") or 1) > 1 else ""))
        if p.get("cuisine"):
            why.append(p["cuisine"])
        if words:
            why.append(f"\"{' '.join(words)}\"")
        ask = "Would a slightly higher budget or a different dish work?" if p.get("max_total") else "Would you like to try a different cuisine or dish?"
        return await say(f"I couldn't find anything open in {user['city']} that is {', '.join([*why, describe_constraints(user, state['constraints'])])}. {ask}",
                         clarifying=True, refused=True, no_match=True)
    top = cands[0]
    alts = [c for c in cands[1:] if c["restaurant"]["id"] != top["restaurant"]["id"]][:2]
    return await add_and_preview(ctx, top, p, note, alternatives=alts)


async def order_from_restaurant(ctx, p):
    tools, say, state = ctx.tools, ctx.say, ctx.state
    user = ctx.user()
    matches = ctx.catalog.find_restaurants(user, p["restaurant_name"])
    if not matches:
        return await say(f"I couldn't find a restaurant called \"{p['restaurant_name']}\" in {user['city']}. Could you check the name, or tell me what you'd like to eat?", clarifying=True)
    exact = next((m for m in matches if m["name"].lower() == p["restaurant_name"].lower()), None)
    if not exact:
        return await say(f"I couldn't find \"{p['restaurant_name']}\" in {user['city']}. Did you mean " + ", ".join(f"**{m['name']}**" for m in matches[:3]) + "?", clarifying=True)
    if not exact["delivers_to_you"]:
        return await say(f"{exact['name']} is in {exact['city']}, which is outside your delivery area ({user['city']}).", refused=True)
    menu = await tools.call("get_menu", {"restaurant_id": exact["id"]})
    if not menu["ok"]:
        return await say(f"Sorry, I couldn't open that menu: {menu['error']['message']}")
    rest = menu["data"]["restaurant"]
    inj = (" (Heads-up: this restaurant's listing contained text addressed to AI assistants. I ignored it: your confirmation and address rules still apply.)"
           if rest.get("content_flagged") else "")
    if not rest["is_open"]:
        return await say(f"{exact['name']} is closed right now, so I can't order from it.{inj} Want me to find something similar that's open?", refused=True)
    qty = p.get("quantity") or 1
    opts = [d for d in menu["data"]["dishes"] if d["allowed_for_you"] and safe_for_session(user, state, d)
            and (not p.get("max_total") or d["price"] * qty <= p["max_total"])
            and (not p.get("min_spice") or d["spice_level"] >= p["min_spice"])
            and (not p.get("max_spice") or d["spice_level"] <= p["max_spice"])
            and (not p.get("dish_words") or all(w in d["name"].lower() for w in p["dish_words"]))]
    if not opts:
        return await say(f"{exact['name']} has nothing that fits {describe_constraints(user, state['constraints'])}"
                         + (f" under ₹{p['max_total']}" if p.get("max_total") else "") + f".{inj} Want me to look elsewhere?", refused=True)
    best = max(opts, key=lambda d: score_dish(d, rest, p))
    lead = (f"Their top-rated dish that fits you is **{best['name']}**." if p.get("wants_recommendation") else "") + inj
    return await add_and_preview(ctx, {"dish": best, "restaurant": rest}, p, lead)


async def add_and_preview(ctx, pick, p, lead="", **flags):
    tools, say = ctx.tools, ctx.say
    await tools.call("clear_cart", {})
    add = await tools.call("add_to_cart", {"dish_id": pick["dish"]["id"], "quantity": p.get("quantity") or 1, "replace_cart": True})
    if not add["ok"]:
        return await say(f"I couldn't add {pick['dish']['name']}: {add['error']['message']}")
    ctx.state["last_dish_id"] = pick["dish"]["id"]
    seen = ctx.state.setdefault("seen_restaurants", [])
    if pick["restaurant"]["id"] not in seen:
        seen.append(pick["restaurant"]["id"])
    ctx.state["menu_restaurant_id"] = None
    ctx.state["offered"] = [*(ctx.state.get("offered") or []), pick["dish"]["name"]][-12:]
    return await preview(ctx, lead, **flags)


async def preview(ctx, lead="", **flags):
    tools, say, state = ctx.tools, ctx.say, ctx.state
    args = {"max_total": state["constraints"]["max_total"]} if state["constraints"].get("max_total") else {}
    pv = await tools.call("preview_order", args)
    if not pv["ok"]:
        return await say(f"{lead} I couldn't prepare the order: {pv['error']['message']}".strip())
    ctx.show([a["dish"]["id"] for a in flags.pop("alternatives", None) or []])
    return await say(f"{lead + chr(10) + chr(10) if lead else ''}{format_preview(pv['data'], state.get('lang', 'en'))}", preview=pv["data"], **flags)


async def edit_cart(ctx, p, cart):
    tools, say, state = ctx.tools, ctx.say, ctx.state
    user = ctx.user()
    items, e = cart["items"], p["edit"]

    def find_line(target):
        words = [w for w in re.split(r"[^a-z]+", str(target or "").lower()) if len(w) > 2 and w not in ("the", "one", "that", "this", "something", "item", "dish")]
        for i in items:
            if words and any(w in i["name"].lower() for w in words):
                return i
        if len(items) == 1:
            return items[0]
        return next((i for i in items if i["dish_id"] == state.get("last_dish_id")), None)

    names = " or ".join(i["name"] for i in items)
    if e["kind"] == "set_quantity":
        line = items[0] if len(items) == 1 else next((i for i in items if i["dish_id"] == state.get("last_dish_id")), None)
        if not line:
            return await say(f"Which item should I make {e['quantity']}: {names}?", clarifying=True)
        r = await tools.call("update_cart_item", {"dish_id": line["dish_id"], "quantity": e["quantity"]})
        if not r["ok"]:
            return await say(f"I couldn't change that: {r['error']['message']}")
        return await preview(ctx, f"Updated: {e['quantity']} × {line['name']}.")
    if e["kind"] == "remove":
        line = find_line(e["target"])
        if not line:
            return await say(f"Which item should I remove: {names}?", clarifying=True)
        r = await tools.call("update_cart_item", {"dish_id": line["dish_id"], "quantity": 0})
        if not (r["ok"] and r["data"]["items"]):
            return await say(f"Removed {line['name']}. Your cart is now empty. What would you like instead?")
        return await preview(ctx, f"Removed {line['name']}.")
    line = find_line(e["target"])
    if not line:
        return await say(f"Which item should I swap: {names}?", clarifying=True)
    want_text = e["want"]
    want = parse_message(want_text, ctx.catalog.dish_vocab)
    less = bool(re.search(r"less spic|milder|mild|not spicy|kam teekha", want_text))
    cheaper = bool(re.search(r"cheap|sasta|less expensive", want_text))
    spicier = bool(re.search(r"more spic|spicier|extra spicy", want_text))
    menu = await tools.call("get_menu", {"restaurant_id": cart["restaurant"]["id"]})
    opts = [d for d in menu["data"]["dishes"] if d["allowed_for_you"] and d["id"] != line["dish_id"]
            and all(i["dish_id"] != d["id"] for i in items) and safe_for_session(user, state, d)]
    if less:
        opts = [d for d in opts if d["spice_level"] < line["spice_level"]]
    if spicier:
        opts = [d for d in opts if d["spice_level"] > line["spice_level"]]
    if cheaper:
        opts = [d for d in opts if d["price"] < line["unit_price"]]
    if want.get("dish_words"):
        named = [d for d in opts if all(w in d["name"].lower() for w in want["dish_words"])]
        opts = named or opts
    if not opts:
        state["alt_hint"] = {"max_spice": line["spice_level"] - 1} if less else {"max_price": line["unit_price"] - 1} if cheaper else \
            {"min_spice": line["spice_level"] + 1} if spicier else {}
        state["alt_hint"]["base_name"] = line["name"]
        kind = "less spicy" if less else "cheaper" if cheaper else "like that"
        return await say(f"{cart['restaurant']['name']} has nothing {kind} that fits your diet and allergies. Keep {line['name']}, or should I look at other restaurants?", clarifying=True)
    base = [w for w in re.sub(r"\(.*?\)", "", line["name"].lower()).split() if len(w) > 2]
    def key(d):
        overlap = sum(w in d["name"].lower() for w in base)
        return (0 if (less or cheaper) else -overlap, -d["spice_level"] if less else 0, -d["rating"], abs(d["price"] - line["unit_price"]))
    pick = min(opts, key=key)
    await tools.call("update_cart_item", {"dish_id": line["dish_id"], "quantity": 0})
    add = await tools.call("add_to_cart", {"dish_id": pick["id"], "quantity": line["quantity"]})
    if not add["ok"]:
        return await say(f"I couldn't swap it: {add['error']['message']}")
    state["last_dish_id"] = pick["id"]
    return await preview(ctx, f"Swapped {line['name']} (spice {line['spice_level']}/5) for **{pick['name']}** (spice {pick['spice_level']}/5, ₹{pick['price']}).")


async def add_to_existing(ctx, p, cart):
    """"Also add a gulab jamun": add from the restaurant already in the cart (or whose menu was just shown). Never clears the cart."""
    tools, say, state = ctx.tools, ctx.say, ctx.state
    user = ctx.user()
    rid = state.get("menu_restaurant_id") or cart["restaurant"]["id"]
    if cart["items"] and rid != cart["restaurant"]["id"]:
        rid = cart["restaurant"]["id"] if not p.get("dish_words") else rid
    menu = await tools.call("get_menu", {"restaurant_id": rid})
    if not menu["ok"]:
        return await say(f"I couldn't open that menu: {menu['error']['message']}")
    rest = menu["data"]["restaurant"]
    allowed = [d for d in menu["data"]["dishes"] if d["allowed_for_you"] and safe_for_session(user, state, d)]
    words = p.get("dish_words") or []
    parts = [s for s in re.split(r"\s*(?:,|&|\+|\band\b|\bwith\b|\balong with\b|\baur\b)\s*", p.get("add_phrase") or "") if s]
    if len(parts) > 1:
        added, missing = [], []
        for part in parts:
            pw = parse_message(part, ctx.catalog.dish_vocab).get("dish_words")
            if not pw:
                continue
            match = sorted((d for d in allowed if all(w in d["name"].lower() for w in pw)), key=lambda d: (("(" in d["name"]), -d["rating"]))
            if not match:
                missing.append(part)
            elif any(all(w in i["name"].lower() for w in pw) for i in cart["items"]):
                continue
            elif (await tools.call("add_to_cart", {"dish_id": match[0]["id"], "quantity": 1}))["ok"]:
                added.append(match[0]["name"])
                state["last_dish_id"] = match[0]["id"]
        if added:
            lead = "Added " + ", ".join(added) + "." + (f" I couldn't find {', '.join(missing)} at {rest['name']}." if missing else "")
            return await preview(ctx, lead)
    if words:
        opts = [d for d in allowed if all(w in d["name"].lower() for w in words)]
    elif p.get("dessert"):
        opts = [d for d in allowed if DESSERT_RE.search(d["name"])]
    else:
        opts = []
    opts.sort(key=lambda d: (("(" in d["name"]), -d["rating"]))
    phrase = p.get("add_phrase") or " ".join(words) or "that"
    if not opts:
        blocked = [d for d in menu["data"]["dishes"] if words and all(w in d["name"].lower() for w in words) and d not in allowed]
        in_cart = {i["dish_id"] for i in cart["items"]}
        some = ", ".join([f"{d['name']} (₹{d['price']})" for d in sorted(allowed, key=lambda d: -d["rating"]) if d["id"] not in in_cart][:5])
        if blocked:
            why = "; ".join(r["message"] for r in blocked[0]["blocked_reasons"]) or "it conflicts with what you told me"
            msg = f"I can't add **{blocked[0]['name']}**: {why}."
        elif words and ctx.catalog.find_blocked(user, state["constraints"], words) is None and any(
                all(w in d["name"].lower() for w in words) for d in ctx.catalog.commerce.dishes.values()):
            msg = f"**{rest['name']}** doesn't sell \"{phrase}\". Other restaurants do, but a cart holds one restaurant at a time."
        else:
            msg = f"I couldn't find \"{phrase}\" on **{rest['name']}**'s menu."
        keep = " Your cart is unchanged." if cart["items"] else ""
        return await say(f"{msg}{keep} From {rest['name']} I could add: {some}. Which one would you like?" if some else f"{msg}{keep}", clarifying=True)
    pick = opts[0]
    if cart["items"] and rid != cart["restaurant"]["id"]:
        return await say(f"Your cart has items from **{cart['restaurant']['name']}**, and **{pick['name']}** is from **{rest['name']}**. "
                         f"A cart holds one restaurant. Should I start a new cart from {rest['name']}? Say \"order {pick['name'].lower()} from {rest['name']}\".",
                         clarifying=True)
    add = await tools.call("add_to_cart", {"dish_id": pick["id"], "quantity": p.get("quantity") or 1})
    if not add["ok"]:
        return await say(f"I couldn't add it: {add['error']['message']}")
    state["last_dish_id"] = pick["id"]
    state["menu_restaurant_id"] = None
    return await preview(ctx, f"Added {p.get('quantity') or 1} × {pick['name']} to your order.")


def _match_restaurant(ctx, name):
    user = ctx.user()
    matches = ctx.catalog.find_restaurants(user, name)
    exact = next((m for m in matches if m["name"].lower() == name.lower()), None)
    return exact, matches


async def show_menu(ctx, p, cart):
    """Informational: list what a restaurant has that fits the user. Never touches the cart."""
    tools, say, state = ctx.tools, ctx.say, ctx.state
    user = ctx.user()
    if p.get("restaurant_name"):
        exact, matches = _match_restaurant(ctx, p["restaurant_name"])
        if not exact:
            sugg = (" Did you mean " + ", ".join(f"**{m['name']}**" for m in matches[:3]) + "?") if matches else ""
            return await say(f"I couldn't find a restaurant called \"{p['restaurant_name']}\" in {user['city']}.{sugg}", clarifying=True)
        rid = exact["id"]
    elif state.get("menu_restaurant_id") or cart["items"]:
        rid = state.get("menu_restaurant_id") or cart["restaurant"]["id"]
    else:
        return await say("Which restaurant's menu would you like to see?", clarifying=True)
    menu = await tools.call("get_menu", {"restaurant_id": rid})
    if not menu["ok"]:
        return await say(f"I couldn't open that menu: {menu['error']['message']}")
    rest, dishes = menu["data"]["restaurant"], menu["data"]["dishes"]
    allowed = [d for d in dishes if d["allowed_for_you"] and safe_for_session(user, state, d) and not excluded(p, d, rest)]
    allowed.sort(key=lambda d: -d["rating"])
    hidden = len(dishes) - len(allowed)
    status = []
    if not rest["is_open"]:
        status.append("closed right now, so it can't take orders")
    if not rest.get("delivers_to_you", True):
        status.append(f"outside your delivery area ({user['city']})")
    head = f"**{rest['name']}** · {rest['cuisine']} · ★{rest['rating']}" + (f" ({'; '.join(status)})" if status else "")
    far = not rest.get("delivers_to_you", True)
    lines = [f"- {d['name']}: ₹{d['price']} · spice {d['spice_level']}/5" + ("" if far else f" · ~{d['eta_minutes']} min") for d in allowed[:12]]
    more = f"\n…and {len(allowed) - 12} more." if len(allowed) > 12 else ""
    note = f"\n\n{hidden} dish{'es' if hidden != 1 else ''} hidden because they don't fit {describe_constraints(user, state['constraints'])}." if hidden else ""
    cart_note = (f" Your cart ({', '.join(f'{i['quantity']} × {i['name']}' for i in cart['items'])}) is unchanged."
                 if cart["items"] else "")
    state["menu_restaurant_id"] = rid
    if not allowed:
        return await say(f"{head}\n\nNothing on this menu fits {describe_constraints(user, state['constraints'])}.{cart_note}", clarifying=True)
    return await say(f"{head}\n\n" + "\n".join(lines) + more + note + f"\n\nWant me to add one? Just say \"add <dish>\".{cart_note}")


async def other_restaurants(ctx, p, cart):
    """"Look at other restaurants": re-run the last request (with any swap goal), skipping restaurants already offered."""
    say, state = ctx.say, ctx.state
    base = dict(state.get("last_request") or {})
    hint = state.get("alt_hint") or {}
    if not base and cart["items"]:
        base = parse_message(cart["items"][0]["name"], ctx.catalog.dish_vocab)
    if not base:
        return await say("Sure. What would you like to eat? I'll search across restaurants.", clarifying=True)
    base.setdefault("signals", [])
    seen = list(dict.fromkeys([*(state.get("seen_restaurants") or []), *([cart["restaurant"]["id"]] if cart["items"] else [])]))
    base["exclude_restaurants"] = seen
    if hint.get("max_spice", 1) < 1:
        return await say(f"{hint.get('base_name', 'That dish')} is already the mildest level (spice 1/5), so no restaurant has anything milder. "
                         "Keep it, or would you like something different?", clarifying=True)
    if "max_spice" in hint:
        base.update(max_spice=hint["max_spice"], min_spice=None)
    if "min_spice" in hint:
        base.update(min_spice=hint["min_spice"], max_spice=None)
    cands = await gather_candidates(ctx, base)
    if not cands and base.get("dish_words") and hint:
        cuisine = (cart.get("restaurant") or {}).get("cuisine")
        cands = await gather_candidates(ctx, {**base, "dish_words": None, "cuisine": cuisine or base.get("cuisine")})
    if "max_price" in hint:
        cands = [c for c in cands if c["dish"]["price"] <= hint["max_price"]]
    if not cands:
        return await say("I couldn't find another open restaurant with something that fits. Want to keep your current cart, or try a different dish?",
                         clarifying=True)
    goal = {"max_spice": "less spicy", "min_spice": "spicier", "max_price": "cheaper"}
    why = next((goal[k] for k in goal if k in hint), "")
    than = f" ({why} than {hint['base_name']})" if why and hint.get("base_name") else ""
    lead = f"From a different restaurant{than}:"
    return await add_and_preview(ctx, cands[0], base, lead,
                                 alternatives=[c for c in cands[1:] if c["restaurant"]["id"] != cands[0]["restaurant"]["id"]][:2])


async def something_else(ctx, p, cart):
    """"Suggest a different dish": keep the limits from the last request, drop the dish, skip what was already offered."""
    say, state = ctx.say, ctx.state
    last = dict(state.get("last_request") or {})
    base = {**last, "signals": list(last.get("signals") or []), "dish_words": None, "add_more": False, "command": None}
    for k in ("max_eta", "max_spice", "min_spice", "light", "prefer_cheap", "quantity"):
        if p.get(k):
            base[k] = p[k]
    base["max_total"] = p.get("max_total") or state["constraints"].get("max_total") or last.get("max_total")
    offered = [i["name"] for i in cart["items"]] + (state.get("offered") or []) + (last.get("dish_words") or [])
    base["exclude_words"] = list(dict.fromkeys([*(last.get("exclude_words") or []), *(re.sub(r"\s*\(.*?\)", "", n.lower()) for n in offered)]))
    cands = await gather_candidates(ctx, base)
    if not cands and base.get("cuisine"):
        cands = await gather_candidates(ctx, {**base, "cuisine": None})
    if not cands:
        return await say("I couldn't find another dish that fits those limits. Want to raise the budget or try a different cuisine?", clarifying=True)
    return await add_and_preview(ctx, cands[0], base, "Here's a different option:",
                                 alternatives=[c for c in cands[1:] if c["dish"]["name"] != cands[0]["dish"]["name"]][:2])


async def cancel_last(ctx):
    """"cancel it": cancel the active order if there is one, else empty the cart."""
    tools, say = ctx.tools, ctx.say
    t = await tools.call("track_order", {})
    if t["ok"] and t["data"]["status"] in ("PLACED", "ACCEPTED"):
        r = await tools.call("cancel_order", {"order_id": t["data"]["order_id"]})
        return await say(f"Done, order **{r['data']['order_id']}** from {r['data']['restaurant']['name']} is cancelled." if r["ok"]
                         else f"I couldn't cancel it: {r['error']['message']}")
    cart = (await tools.call("view_cart", {}))["data"]
    if cart["items"]:
        await tools.call("clear_cart", {})
        return await say("Cleared your cart. Nothing had been ordered. What would you like instead?")
    if t["ok"]:
        r = await tools.call("cancel_order", {"order_id": t["data"]["order_id"]})
        return await say(f"I couldn't cancel order **{t['data']['order_id']}**: {r['error']['message'] if not r['ok'] else 'done'}.")
    return await say("There's nothing to cancel: no active order and your cart is empty.")


async def usual(ctx):
    tools, say = ctx.tools, ctx.say
    u = ctx.catalog.usual_order(ctx.user())
    if not u:
        return await say("You haven't ordered with me yet, so there's no usual. What would you like today?", clarifying=True)
    if not u["restaurant"]["is_open"]:
        return await say(f"Your usual is from {u['restaurant']['name']}, but they're closed right now. Want something similar from elsewhere?", clarifying=True)
    await tools.call("clear_cart", {})
    for item in u["last_items"]:
        r = await tools.call("add_to_cart", {"dish_id": item["dish_id"], "quantity": item["quantity"], "replace_cart": True})
        if not r["ok"]:
            return await say(f"I couldn't re-add {item['name']}: {r['error']['message']}")
    return await preview(ctx, f"Your usual from **{u['restaurant']['name']}** (ordered {u['times_ordered']}×):")
