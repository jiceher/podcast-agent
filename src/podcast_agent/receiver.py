"""Tiny authenticated receiver for data pushed by the iPhone (Shortcuts): location and reminders.

Run behind HTTPS (Cloudflare Tunnel, Tailscale Serve, reverse proxy...). Never expose it in plain HTTP.
"""

import hmac
import json

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .collectors.location import save_location
from .config import Config
from .secrets import get_secret


class LocationIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    city: str | None = Field(default=None, max_length=100)


class ReminderIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    due: str | None = None
    list: str | None = Field(default=None, max_length=100)


class RemindersIn(BaseModel):
    reminders: list[ReminderIn] = Field(max_length=500)


def parse_reminder_lines(text: str) -> list[ReminderIn]:
    """Shortcut-friendly plain text: one reminder per line, 'title|due ISO date (optional)|list (optional)'."""
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        title, due, lst = (line.split("|") + ["", ""])[:3]
        out.append(ReminderIn(title=title.strip(), due=due.strip() or None, list=lst.strip() or None))
    return out


def create_app(cfg: Config, token: str | None = None) -> FastAPI:
    token = token or get_secret("RECEIVER_TOKEN") or ""
    if len(token) < 16:
        raise RuntimeError("Set RECEIVER_TOKEN (at least 16 characters) in .env")
    app = FastAPI(title="podcast-agent receiver", docs_url=None, redoc_url=None, openapi_url=None)

    def auth(authorization: str = Header(default="")):
        if not hmac.compare_digest(authorization.removeprefix("Bearer ").strip(), token):
            raise HTTPException(status_code=401, detail="unauthorized")

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/location", dependencies=[Depends(auth)])
    def location(body: LocationIn):
        save_location(cfg, body.latitude, body.longitude, body.city)
        return {"ok": True}

    @app.post("/reminders", dependencies=[Depends(auth)])
    async def reminders(request: Request):
        raw = (await request.body()).decode("utf-8", errors="replace")
        try:
            items = RemindersIn.model_validate(json.loads(raw)).reminders
        except ValueError:
            try:
                items = parse_reminder_lines(raw)
            except ValueError as e:
                raise HTTPException(status_code=422, detail=str(e)) from e
        f = cfg.icloud.reminders_file
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps([i.model_dump() for i in items], ensure_ascii=False), encoding="utf-8")
        tmp.replace(f)
        return {"ok": True, "count": len(items)}

    return app
