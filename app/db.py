"""Storage: plain SQL through SQLAlchemy, on SQLite or Postgres (DATABASE_URL)."""
import json
import os
from contextvars import ContextVar
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parent.parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS restaurants (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT NOT NULL,
  description TEXT NOT NULL, lat REAL NOT NULL, lng REAL NOT NULL, rating REAL NOT NULL,
  open_hours TEXT NOT NULL, is_open INTEGER NOT NULL, price_band INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rest_city ON restaurants(city);
CREATE TABLE IF NOT EXISTS dishes (
  id TEXT PRIMARY KEY, restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
  name TEXT NOT NULL, veg_type TEXT NOT NULL CHECK (veg_type IN ('veg','egg','nonveg')),
  jain_friendly INTEGER NOT NULL, spice_level INTEGER NOT NULL, allergens TEXT NOT NULL,
  price INTEGER NOT NULL, prep_minutes INTEGER NOT NULL, rating REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dish_rest ON dishes(restaurant_id);
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, email TEXT UNIQUE, name TEXT, password_hash TEXT,
  diet TEXT NOT NULL CHECK (diet IN ('veg','jain','eggetarian','nonveg')),
  allergens TEXT NOT NULL, budget INTEGER NOT NULL, city TEXT NOT NULL, address TEXT NOT NULL,
  lat REAL NOT NULL, lng REAL NOT NULL, is_eval INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS google_accounts (
  sub TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tokens (
  token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cart_items (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  dish_id TEXT NOT NULL REFERENCES dishes(id), quantity INTEGER NOT NULL CHECK (quantity > 0),
  added_at TEXT NOT NULL, PRIMARY KEY (user_id, dish_id)
);
CREATE TABLE IF NOT EXISTS confirmations (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, cart_hash TEXT NOT NULL, total INTEGER NOT NULL, snapshot TEXT NOT NULL,
  needs_reconfirm INTEGER NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_conf_user ON confirmations(user_id);
CREATE TABLE IF NOT EXISTS orders (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  restaurant_id TEXT NOT NULL REFERENCES restaurants(id), items TEXT NOT NULL,
  total INTEGER NOT NULL, eta_minutes INTEGER NOT NULL, address TEXT NOT NULL,
  confirmation_id TEXT NOT NULL UNIQUE, status TEXT NOT NULL, placed_at TEXT NOT NULL,
  cancelled_at TEXT, timeline TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id, placed_at);
CREATE TABLE IF NOT EXISTS group_orders (
  code TEXT PRIMARY KEY, host_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  status TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_group_host ON group_orders(host_id);
CREATE TABLE IF NOT EXISTS group_members (
  token_hash TEXT PRIMARY KEY, code TEXT NOT NULL REFERENCES group_orders(code) ON DELETE CASCADE,
  name TEXT NOT NULL, diet TEXT NOT NULL, allergens TEXT NOT NULL, joined_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_member_code ON group_members(code);
CREATE TABLE IF NOT EXISTS group_items (
  token_hash TEXT NOT NULL REFERENCES group_members(token_hash) ON DELETE CASCADE,
  dish_id TEXT NOT NULL REFERENCES dishes(id), quantity INTEGER NOT NULL CHECK (quantity > 0),
  PRIMARY KEY (token_hash, dish_id)
);
CREATE TABLE IF NOT EXISTS addresses (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  label TEXT NOT NULL, line TEXT NOT NULL, area TEXT NOT NULL, landmark TEXT NOT NULL, city TEXT NOT NULL,
  pincode TEXT NOT NULL, phone TEXT NOT NULL, lat DOUBLE PRECISION NOT NULL, lng DOUBLE PRECISION NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_address_user ON addresses(user_id);
CREATE TABLE IF NOT EXISTS genie_state (
  key TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""


def postgres_url_from_env(env=None) -> str | None:
    """DATABASE_URL or POSTGRES_URL. Vercel's storage integrations can add a prefix (STORAGE_DATABASE_URL), so accept that too."""
    env = os.environ if env is None else env
    if env.get("DATABASE_URL"):
        return env["DATABASE_URL"]
    for suffix in ("POSTGRES_URL", "DATABASE_URL"):
        for name in sorted(env, key=len):
            if name.endswith(suffix) and env[name].startswith(("postgres://", "postgresql://")):
                return env[name]
    return None


class DB:
    """Tiny wrapper: q(sql) -> list[dict], one(sql) -> dict|None, run(sql) -> rowcount, tx() for transactions."""

    def __init__(self, url: str | None = None):
        default_file = "/tmp/twiggy.db" if os.environ.get("VERCEL") else ROOT / "var" / "twiggy.db"
        url = url or postgres_url_from_env() or f"sqlite:///{os.environ.get('DB_FILE', default_file)}"
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        if url in ("sqlite://", "sqlite:///:memory:"):
            self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        else:
            if url.startswith("sqlite:///"):
                Path(url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
                self.engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})
            else:
                small = bool(os.environ.get("VERCEL"))
                self.engine = create_engine(url, pool_pre_ping=True, pool_size=1 if small else 5, max_overflow=2 if small else 5,
                                            pool_recycle=300)
        self.is_sqlite = self.engine.dialect.name == "sqlite"
        self._tx: ContextVar = ContextVar(f'tx_{id(self)}', default=None)
        with self.engine.begin() as c:
            if self.is_sqlite:
                c.exec_driver_sql("PRAGMA journal_mode=WAL")
                c.exec_driver_sql("PRAGMA foreign_keys=ON")
            else:
                c.exec_driver_sql("SELECT pg_advisory_xact_lock(424242)")
            for stmt in SCHEMA.split(";"):
                if stmt.strip():
                    c.exec_driver_sql(stmt)
            self._seed(c)

    @contextmanager
    def tx(self):
        """All q/one/run calls inside this block share one transaction (commit on success, rollback on error)."""
        if self._tx.get() is not None:
            yield
            return
        with self.engine.begin() as c:
            token = self._tx.set(c)
            try:
                yield
            finally:
                self._tx.reset(token)

    def _exec(self, sql, params):
        conn = self._tx.get()
        if conn is not None:
            return conn.execute(text(sql), params or {})
        with self.engine.begin() as c:
            res = c.execute(text(sql), params or {})
            return _Materialized(res)

    def q(self, sql: str, **params) -> list[dict]:
        res = self._exec(sql, params)
        return [dict(r._mapping) for r in res] if not isinstance(res, _Materialized) else res.rows

    def one(self, sql: str, **params) -> dict | None:
        rows = self.q(sql, **params)
        return rows[0] if rows else None

    def run(self, sql: str, **params) -> int:
        return self._exec(sql, params).rowcount

    def _seed(self, c):
        if c.execute(text("SELECT COUNT(*) FROM restaurants")).scalar() > 0:
            return
        restaurants = json.loads((ROOT / "data" / "restaurants.json").read_text(encoding="utf-8"))
        dishes = json.loads((ROOT / "data" / "dishes.json").read_text(encoding="utf-8"))
        c.execute(text("INSERT INTO restaurants VALUES (:id,:name,:city,:cuisine,:description,:lat,:lng,:rating,:open_hours,:is_open,:price_band)"),
                  [{**r, "is_open": 1 if r["is_open"] else 0} for r in restaurants])
        c.execute(text("INSERT INTO dishes VALUES (:id,:restaurant_id,:name,:veg_type,:jain_friendly,:spice_level,:allergens,:price,:prep_minutes,:rating)"),
                  [{**d, "jain_friendly": 1 if d["jain_friendly"] else 0, "allergens": json.dumps(d["allergens"])} for d in dishes])


class _Materialized:
    """Result read fully before its connection closes."""

    def __init__(self, res):
        self.rowcount = res.rowcount
        self.rows = [dict(r._mapping) for r in res] if res.returns_rows else []
