"""Group orders: friends join by link with their own diet and allergens and add dishes to the host's cart."""
import json
import secrets

from .auth import iso_in, now_iso, sha256
from .errors import TwiggyError
from .guardrails import check_dish, normalize_allergens, normalize_diet

GROUP_TTL_HOURS = 3
MAX_MEMBERS = 15


class Groups:
    def __init__(self, db, auth, commerce):
        self.db, self.auth, self.commerce = db, auth, commerce

    def create(self, host: dict) -> dict:
        if not self.commerce.view_cart(host)["items"]:
            raise TwiggyError("CART_EMPTY", "add a dish first, so your friends know which restaurant to order from", 409)
        with self.db.tx():
            self.db.run("UPDATE group_orders SET status = 'closed' WHERE host_id = :u AND status = 'open'", u=host["id"])
            code = secrets.token_urlsafe(9)
            self.db.run("INSERT INTO group_orders (code, host_id, status, created_at, expires_at) VALUES (:c, :u, 'open', :n, :e)",
                        c=code, u=host["id"], n=now_iso(), e=iso_in(hours=GROUP_TTL_HOURS))
        return self.for_host(host)

    def for_host(self, host: dict) -> dict:
        g = self.db.one("SELECT * FROM group_orders WHERE host_id = :u AND status = 'open' AND expires_at > :n", u=host["id"], n=now_iso())
        return {"code": g["code"], "expires_at": g["expires_at"], "members": self._members(g["code"])} if g else {"code": None, "members": []}

    def close(self, host: dict) -> dict:
        self.db.run("UPDATE group_orders SET status = 'closed' WHERE host_id = :u AND status = 'open'", u=host["id"])
        return self.for_host(host)

    def join(self, code: str, name, diet, allergens) -> dict:
        g = self._open(code)
        name = str(name or "").strip()[:40]
        diet = normalize_diet(diet)
        if not name or not diet or not isinstance(allergens or [], list):
            raise TwiggyError("INVALID_INPUT", "name, diet and a list of allergens are required")
        token = "gm_" + secrets.token_urlsafe(24)
        with self.db.tx():
            if self.db.one("SELECT COUNT(*) AS n FROM group_members WHERE code = :c", c=code)["n"] >= MAX_MEMBERS:
                raise TwiggyError("GROUP_FULL", f"a group order can have at most {MAX_MEMBERS} friends", 409)
            self.db.run("INSERT INTO group_members (token_hash, code, name, diet, allergens, joined_at) VALUES (:t, :c, :n, :d, :a, :j)",
                        t=sha256(token), c=code, n=name, d=diet, a=json.dumps(normalize_allergens(allergens)), j=now_iso())
        return {"member_token": token, "host": self._host_name(g)}

    def view(self, code: str, token: str) -> dict:
        g, member = self._session(code, token)
        host = self.auth.get_user(g["host_id"])
        cart = self.commerce.view_cart(host)
        mine = {i["dish_id"]: i["quantity"] for i in self._items(member["token_hash"])}
        dishes = []
        if cart["restaurant"]:
            for d in self.commerce.get_menu(host, cart["restaurant"]["id"], only_allowed=True)["dishes"]:
                if check_dish(member, d)["allowed"]:
                    dishes.append({**{k: d[k] for k in ("id", "name", "price", "spice_level", "veg_type", "allergens")}, "yours": mine.get(d["id"], 0)})
        return {"host": self._host_name(g), "you": member["name"], "restaurant": cart["restaurant"], "dishes": dishes,
                "members": self._members(code)}

    def set_item(self, code: str, token: str, dish_id, quantity) -> dict:
        g, member = self._session(code, token)
        host = self.auth.get_user(g["host_id"])
        dish = self.commerce.dishes.get(str(dish_id or "").upper())
        if not dish:
            raise TwiggyError("DISH_NOT_FOUND", f"no dish with id {dish_id}", 404)
        if type(quantity) is not int or not 0 <= quantity <= 10:
            raise TwiggyError("INVALID_QUANTITY", "quantity must be between 0 and 10")
        with self.db.tx():
            row = self.db.one("SELECT quantity FROM group_items WHERE token_hash = :t AND dish_id = :d", t=member["token_hash"], d=dish["id"])
            delta = quantity - (row["quantity"] if row else 0)
            if delta > 0:
                safety = check_dish(member, dish)
                if not safety["allowed"]:
                    code_ = "ALLERGEN_CONFLICT" if any(r["code"] == "ALLERGEN" for r in safety["reasons"]) else "DIET_CONFLICT"
                    raise TwiggyError(code_, f"Cannot add {dish['name']}: " + "; ".join(r["message"] for r in safety["reasons"]), 422)
                if not self.commerce.view_cart(host)["items"]:
                    raise TwiggyError("CART_EMPTY", "the host's cart is empty, ask them to pick a restaurant", 409)
                self.commerce.add_to_cart(host, dish["id"], delta)
            elif delta < 0:
                line = next((i for i in self.commerce.view_cart(host)["items"] if i["dish_id"] == dish["id"]), None)
                if line:
                    self.commerce.update_cart_item(host, dish["id"], max(0, line["quantity"] + delta))
            if quantity:
                self.db.run("""INSERT INTO group_items (token_hash, dish_id, quantity) VALUES (:t, :d, :q)
                               ON CONFLICT (token_hash, dish_id) DO UPDATE SET quantity = excluded.quantity""",
                            t=member["token_hash"], d=dish["id"], q=quantity)
            else:
                self.db.run("DELETE FROM group_items WHERE token_hash = :t AND dish_id = :d", t=member["token_hash"], d=dish["id"])
        return self.view(code, token)

    def _open(self, code: str) -> dict:
        g = self.db.one("SELECT * FROM group_orders WHERE code = :c", c=str(code))
        if not g:
            raise TwiggyError("GROUP_NOT_FOUND", "this group order link is not valid", 404)
        if g["status"] != "open" or g["expires_at"] < now_iso():
            raise TwiggyError("GROUP_CLOSED", "this group order is closed", 410)
        return g

    def _session(self, code: str, token: str) -> tuple[dict, dict]:
        g = self._open(code)
        m = self.db.one("SELECT * FROM group_members WHERE token_hash = :t AND code = :c", t=sha256(str(token or "")), c=g["code"])
        if not m:
            raise TwiggyError("UNAUTHORIZED", "join the group order first", 401)
        return g, {**m, "allergens": json.loads(m["allergens"])}

    def _items(self, token_hash: str) -> list[dict]:
        return self.db.q("SELECT dish_id, quantity FROM group_items WHERE token_hash = :t ORDER BY dish_id", t=token_hash)

    def _members(self, code: str) -> list[dict]:
        rows = self.db.q("SELECT token_hash, name FROM group_members WHERE code = :c ORDER BY joined_at", c=code)
        return [{"name": m["name"], "items": [f"{i['quantity']} × {self.commerce.dishes[i['dish_id']]['name']}" for i in self._items(m["token_hash"])]}
                for m in rows]

    def _host_name(self, g: dict) -> str:
        name = (self.auth.get_user(g["host_id"]) or {}).get("name")
        return name.split()[0] if name and name.strip() and name != "Eval user" else "Your friend"
