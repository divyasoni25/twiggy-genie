"""Account page: saved delivery addresses and password changes."""
import re
import uuid

from .auth import CITY_CENTERS, hash_password, now_iso, sha256, verify_password
from .errors import TwiggyError

AREAS = {
    "Bengaluru": {"Koramangala": (12.9352, 77.6245), "Indiranagar": (12.9784, 77.6408), "HSR Layout": (12.9116, 77.6389), "Whitefield": (12.9698, 77.75),
                  "Jayanagar": (12.9299, 77.5826), "MG Road": (12.9756, 77.6066), "Hebbal": (13.0358, 77.597), "Electronic City": (12.8452, 77.6602)},
    "Mumbai": {"Bandra West": (19.0596, 72.8295), "Andheri East": (19.1155, 72.8727), "Powai": (19.1176, 72.906), "Dadar": (19.0178, 72.8478),
               "Lower Parel": (18.9977, 72.8302), "Colaba": (18.9067, 72.8147), "Borivali West": (19.2307, 72.8567)},
    "Delhi": {"Connaught Place": (28.6315, 77.2167), "Hauz Khas": (28.5494, 77.2001), "Saket": (28.5245, 77.2066), "Karol Bagh": (28.6514, 77.1907),
              "Lajpat Nagar": (28.5677, 77.2433), "Dwarka": (28.5921, 77.046), "Rohini": (28.7495, 77.0565)},
    "Hyderabad": {"Banjara Hills": (17.4156, 78.4347), "Gachibowli": (17.4401, 78.3489), "HITEC City": (17.4435, 78.3772), "Jubilee Hills": (17.4326, 78.4071),
                  "Kukatpally": (17.4948, 78.3996), "Secunderabad": (17.4399, 78.4983)},
    "Chennai": {"T. Nagar": (13.0418, 80.2341), "Adyar": (13.0012, 80.2565), "Velachery": (12.9815, 80.218), "Anna Nagar": (13.085, 80.2101),
                "Mylapore": (13.0368, 80.2676), "Nungambakkam": (13.0569, 80.2425)},
    "Pune": {"Koregaon Park": (18.5362, 73.894), "Kothrud": (18.5074, 73.8077), "Viman Nagar": (18.5679, 73.9143), "Hinjewadi": (18.5913, 73.7389),
             "Baner": (18.559, 73.7868), "Shivajinagar": (18.5308, 73.8475)},
}
MAX_ADDRESSES = 10
FIELDS = ("id", "label", "line", "area", "city", "landmark", "pincode", "phone", "lat", "lng")


def _clean(b: dict) -> dict:
    text = lambda k, n: re.sub(r"\s+", " ", str(b.get(k) or "")).strip()[:n]
    a = {"label": text("label", 20) or "Home", "line": text("line", 120), "area": text("area", 60), "landmark": text("landmark", 80),
         "city": text("city", 30), "pincode": text("pincode", 10), "phone": re.sub(r"[\s-]", "", text("phone", 20))}
    if a["city"] not in CITY_CENTERS:
        raise TwiggyError("INVALID_ADDRESS", f"Choose one of our cities: {', '.join(CITY_CENTERS)}")
    if len(a["line"]) < 3:
        raise TwiggyError("INVALID_ADDRESS", "Add your flat or house number and building")
    if not a["area"]:
        raise TwiggyError("INVALID_ADDRESS", "Add your area")
    if not re.fullmatch(r"[1-9]\d{5}", a["pincode"]):
        raise TwiggyError("INVALID_ADDRESS", "The PIN code should be 6 digits")
    if not re.fullmatch(r"(?:\+?91|0)?[6-9]\d{9}", a["phone"]):
        raise TwiggyError("INVALID_ADDRESS", "Enter a 10-digit mobile number, so the rider can call")
    a["phone"] = a["phone"][-10:]
    try:
        lat, lng = float(b["lat"]), float(b["lng"])
    except (KeyError, TypeError, ValueError):
        c = CITY_CENTERS[a["city"]]
        lat, lng = AREAS[a["city"]].get(a["area"], (c["lat"], c["lng"]))
    if not (abs(lat) <= 90 and abs(lng) <= 180):
        raise TwiggyError("INVALID_ADDRESS", "That location is not valid")
    return {**a, "lat": lat, "lng": lng}


def one_line(a: dict) -> str:
    return ", ".join(x for x in (a["line"], a["landmark"], a["area"], f"{a['city']} {a['pincode']}") if x)


class Accounts:
    def __init__(self, db, auth):
        self.db, self.auth = db, auth

    def addresses(self, uid: str) -> list[dict]:
        rows = self.db.q("SELECT * FROM addresses WHERE user_id = :u ORDER BY created_at", u=uid)
        return [{**{k: r[k] for k in FIELDS}, "text": one_line(r)} for r in rows]

    def overview(self, user: dict) -> dict:
        u = self.db.one("SELECT password_hash, is_eval, created_at FROM users WHERE id = :u", u=user["id"])
        saved = self.addresses(user["id"])
        current = next((a["id"] for a in saved if a["text"] == user["address"]), None)
        return {"user": user, "demo": bool(u["is_eval"]), "has_password": bool(u["password_hash"]), "member_since": u["created_at"],
                "google": bool(self.db.one("SELECT 1 AS x FROM google_accounts WHERE user_id = :u", u=user["id"])),
                "addresses": saved, "current_address_id": current}

    def _get(self, uid: str, aid: str) -> dict:
        a = self.db.one("SELECT * FROM addresses WHERE id = :a AND user_id = :u", a=aid, u=uid)
        if not a:
            raise TwiggyError("ADDRESS_NOT_FOUND", "That address is not in your account", 404)
        return a

    def deliver_to(self, uid: str, aid: str) -> dict:
        a = self._get(uid, aid)
        return self.auth.update_profile(uid, {"city": a["city"], "address": one_line(a), "lat": a["lat"], "lng": a["lng"]})

    def save_address(self, uid: str, body: dict, aid: str | None = None) -> dict:
        a = _clean(body)
        if aid:
            self._get(uid, aid)
            self.db.run("UPDATE addresses SET label=:label, line=:line, area=:area, landmark=:landmark, city=:city, pincode=:pincode, phone=:phone, "
                        "lat=:lat, lng=:lng WHERE id=:id AND user_id=:u", **a, id=aid, u=uid)
        else:
            if len(self.addresses(uid)) >= MAX_ADDRESSES:
                raise TwiggyError("TOO_MANY_ADDRESSES", f"You can save up to {MAX_ADDRESSES} addresses. Remove one first.", 409)
            aid = f"adr_{uuid.uuid4()}"
            self.db.run("INSERT INTO addresses (id, user_id, label, line, area, landmark, city, pincode, phone, lat, lng, created_at) "
                        "VALUES (:id, :u, :label, :line, :area, :landmark, :city, :pincode, :phone, :lat, :lng, :now)", **a, id=aid, u=uid, now=now_iso())
        return self.overview(self.deliver_to(uid, aid))

    def delete_address(self, uid: str, aid: str) -> dict:
        user = self.auth.get_user(uid)
        if one_line(self._get(uid, aid)) == user["address"]:
            raise TwiggyError("ADDRESS_IN_USE", "This is your delivery address. Choose another one first.", 409)
        self.db.run("DELETE FROM addresses WHERE id = :a AND user_id = :u", a=aid, u=uid)
        return self.overview(user)

    def set_password(self, uid: str, current: str | None, new: str | None, token: str) -> dict:
        """Change the password (or add one to a Google account) and sign out every other session."""
        row = self.db.one("SELECT password_hash, is_eval FROM users WHERE id = :u", u=uid)
        if row["is_eval"]:
            raise TwiggyError("DEMO_ACCOUNT", "Demo accounts have no password. Create an account to set one.", 409)
        if row["password_hash"] and not verify_password(str(current or ""), row["password_hash"]):
            raise TwiggyError("WRONG_PASSWORD", "Your current password is not right", 403)
        if len(str(new or "")) < 8:
            raise TwiggyError("INVALID_INPUT", "The new password must be at least 8 characters")
        with self.db.tx():
            self.db.run("UPDATE users SET password_hash = :h WHERE id = :u", h=hash_password(str(new)), u=uid)
            self.db.run("DELETE FROM tokens WHERE user_id = :u AND token_hash <> :t", u=uid, t=sha256(token))
        return self.overview(self.auth.get_user(uid))
