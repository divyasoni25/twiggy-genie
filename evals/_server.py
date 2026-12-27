"""Start the real app (uvicorn, temp SQLite DB) on a free port for evals, unless --base is given."""
import os
import socket
import tempfile
import threading
import time

import uvicorn


def start_local_server(**app_kwargs) -> str:
    from app.main import create_app
    db = os.path.join(tempfile.mkdtemp(prefix="twiggy-eval-"), "eval.db")
    app = create_app(f"sqlite:///{db}", **app_kwargs)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    return f"http://127.0.0.1:{port}"
