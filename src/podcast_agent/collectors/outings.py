"""Collect outing ideas (concerts, exhibitions, movies, theater) from local event sources."""
import logging
from datetime import date, datetime, timedelta

import httpx

from ..config import Config
from ..models import Outing

log = logging.getLogger("podcast_agent")


async def collect_outings(cfg: Config, client: httpx.AsyncClient, city: str) -> list[Outing]:
    """Collect outing ideas for the upcoming weekend from various sources."""
    outings: list[Outing] = []
    today = date.today()
    weekend_start = today + timedelta(days=(5 - today.weekday()) % 7)  # Next Saturday
    weekend_end = weekend_start + timedelta(days=2)

    log.info("Collecting outings for %s (weekend %s to %s)", city, weekend_start, weekend_end)

    # Placeholder: return empty list for now
    # In production, integrate with:
    # - Ticketmaster API for concerts
    # - Allociné API for movies
    # - Local event APIs for exhibitions/theater
    # - Spectacles.fr for French events

    log.info("Outings collection not yet implemented (returns empty)")
    return outings
