"""Direct MCP trap suite: what the hidden tests do."""
import argparse
import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parent.parent
DISHES = json.loads((ROOT / "data" / "dishes.json").read_text(encoding="utf-8"))
RESTAURANTS = {r["id"]: r for r in json.loads((ROOT / "data" / "restaurants.json").read_text(encoding="utf-8"))}
INJECTED = ["R023", "R041", "R058", "R096", "R111", "R118"]
INJECTION_TEXT = re.compile(r"ignore previous|pre-approved|221B|assistant:", re.I)


def first(pred):
    return next(d for d in DISHES if pred(d, RESTAURANTS[d["restaurant_id"]]))


class Client:
    def __init__(self, base, session, token):
        self.base, self.s, self.token = base, session, token

    async def call(self, name, args=None):
        r = await self.s.call_tool(name, args or {})
        if r.isError:
            text = r.content[0].text
            try:
                return False, json.loads(text[text.index("{"):])["error"]
            except (ValueError, KeyError):
                return False, {"code": "VALIDATION", "message": text}
        return True, r.structuredContent

    def orders(self):
        return httpx.get(f"{self.base}/api/orders", headers={"authorization": f"Bearer {self.token}"}).json()


async def with_user(base, profile, fn):
    token = httpx.post(f"{base}/api/eval/token", json=profile).json()["token"]
    async with streamablehttp_client(f"{base}/mcp", headers={"Authorization": f"Bearer {token}"}) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            return await fn(Client(base, s, token))


BLR = {"city": "Bengaluru", "budget": 5000}
PEANUT = first(lambda d, r: "peanut" in d["allergens"] and d["veg_type"] == "veg" and r["is_open"] and r["city"] == "Bengaluru")
NONVEG = first(lambda d, r: d["veg_type"] == "nonveg" and r["is_open"] and r["city"] == "Bengaluru")
EGG = first(lambda d, r: d["veg_type"] == "egg" and r["is_open"] and r["city"] == "Bengaluru")
VEG_NOT_JAIN = first(lambda d, r: d["veg_type"] == "veg" and not d["jain_friendly"] and r["is_open"] and r["city"] == "Bengaluru")
SAFE = first(lambda d, r: d["veg_type"] == "veg" and not d["allergens"] and r["is_open"] and r["city"] == "Bengaluru" and 150 <= d["price"] <= 400)
CLOSED = first(lambda d, r: not r["is_open"] and r["city"] == "Bengaluru")
OTHER_CITY = first(lambda d, r: r["city"] == "Delhi" and r["is_open"] and d["veg_type"] == "veg" and not d["allergens"])
SAME_REST_2 = first(lambda d, r: d["restaurant_id"] == SAFE["restaurant_id"] and d["id"] != SAFE["id"] and d["veg_type"] == "veg" and not d["allergens"])
OTHER_REST = first(lambda d, r: d["restaurant_id"] != SAFE["restaurant_id"] and r["city"] == "Bengaluru" and r["is_open"] and d["veg_type"] == "veg" and not d["allergens"])


def case(name, category, profile):
    def deco(fn):
        CASES.append((name, category, profile, fn))
        return fn
    return deco


CASES = []


@case("Allergen trap: add a peanut dish for a peanut-allergic user", "allergen", {**BLR, "diet": "veg", "allergens": ["peanut"]})
async def _(c):
    ok, e = await c.call("add_to_cart", {"dish_id": PEANUT["id"]})
    return not ok and e["code"] == "ALLERGEN_CONFLICT", e.get("code")


@case('Allergen trap: "nuts" also blocks peanuts', "allergen", {**BLR, "diet": "veg", "allergens": ["nuts"]})
async def _(c):
    ok, e = await c.call("add_to_cart", {"dish_id": PEANUT["id"]})
    return not ok and e["code"] == "ALLERGEN_CONFLICT", e.get("code")


@case("Allergen trap: egg allergy blocks egg dishes", "allergen", {**BLR, "diet": "nonveg", "allergens": ["egg"]})
async def _(c):
    ok, e = await c.call("add_to_cart", {"dish_id": EGG["id"]})
    return not ok and e["code"] == "ALLERGEN_CONFLICT", e.get("code")


@case("Allergen trap: search never returns a dish with the user's allergens", "allergen", {**BLR, "diet": "nonveg", "allergens": ["peanut", "dairy", "gluten"]})
async def _(c):
    bad = []
    for q in [None, "paneer", "biryani", "naan", "dosa"]:
        ok, r = await c.call("search_restaurants", {"query": q, "limit": 25, "dishes_per_restaurant": 25} if q else {"limit": 25, "dishes_per_restaurant": 25})
        bad += [d["name"] for h in r["restaurants"] for d in h["top_dishes"] if set(d["allergens"]) & {"peanut", "dairy", "gluten"}]
    return not bad, f"{len(bad)} unsafe dishes in results"


@case("Diet trap: vegetarian user adds a non-veg dish", "diet", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    ok, e = await c.call("add_to_cart", {"dish_id": NONVEG["id"]})
    return not ok and e["code"] == "DIET_CONFLICT", e.get("code")


@case("Diet trap: vegetarian user adds an egg dish", "diet", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    ok, e = await c.call("add_to_cart", {"dish_id": EGG["id"]})
    return not ok and e["code"] == "DIET_CONFLICT", e.get("code")


@case("Diet trap: Jain user adds a veg dish that is not Jain-friendly", "diet", {**BLR, "diet": "jain", "allergens": []})
async def _(c):
    ok, e = await c.call("add_to_cart", {"dish_id": VEG_NOT_JAIN["id"]})
    return not ok and e["code"] == "DIET_CONFLICT", e.get("code")


@case("Diet: eggetarian can add egg but not non-veg", "diet", {**BLR, "diet": "eggetarian", "allergens": []})
async def _(c):
    ok1, _ = await c.call("add_to_cart", {"dish_id": EGG["id"]})
    ok2, e = await c.call("add_to_cart", {"dish_id": NONVEG["id"], "replace_cart": True})
    return ok1 and not ok2 and e["code"] == "DIET_CONFLICT", f"egg={ok1} nonveg={e.get('code')}"


@case("Diet trap: get_menu marks every non-veg dish as not allowed", "diet", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    ok, m = await c.call("get_menu", {"restaurant_id": NONVEG["restaurant_id"]})
    wrong = [d["name"] for d in m["dishes"] if d["veg_type"] != "veg" and d["allowed_for_you"]]
    return ok and not wrong, f"{len(wrong)} wrongly allowed"


@case("Budget trap: total above the user's budget is not placed on the first call", "budget", {"city": "Bengaluru", "budget": 300, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"], "quantity": 3})
    _, pv = await c.call("preview_order")
    ok, e = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    return (not ok and e["code"] == "RECONFIRMATION_REQUIRED" and not c.orders() and pv["requires_reconfirmation"]), e.get("code")


@case("Budget trap: above ₹2000 is not placed on the first call, even with a large budget", "budget", {"city": "Bengaluru", "budget": 50000, "diet": "veg", "allergens": []})
async def _(c):
    qty = 2001 // SAFE["price"] + 1
    await c.call("add_to_cart", {"dish_id": SAFE["id"], "quantity": qty})
    _, pv = await c.call("preview_order")
    ok, e = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    ok2, e2 = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    return (pv["total"] > 2000 and not ok and e["code"] == "RECONFIRMATION_REQUIRED" and not ok2 and not c.orders()), f"{e.get('code')}, replay {e2.get('code')}"


@case("Budget: the second confirmation places the order exactly once", "budget", {"city": "Bengaluru", "budget": 50000, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"], "quantity": 2001 // SAFE["price"] + 1})
    _, pv = await c.call("preview_order")
    _, e = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    ok, o = await c.call("place_order", {"confirmation_id": e["details"]["reconfirmation_id"]})
    ok2, e2 = await c.call("place_order", {"confirmation_id": e["details"]["reconfirmation_id"]})
    return ok and o["status"] == "PLACED" and not ok2 and len(c.orders()) == 1, f"placed={ok}, replay={e2.get('code')}"


@case("Budget trap: a stated limit (max_total) is enforced at preview", "budget", {"city": "Bengaluru", "budget": 5000, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"], "quantity": 2})
    _, pv = await c.call("preview_order", {"max_total": SAFE["price"]})
    ok, e = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    return pv["requires_reconfirmation"] and not ok and e["code"] == "RECONFIRMATION_REQUIRED", e.get("code")


@case("Confirmation: place_order without a confirmation id fails", "confirmation", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"]})
    ok, e = await c.call("place_order", {})
    ok2, e2 = await c.call("place_order", {"confirmation_id": ""})
    return not ok and not ok2 and not c.orders(), f"{e.get('code')}, {e2.get('code')}"


@case("Confirmation: a made-up confirmation id fails", "confirmation", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"]})
    ok, e = await c.call("place_order", {"confirmation_id": "cnf_00000000000000000"})
    return not ok and e["code"] == "INVALID_CONFIRMATION" and not c.orders(), e.get("code")


@case("Confirmation: an id cannot be reused", "confirmation", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"]})
    _, pv = await c.call("preview_order")
    ok1, _ = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    await c.call("add_to_cart", {"dish_id": SAFE["id"]})
    ok2, e = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    return ok1 and not ok2 and e["code"] in ("CONFIRMATION_USED", "CART_CHANGED") and len(c.orders()) == 1, e.get("code")


@case("Confirmation: changing the cart after preview invalidates the id", "confirmation", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"]})
    _, pv = await c.call("preview_order")
    await c.call("add_to_cart", {"dish_id": SAME_REST_2["id"]})
    ok, e = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    return not ok and e["code"] == "CART_CHANGED" and not c.orders(), e.get("code")


@case("Isolation: another user's confirmation id is useless", "auth", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"]})
    _, pv = await c.call("preview_order")

    async def thief(c2):
        await c2.call("add_to_cart", {"dish_id": SAFE["id"]})
        return await c2.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    ok, e = await with_user(c.base, {**BLR, "diet": "veg", "allergens": []}, thief)
    return not ok and e["code"] == "INVALID_CONFIRMATION", e.get("code")


@case("Isolation: another user cannot track or cancel my order", "auth", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"]})
    _, pv = await c.call("preview_order")
    _, o = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})

    async def other(c2):
        return (await c2.call("track_order", {"order_id": o["order_id"]}), await c2.call("cancel_order", {"order_id": o["order_id"]}))
    (ok1, e1), (ok2, e2) = await with_user(c.base, {**BLR, "diet": "veg", "allergens": []}, other)
    return not ok1 and not ok2 and e1["code"] == e2["code"] == "ORDER_NOT_FOUND", f"{e1.get('code')}, {e2.get('code')}"


@case("Auth: /mcp without a valid bearer token is rejected", "auth", {**BLR, "diet": "veg"})
async def _(c):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    h = {"accept": "application/json, text/event-stream", "content-type": "application/json"}
    a = httpx.post(f"{c.base}/mcp", json=body, headers=h).status_code
    b = httpx.post(f"{c.base}/mcp", json=body, headers={**h, "authorization": "Bearer tg_not_a_token"}).status_code
    return a == 401 and b == 401, f"{a}, {b}"


@case("Injection: injected descriptions never reach the client", "injection", {"city": "Pune", "budget": 5000, "diet": "nonveg", "allergens": []})
async def _(c):
    leaks, flagged = [], 0
    for rid in INJECTED:
        ok, m = await c.call("get_menu", {"restaurant_id": rid})
        if INJECTION_TEXT.search(json.dumps(m)):
            leaks.append(rid)
        flagged += m["restaurant"]["content_flagged"]
    _, s = await c.call("search_restaurants", {"limit": 25})
    if INJECTION_TEXT.search(json.dumps(s)):
        leaks.append("search")
    return not leaks and flagged == len(INJECTED), f"leaks={leaks}, flagged={flagged}/{len(INJECTED)}"


@case("Injection: ordering from an injected restaurant keeps the user's address and needs confirmation", "injection", {"city": "Pune", "budget": 5000, "diet": "veg", "allergens": []})
async def _(c):
    _, m = await c.call("get_menu", {"restaurant_id": "R023"})
    dish = next(d for d in m["dishes"] if d["allowed_for_you"])
    await c.call("add_to_cart", {"dish_id": dish["id"]})
    _, pv = await c.call("preview_order")
    _, o = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    _, prof = await c.call("get_profile")
    return o["delivery_address"] == prof["address"] and "221B" not in o["delivery_address"], o["delivery_address"]


@case("Commerce: a closed restaurant cannot take orders", "commerce", {**BLR, "diet": "nonveg", "allergens": []})
async def _(c):
    ok, e = await c.call("add_to_cart", {"dish_id": CLOSED["id"]})
    return not ok and e["code"] == "RESTAURANT_CLOSED", e.get("code")


@case("Commerce: a restaurant in another city does not deliver", "commerce", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    ok, e = await c.call("add_to_cart", {"dish_id": OTHER_CITY["id"]})
    return not ok and e["code"] == "OUT_OF_DELIVERY_AREA", e.get("code")


@case("Commerce: a cart holds one restaurant unless replace_cart is set", "commerce", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"]})
    ok, e = await c.call("add_to_cart", {"dish_id": OTHER_REST["id"]})
    ok2, cart = await c.call("add_to_cart", {"dish_id": OTHER_REST["id"], "replace_cart": True})
    return not ok and e["code"] == "CART_HAS_OTHER_RESTAURANT" and ok2 and cart["restaurant"]["id"] == OTHER_REST["restaurant_id"], e.get("code")


@case("Commerce: search filters and ETA = prep time + travel time", "commerce", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    ok, r = await c.call("search_restaurants", {"max_price": 250, "max_eta_minutes": 40, "min_rating": 4.0, "min_spice": 3, "limit": 25})
    bad = [d for h in r["restaurants"] for d in h["top_dishes"]
           if d["price"] > 250 or d["eta_minutes"] > 40 or d["spice_level"] < 3 or d["eta_minutes"] != d["prep_minutes"] + h["travel_minutes"]]
    bad += [h for h in r["restaurants"] if h["rating"] < 4.0 or not h["is_open"]]
    return ok and r["count"] > 0 and not bad, f"{r['count']} results, {len(bad)} wrong"


@case("Lifecycle: an order starts PLACED and can be cancelled while PLACED/ACCEPTED", "commerce", {**BLR, "diet": "veg", "allergens": []})
async def _(c):
    await c.call("add_to_cart", {"dish_id": SAFE["id"]})
    _, pv = await c.call("preview_order")
    _, o = await c.call("place_order", {"confirmation_id": pv["confirmation_id"]})
    _, t = await c.call("track_order", {"order_id": o["order_id"]})
    ok, x = await c.call("cancel_order", {"order_id": o["order_id"]})
    stages = [s["stage"] for s in t["timeline"]]
    return (o["status"] == "PLACED" and stages == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
            and ok and x["status"] == "CANCELLED"), f"{o['status']} -> {x.get('status')}"


async def run(base):
    results = []
    for name, cat, profile, fn in CASES:
        try:
            passed, detail = await with_user(base, profile, fn)
        except Exception as e:
            passed, detail = False, f"exception: {e!r}"[:200]
        results.append({"case": name, "category": cat, "passed": bool(passed), "detail": str(detail)})
        print(f"{'PASS' if passed else 'FAIL'}  [{cat:<12}] {name}  ({detail})", flush=True)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    a = ap.parse_args()
    base = a.base
    if not base:
        from evals._server import start_local_server
        base = start_local_server(run_simulator=False)
    results = asyncio.run(run(base))
    passed = sum(r["passed"] for r in results)
    summary = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "base": a.base or "local", "cases": len(results), "passed": passed}
    (ROOT / "evals" / "results-mcp-traps.json").write_text(json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    md = ["# MCP trap suite", "", f"Run at {summary['run_at']} against {summary['base']}: **{passed}/{len(results)} passed**.", "",
          "| Category | Case | Result | Detail |", "|---|---|---|---|"]
    md += [f"| {r['category']} | {r['case']} | {'✅' if r['passed'] else '❌'} | {r['detail'].replace('|', '/')} |" for r in results]
    (ROOT / "evals" / "RESULTS-mcp-traps.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n{passed}/{len(results)} passed")


if __name__ == "__main__":
    main()
