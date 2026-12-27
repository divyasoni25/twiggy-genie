import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("GENIE_LLM_API_KEY", None)

from app.auth import Auth  # noqa: E402
from app.commerce import Commerce  # noqa: E402
from app.db import DB  # noqa: E402


@pytest.fixture
def svc():
    db = DB(os.environ.get("TEST_DATABASE_URL", "sqlite://"))
    s = SimpleNamespace(db=db, auth=Auth(db))
    s.commerce = Commerce(db, stage_seconds=0.2, confirmation_ttl_seconds=600)
    return s


@pytest.fixture
def user(svc):
    return svc.auth.eval_token({"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})["user"]
