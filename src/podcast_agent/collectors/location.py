import json
from datetime import datetime, timedelta, timezone

from ..config import Config
from ..models import Location


def save_location(cfg: Config, latitude: float, longitude: float, city: str | None = None) -> None:
    """Called by the location receiver when the phone posts its position."""
    cfg.location.file.parent.mkdir(parents=True, exist_ok=True)
    cfg.location.file.write_text(
        json.dumps(
            {
                "latitude": latitude,
                "longitude": longitude,
                "city": city,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ),
        encoding="utf-8",
    )


def collect_location(cfg: Config, now: datetime | None = None) -> Location:
    """Fresh phone position, else last known position, else home city."""
    now = now or datetime.now(timezone.utc)
    f = cfg.location.file
    if f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        ts = datetime.fromisoformat(d["timestamp"])
        fresh = now - ts <= timedelta(hours=cfg.location.max_age_hours)
        return Location(
            latitude=d["latitude"],
            longitude=d["longitude"],
            city=d.get("city") or "votre position",
            timestamp=ts,
            source="phone" if fresh else "last_known",
        )
    h = cfg.home
    return Location(latitude=h.latitude, longitude=h.longitude, city=h.city, source="default")
