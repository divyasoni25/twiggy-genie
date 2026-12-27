"""In-process pub/sub for live updates (cart changes, order status) pushed over SSE. Commerce runs in worker threads, subscribers are asyncio queues."""
import asyncio
import threading


class Events:
    def __init__(self):
        self._subs: dict[str, set] = {}
        self._lock = threading.Lock()

    def subscribe(self, user_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        q._loop_ref = asyncio.get_running_loop()
        with self._lock:
            self._subs.setdefault(user_id, set()).add(q)
        return q

    def unsubscribe(self, user_id: str, q):
        with self._lock:
            self._subs.get(user_id, set()).discard(q)

    def publish(self, user_id: str, kind: str, data=None):
        with self._lock:
            subs = list(self._subs.get(user_id, ()))
        for q in subs:
            try:
                q._loop_ref.call_soon_threadsafe(q.put_nowait, {"type": kind, "data": data})
            except Exception:
                pass
