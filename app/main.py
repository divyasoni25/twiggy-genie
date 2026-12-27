"""HTTP app: REST API, the /mcp endpoint, Genie chat (JSON or SSE), live events and the web UI."""
import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import google
from .account import AREAS, Accounts
from .auth import Auth, iso_in
from .commerce import Commerce
from .db import DB
from .errors import TwiggyError
from .genie.agent import Genie
from .groups import Groups
from .mcp_server import build_mcp
from .plans import plan_meal

PUBLIC = Path(__file__).resolve().parent.parent / "public"
log = logging.getLogger("twiggy")


def bearer(request: Request) -> str | None:
    h = request.headers.get("authorization", "")
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    return request.query_params.get("token")


class RateLimiter:
    def __init__(self):
        self.hits: dict[str, list[float]] = {}

    def check(self, key: str, max_hits: int, window: float):
        now = time.monotonic()
        arr = [t for t in self.hits.get(key, []) if now - t < window]
        arr.append(now)
        self.hits[key] = arr
        if len(arr) > max_hits:
            raise TwiggyError("RATE_LIMITED", "too many requests, slow down", 429)


def create_app(db_url: str | None = None, *, genie_mode: str | None = None, llm_providers: list | None = None,
               stage_seconds: float | None = None, run_simulator: bool = True) -> FastAPI:
    db = DB(db_url)
    services = SimpleNamespace(db=db, auth=Auth(db))
    services.commerce = Commerce(db, stage_seconds=stage_seconds)
    groups = Groups(db, services.auth, services.commerce)
    accounts = Accounts(db, services.auth)
    mcp = build_mcp(services)
    mcp_http = mcp.streamable_http_app()
    services.genie = Genie(services, mcp, mode=genie_mode, providers=llm_providers)
    limiter = RateLimiter()

    @asynccontextmanager
    async def lifespan(app):
        async def simulator():
            while True:
                await asyncio.sleep(2)
                try:
                    await asyncio.to_thread(services.commerce.tick)
                except Exception:
                    log.exception("simulator tick failed")
        task = asyncio.create_task(simulator()) if run_simulator else None
        async with mcp.session_manager.run():
            yield
        if task:
            task.cancel()

    app = FastAPI(title="Twiggy", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.services = services
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
                       expose_headers=["mcp-session-id", "WWW-Authenticate"])

    @app.exception_handler(TwiggyError)
    async def twiggy_error(_, e: TwiggyError):
        return JSONResponse(e.to_dict(), status_code=e.status)

    def unauthorized():
        return JSONResponse({"error": {"code": "UNAUTHORIZED", "message": "missing or invalid bearer token"}}, status_code=401,
                            headers={"WWW-Authenticate": 'Bearer realm="twiggy"'})

    def current_user(request: Request) -> dict:
        u = services.auth.user_from_token(bearer(request))
        if not u:
            raise TwiggyError("UNAUTHORIZED", "missing or invalid bearer token", 401)
        return u

    def ip(request: Request) -> str:
        return (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "?"))

    async def body(request: Request) -> dict:
        try:
            data = await request.json()
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    @app.middleware("http")
    async def mcp_gate(request: Request, call_next):
        if request.url.path.rstrip("/") != "/mcp":
            return await call_next(request)
        if request.method == "OPTIONS":
            return await call_next(request)
        user = await asyncio.to_thread(services.auth.user_from_token, bearer(request))
        if not user:
            return unauthorized()
        if request.method != "POST":
            return JSONResponse({"jsonrpc": "2.0", "error": {"code": -32000, "message": "Method not allowed: this server is stateless, use POST"}, "id": None},
                                status_code=405, headers={"Allow": "POST"})
        try:
            limiter.check(f"mcp:{user['id']}", 600, 60)
        except TwiggyError as e:
            return JSONResponse(e.to_dict(), status_code=e.status)
        scope = dict(request.scope, path="/mcp", raw_path=b"/mcp", twiggy_user_id=user["id"])
        return await _asgi_response(mcp_http, scope, request.receive)

    @app.get("/api/health")
    def health():
        out = {"ok": True, "genie_mode": services.genie.mode, "db": services.db.engine.dialect.name}
        if os.environ.get("VERCEL") and services.db.is_sqlite:
            out["warning"] = ("No DATABASE_URL: each serverless instance has its own temporary SQLite file, so tokens and carts "
                              "are not shared between requests. Add a Postgres database (e.g. Neon from the Vercel Marketplace).")
        return out

    @app.post("/api/auth/signup")
    async def signup(request: Request):
        limiter.check(f"auth:{ip(request)}", 20, 60)
        return services.auth.signup(**{k: v for k, v in (await body(request)).items() if k in ("email", "password", "name", "diet", "allergens", "budget", "city", "address")})

    @app.post("/api/auth/login")
    async def login(request: Request):
        limiter.check(f"auth:{ip(request)}", 20, 60)
        b = await body(request)
        return services.auth.login(b.get("email"), b.get("password"))

    @app.get("/api/auth/config")
    def auth_config():
        return {"google_client_id": google.client_id()}

    @app.post("/api/auth/google")
    async def google_signin(request: Request):
        limiter.check(f"auth:{ip(request)}", 20, 60)
        credential = (await body(request)).get("credential")
        claims = await asyncio.to_thread(google.verify_google_token, credential)
        return services.auth.google_login(claims["sub"], claims["email"], claims.get("name"))

    @app.post("/api/auth/logout")
    def logout(request: Request, user=Depends(current_user)):
        services.auth.revoke_token(bearer(request))
        return {"ok": True}

    @app.get("/api/me")
    def me(user=Depends(current_user)):
        return user

    @app.put("/api/me")
    async def update_me(request: Request, user=Depends(current_user)):
        return services.auth.update_profile(user["id"], await body(request))

    @app.get("/api/account")
    def account(user=Depends(current_user)):
        return {**accounts.overview(user), "areas": {c: list(a) for c, a in AREAS.items()}}

    @app.post("/api/account/addresses")
    async def add_address(request: Request, user=Depends(current_user)):
        return accounts.save_address(user["id"], await body(request))

    @app.put("/api/account/addresses/{aid}")
    async def edit_address(aid: str, request: Request, user=Depends(current_user)):
        return accounts.save_address(user["id"], await body(request), aid)

    @app.post("/api/account/addresses/{aid}/select")
    def select_address(aid: str, user=Depends(current_user)):
        return accounts.overview(accounts.deliver_to(user["id"], aid))

    @app.delete("/api/account/addresses/{aid}")
    def remove_address(aid: str, user=Depends(current_user)):
        return accounts.delete_address(user["id"], aid)

    @app.post("/api/account/password")
    async def change_password(request: Request, user=Depends(current_user)):
        limiter.check(f"password:{user['id']}", 10, 300)
        b = await body(request)
        return await asyncio.to_thread(accounts.set_password, user["id"], b.get("current"), b.get("new"), bearer(request))

    @app.post("/api/plan")
    async def plan(request: Request, user=Depends(current_user)):
        b = await body(request)
        return plan_meal(services.commerce, user, b.get("people"), b.get("budget"), b.get("cuisine") or None)

    @app.post("/api/eval/token")
    async def eval_token(request: Request):
        """Contract for automated tests: fresh user with this profile; the token is an MCP bearer token."""
        if os.environ.get("DISABLE_EVAL_TOKEN") == "true":
            raise TwiggyError("DISABLED", "eval tokens are disabled", 403)
        limiter.check(f"eval:{ip(request)}", 300, 60)
        r = services.auth.eval_token(await body(request))
        u = r["user"]
        return {"token": r["token"], "user_id": u["id"],
                "profile": {k: u[k] for k in ("diet", "allergens", "city", "budget", "address")}}

    C = services.commerce

    def search_filters(q) -> dict:
        num = lambda k, t=float: t(q[k]) if q.get(k) else None
        return dict(query=q.get("q"), dish_query=q.get("dish"), cuisine=q.get("cuisine"), veg_only=q.get("veg_only") in ("true", "1"),
                    max_price=num("max_price", int), min_rating=num("min_rating"), max_eta_minutes=num("max_eta", int),
                    min_spice=num("min_spice", int), max_spice=num("max_spice", int),
                    exclude_allergens=q["exclude_allergens"].split(",") if q.get("exclude_allergens") else None)

    @app.get("/api/restaurants")
    def search(request: Request, user=Depends(current_user)):
        q = request.query_params
        return C.search_restaurants(user, **search_filters(q), open_only=q.get("open_only") not in ("false", "0"),
                                    sort=q.get("sort") or "relevance", limit=int(q.get("limit") or 10))

    @app.get("/api/dishes")
    def dishes(request: Request, user=Depends(current_user)):
        return C.browse_dishes(user, request.query_params.get("sort") or "rating", **search_filters(request.query_params))

    @app.get("/api/restaurants/{rid}/menu")
    def menu(rid: str, request: Request, user=Depends(current_user)):
        return C.get_menu(user, rid, only_allowed=request.query_params.get("only_allowed") in ("true", "1"))

    @app.get("/api/cart")
    def cart(user=Depends(current_user)):
        return C.view_cart(user)

    @app.post("/api/cart/items")
    async def add_item(request: Request, user=Depends(current_user)):
        b = await body(request)
        return C.add_to_cart(user, b.get("dish_id"), b.get("quantity", 1), bool(b.get("replace_cart")))

    @app.put("/api/cart/items/{dish_id}")
    async def set_item(dish_id: str, request: Request, user=Depends(current_user)):
        return C.update_cart_item(user, dish_id, (await body(request)).get("quantity", 0))

    @app.delete("/api/cart")
    def clear(user=Depends(current_user)):
        return C.clear_cart(user)

    @app.post("/api/orders/preview")
    async def preview(request: Request, user=Depends(current_user)):
        return C.preview_order(user, (await body(request)).get("max_total"))

    @app.post("/api/orders")
    async def place(request: Request, user=Depends(current_user)):
        return C.place_order(user, (await body(request)).get("confirmation_id"))

    @app.get("/api/orders")
    def orders(user=Depends(current_user)):
        return C.list_orders(user)

    @app.get("/api/orders/{oid}")
    def order(oid: str, user=Depends(current_user)):
        return C.track_order(user, oid)

    @app.post("/api/orders/{oid}/cancel")
    def cancel(oid: str, user=Depends(current_user)):
        return C.cancel_order(user, oid)

    @app.get("/api/group")
    def my_group(user=Depends(current_user)):
        return groups.for_host(user)

    @app.post("/api/group")
    def start_group(user=Depends(current_user)):
        return groups.create(user)

    @app.delete("/api/group")
    def close_group(user=Depends(current_user)):
        return groups.close(user)

    @app.post("/api/groups/{code}/join")
    async def join_group(code: str, request: Request):
        limiter.check(f"group:{ip(request)}", 30, 60)
        b = await body(request)
        return groups.join(code, b.get("name"), b.get("diet"), b.get("allergens"))

    @app.get("/api/groups/{code}")
    def view_group(code: str, request: Request):
        return groups.view(code, bearer(request))

    @app.put("/api/groups/{code}/items/{dish_id}")
    async def set_group_item(code: str, dish_id: str, request: Request):
        limiter.check(f"group:{ip(request)}", 120, 60)
        return groups.set_item(code, bearer(request), dish_id, (await body(request)).get("quantity"))

    @app.get("/api/genie/hello")
    def hello(user=Depends(current_user)):
        return services.genie.hello(user["id"])

    @app.post("/api/genie/chat")
    async def chat(request: Request, user=Depends(current_user)):
        b = await body(request)
        message = str(b.get("message") or "")[:2000]
        if not message.strip():
            raise TwiggyError("INVALID_INPUT", "message is required")
        limiter.check(f"chat:{user['id']}", 60, 60)
        cid = b.get("conversation_id")
        if "text/event-stream" not in request.headers.get("accept", ""):
            return await services.genie.chat(user["id"], message, cid)
        queue: asyncio.Queue = asyncio.Queue()

        async def emit(ev):
            await queue.put(ev)

        async def run():
            try:
                await services.genie.chat(user["id"], message, cid, emit=emit)
            finally:
                await queue.put(None)

        async def stream():
            task = asyncio.create_task(run())
            try:
                while (ev := await queue.get()) is not None:
                    yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
            finally:
                await task
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"cache-control": "no-cache", "x-accel-buffering": "no"})

    @app.get("/api/events")
    async def events(request: Request, user=Depends(current_user)):
        """Live cart and order-status updates (SSE)."""
        q = services.commerce.events.subscribe(user["id"])
        C = services.commerce
        sent: dict[str, str] = {}

        def active_orders():
            rows = C.db.q("SELECT * FROM orders WHERE user_id = :u AND (status NOT IN ('DELIVERED','CANCELLED') OR placed_at > :since) "
                          "ORDER BY placed_at DESC LIMIT 10", u=user["id"], since=iso_in(hours=-1))
            out = []
            for o in rows:
                C._sync(o)
                out.append(C._order_public(o))
            return out

        def cart_event():
            cart = C.view_cart(services.auth.get_user(user["id"]))
            key = json.dumps([(i["dish_id"], i["quantity"]) for i in cart["items"]])
            if sent.get("cart") == key:
                return None
            sent["cart"] = key
            return cart

        def changed(order):
            if sent.get(order["order_id"]) == order["status"]:
                return False
            sent[order["order_id"]] = order["status"]
            return True

        async def stream():
            try:
                for o in await asyncio.to_thread(active_orders):
                    sent[o["order_id"]] = o["status"]
                await asyncio.to_thread(cart_event)
                yield ": connected\n\n"
                quiet = 0.0
                while True:
                    try:
                        ev = await asyncio.wait_for(q.get(), timeout=3)
                        if ev["type"] == "order" and not changed(ev["data"]):
                            continue
                        yield f"event: {ev['type']}\ndata: {json.dumps(ev['data'], ensure_ascii=False, default=str)}\n\n"
                    except asyncio.TimeoutError:
                        if await request.is_disconnected():
                            break
                        for o in await asyncio.to_thread(active_orders):
                            if changed(o):
                                yield f"event: order\ndata: {json.dumps(o, ensure_ascii=False, default=str)}\n\n"
                        if cart := await asyncio.to_thread(cart_event):
                            yield f"event: cart\ndata: {json.dumps(cart, ensure_ascii=False, default=str)}\n\n"
                        quiet += 3
                        if quiet >= 15:
                            quiet = 0
                            yield ": ping\n\n"
            finally:
                services.commerce.events.unsubscribe(user["id"], q)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"cache-control": "no-cache", "x-accel-buffering": "no"})

    @app.get("/", include_in_schema=False)
    async def index():
        page = PUBLIC / "index.html"
        return FileResponse(page) if page.exists() else RedirectResponse("/index.html")

    if not os.environ.get("VERCEL"):
        app.mount("/", StaticFiles(directory=PUBLIC, html=True), name="web")
    return app


async def _asgi_response(asgi_app, scope, receive):
    """Run a sub ASGI app and hand its response back to FastAPI's middleware chain."""
    from starlette.responses import Response
    status, headers, chunks = 500, [], []

    async def send(msg):
        nonlocal status, headers
        if msg["type"] == "http.response.start":
            status, headers = msg["status"], msg.get("headers", [])
        elif msg["type"] == "http.response.body":
            chunks.append(msg.get("body", b""))
    await asgi_app(scope, receive, send)
    resp = Response(content=b"".join(chunks), status_code=status)
    resp.raw_headers = [(k, v) for k, v in headers if k.lower() != b"content-length"] + [(b"content-length", str(len(b"".join(chunks))).encode())]
    return resp

