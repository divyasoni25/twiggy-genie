"""Users, password hashing (scrypt), opaque bearer tokens (only their SHA-256 is stored), profiles."""
import hashlib
import hmac
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from .errors import TwiggyError
from .guardrails import normalize_allergens, normalize_diet

CITY_CENTERS = {
    "Bengaluru": {"lat": 12.9716, "lng": 77.5946, "address": "MG Road, Bengaluru"},
    "Mumbai": {"lat": 19.076, "lng": 72.8777, "address": "Bandra West, Mumbai"},
    "Delhi": {"lat": 28.6139, "lng": 77.209, "address": "Connaught Place, New Delhi"},
    "Hyderabad": {"lat": 17.385, "lng": 78.4867, "address": "Banjara Hills, Hyderabad"},
    "Chennai": {"lat": 13.0827, "lng": 80.2707, "address": "T. Nagar, Chennai"},
    "Pune": {"lat": 18.5204, "lng": 73.8567, "address": "Koregaon Park, Pune"},
}
CITY_ALIASES = {"bangalore": "Bengaluru", "bengaluru": "Bengaluru", "bombay": "Mumbai", "mumbai": "Mumbai",
                "delhi": "Delhi", "new delhi": "Delhi", "hyderabad": "Hyderabad", "chennai": "Chennai",
                "madras": "Chennai", "pune": "Pune", "poona": "Pune"}
DEFAULT_BUDGET = 500


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def iso_in(**delta) -> str:
    return (datetime.now(timezone.utc) + timedelta(**delta)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def normalize_city(c) -> str | None:
    return CITY_ALIASES.get(str(c or "").lower().strip())


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=16384, r=8, p=1, dklen=64)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(pw: str, stored: str | None) -> bool:
    try:
        _, salt, h = (stored or "").split("$")
    except ValueError:
        return False
    calc = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=64)
    return hmac.compare_digest(calc, bytes.fromhex(h))


def row_to_profile(u: dict) -> dict:
    return {"id": u["id"], "email": u["email"], "name": u["name"], "diet": u["diet"],
            "allergens": json.loads(u["allergens"]), "budget": u["budget"], "city": u["city"],
            "address": u["address"], "lat": u["lat"], "lng": u["lng"]}


def clean_profile(inp: dict, base: dict) -> dict:
    """Validate and normalise a profile patch on top of `base`. Raises TwiggyError."""
    out = dict(base)
    if inp.get("diet") is not None:
        d = normalize_diet(inp["diet"])
        if not d:
            raise TwiggyError("INVALID_PROFILE", "diet must be one of veg, jain, eggetarian, nonveg")
        out["diet"] = d
    if inp.get("allergens") is not None:
        if not isinstance(inp["allergens"], list):
            raise TwiggyError("INVALID_PROFILE", "allergens must be a list")
        out["allergens"] = normalize_allergens(inp["allergens"])
    if inp.get("budget") is not None:
        try:
            b = float(inp["budget"])
        except (TypeError, ValueError):
            b = -1
        if not (0 < b <= 100000):
            raise TwiggyError("INVALID_PROFILE", "budget must be a positive number of rupees")
        out["budget"] = round(b)
    if inp.get("city") is not None:
        c = normalize_city(inp["city"])
        if not c:
            raise TwiggyError("INVALID_PROFILE", f"city must be one of {', '.join(CITY_CENTERS)}")
        if c != base.get("city"):
            out.update(city=c, lat=CITY_CENTERS[c]["lat"], lng=CITY_CENTERS[c]["lng"])
            if inp.get("address") is None:
                out["address"] = CITY_CENTERS[c]["address"]
    if inp.get("address") is not None:
        out["address"] = str(inp["address"])[:300]
    if inp.get("lat") is not None and inp.get("lng") is not None:
        lat, lng = float(inp["lat"]), float(inp["lng"])
        if not (abs(lat) <= 90 and abs(lng) <= 180):
            raise TwiggyError("INVALID_PROFILE", "invalid coordinates")
        out.update(lat=lat, lng=lng)
    if inp.get("name") is not None:
        out["name"] = str(inp["name"])[:100]
    return out


class Auth:
    def __init__(self, db):
        self.db = db

    def create_user(self, *, email=None, name=None, password=None, is_eval=False, **profile) -> dict:
        city = normalize_city(profile.get("city") or "Bengaluru")
        if not city:
            raise TwiggyError("INVALID_PROFILE", f"city must be one of {', '.join(CITY_CENTERS)}")
        cc = CITY_CENTERS[city]
        base = {"diet": "veg", "allergens": [], "budget": DEFAULT_BUDGET, "city": city,
                "address": cc["address"], "lat": cc["lat"], "lng": cc["lng"], "name": name}
        p = clean_profile({**profile, "city": None}, base)
        uid = f"u_{uuid.uuid4()}"
        self.db.run("""INSERT INTO users (id,email,name,password_hash,diet,allergens,budget,city,address,lat,lng,is_eval,created_at)
                       VALUES (:id,:email,:name,:ph,:diet,:allergens,:budget,:city,:address,:lat,:lng,:is_eval,:now)""",
                    id=uid, email=email, name=p["name"], ph=hash_password(password) if password else None,
                    diet=p["diet"], allergens=json.dumps(p["allergens"]), budget=p["budget"], city=p["city"],
                    address=p["address"], lat=p["lat"], lng=p["lng"], is_eval=1 if is_eval else 0, now=now_iso())
        return self.get_user(uid)

    def get_user(self, uid: str) -> dict | None:
        u = self.db.one("SELECT * FROM users WHERE id = :id", id=uid)
        return row_to_profile(u) if u else None

    def issue_token(self, uid: str, kind="session", days=30) -> str:
        token = "tg_" + secrets.token_urlsafe(32)
        self.db.run("INSERT INTO tokens VALUES (:h,:u,:k,:c,:e)", h=sha256(token), u=uid, k=kind, c=now_iso(), e=iso_in(days=days))
        return token

    def user_from_token(self, token) -> dict | None:
        if not token or not isinstance(token, str):
            return None
        row = self.db.one("SELECT user_id, expires_at FROM tokens WHERE token_hash = :h", h=sha256(token))
        if not row or row["expires_at"] < now_iso():
            return None
        return self.get_user(row["user_id"])

    def revoke_token(self, token: str):
        self.db.run("DELETE FROM tokens WHERE token_hash = :h", h=sha256(token))

    def signup(self, email=None, password=None, name=None, **profile) -> dict:
        if not email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", str(email)):
            raise TwiggyError("INVALID_INPUT", "a valid email is required")
        if not password or len(str(password)) < 8:
            raise TwiggyError("INVALID_INPUT", "password must be at least 8 characters")
        e = str(email).lower().strip()
        if self.db.one("SELECT 1 AS x FROM users WHERE email = :e", e=e):
            raise TwiggyError("EMAIL_TAKEN", "an account with this email already exists", 409)
        user = self.create_user(email=e, name=name, password=str(password), **profile)
        return {"user": user, "token": self.issue_token(user["id"])}

    def login(self, email=None, password=None) -> dict:
        u = self.db.one("SELECT * FROM users WHERE email = :e", e=str(email or "").lower().strip())
        if not u or not verify_password(str(password or ""), u["password_hash"]):
            raise TwiggyError("INVALID_CREDENTIALS", "wrong email or password", 401)
        return {"user": row_to_profile(u), "token": self.issue_token(u["id"])}

    def google_login(self, sub: str, email: str, name: str | None = None) -> dict:
        """Sign in with a Google identity that has already been verified."""
        row = self.db.one("SELECT user_id FROM google_accounts WHERE sub = :s", s=sub)
        if row:
            return {"user": self.get_user(row["user_id"]), "token": self.issue_token(row["user_id"]), "new_user": False, "linked": False}
        email = str(email).lower().strip()
        with self.db.tx():
            existing = self.db.one("SELECT id FROM users WHERE email = :e", e=email)
            if existing:
                uid = existing["id"]
                self.db.run("UPDATE users SET password_hash = NULL WHERE id = :id", id=uid)
                self.db.run("DELETE FROM tokens WHERE user_id = :id", id=uid)
            else:
                uid = self.create_user(email=email, name=name)["id"]
            self.db.run("INSERT INTO google_accounts (sub, user_id, created_at) VALUES (:s, :u, :c)", s=sub, u=uid, c=now_iso())
        return {"user": self.get_user(uid), "token": self.issue_token(uid), "new_user": not existing, "linked": bool(existing)}

    def update_profile(self, uid: str, patch: dict) -> dict:
        cur = self.get_user(uid)
        p = clean_profile(patch, cur)
        with self.db.tx():
            self.db.run("UPDATE users SET name=:name, diet=:diet, allergens=:allergens, budget=:budget, city=:city, address=:address, lat=:lat, lng=:lng WHERE id=:id",
                        **{**p, "allergens": json.dumps(p["allergens"]), "id": uid})
            if p["city"] != cur["city"]:
                self.db.run("DELETE FROM cart_items WHERE user_id = :u", u=uid)
        return self.get_user(uid)

    def eval_token(self, profile: dict) -> dict:
        """Contract: POST /api/eval/token creates a fresh user with this profile; the token is an MCP bearer."""
        allowed = {k: profile.get(k) for k in ("diet", "allergens", "city", "budget", "address", "lat", "lng")}
        user = self.create_user(is_eval=True, name="Eval user", **allowed)
        return {"token": self.issue_token(user["id"], "eval", 7), "user": user}
