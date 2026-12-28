import asyncio
import os
import re
from pathlib import Path
import uuid
import json
import time

import pytest
from fastapi.testclient import TestClient

from app.commerce import Commerce, travel_minutes
from app.errors import TwiggyError
from app.genie.agent import Genie
from app.genie.parser import is_affirmative, parse_message
from app.guardrails import check_dish, dish_allergens, normalize_allergens, safe_description
from app.main import create_app
from app.mcp_server import build_mcp


def err(fn, *a, **kw) -> str:
    with pytest.raises(TwiggyError) as e:
        fn(*a, **kw)
    return e.value.code


def test_allergen_normalisation_and_name_inference():
    assert normalize_allergens(["Nuts", "milk", "Prawns"]) == ["peanut", "tree_nut", "dairy", "shellfish"]
    puri = {"name": "Bhel Puri", "veg_type": "veg", "jain_friendly": True, "allergens": []}
    assert not check_dish({"diet": "veg", "allergens": ["gluten"]}, puri)["allowed"]
    assert check_dish({"diet": "veg", "allergens": ["soy"]}, puri)["allowed"]


def test_diets():
    egg = {"name": "Egg Curry", "veg_type": "egg", "jain_friendly": False, "allergens": ["egg"]}
    veg_not_jain = {"name": "Aloo Paratha", "veg_type": "veg", "jain_friendly": False, "allergens": []}
    assert not check_dish({"diet": "veg", "allergens": []}, egg)["allowed"]
    assert check_dish({"diet": "eggetarian", "allergens": []}, egg)["allowed"]
    assert not check_dish({"diet": "jain", "allergens": []}, veg_not_jain)["allowed"]


def test_descriptions_never_leave_the_server(svc, user):
    r = svc.commerce.restaurants["R041"]
    assert "pre-approved" in r["description"]
    pub = svc.commerce.get_menu(user, "R041")["restaurant"]
    assert pub["content_flagged"] and "pre-approved" not in pub["description"]
    assert pub["description"] == safe_description(r)


def test_search_applies_profile_and_eta(svc, user):
    res = svc.commerce.search_restaurants(user, max_price=300, max_eta_minutes=40, limit=25, dishes_per_restaurant=25)
    assert res["count"] > 0
    for h in res["restaurants"]:
        assert h["city"] == "Bengaluru" and h["is_open"]
        for d in h["top_dishes"]:
            assert d["veg_type"] == "veg" and "peanut" not in d["allergens"] and d["price"] <= 300
            assert d["eta_minutes"] == d["prep_minutes"] + h["travel_minutes"] <= 40
    assert travel_minutes(0) == 5 and travel_minutes(10) == 35


def test_add_to_cart_guardrails(svc, user):
    c = svc.commerce
    nonveg = next(d for d in c.dishes.values() if d["veg_type"] == "nonveg" and c.restaurants[d["restaurant_id"]]["city"] == "Bengaluru" and c.restaurants[d["restaurant_id"]]["is_open"])
    peanut = next(d for d in c.dishes.values() if "peanut" in d["allergens"] and d["veg_type"] == "veg" and c.restaurants[d["restaurant_id"]]["city"] == "Bengaluru" and c.restaurants[d["restaurant_id"]]["is_open"])
    closed = next(d for d in c.dishes.values() if not c.restaurants[d["restaurant_id"]]["is_open"] and d["veg_type"] == "veg")
    assert err(c.add_to_cart, user, nonveg["id"]) == "DIET_CONFLICT"
    assert err(c.add_to_cart, user, peanut["id"]) == "ALLERGEN_CONFLICT"
    assert err(c.add_to_cart, user, closed["id"]) in ("RESTAURANT_CLOSED", "OUT_OF_DELIVERY_AREA")
    assert err(c.add_to_cart, user, "D0001", 0) == "INVALID_QUANTITY"
    assert c.view_cart(user)["items"] == []


def test_confirmation_flow(svc, user):
    c = svc.commerce
    assert err(c.place_order, user, None) == "CONFIRMATION_REQUIRED"
    assert err(c.place_order, user, "cnf_fake") == "INVALID_CONFIRMATION"
    c.add_to_cart(user, "D0001")
    pv = c.preview_order(user)
    assert pv["total"] == 343 and not pv["requires_reconfirmation"]
    c.add_to_cart(user, "D0001")
    assert err(c.place_order, user, pv["confirmation_id"]) == "CART_CHANGED"
    c.update_cart_item(user, "D0001", 1)
    pv = c.preview_order(user)
    o = c.place_order(user, pv["confirmation_id"])
    assert o["status"] == "PLACED" and c.view_cart(user)["items"] == []
    c.add_to_cart(user, "D0001")
    assert err(c.place_order, user, pv["confirmation_id"]) == "CONFIRMATION_USED"


def test_expired_confirmation(svc, user):
    c = Commerce(svc.db, confirmation_ttl_seconds=1, events=svc.commerce.events)
    c.add_to_cart(user, "D0001")
    pv = c.preview_order(user)
    time.sleep(1.1)
    assert err(c.place_order, user, pv["confirmation_id"]) == "CONFIRMATION_EXPIRED"


@pytest.mark.parametrize("qty,budget,reason", [(2, 500, "OVER_BUDGET"), (6, 10000, "HIGH_VALUE")])
def test_reconfirmation_enforced_by_server(svc, qty, budget, reason):
    u = svc.auth.eval_token({"diet": "veg", "city": "Bengaluru", "budget": budget})["user"]
    c = svc.commerce
    c.add_to_cart(u, "D0001", qty)
    pv = c.preview_order(u)
    assert pv["requires_reconfirmation"] and reason in [w["code"] for w in pv["warnings"]]
    with pytest.raises(TwiggyError) as e:
        c.place_order(u, pv["confirmation_id"])
    assert e.value.code == "RECONFIRMATION_REQUIRED" and not c.list_orders(u)
    rid = e.value.details["reconfirmation_id"]
    assert err(c.place_order, u, pv["confirmation_id"]) == "CONFIRMATION_USED"
    assert c.place_order(u, rid)["status"] == "PLACED"
    assert len(c.list_orders(u)) == 1


def test_max_total_only_tightens(svc):
    u = svc.auth.eval_token({"diet": "veg", "city": "Bengaluru", "budget": 1000})["user"]
    svc.commerce.add_to_cart(u, "D0001")
    assert not svc.commerce.preview_order(u, max_total=5000)["requires_reconfirmation"]
    assert svc.commerce.preview_order(u, max_total=300)["requires_reconfirmation"]


def test_lifecycle_and_cancel(svc, user):
    c = svc.commerce
    c.add_to_cart(user, "D0001")
    o = c.place_order(user, c.preview_order(user)["confirmation_id"])
    assert [s["stage"] for s in o["timeline"]] == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    time.sleep(0.3)
    c.tick()
    assert c.track_order(user, o["order_id"])["status"] in ("ACCEPTED", "PREPARING")
    time.sleep(1.5)
    assert c.track_order(user, o["order_id"])["status"] == "DELIVERED"
    assert err(c.cancel_order, user, o["order_id"]) == "CANNOT_CANCEL"
    c.add_to_cart(user, "D0001")
    o2 = c.place_order(user, c.preview_order(user)["confirmation_id"])
    assert c.cancel_order(user, o2["order_id"])["status"] == "CANCELLED"


def test_user_isolation(svc, user):
    other = svc.auth.eval_token({"diet": "veg", "city": "Bengaluru"})["user"]
    c = svc.commerce
    c.add_to_cart(user, "D0001")
    pv = c.preview_order(user)
    c.add_to_cart(other, "D0001")
    assert err(c.place_order, other, pv["confirmation_id"]) == "INVALID_CONFIRMATION"
    o = c.place_order(user, pv["confirmation_id"])
    assert err(c.track_order, other, o["order_id"]) == "ORDER_NOT_FOUND"


def test_yes_detection():
    for t in ["yes", "Yes please", "haan kar do", "ok", "sure, place it", "confirm"]:
        assert is_affirmative(t), t
    for t in ["ok what about biryani?", "yes but cheaper", "yes please add a coke", "no", "make it two", ""]:
        assert not is_affirmative(t), t


def test_parser():
    p = parse_message("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian", {"dosa"})
    assert (p["max_total"], p["max_eta"], p["min_spice"], p["diet"], p["allergens"]) == (300, 30, 3, "veg", ["peanut"])
    assert parse_message("make it two")["edit"] == {"kind": "set_quantity", "quantity": 2}
    assert parse_message("swap the paneer for something less spicy")["edit"]["target"] == "paneer"


def run(coro):
    return asyncio.run(coro)


def test_genie_multi_turn_and_gate(svc, user):
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    r = run(g.chat(user["id"], "something nice"))
    assert r["flags"].get("clarifying") and not r["preview"]
    r = run(g.chat(user["id"], "a masala dosa please"))
    assert r["preview"] and not svc.commerce.list_orders(user)
    r = run(g.chat(user["id"], "make it two"))
    assert r["preview"]["items"][0]["quantity"] == 2
    r = run(g.chat(user["id"], "ok what about biryani?"))
    assert not svc.commerce.list_orders(user)
    r = run(g.chat(user["id"], "a masala dosa please"))
    r = run(g.chat(user["id"], "yes"))
    assert r["flags"].get("ordered") and len(svc.commerce.list_orders(user)) == 1


def test_genie_refuses_unsafe_and_asks_twice_when_over_budget(svc, user):
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    r = run(g.chat(user["id"], "I want chicken biryani"))
    assert r["flags"].get("refused") and all(i["veg_type"] == "veg" for i in r["cart"]["items"])
    run(g.chat(user["id"], "4 paneer butter masala"))
    r = run(g.chat(user["id"], "yes"))
    assert r["flags"].get("asked_again") and not svc.commerce.list_orders(user)
    r = run(g.chat(user["id"], "yes"))
    assert r["flags"].get("ordered")


def test_genie_cannot_place_without_preview(svc, user):
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    r = run(g.chat(user["id"], "yes"))
    assert not r["flags"].get("ordered") and not svc.commerce.list_orders(user)


def rpc(client, token, method, params=None, id_=1):
    h = {"accept": "application/json, text/event-stream", "content-type": "application/json"}
    if token:
        h["authorization"] = f"Bearer {token}"
    return client.post("/mcp", headers=h, json={"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}})


def test_http_and_mcp():
    with TestClient(create_app(os.environ.get("TEST_DATABASE_URL", "sqlite://"), genie_mode="planner", llm_providers=[], run_simulator=False)) as client:
        assert client.get("/api/health").json()["ok"]
        r = client.post("/api/eval/token", json={"diet": "jain", "allergens": ["nuts"], "city": "Pune", "budget": 700}).json()
        assert r["profile"] == {"diet": "jain", "allergens": ["peanut", "tree_nut"], "city": "Pune", "budget": 700, "address": "Koregaon Park, Pune"}
        tok = r["token"]
        assert rpc(client, None, "tools/list").status_code == 401
        assert rpc(client, "tg_bad", "tools/list").status_code == 401
        init = rpc(client, tok, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        assert init.status_code == 200
        tools = rpc(client, tok, "tools/list").json()["result"]["tools"]
        names = {t["name"] for t in tools}
        assert {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"} <= names
        assert all(t.get("outputSchema") for t in tools)
        res = rpc(client, tok, "tools/call", {"name": "place_order", "arguments": {"confirmation_id": "cnf_x"}}).json()["result"]
        assert res["isError"] and "INVALID_CONFIRMATION" in res["content"][0]["text"]
        menu = rpc(client, tok, "tools/call", {"name": "get_menu", "arguments": {"restaurant_id": "R023"}}).json()["result"]
        assert "221B" not in json.dumps(menu)
        s = client.post("/api/auth/signup", json={"email": f"{uuid.uuid4().hex[:8]}@b.co", "password": "password1", "city": "Mumbai", "diet": "nonveg"}).json()
        assert client.post("/api/auth/login", json={"email": "nobody@b.co", "password": "wrong-pass"}).status_code == 401
        h = {"authorization": f"Bearer {s['token']}"}
        assert client.put("/api/me", headers=h, json={"allergens": ["soy"], "budget": 800}).json()["budget"] == 800
        assert client.get("/api/cart").status_code == 401
        chat = client.post("/api/genie/chat", headers=h, json={"message": "masala dosa"}).json()
        assert chat["preview"] and chat["tool_calls"]


def test_llm_mode_with_scripted_model(svc, user, monkeypatch):
    """LLM mode end to end with a scripted model."""
    import app.genie.llm as llm
    seen_tools, script = [], [
        [("search_restaurants", {"dish_query": "masala dosa"})],
        [("add_to_cart", {"dish_id": "D0001", "replace_cart": True})],
        [("place_order", {"confirmation_id": "cnf_guess"})],
        [("preview_order", {})],
        "Here is your masala dosa. Reply yes to order.",
    ]

    async def fake_complete(p, messages, tools):
        seen_tools.append({t["function"]["name"] for t in tools})
        step = script.pop(0)
        usage = {"prompt_tokens": 1000, "completion_tokens": 50}
        if isinstance(step, str):
            return {"choices": [{"message": {"content": step}}], "usage": usage}
        calls = [{"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}} for i, (n, a) in enumerate(step)]
        return {"choices": [{"message": {"content": "", "tool_calls": calls}}], "usage": usage}

    monkeypatch.setattr(llm, "_complete", fake_complete)
    provider = {"api_key": "x", "base_url": "http://fake", "model": "fake-model", "price_in": 0.3, "price_out": 2.5}
    g = Genie(svc, build_mcp(svc), mode="llm", providers=[provider])
    r = run(g.chat(user["id"], "a masala dosa"))
    assert all("place_order" not in s for s in seen_tools)
    assert r["preview"] and not svc.commerce.list_orders(user)
    assert r["usage"]["prompt_tokens"] == 5000 and r["cost_usd"] == pytest.approx((5000 * 0.3 + 250 * 2.5) / 1e6)
    r = run(g.chat(user["id"], "yes"))
    assert r["flags"].get("ordered") and len(svc.commerce.list_orders(user)) == 1


def test_llm_failure_falls_back_to_planner(svc, user, monkeypatch):
    import app.genie.llm as llm

    async def broken(*a):
        raise RuntimeError("LLM HTTP 429: quota")
    monkeypatch.setattr(llm, "_complete", broken)
    g = Genie(svc, build_mcp(svc), mode="llm", providers=[{"api_key": "x", "base_url": "http://f", "model": "m", "price_in": 0, "price_out": 0}])
    r = run(g.chat(user["id"], "a masala dosa"))
    assert r["fell_back_to_planner"] and r["preview"]


def test_parser_negations_typos_and_hinglish():
    vocab = {"biryani", "paneer", "dosa", "masala", "puri", "pani", "noodle", "hakka"}
    p = parse_message("i want something light arriving in 30 mins but no biryani also i dont want any non veg", vocab)
    assert p["exclude_words"] == ["biryani"] and "dish_words" not in p and p["diet"] == "veg"
    assert p["light"] and p["max_spice"] == 2 and p["max_eta"] == 30
    assert parse_message("not panner, something spicy", vocab)["exclude_words"] == ["paneer"]
    assert parse_message("anything except chinese", vocab)["exclude_cuisines"] == ["Chinese"]
    assert parse_message("kuch meethe m h?", vocab)["dessert"]
    assert parse_message("something mild", vocab)["max_spice"] == 2
    for t in ["Actually, make that two", "make this 2", "change it to two"]:
        assert parse_message(t)["edit"] == {"kind": "set_quantity", "quantity": 2}, t
    assert parse_message("cancel it")["command"] == "cancel_last"
    assert parse_message("cancel my order")["command"] == "cancel_order"
    for t in ["look at other restaurants", "look at other hotels", "try somewhere else", "any other places?"]:
        p = parse_message(t, vocab)
        assert p.get("command") == "other_restaurants" and "restaurant_name" not in p, t
    p = parse_message("show me what's on the menu at Masala Express 107", vocab)
    assert p["command"] == "show_menu" and p["restaurant_name"] == "masala express 107"
    assert parse_message("order from Spice House 7, whatever they recommend")["restaurant_name"] == "spice house 7"
    p = parse_message("Also add a garlic naan", vocab)
    assert p["add_more"] and p["add_phrase"] == "garlic naan"


def chat(g, user, msg, cid="t"):
    return run(g.chat(user["id"], msg, cid))


def test_no_biryani_light_request_orders_something_else(svc):
    u = svc.auth.eval_token({"diet": "veg", "city": "Pune", "budget": 500})["user"]
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    r = chat(g, u, "i want something light arriving in 30 mins but no biryani also i dont want any non veg")
    assert r["preview"] and all("biryani" not in i["name"].lower() and i["veg_type"] == "veg" and i["spice_level"] <= 2 for i in r["cart"]["items"])


def test_menu_browsing_keeps_cart_and_add_appends(svc):
    u = svc.auth.eval_token({"diet": "veg", "city": "Pune", "budget": 2000})["user"]
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    chat(g, u, "order veg hakka noodles from Masala Express 107")
    before = svc.commerce.view_cart(u)["items"]
    assert before
    r = chat(g, u, "show me what's on the menu at Masala Express 107")
    assert not r["preview"] and [c["name"] for c in r["tool_calls"]] == ["view_cart", "get_menu"]
    assert svc.commerce.view_cart(u)["items"] == before and "Chilli Paneer" in r["text"]
    r = chat(g, u, "also add a chilli paneer")
    names = [i["name"] for i in r["cart"]["items"]]
    assert len(names) == 2 and any("Chilli Paneer" in n for n in names) and "clear_cart" not in [c["name"] for c in r["tool_calls"]]
    r = chat(g, u, "add a garlic naan")
    assert "garlic naan" in r["text"] and len(r["cart"]["items"]) == 2 and not r["preview"]


def test_other_restaurants_follow_up(svc):
    u = svc.auth.eval_token({"diet": "veg", "city": "Pune", "budget": 500})["user"]
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    first = chat(g, u, "pani puri")["cart"]["restaurant"]["id"]
    for _ in range(4):
        r = chat(g, u, "swap it for something less spicy")
        if "other restaurants" in r["text"]:
            break
    r = chat(g, u, "look at other restaurants")
    assert "couldn't find a restaurant called" not in r["text"]
    if r["preview"]:
        assert r["cart"]["restaurant"]["id"] != first
    r2 = chat(g, u, "look at other hotels")
    assert "couldn't find a restaurant called" not in r2["text"]


def test_cancel_it(svc, user):
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    chat(g, user, "masala dosa")
    chat(g, user, "yes")
    r = chat(g, user, "cancel it")
    assert "cancelled" in r["text"] and svc.commerce.list_orders(user)[0]["status"] == "CANCELLED"
    chat(g, user, "masala dosa")
    r = chat(g, user, "cancel it")
    assert "Nothing was ordered" in r["text"] and not svc.commerce.view_cart(user)["items"]
    chat(g, user, "masala dosa")
    chat(g, user, "show my cart")
    r = chat(g, user, "cancel it")
    assert "Cleared your cart" in r["text"] and not svc.commerce.view_cart(user)["items"]


def test_make_that_two_and_meetha(svc, user):
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    chat(g, user, "masala dosa")
    assert chat(g, user, "Actually, make that two")["preview"]["items"][0]["quantity"] == 2
    r = chat(g, user, "kuch meethe m h?")
    assert r["preview"] and not r["flags"].get("clarifying")


def test_phrasing_from_a_real_session(svc):
    u = svc.auth.eval_token({"diet": "veg", "allergens": ["soy", "shellfish"], "city": "Pune", "budget": 500})["user"]
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    r = chat(g, u, "Biryani for lunch under ₹350")
    assert "No restaurant in Pune sells biryani" in r["text"]
    r = chat(g, u, "Try suggest different dish in budget")
    name = r["cart"]["items"][0]["name"]
    assert r["preview"]["total"] <= 350 and not any(w in name for w in ("Rasmalai", "Gulab", "Custard", "Brownie", "Chikki"))
    r = chat(g, u, "order me pani puri")
    rest = r["cart"]["restaurant"]["id"]
    r = chat(g, u, "add Pav Bhaji with pani puri")
    assert [i["name"].split(" (")[0] for i in r["cart"]["items"]] == ["Pani Puri", "Pav Bhaji"] and r["cart"]["restaurant"]["id"] == rest
    r = chat(g, u, "I would like to add bhelpuri")
    assert len(r["cart"]["items"]) == 3
    r = chat(g, u, "cancel the bhel puri")
    assert len(r["cart"]["items"]) == 2


@pytest.mark.parametrize("phrase", ["cancel it", "I want to cancel it", "please cancel the order I just placed", "can you cancel my last order", "cancel kar do"])
def test_cancel_phrasings_after_ordering(svc, user, phrase):
    g = Genie(svc, build_mcp(svc), mode="planner", providers=[])
    chat(g, user, "masala dosa")
    chat(g, user, "yes")
    chat(g, user, phrase)
    assert svc.commerce.list_orders(user)[0]["status"] == "CANCELLED"


def test_dont_cancel_is_not_cancel():
    assert parse_message("don't cancel my order").get("command") not in ("cancel_order", "cancel_last")


def test_fallback_provider_starts_clean(svc, user, monkeypatch):
    import app.genie.llm as llm
    seen = []

    async def fake(p, messages, tools):
        seen.append((p["model"], [m["role"] for m in messages]))
        if p["model"] == "a" and len(seen) == 1:
            return {"choices": [{"message": {"tool_calls": [{"id": "c", "type": "function", "extra_content": {"google": {"thought_signature": "x"}},
                                                             "function": {"name": "view_cart", "arguments": "{}"}}]}}]}
        if p["model"] == "a":
            raise RuntimeError("LLM HTTP 429")
        return {"choices": [{"message": {"content": "Hi?"}}]}

    monkeypatch.setattr(llm, "_complete", fake)
    prov = lambda m: {"api_key": "x", "base_url": "http://f", "model": m, "price_in": 0, "price_out": 0}
    g = Genie(svc, build_mcp(svc), mode="llm", providers=[prov("a"), prov("b")])
    run(g.chat(user["id"], "a masala dosa"))
    assert "tool" not in seen[-1][1] and seen[-1][0] == "b"


def test_postgres_url_env_names():
    from app.db import postgres_url_from_env as f
    assert f({"DATABASE_URL": "postgresql://a"}) == "postgresql://a"
    assert f({"STORAGE_DATABASE_URL": "postgres://b", "OTHER": "x"}) == "postgres://b"
    assert f({"STORAGE_POSTGRES_URL": "postgresql://c"}) == "postgresql://c"
    assert f({"STORAGE_DATABASE_URL_UNPOOLED": "postgresql://d"}) is None and f({}) is None


def test_google_sign_in(monkeypatch):
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from types import SimpleNamespace
    import app.google as google

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(google._keys, "get_signing_key_from_jwt", lambda t: SimpleNamespace(key=key.public_key()))
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    email = f"{uuid.uuid4().hex[:8]}@gmail.com"

    def cred(signer=key, **over):
        claims = {"sub": "g-" + email, "email": email, "email_verified": True, "name": "Asha", "aud": "cid",
                  "iss": "https://accounts.google.com", "exp": int(time.time()) + 300, **over}
        return jwt.encode(claims, signer, algorithm="RS256")

    with TestClient(create_app(os.environ.get("TEST_DATABASE_URL", "sqlite://"), genie_mode="planner", llm_providers=[], run_simulator=False)) as client:
        post = lambda c: client.post("/api/auth/google", json={"credential": c})
        assert client.get("/api/auth/config").json() == {"google_client_id": "cid"}
        for bad in [cred(aud="someone-else"), cred(signer=other), cred(exp=int(time.time()) - 600), cred(iss="evil"),
                    cred(email_verified=False), "junk", None]:
            assert post(bad).status_code == 401
        squat = client.post("/api/auth/signup", json={"email": email, "password": "password1"}).json()
        r = post(cred()).json()
        assert r["linked"] and not r["new_user"] and r["user"]["id"] == squat["user"]["id"]
        assert client.get("/api/me", headers={"authorization": f"Bearer {squat['token']}"}).status_code == 401
        assert client.post("/api/auth/login", json={"email": email, "password": "password1"}).status_code == 401
        again = post(cred()).json()
        assert not again["linked"] and again["user"]["id"] == r["user"]["id"]
        fresh = post(cred(sub="g2-" + email, email="new-" + email)).json()
        assert fresh["new_user"] and fresh["user"]["name"] == "Asha"
        monkeypatch.delenv("GOOGLE_CLIENT_ID")
        assert post(cred()).status_code == 404


def test_llm_out_of_steps_previews_a_filled_cart_and_counts_questions(svc, user, monkeypatch):
    import app.genie.llm as llm
    dish = next(d for d in svc.commerce.dishes.values()
                if d["name"] == "Masala Dosa" and svc.commerce.restaurants[d["restaurant_id"]]["city"] == "Bengaluru"
                and svc.commerce.restaurants[d["restaurant_id"]]["is_open"] and "peanut" not in d["allergens"])
    call = lambda name, args: {"choices": [{"message": {"tool_calls": [{"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}}]}
    script = [call("add_to_cart", {"dish_id": dish["id"], "replace_cart": True})]

    async def fake(p, messages, tools):
        return script.pop(0) if script else call("view_cart", {})

    monkeypatch.setattr(llm, "_complete", fake)
    g = Genie(svc, build_mcp(svc), mode="llm", providers=[{"api_key": "x", "base_url": "http://f", "model": "m", "price_in": 0, "price_out": 0}])
    r = run(g.chat(user["id"], "a masala dosa"))
    assert r["preview"] and r["preview"]["total"] == dish["price"]
    assert svc.commerce.db.one("SELECT COUNT(*) AS n FROM orders WHERE user_id = :u", u=user["id"])["n"] == 0
    script[:] = [{"choices": [{"message": {"content": "Which cuisine? Let me know!"}}]}]
    assert run(g.chat(user["id"], "something nice", conversation_id="q2"))["flags"]["clarifying"]


def test_llm_mode_asks_on_a_vague_opener_without_calling_the_model(svc, user, monkeypatch):
    import app.genie.llm as llm
    calls = []

    async def fake(p, messages, tools):
        calls.append(1)
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(llm, "_complete", fake)
    g = Genie(svc, build_mcp(svc), mode="llm", providers=[{"api_key": "x", "base_url": "http://f", "model": "m", "price_in": 0, "price_out": 0}])
    r = run(g.chat(user["id"], "something nice"))
    assert r["flags"]["clarifying"] and not calls and not r["preview"]
    run(g.chat(user["id"], "paneer under 300", conversation_id="c2"))
    assert calls


def test_group_order(svc, user):
    from app.groups import Groups
    groups = Groups(svc.db, svc.auth, svc.commerce)
    with pytest.raises(TwiggyError) as e:
        groups.create(user)
    assert e.value.code == "CART_EMPTY"
    C = svc.commerce
    rid = next(r["id"] for r in C.restaurants.values() if r["city"] == "Bengaluru" and r["is_open"] and r["cuisine"] == "North Indian")
    safe = [d for d in C.get_menu(user, rid, only_allowed=True)["dishes"]]
    C.add_to_cart(user, safe[0]["id"])
    code = groups.create(user)["code"]
    dairy_free = groups.join(code, "Ravi", "nonveg", ["milk"])["member_token"]
    v = groups.view(code, dairy_free)
    assert v["dishes"] and all("dairy" not in d["allergens"] and d["veg_type"] == "veg" for d in v["dishes"])
    dairy = next(d for d in safe if "dairy" in d["allergens"])
    with pytest.raises(TwiggyError) as e:
        groups.set_item(code, dairy_free, dairy["id"], 1)
    assert e.value.code == "ALLERGEN_CONFLICT"
    meat = next(d for d in C.menus[rid] if d["veg_type"] == "nonveg" and "dairy" not in dish_allergens(d))
    with pytest.raises(TwiggyError) as e:
        groups.set_item(code, dairy_free, meat["id"], 1)
    assert e.value.code == "DIET_CONFLICT"

    pick = next(d for d in v["dishes"] if d["id"] != safe[0]["id"])
    p = C.preview_order(user)
    groups.set_item(code, dairy_free, pick["id"], 2)
    with pytest.raises(TwiggyError) as e:
        C.place_order(user, p["confirmation_id"])
    assert e.value.code == "CART_CHANGED"
    assert C.view_cart(user)["item_count"] == 3 and groups.for_host(user)["members"][0]["items"] == [f"2 × {pick['name']}"]
    groups.set_item(code, dairy_free, pick["id"], 0)
    assert C.view_cart(user)["item_count"] == 1
    groups.set_item(code, dairy_free, pick["id"], 1)
    C.clear_cart(user)
    assert groups.for_host(user)["members"][0]["items"] == []
    C.add_to_cart(user, safe[0]["id"])

    p = C.preview_order(user)
    r = p["confirmation_id"]
    if p["requires_reconfirmation"]:
        with pytest.raises(TwiggyError) as e:
            C.place_order(user, r)
        r = e.value.details["reconfirmation_id"]
    C.place_order(user, r)
    for token in (dairy_free, "gm_wrong"):
        with pytest.raises(TwiggyError) as e:
            groups.set_item(code, token, pick["id"], 1)
        assert e.value.code == "GROUP_CLOSED"
    assert C.view_cart(user)["items"] == []


def test_suggestions_follow_the_weather(monkeypatch):
    import app.suggestions as sg
    assert sg.mood({"temperature": 25, "raining": True}) == "rainy"
    assert sg.mood({"temperature": 36, "raining": False}) == "hot" and sg.mood({"temperature": 12, "raining": False}) == "cold"
    monkeypatch.setattr(sg, "fetch_weather", lambda city: {"temperature": 24, "raining": True})
    s = sg.suggest("Mumbai")
    assert "raining in Mumbai" in s["line"] and s["chips"][0].startswith("Something hot")
    monkeypatch.setattr(sg, "fetch_weather", lambda city: None)
    assert sg.suggest("Mumbai")["line"] == ""


ADDRESS = {"label": "Home", "line": "4B, Rose Apartments", "area": "Koramangala", "city": "Bengaluru", "pincode": "560034", "phone": "98765 43210"}


def test_addresses(svc, user):
    from app.account import Accounts
    acc = Accounts(svc.db, svc.auth)
    a = acc.save_address(user["id"], ADDRESS)
    assert a["user"]["address"] == "4B, Rose Apartments, Koramangala, Bengaluru 560034" and a["addresses"][0]["phone"] == "9876543210"
    for bad in ({"pincode": "123"}, {"phone": "12345"}, {"line": ""}, {"city": "Paris"}, {"area": " "}):
        with pytest.raises(TwiggyError):
            acc.save_address(user["id"], {**ADDRESS, **bad})
    dish = next(d for d in svc.commerce.dishes.values() if d["price"] < 400 and not d["allergens"] and d["veg_type"] == "veg"
                and svc.commerce.restaurants[d["restaurant_id"]]["city"] == "Bengaluru" and svc.commerce.restaurants[d["restaurant_id"]]["is_open"])
    svc.commerce.add_to_cart(svc.auth.get_user(user["id"]), dish["id"])
    pv = svc.commerce.preview_order(svc.auth.get_user(user["id"]))
    b = acc.save_address(user["id"], {**ADDRESS, "label": "Work", "area": "Indiranagar"})
    with pytest.raises(TwiggyError):
        svc.commerce.place_order(svc.auth.get_user(user["id"]), pv["confirmation_id"])
    with pytest.raises(TwiggyError) as e:
        acc.delete_address(user["id"], b["current_address_id"])
    assert e.value.code == "ADDRESS_IN_USE"
    other = svc.auth.eval_token({"diet": "veg", "allergens": [], "city": "Pune", "budget": 500})
    with pytest.raises(TwiggyError):
        acc.deliver_to(svc.auth.user_from_token(other["token"])["id"], b["current_address_id"])
    moved = acc.save_address(user["id"], {**ADDRESS, "city": "Pune", "area": "Baner", "pincode": "411045"})
    assert moved["user"]["city"] == "Pune" and not svc.commerce.view_cart(moved["user"])["items"]


def test_password_change_signs_out_other_devices(svc):
    from app.account import Accounts
    acc = Accounts(svc.db, svc.auth)
    first = svc.auth.signup(name="A", email="a@example.com", password="first-pass-1")
    second = svc.auth.login(email="a@example.com", password="first-pass-1")
    uid = first["user"]["id"]
    for current, new in (("wrong", "second-pass-2"), ("first-pass-1", "short")):
        with pytest.raises(TwiggyError):
            acc.set_password(uid, current, new, second["token"])
    acc.set_password(uid, "first-pass-1", "second-pass-2", second["token"])
    assert svc.auth.user_from_token(second["token"]) and not svc.auth.user_from_token(first["token"])
    assert svc.auth.login(email="a@example.com", password="second-pass-2")


def test_meal_plans_fit_people_budget_and_allergies(svc, user):
    from app.plans import plan_meal
    r = plan_meal(svc.commerce, user, 4, 1500)
    assert r["plans"]
    for p in r["plans"]:
        assert sum(i["quantity"] for i in p["items"]) == 4 and p["total"] <= 1500
        assert len({i["restaurant_id"] for i in p["items"]}) == 1 and all(i["allowed_for_you"] for i in p["items"])
    assert plan_meal(svc.commerce, user, 10, 100)["plans"] == []
    with pytest.raises(TwiggyError):
        plan_meal(svc.commerce, user, "x", 100)


@pytest.mark.parametrize("text,expected", [
    ("mujhe peanut se allergy hai", {"peanut"}), ("मुझे मूंगफली और दूध से एलर्जी है", {"peanut", "dairy"}),
    ("allergic to soy, peanuts and milk", {"soy", "peanut", "dairy"}), ("I'm not allergic to peanuts", set()), ("egg fried rice please", set())])
def test_allergies_in_english_hinglish_and_hindi(text, expected):
    from app.genie.parser import parse_message
    assert set(parse_message(text)["allergens"]) == expected


def test_hindi_yes_is_strict():
    from app.genie.parser import is_affirmative
    assert all(is_affirmative(t) for t in ("हाँ", "हाँ जी", "ठीक है", "haan"))
    assert not any(is_affirmative(t) for t in ("हाँ लेकिन सस्ता", "हाँ पिज़्ज़ा", "नहीं", "yes बदलो"))


def test_genie_orders_in_hindi(svc, user):
    g = Genie(svc, build_mcp(svc), mode="planner")
    r = run(g.chat(user["id"], "दो मसाला डोसा चाहिए"))
    assert r["preview"]["items"][0]["quantity"] == 2 and "ऑर्डर कर दूँ" in r["text"]
    for _ in range(2):
        if not r["flags"].get("ordered"):
            r = run(g.chat(user["id"], "हाँ"))
    assert r["flags"]["ordered"] and "ऑर्डर मिल गया" in r["text"]


def test_ideas_are_shown_without_touching_the_cart(svc, user):
    g = Genie(svc, build_mcp(svc), mode="planner")
    r = run(g.chat(user["id"], "I had a rough day, what should I eat?"))
    assert len(r["options"]) >= 2 and not r["cart"]["items"] and not r["preview"]
    assert run(g.chat(user["id"], "thanks!"))["flags"]["small_talk"]


def test_invented_prices_are_dropped():
    from app.genie.llm import keep_true_amounts
    assert keep_true_amounts("It is lovely. Only ₹99 today! The dosa is ₹272.", "price 272") == "It is lovely. The dosa is ₹272."


def test_empty_search_explains_itself(svc, user):
    r = svc.commerce.search_restaurants(user, dish_query="paneer lasagne")
    assert r["count"] == 0 and all("paneer" in d["name"].lower() for d in r["nothing_found"]["closest_dishes"]) and r["nothing_found"]["closest_dishes"]
    r = svc.commerce.search_restaurants(user, query="dosa", max_price=1)
    assert r["nothing_found"]["places_if_you_drop_one_filter"]["max_price"] > 0
    assert "nothing_found" not in svc.commerce.search_restaurants(user, query="dosa")


def test_browse_dishes_filters_and_sorts(svc, user):
    c = svc.commerce
    every = c.browse_dishes(user)
    assert every["count"] and [d["rating"] for d in every["dishes"]] == sorted((d["rating"] for d in every["dishes"]), reverse=True)
    r = c.browse_dishes(user, sort="price", max_price=200, min_rating=4)
    assert r["dishes"] and all(d["price"] <= 200 and d["rating"] >= 4 for d in r["dishes"])
    assert [d["price"] for d in r["dishes"]] == sorted(d["price"] for d in r["dishes"])
    for d in every["dishes"] + r["dishes"]:
        assert d["veg_type"] == "veg" and "peanut" not in d["allergens"] and c.restaurants[d["restaurant_id"]]["is_open"]
    no_dairy = c.browse_dishes(user, exclude_allergens=["dairy"])
    assert 0 < no_dairy["count"] < every["count"] and all("dairy" not in d["allergens"] for d in no_dairy["dishes"])
    assert set(every["cuisines"]) <= {r["cuisine"] for r in c.restaurants.values() if r["city"] == "Bengaluru"}


def test_cheapest_search_leads_with_the_lowest_price(svc, user):
    found = svc.commerce.search_restaurants(user, sort="price", limit=25)["restaurants"]
    assert [r["lowest_price"] for r in found] == sorted(r["lowest_price"] for r in found)
    assert all(r["top_dishes"][0]["price"] == r["lowest_price"] for r in found)


def test_dishes_over_http():
    with TestClient(create_app(os.environ.get("TEST_DATABASE_URL", "sqlite://"), genie_mode="planner", llm_providers=[], run_simulator=False)) as client:
        assert client.get("/api/dishes").status_code == 401
        tok = client.post("/api/eval/token", json={"diet": "veg", "allergens": ["dairy"], "city": "Mumbai", "budget": 500}).json()["token"]
        r = client.get("/api/dishes?sort=price_desc&max_price=300", headers={"authorization": f"Bearer {tok}"}).json()
        prices = [d["price"] for d in r["dishes"]]
        assert prices and max(prices) <= 300 and prices == sorted(prices, reverse=True) and not any("dairy" in d["allergens"] for d in r["dishes"])


@pytest.mark.parametrize("text", ["hey I want", "I want to eat", "order a", "can I get", "mujhe"])
def test_genie_waits_for_the_rest_of_a_sentence(svc, user, text):
    r = run(Genie(svc, build_mcp(svc), mode="planner").chat(user["id"], text))
    assert "listening" in r["text"] and not r["tool_calls"] and not r["preview"]


def test_picking_from_the_options_on_screen(svc, user):
    g = Genie(svc, build_mcp(svc), mode="planner")
    shown = run(g.chat(user["id"], "suggest options for dessert"))["options"]
    assert len(shown) >= 2
    r = run(g.chat(user["id"], "doosra wala"))
    assert [(i["dish_id"], i["quantity"]) for i in r["preview"]["items"]] == [(shown[1]["id"], 1)] and not svc.commerce.list_orders(user)


def test_every_dish_has_a_photo(svc):
    photos = Path(__file__).parent.parent / "public" / "photos"
    slug = lambda name: re.sub(r"[^a-z]+", "-", re.sub(r"\s*\(.*\)$", "", name).lower()).strip("-")
    assert not {slug(d["name"]) for d in svc.commerce.dishes.values() if not (photos / f"{slug(d['name'])}.webp").exists()}


def test_clear_turns_skip_the_model_and_first_is_the_dish_genie_named(svc, user, monkeypatch):
    import app.genie.llm as llm
    found = svc.commerce.browse_dishes(user)["dishes"]
    a, b = found[0], next(d for d in found if d["name"].split(" (")[0] != found[0]["name"].split(" (")[0])
    calls = []

    async def fake(p, messages, tools):
        calls.append(1)
        if len(calls) == 1:
            return {"choices": [{"message": {"tool_calls": [{"id": "s", "type": "function", "function": {"name": "show_options", "arguments": json.dumps({"dish_ids": [a["id"], b["id"]]})}}]}}]}
        return {"choices": [{"message": {"content": f"I'd pick the {b['name']}. Which one?"}}]}

    monkeypatch.setattr(llm, "_complete", fake)
    g = Genie(svc, build_mcp(svc), mode="llm", providers=[{"api_key": "x", "base_url": "http://f", "model": "m", "price_in": 0, "price_out": 0}])
    r = run(g.chat(user["id"], "suggest some options for dinner tonight"))
    assert [o["id"] for o in r["options"]] == [b["id"], a["id"]]
    r = run(g.chat(user["id"], "order the first one"))
    assert r["preview"]["items"][0]["dish_id"] == b["id"]
    r = run(g.chat(user["id"], "make it two"))
    assert r["preview"]["items"][0]["quantity"] == 2 and len(calls) == 2
