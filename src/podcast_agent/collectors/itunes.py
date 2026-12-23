"""Collect new music releases from iTunes Search API (no authentication required)."""
import logging
from datetime import datetime, timedelta

import httpx

from ..config import Config
from ..models import SpotifyRelease

log = logging.getLogger("podcast_agent")


async def collect_itunes_releases(cfg: Config, client: httpx.AsyncClient) -> list[SpotifyRelease]:
    """Collect new album releases from iTunes Search API."""
    try:
        # Search for new albums released in the last 30 days
        # iTunes API doesn't have a "new releases" endpoint, so we search by date
        today = datetime.now()
        thirty_days_ago = today - timedelta(days=30)

        # Search for recent albums across various genres
        # We'll search for "new" releases by date filtering in the query
        response = await client.get(
            "https://itunes.apple.com/search",
            params={
                "term": "album",
                "media": "music",
                "entity": "album",
                "limit": 20,
                "country": "FR",  # Change based on user's country
            },
        )
        response.raise_for_status()
        data = response.json()

        releases: list[SpotifyRelease] = []
        seen = set()  # Avoid duplicates

        for item in data.get("results", []):
            release_date_str = item.get("releaseDate", "")
            if not release_date_str:
                continue

            try:
                release_date = datetime.fromisoformat(release_date_str.replace("Z", "+00:00"))
            except Exception:
                continue

            # Only include releases from the last 30 days
            if release_date < thirty_days_ago:
                continue

            # Deduplicate by album name + artist
            key = (item.get("collectionName", ""), item.get("artistName", ""))
            if key in seen:
                continue
            seen.add(key)

            releases.append(SpotifyRelease(
                title=item.get("collectionName", ""),
                artist=item.get("artistName", ""),
                album_type="album",  # iTunes doesn't distinguish album/single in search
                release_date=release_date_str[:10],  # YYYY-MM-DD
                link=item.get("collectionViewUrl"),
            ))

            if len(releases) >= cfg.spotify.max_releases:
                break

        log.info("Found %d new iTunes releases", len(releases))
        return releases

    except Exception as e:
        log.warning("Failed to collect iTunes releases: %r", e)
        return []
