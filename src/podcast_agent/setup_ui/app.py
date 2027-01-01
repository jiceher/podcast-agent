"""Settings server. Local only: bound to 127.0.0.1, with a random token and a Host check (DNS rebinding)."""
import hmac
import secrets
import threading
import webbrowser
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from . import schedule, store

PAGE = Path(__file__).with_name("index.html")


class Save(BaseModel):
    changes: dict = {}
    secrets: dict[str, str] = {}
    birthday: str | None = None


def create_app(root: Path, token: str) -> FastAPI:
    app = FastAPI(title="podcast-agent settings", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.url.hostname not in ("127.0.0.1", "localhost"):
            return JSONResponse({"detail": "forbidden"}, status_code=403)
        return await call_next(request)

    def auth(x_setup_token: str = Header(default="")):
        if not hmac.compare_digest(x_setup_token.encode(), token.encode()):
            raise HTTPException(401, "Open the address printed by `podcast-agent setup`")

    @app.get("/", response_class=HTMLResponse)
    def page():
        return PAGE.read_text(encoding="utf-8")

    @app.get("/api/settings", dependencies=[Depends(auth)])
    def settings():
        return store.state(root)

    @app.post("/api/settings", dependencies=[Depends(auth)])
    def save(body: Save):
        try:
            store.save(root, body.changes, body.secrets, body.birthday)
        except ValueError as e:  # includes pydantic validation errors
            errors = e.errors() if hasattr(e, "errors") else None
            detail = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in errors) if errors else str(e)
            raise HTTPException(422, detail) from None
        return {"ok": True}

    @app.post("/api/schedule", dependencies=[Depends(auth)])
    def enable_schedule():
        data = store.load_raw(root).get("schedule") or {}
        try:
            return {"message": schedule.install(root, int(data.get("hour", 6)), int(data.get("minute", 0)))}
        except (RuntimeError, OSError) as e:
            raise HTTPException(400, str(e)) from None

    return app


def serve(root: Path, port: int) -> None:
    import uvicorn

    token = secrets.token_urlsafe(24)
    url = f"http://127.0.0.1:{port}/#{token}"
    print(f"Settings page: {url}\nPress Ctrl+C when you are done.", flush=True)
    threading.Timer(1, webbrowser.open, [url]).start()
    uvicorn.run(create_app(root, token), host="127.0.0.1", port=port, log_level="warning")
