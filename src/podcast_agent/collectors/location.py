import json
import logging
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..config import Config
from ..models import Location

log = logging.getLogger("podcast_agent")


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


def _read_text(f: Path, timeout: int = 20) -> str:
    """Read in a child process: under launchd, a pending macOS privacy prompt or iCloud download blocks open() forever."""
    code = "import sys; sys.stdout.buffer.write(open(sys.argv[1], 'rb').read())"
    r = subprocess.run([sys.executable, "-c", code, str(f)], capture_output=True, timeout=timeout)
    if r.returncode:
        raise OSError(r.stderr.decode(errors="replace").strip().splitlines()[-1])
    return r.stdout.decode("utf-8-sig")


def _read_position(f: Path) -> Location | None:
    """Parse a position file. The Shortcut may write numbers as French-formatted text ("48,85")."""
    try:
        if not f.exists():
            return None
        d = json.loads(_read_text(f))
        ts = datetime.fromisoformat(d["timestamp"]) if d.get("timestamp") else datetime.fromtimestamp(f.stat().st_mtime, timezone.utc)
        lat, lon = (float(str(d[k]).replace(",", ".")) for k in ("latitude", "longitude"))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("coordinates out of range")
        return Location(latitude=lat, longitude=lon, city=d.get("city") or "votre position",
                        timestamp=ts if ts.tzinfo else ts.astimezone(), source="phone")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
        log.warning("location file %s ignored: %r", f, e)
        return None


def collect_location(cfg: Config, now: datetime | None = None) -> Location:
    """Fresh phone position, else last known position, else home city."""
    now = now or datetime.now(timezone.utc)
    files = (cfg.location.file, cfg.location.icloud_file.expanduser())
    found = [loc for loc in map(_read_position, files) if loc]
    if found:
        loc = max(found, key=lambda x: x.timestamp)
        if now - loc.timestamp > timedelta(hours=cfg.location.max_age_hours):
            loc.source = "last_known"
        return loc
    h = cfg.home
    return Location(latitude=h.latitude, longitude=h.longitude, city=h.city, source="default")
