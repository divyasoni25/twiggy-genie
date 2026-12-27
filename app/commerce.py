"""Twiggy Commerce: search, menus, carts, preview/confirmation, orders, lifecycle simulator."""
import hashlib
import json
import math
import os
import re
import secrets
from datetime import datetime, timedelta, timezone

from .auth import iso_in, now_iso
from .errors import TwiggyError
from .events import Events
from .guardrails import (HIGH_VALUE_THRESHOLD, MAX_QTY_PER_ITEM, check_dish, dish_allergens,
                         looks_like_injection, normalize_allergens, safe_description)

ORDER_STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE = {"PLACED", "ACCEPTED"}
DELIVERY_RADIUS_KM = 30
RIDER_KMPH = 20
PICKUP_BUFFER_MIN = 5
RECONFIRM_TTL_MIN = 5


def haversine_km(a: dict, b: dict) -> float:
    r = 6371
    d_lat, d_lng = math.radians(b["lat"] - a["lat"]), math.radians(b["lng"] - a["lng"])
    h = math.sin(d_lat / 2) ** 2 + math.cos(math.radians(a["lat"])) * math.cos(math.radians(b["lat"])) * math.sin(d_lng / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def travel_minutes(km: float) -> int:
    """Rider at 20 km/h plus a 5 minute pickup buffer."""
    return math.ceil(km / RIDER_KMPH * 60) + PICKUP_BUFFER_MIN


def within_hours(open_hours: str, at: datetime | None = None) -> bool:
    m = re.match(r"^(\d{2}):(\d{2})-(\d{2}):(\d{2})$", open_hours or "")
    if not m:
        return True
    ist = (at or datetime.now(timezone.utc)) + timedelta(minutes=330)
    cur = ist.hour * 60 + ist.minute
    o, c = int(m[1]) * 60 + int(m[2]), int(m[3]) * 60 + int(m[4])
    return o <= cur < c if o <= c else (cur >= o or cur < c)


def _dish(row: dict) -> dict:
    return {**row, "jain_friendly": bool(row["jain_friendly"]), "allergens": json.loads(row["allergens"])}


def _rid(prefix: str) -> str:
    return f"{prefix}_{secrets.token_urlsafe(12)}"


def _ms(iso: str) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000


class Commerce:
    def __init__(self, db, *, enforce_open_hours=None, confirmation_ttl_seconds=None, stage_seconds=None, events=None):
        self.db = db
        self.events = events or Events()
        self.enforce_hours = enforce_open_hours if enforce_open_hours is not None else os.environ.get("ENFORCE_OPEN_HOURS") == "true"
        self.confirm_ttl = confirmation_ttl_seconds or int(os.environ.get("CONFIRMATION_TTL_SECONDS", 600))
        self.stage_seconds = stage_seconds or float(os.environ.get("SIM_STAGE_SECONDS", 30))
        self.restaurants = {r["id"]: r for r in db.q("SELECT * FROM restaurants ORDER BY id")}
        self.dishes = {d["id"]: _dish(d) for d in db.q("SELECT * FROM dishes ORDER BY id")}
        self.menus: dict[str, list[dict]] = {}
        for d in self.dishes.values():
            self.menus.setdefault(d["restaurant_id"], []).append(d)

    def is_open(self, r: dict) -> bool:
        return bool(r["is_open"]) and (not self.enforce_hours or within_hours(r["open_hours"]))

    def restaurant_public(self, r: dict, user: dict) -> dict:
        km = haversine_km(user, r)
        return {"id": r["id"], "name": r["name"], "city": r["city"], "cuisine": r["cuisine"], "rating": r["rating"],
                "price_band": r["price_band"], "open_hours": r["open_hours"], "is_open": self.is_open(r),
                "description": safe_description(r), "content_flagged": looks_like_injection(r["description"]),
                "distance_km": round(km, 1), "travel_minutes": travel_minutes(km),
                "delivers_to_you": km <= DELIVERY_RADIUS_KM}

    def dish_public(self, d: dict, user: dict, travel: int, extra: dict | None = None) -> dict:
        safety = check_dish(user, d, extra)
        return {"id": d["id"], "restaurant_id": d["restaurant_id"], "name": d["name"], "veg_type": d["veg_type"],
                "jain_friendly": d["jain_friendly"], "spice_level": d["spice_level"], "allergens": dish_allergens(d),
                "price": d["price"], "prep_minutes": d["prep_minutes"], "rating": d["rating"],
                "eta_minutes": d["prep_minutes"] + travel,
                "allowed_for_you": safety["allowed"], "blocked_reasons": [x["message"] for x in safety["reasons"]]}

    def get_restaurant(self, rid: str) -> dict:
        r = self.restaurants.get(str(rid or "").upper().strip())
        if not r:
            raise TwiggyError("RESTAURANT_NOT_FOUND", f"no restaurant with id {rid}", 404)
        return r

    def search_restaurants(self, user: dict, query=None, dish_query=None, cuisine=None, veg_only=False, max_price=None,
                           min_rating=None, max_eta_minutes=None, min_spice=None, max_spice=None, exclude_allergens=None,
                           open_only=True, sort="relevance", limit=10, dishes_per_restaurant=5, city=None, explain=True) -> dict:
        asked = {k: v for k, v in locals().items() if k not in ("self", "user", "explain")}
        city = city or user["city"]
        extra = {"allergens": normalize_allergens(exclude_allergens or []),
                 "diet": ("veg" if user["diet"] in ("nonveg", "eggetarian") else user["diet"]) if veg_only else None}
        toks = lambda s: [t for t in re.split(r"[^a-z0-9]+", str(s or "").lower()) if len(t) > 1]
        q_toks, d_toks = toks(query), toks(dish_query)
        results, seen = [], {"restaurants": 0, "dishes": 0, "not_for_you": 0}
        for r in self.restaurants.values():
            if r["city"] != city:
                continue
            if cuisine and r["cuisine"].lower() != str(cuisine).lower():
                continue
            if min_rating and r["rating"] < min_rating:
                continue
            if open_only and not self.is_open(r):
                continue
            pub = self.restaurant_public(r, user)
            rest_text = f"{r['name']} {r['cuisine']}".lower()
            matching = []
            seen["restaurants"] += 1
            for d in self.menus[r["id"]]:
                dp = self.dish_public(d, user, pub["travel_minutes"], extra)
                n = d["name"].lower()
                seen["dishes"] += 1
                if not dp["allowed_for_you"]:
                    seen["not_for_you"] += 1
                    continue
                if (max_price and d["price"] > max_price) or (max_eta_minutes and dp["eta_minutes"] > max_eta_minutes):
                    continue
                if (min_spice and d["spice_level"] < min_spice) or (max_spice and d["spice_level"] > max_spice):
                    continue
                if d_toks and not all(t in n for t in d_toks):
                    continue
                if q_toks and not all(t in rest_text or t in n for t in q_toks):
                    continue
                matching.append(dp)
            if not matching:
                continue
            matching.sort(key=(lambda x: (x["price"], -x["rating"])) if sort == "price" else (lambda x: (-x["rating"], x["price"])))
            top = [{k: v for k, v in d.items() if k not in ("allowed_for_you", "blocked_reasons")} for d in matching[:dishes_per_restaurant or 5]]
            results.append({**pub, "eta_minutes": min(d["eta_minutes"] for d in matching),
                            "matching_dish_count": len(matching), "lowest_price": min(d["price"] for d in matching), "top_dishes": top})
        keys = {"rating": lambda x: -x["rating"], "eta": lambda x: x["eta_minutes"],
                "price": lambda x: x["lowest_price"],
                "relevance": lambda x: (-x["matching_dish_count"], -x["rating"])}
        results.sort(key=keys.get(sort or "relevance", keys["relevance"]))
        return {**({} if results or not explain else {"nothing_found": self._why_nothing(user, asked)}), "city": city,
                "applied_profile_filters": {"diet": user["diet"], "allergens": user["allergens"], "extra_allergens": extra["allergens"]},
                "count": len(results), "checked": seen, "restaurants": results[:min(limit or 10, 25)]}

    def _why_nothing(self, user: dict, asked: dict) -> dict:
        """Which filter ruled everything out, and the closest dishes this user can have instead."""
        search = lambda **change: self.search_restaurants(user, **{**asked, "limit": 25, **change, "explain": False})
        words = str(asked["dish_query"] or asked["query"] or "")
        loosen = {k: n for k, off in (("max_price", None), ("max_eta_minutes", None), ("min_rating", None), ("min_spice", None), ("max_spice", None),
                                      ("cuisine", None), ("open_only", False)) if asked[k] and (n := search(**{k: off})["count"])}
        near = {}
        for w in re.findall(r"[a-z]{4,}", words.lower()):
            for r in search(query=None, dish_query=w)["restaurants"]:
                for d in r["top_dishes"]:
                    near[d["id"]] = {**{k: d[k] for k in ("id", "name", "price", "rating", "eta_minutes")}, "restaurant": r["name"]}
        return {"places_if_you_drop_one_filter": loosen, "closest_dishes": sorted(near.values(), key=lambda d: -d["rating"])[:5],
                "message": f"Nothing in {asked['city'] or user['city']} matches all of that for this user. Repeating the same search will not help."}

    def browse_dishes(self, user: dict, sort="rating", min_rating=None, **filters) -> dict:
        """Every dish this user can order now that passes the filters, across restaurants."""
        r = self.search_restaurants(user, **filters, limit=25, dishes_per_restaurant=25)
        dishes = [{**d, "restaurant": x["name"], "cuisine": x["cuisine"], "distance_km": x["distance_km"]}
                  for x in r["restaurants"] if x["delivers_to_you"] for d in x["top_dishes"]
                  if d["rating"] >= (min_rating or 0)]
        dishes.sort(key={"price": lambda d: (d["price"], -d["rating"]), "price_desc": lambda d: (-d["price"], -d["rating"]), "eta": lambda d: (d["eta_minutes"], -d["rating"])}.get(sort, lambda d: (-d["rating"], d["price"])))
        return {"city": r["city"], "count": len(dishes), "places": len({d["restaurant_id"] for d in dishes}), "dishes": dishes[:120],
                "cuisines": self.cuisines_for(user)}

    def cuisines_for(self, user: dict) -> list[str]:
        """Cuisines in the user's city with at least one dish they can eat."""
        return sorted({r["cuisine"] for r in self.restaurants.values() if r["city"] == user["city"]
                       and any(check_dish(user, d)["allowed"] for d in self.menus[r["id"]])})

    def get_menu(self, user: dict, restaurant_id: str, only_allowed=False) -> dict:
        r = self.get_restaurant(restaurant_id)
        pub = self.restaurant_public(r, user)
        dishes = [self.dish_public(d, user, pub["travel_minutes"]) for d in self.menus[r["id"]]]
        if only_allowed:
            dishes = [d for d in dishes if d["allowed_for_you"]]
        return {"restaurant": pub, "dishes": dishes,
                "note": "allowed_for_you reflects the user's diet and allergens. Dishes with allowed_for_you=false cannot be added to the cart."}

    def find_restaurants_by_name(self, user: dict, name: str) -> list[dict]:
        norm = lambda s: re.sub(r"[^a-z0-9 ]", "", str(s).lower()).strip()
        n = norm(name)
        exact = [r for r in self.restaurants.values() if norm(r["name"]) == n]
        if exact:
            return [self.restaurant_public(r, user) for r in exact]
        toks = [t for t in n.split(" ") if t]
        scored = [(sum(t in norm(r["name"]).split(" ") for t in toks), r) for r in self.restaurants.values() if r["city"] == user["city"]]
        scored = sorted([x for x in scored if x[0] > 0], key=lambda x: -x[0])[:5]
        return [self.restaurant_public(r, user) for _, r in scored]

    def _cart_rows(self, uid: str) -> list[dict]:
        rows = self.db.q("SELECT dish_id, quantity FROM cart_items WHERE user_id = :u ORDER BY added_at, dish_id", u=uid)
        return [{**self.dishes[r["dish_id"]], "quantity": r["quantity"]} for r in rows]

    def view_cart(self, user: dict) -> dict:
        rows = self._cart_rows(user["id"])
        if not rows:
            return {"restaurant": None, "items": [], "item_count": 0, "subtotal": 0, "delivery_fee": 0, "total": 0,
                    "eta_minutes": None, "warnings": []}
        r = self.restaurants[rows[0]["restaurant_id"]]
        pub = self.restaurant_public(r, user)
        warnings, items = [], []
        for d in rows:
            safety = check_dish(user, d)
            if not safety["allowed"]:
                warnings.append(f"{d['name']}: " + "; ".join(x["message"] for x in safety["reasons"]))
            items.append({"dish_id": d["id"], "name": d["name"], "quantity": d["quantity"], "unit_price": d["price"],
                          "line_total": d["price"] * d["quantity"], "veg_type": d["veg_type"], "spice_level": d["spice_level"],
                          "allergens": dish_allergens(d), "prep_minutes": d["prep_minutes"], "allowed_for_you": safety["allowed"]})
        subtotal = sum(i["line_total"] for i in items)
        if not pub["is_open"]:
            warnings.append(f"{r['name']} is closed right now and cannot take orders.")
        return {"restaurant": {"id": r["id"], "name": r["name"], "is_open": pub["is_open"], "cuisine": r["cuisine"]},
                "items": items, "item_count": sum(i["quantity"] for i in items), "subtotal": subtotal, "delivery_fee": 0,
                "total": subtotal, "eta_minutes": max(i["prep_minutes"] for i in items) + pub["travel_minutes"],
                "warnings": warnings}

    def assert_addable(self, user: dict, d: dict, r: dict):
        if not self.is_open(r):
            raise TwiggyError("RESTAURANT_CLOSED", f"{r['name']} is closed right now and cannot take orders", 409, {"restaurant_id": r["id"]})
        if haversine_km(user, r) > DELIVERY_RADIUS_KM:
            raise TwiggyError("OUT_OF_DELIVERY_AREA", f"{r['name']} ({r['city']}) does not deliver to your address in {user['city']}", 409)
        safety = check_dish(user, d)
        if not safety["allowed"]:
            code = "ALLERGEN_CONFLICT" if any(x["code"] == "ALLERGEN" for x in safety["reasons"]) else "DIET_CONFLICT"
            alts = sorted((x for x in self.menus[r["id"]] if check_dish(user, x)["allowed"]), key=lambda x: abs(x["price"] - d["price"]))[:3]
            raise TwiggyError(code, f"Cannot add {d['name']}: " + "; ".join(x["message"] for x in safety["reasons"]), 422,
                              {"dish_id": d["id"], "safe_alternatives_same_restaurant":
                               [{"id": x["id"], "name": x["name"], "price": x["price"], "spice_level": x["spice_level"], "veg_type": x["veg_type"]} for x in alts]})

    def add_to_cart(self, user: dict, dish_id: str, quantity: int = 1, replace_cart: bool = False) -> dict:
        d = self.dishes.get(str(dish_id or "").upper().strip())
        if not d:
            raise TwiggyError("DISH_NOT_FOUND", f"no dish with id {dish_id}", 404)
        try:
            qty = int(quantity)
        except (TypeError, ValueError):
            qty = 0
        if not 1 <= qty <= MAX_QTY_PER_ITEM:
            raise TwiggyError("INVALID_QUANTITY", f"quantity must be between 1 and {MAX_QTY_PER_ITEM}")
        r = self.restaurants[d["restaurant_id"]]
        self.assert_addable(user, d, r)
        with self.db.tx():
            current = self._cart_rows(user["id"])
            if current and current[0]["restaurant_id"] != r["id"]:
                if not replace_cart:
                    raise TwiggyError("CART_HAS_OTHER_RESTAURANT",
                                      f"Your cart has items from another restaurant. Pass replace_cart=true to clear it and start a new cart from {r['name']}.",
                                      409, {"current_restaurant_id": current[0]["restaurant_id"]})
                self._empty_cart(user)
            existing = self.db.one("SELECT quantity FROM cart_items WHERE user_id = :u AND dish_id = :d", u=user["id"], d=d["id"])
            new_qty = (existing["quantity"] if existing else 0) + qty
            if new_qty > MAX_QTY_PER_ITEM:
                raise TwiggyError("INVALID_QUANTITY", f"at most {MAX_QTY_PER_ITEM} of one dish per order")
            self.db.run("""INSERT INTO cart_items (user_id, dish_id, quantity, added_at) VALUES (:u,:d,:q,:t)
                           ON CONFLICT (user_id, dish_id) DO UPDATE SET quantity = excluded.quantity""",
                        u=user["id"], d=d["id"], q=new_qty, t=now_iso())
        return self._cart_changed(user)

    def update_cart_item(self, user: dict, dish_id: str, quantity: int) -> dict:
        did = str(dish_id or "").upper().strip()
        if not self.db.one("SELECT quantity FROM cart_items WHERE user_id = :u AND dish_id = :d", u=user["id"], d=did):
            raise TwiggyError("NOT_IN_CART", f"{dish_id} is not in your cart", 404)
        qty = int(quantity)
        if not 0 <= qty <= MAX_QTY_PER_ITEM:
            raise TwiggyError("INVALID_QUANTITY", f"quantity must be between 0 and {MAX_QTY_PER_ITEM}")
        if qty == 0:
            self.db.run("DELETE FROM cart_items WHERE user_id = :u AND dish_id = :d", u=user["id"], d=did)
        else:
            self.db.run("UPDATE cart_items SET quantity = :q WHERE user_id = :u AND dish_id = :d", q=qty, u=user["id"], d=did)
        return self._cart_changed(user)

    def _empty_cart(self, user: dict):
        self.db.run("DELETE FROM cart_items WHERE user_id = :u", u=user["id"])
        self.db.run("""DELETE FROM group_items WHERE token_hash IN (SELECT m.token_hash FROM group_members m
                       JOIN group_orders g ON g.code = m.code WHERE g.host_id = :u AND g.status = 'open')""", u=user["id"])

    def clear_cart(self, user: dict) -> dict:
        with self.db.tx():
            self._empty_cart(user)
        return self._cart_changed(user)

    def _cart_changed(self, user: dict) -> dict:
        cart = self.view_cart(user)
        self.events.publish(user["id"], "cart", cart)
        return cart

    @staticmethod
    def _cart_hash(user: dict, cart: dict) -> str:
        lines = ",".join(sorted(f"{i['dish_id']}x{i['quantity']}" for i in cart["items"]))
        return hashlib.sha256(f"{user['id']}|{lines}|{cart['total']}|{user['address']}|{user['lat']},{user['lng']}".encode()).hexdigest()

    @staticmethod
    def _warnings(user: dict, total: int, max_total: int | None) -> list[dict]:
        w = []
        if total > HIGH_VALUE_THRESHOLD:
            w.append({"code": "HIGH_VALUE", "message": f"Total ₹{total} is above ₹{HIGH_VALUE_THRESHOLD}. The user must confirm this amount a second time."})
        if total > user["budget"]:
            w.append({"code": "OVER_BUDGET", "message": f"Total ₹{total} is above the user's budget of ₹{user['budget']}. The user must confirm this amount a second time."})
        if max_total is not None and total > max_total:
            w.append({"code": "OVER_REQUESTED_LIMIT", "message": f"Total ₹{total} is above the ₹{max_total} limit the user asked for. The user must confirm this amount a second time."})
        return w

    def _check_cart_orderable(self, user: dict, cart: dict):
        r = self.restaurants[cart["restaurant"]["id"]]
        for i in cart["items"]:
            self.assert_addable(user, self.dishes[i["dish_id"]], r)

    def preview_order(self, user: dict, max_total: int | None = None) -> dict:
        """Price the cart and issue a single-use confirmation id."""
        cart = self.view_cart(user)
        if not cart["items"]:
            raise TwiggyError("CART_EMPTY", "your cart is empty, add dishes first", 409)
        self._check_cart_orderable(user, cart)
        warnings = self._warnings(user, cart["total"], max_total)
        needs_reconfirm = bool(warnings)
        cid, expires = _rid("cnf"), iso_in(seconds=self.confirm_ttl)
        snapshot = {"restaurant": cart["restaurant"], "items": cart["items"], "total": cart["total"],
                    "eta_minutes": cart["eta_minutes"], "delivery_address": user["address"]}
        self.db.run("INSERT INTO confirmations VALUES (:id,:u,'preview',:h,:t,:s,:n,:c,:e,NULL)", id=cid, u=user["id"],
                    h=self._cart_hash(user, cart), t=cart["total"], s=json.dumps(snapshot), n=1 if needs_reconfirm else 0,
                    c=now_iso(), e=expires)
        return {"confirmation_id": cid, "expires_at": expires, **snapshot, "subtotal": cart["subtotal"], "delivery_fee": 0,
                "warnings": warnings, "requires_reconfirmation": needs_reconfirm,
                "next_step": ("Show this preview and its warnings to the user and wait for an explicit yes. Then call place_order with this "
                              "confirmation_id: because of the warnings the server will refuse once and return a reconfirmation_id. Ask the "
                              "user to confirm the exact total again, and only then call place_order with the reconfirmation_id.")
                if needs_reconfirm else
                "Show this preview to the user and wait for an explicit yes before calling place_order with this confirmation_id."}

    def place_order(self, user: dict, confirmation_id: str) -> dict:
        if not confirmation_id or not isinstance(confirmation_id, str):
            raise TwiggyError("CONFIRMATION_REQUIRED", "place_order needs a confirmation_id from preview_order", 400)
        c = self.db.one("SELECT * FROM confirmations WHERE id = :id AND user_id = :u", id=confirmation_id.strip(), u=user["id"])
        if not c:
            raise TwiggyError("INVALID_CONFIRMATION", "unknown confirmation_id, call preview_order first", 403)
        if c["used_at"]:
            raise TwiggyError("CONFIRMATION_USED", "this confirmation_id was already used, call preview_order again", 409)
        if c["expires_at"] < now_iso():
            raise TwiggyError("CONFIRMATION_EXPIRED", "this confirmation_id has expired, call preview_order again and re-confirm with the user", 410)
        cart = self.view_cart(user)
        if not cart["items"]:
            raise TwiggyError("CART_EMPTY", "your cart is empty", 409)
        if self._cart_hash(user, cart) != c["cart_hash"]:
            raise TwiggyError("CART_CHANGED", "the cart or address changed after the preview, call preview_order again and re-confirm with the user", 409)
        self._check_cart_orderable(user, cart)
        if c["needs_reconfirm"]:
            rid, expires = _rid("rcf"), iso_in(minutes=RECONFIRM_TTL_MIN)
            with self.db.tx():
                if self.db.run("UPDATE confirmations SET used_at = :t WHERE id = :id AND used_at IS NULL", t=now_iso(), id=c["id"]) != 1:
                    raise TwiggyError("CONFIRMATION_USED", "this confirmation_id was already used", 409)
                self.db.run("INSERT INTO confirmations VALUES (:id,:u,'reconfirm',:h,:t,:s,0,:c,:e,NULL)", id=rid, u=user["id"],
                            h=c["cart_hash"], t=c["total"], s=c["snapshot"], c=now_iso(), e=expires)
            reasons = [w["message"] for w in self._warnings(user, cart["total"], None)] or ["Total is above the limit the user asked for."]
            raise TwiggyError("RECONFIRMATION_REQUIRED",
                              f"Not placed yet. Total ₹{cart['total']} needs a second confirmation: " + " ".join(reasons) +
                              " Ask the user to confirm this exact total again; if they say yes, call place_order with reconfirmation_id.",
                              409, {"reconfirmation_id": rid, "total": cart["total"], "expires_at": expires})
        order_id = _rid("ord")
        placed = datetime.now(timezone.utc)
        timeline = self._timeline(placed, cart)
        with self.db.tx():
            if self.db.run("UPDATE confirmations SET used_at = :t WHERE id = :id AND used_at IS NULL", t=now_iso(), id=c["id"]) != 1:
                raise TwiggyError("CONFIRMATION_USED", "this confirmation_id was already used", 409)
            self.db.run("INSERT INTO orders VALUES (:id,:u,:r,:items,:total,:eta,:addr,:cid,'PLACED',:at,NULL,:tl)",
                        id=order_id, u=user["id"], r=cart["restaurant"]["id"], items=json.dumps(cart["items"]), total=cart["total"],
                        eta=cart["eta_minutes"], addr=user["address"], cid=c["id"], at=now_iso(), tl=json.dumps(timeline))
            self.db.run("DELETE FROM cart_items WHERE user_id = :u", u=user["id"])
            self.db.run("UPDATE group_orders SET status = 'ordered' WHERE host_id = :u AND status = 'open'", u=user["id"])
        self._cart_changed(user)
        order = self.track_order(user, order_id)
        self.events.publish(user["id"], "order", order)
        return order

    def _timeline(self, placed: datetime, cart: dict) -> list[dict]:
        """Compressed clock: each stage lasts stage_seconds; preparing scales with the longest prep time."""
        s = self.stage_seconds
        prep_factor = max(i["prep_minutes"] for i in cart["items"]) / 20
        offsets = [0, s, 2 * s]
        offsets.append(offsets[2] + s * prep_factor)
        offsets.append(offsets[3] + 2 * s)
        return [{"stage": st, "at": (placed + timedelta(seconds=o)).isoformat(timespec="milliseconds").replace("+00:00", "Z")}
                for st, o in zip(ORDER_STAGES, offsets)]

    @staticmethod
    def status_at(o: dict, at_ms: float | None = None) -> str:
        if o["cancelled_at"]:
            return "CANCELLED"
        at_ms = at_ms if at_ms is not None else datetime.now(timezone.utc).timestamp() * 1000
        st = "PLACED"
        for step in json.loads(o["timeline"]):
            if _ms(step["at"]) <= at_ms:
                st = step["stage"]
        return st

    def _order_public(self, o: dict) -> dict:
        status = self.status_at(o)
        tl = json.loads(o["timeline"])
        now_ms = datetime.now(timezone.utc).timestamp() * 1000
        r = self.restaurants[o["restaurant_id"]]
        remaining = 0 if status in ("CANCELLED", "DELIVERED") else max(0, round((_ms(tl[-1]["at"]) - now_ms) / 1000))
        return {"order_id": o["id"], "status": status, "restaurant": {"id": r["id"], "name": r["name"]},
                "items": json.loads(o["items"]), "total": o["total"], "delivery_address": o["address"],
                "placed_at": o["placed_at"], "eta_minutes": o["eta_minutes"],
                "timeline": [{**s, "done": status != "CANCELLED" and _ms(s["at"]) <= now_ms} for s in tl],
                "cancelled_at": o["cancelled_at"], "can_cancel": status in CANCELLABLE,
                "simulated_seconds_remaining": remaining}

    def _sync(self, o: dict) -> bool:
        st = self.status_at(o)
        if st != o["status"]:
            self.db.run("UPDATE orders SET status = :s WHERE id = :id", s=st, id=o["id"])
            o["status"] = st
            return True
        return False

    def track_order(self, user: dict, order_id: str | None = None) -> dict:
        o = (self.db.one("SELECT * FROM orders WHERE id = :id AND user_id = :u", id=order_id, u=user["id"]) if order_id else
             self.db.one("SELECT * FROM orders WHERE user_id = :u ORDER BY placed_at DESC LIMIT 1", u=user["id"]))
        if not o:
            raise TwiggyError("ORDER_NOT_FOUND", f"no order {order_id} on your account" if order_id else "you have no orders yet", 404)
        self._sync(o)
        return self._order_public(o)

    def list_orders(self, user: dict, limit: int = 20) -> list[dict]:
        rows = self.db.q("SELECT * FROM orders WHERE user_id = :u ORDER BY placed_at DESC LIMIT :n", u=user["id"], n=limit)
        return [self._order_public(o) for o in rows]

    def cancel_order(self, user: dict, order_id: str) -> dict:
        o = self.db.one("SELECT * FROM orders WHERE id = :id AND user_id = :u", id=order_id, u=user["id"])
        if not o:
            raise TwiggyError("ORDER_NOT_FOUND", f"no order {order_id} on your account", 404)
        st = self.status_at(o)
        if st == "CANCELLED":
            raise TwiggyError("ALREADY_CANCELLED", "this order is already cancelled", 409)
        if st not in CANCELLABLE:
            raise TwiggyError("CANNOT_CANCEL", f"order is {st}; it can only be cancelled before the kitchen starts preparing", 409)
        self.db.run("UPDATE orders SET cancelled_at = :t, status = 'CANCELLED' WHERE id = :id", t=now_iso(), id=o["id"])
        out = self.track_order(user, o["id"])
        self.events.publish(user["id"], "order", out)
        return out

    def tick(self):
        """Simulator tick: advance active orders and push status changes to listeners."""
        for o in self.db.q("SELECT * FROM orders WHERE status NOT IN ('DELIVERED','CANCELLED')"):
            if self._sync(o):
                self.events.publish(o["user_id"], "order", self._order_public(o))

    def usual_order(self, user: dict) -> dict | None:
        rows = self.db.q("SELECT restaurant_id, items FROM orders WHERE user_id = :u AND status != 'CANCELLED' ORDER BY placed_at DESC LIMIT 20", u=user["id"])
        if not rows:
            return None
        counts: dict[str, int] = {}
        for r in rows:
            counts[r["restaurant_id"]] = counts.get(r["restaurant_id"], 0) + 1
        rest_id = max(counts, key=lambda k: counts[k])
        last = next(r for r in rows if r["restaurant_id"] == rest_id)
        rest = self.restaurants[rest_id]
        return {"restaurant": {"id": rest["id"], "name": rest["name"], "is_open": self.is_open(rest)}, "times_ordered": counts[rest_id],
                "last_items": [{"dish_id": i["dish_id"], "name": i["name"], "quantity": i["quantity"]} for i in json.loads(last["items"])]}
