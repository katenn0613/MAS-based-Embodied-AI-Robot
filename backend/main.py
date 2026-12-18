import asyncio
import secrets

from anyio import CancelScope
from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT, Settings
from .core.session import SessionManager

settings = Settings()
manager = SessionManager(settings)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
def health():
    return {"status": "ok", "version": "0.1"}


@app.get("/api/logs/export")
async def export(authorization: str = Header("")):
    runtime = manager.active.get(authorization[7:]) if authorization.startswith("Bearer ") else None
    if not runtime:
        raise HTTPException(403)
    await runtime.bus.drain()
    path = runtime.bus.path
    return FileResponse(
        path,
        filename=path.name,
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store"},
    )


@app.websocket("/ws")
async def websocket(ws: WebSocket):
    origin = ws.headers.get("origin")
    if origin and origin not in {f"{scheme}://{ws.headers.get('host')}" for scheme in ("http", "https")}:
        await ws.close(code=1008)
        return
    await ws.accept()
    secret = settings.access_passphrase.get_secret_value()
    if secret:
        await ws.send_json({"type": "auth.required", "payload": {}})
        try:
            answer = await asyncio.wait_for(ws.receive_text(), 30)
        except (KeyError, TimeoutError):
            await ws.close(code=4403)
            return
        except WebSocketDisconnect:
            return
        if not secrets.compare_digest(answer.encode(), secret.encode()):
            await ws.close(code=4403)
            return
    out = asyncio.Queue(maxsize=512)
    overflow = asyncio.Event()

    def send(kind, payload):
        if out.full():
            overflow.set()
        else:
            out.put_nowait(dict(type=kind, payload=payload))

    runtime = manager.open(send)
    if not runtime:
        await ws.close(code=4429)
        return

    async def writer():
        while True:
            await ws.send_json(await out.get())

    async def reader():
        while True:
            packet = await ws.receive()
            if packet["type"] == "websocket.disconnect":
                return
            raw = packet.get("text")
            if raw is None:
                await ws.close(code=1003)
                return
            if len(raw) > 520000:
                await ws.close(code=1009)
                return
            runtime.receive(raw)

    jobs = [asyncio.create_task(fn()) for fn in (reader, writer, overflow.wait)]
    try:
        runtime.ready()
        await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
        if overflow.is_set():
            await ws.close(code=1013)
    finally:
        for job in jobs:
            job.cancel()
        # ASGI hosts may cancel the connection scope during disconnect.
        # Revoke access before the first await, then finish pending audit writes.
        with CancelScope(shield=True):
            await manager.close(runtime)
            results = await asyncio.gather(*jobs, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception) and not isinstance(result, WebSocketDisconnect):
                raise result


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.host, port=settings.port, ws_max_size=524288)
