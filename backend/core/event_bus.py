import asyncio
from collections import defaultdict

from .schemas import Event


class EventBus:
    """Synchronous in-loop dispatch keeps safety transitions atomic. Batch disk I/O off-loop."""

    def __init__(self, session_id, log_dir):
        self.session_id = session_id
        self.listeners = defaultdict(list)
        log_dir.mkdir(exist_ok=True, parents=True)
        self.path = log_dir / f"{session_id}.jsonl"
        self.pending = []
        self.writer = None

    def on(self, kind, handler):
        self.listeners[kind].append(handler)

    def emit(self, source, kind, payload=None, **context):
        event = Event(
            session_id=self.session_id, source=source, type=kind, payload=payload or {}, **context
        )
        self.pending.append(event.model_dump_json() + "\n")
        if not self.writer or self.writer.done():
            self.writer = asyncio.create_task(self.flush())
        for key in ("*", kind):
            for handler in self.listeners[key]:
                handler(event)
        return event

    def append(self, lines):
        with self.path.open("a", encoding="utf8") as f:
            f.writelines(lines)

    async def flush(self):
        while self.pending:
            lines, self.pending = self.pending, []
            await asyncio.to_thread(self.append, lines)

    async def drain(self):
        if self.writer:
            await self.writer
