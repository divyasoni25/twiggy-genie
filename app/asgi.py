"""Module-level ASGI app for hosts that import `app` instead of calling the factory (Vercel, `uvicorn app.asgi:app`)."""
import os

from .main import create_app

app = create_app(run_simulator=not os.environ.get("VERCEL"))
