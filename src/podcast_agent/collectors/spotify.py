"""Collect new music releases from Spotify (requires OAuth 2.0 Authorization Code Flow)."""
import logging
import webbrowser
from datetime import datetime

import httpx

from ..config import Config
from ..models import SpotifyRelease
from ..secrets import delete_secret, get_secret, set_secret

log = logging.getLogger("podcast_agent")


SPOTIFY_CLIENT_ID_ENV = "SPOTIFY_CLIENT_ID"
SPOTIFY_CLIENT_SECRET_ENV = "SPOTIFY_CLIENT_SECRET"
SPOTIFY_ACCESS_TOKEN_ENV = "SPOTIFY_ACCESS_TOKEN"
SPOTIFY_REFRESH_TOKEN_ENV = "SPOTIFY_REFRESH_TOKEN"
SPOTIFY_TOKEN_EXPIRES_AT_ENV = "SPOTIFY_TOKEN_EXPIRES_AT"


def get_auth_url(client_id: str) -> str:
    """Generate the Spotify authorization URL using out-of-band (OOB) flow (no redirect URI needed)."""
    return (
        f"https://accounts.spotify.com/authorize"
        f"?client_id={client_id}"
        f"&response_type=code"
        f"&redirect_uri=urn:ietf:wg:oauth:2.0:oob"
        f"&scope=user-read-private user-read-email"
        f"&show_dialog=true"
    )


async def exchange_code_for_tokens(client_id: str, client_secret: str, code: str) -> dict:
    """Exchange authorization code for access and refresh tokens using OOB flow."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": "urn:ietf:wg:oauth:2.0:oob",
            },
            auth=(client_id, client_secret),
        )
        response.raise_for_status()
        return response.json()


async def refresh_access_token(client_id: str, client_secret: str, refresh_token: str) -> dict:
    """Refresh the access token using the refresh token."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
            auth=(client_id, client_secret),
        )
        response.raise_for_status()
        return response.json()


def is_token_expired(expires_at_str: str | None) -> bool:
    """Check if the access token is expired."""
    if not expires_at_str:
        return True
    try:
        expires_at = datetime.fromisoformat(expires_at_str)
        return datetime.now() >= expires_at
    except Exception:
        return True


async def get_valid_access_token(client_id: str, client_secret: str) -> str:
    """Get a valid access token, refreshing if necessary."""
    access_token = get_secret(SPOTIFY_ACCESS_TOKEN_ENV)
    refresh_token = get_secret(SPOTIFY_REFRESH_TOKEN_ENV)
    expires_at = get_secret(SPOTIFY_TOKEN_EXPIRES_AT_ENV)

    # If we have a valid access token, return it
    if access_token and not is_token_expired(expires_at):
        return access_token

    # If we have a refresh token, use it to get a new access token
    if refresh_token:
        log.info("Refreshing Spotify access token")
        tokens = await refresh_access_token(client_id, client_secret, refresh_token)
        new_access_token = tokens.get("access_token")
        new_refresh_token = tokens.get("refresh_token", refresh_token)
        expires_in = tokens.get("expires_in", 3600)

        # Store the new tokens
        set_secret(SPOTIFY_ACCESS_TOKEN_ENV, new_access_token)
        set_secret(SPOTIFY_REFRESH_TOKEN_ENV, new_refresh_token)
        expires_at = datetime.now().timestamp() + expires_in - 300  # 5 min buffer
        set_secret(SPOTIFY_TOKEN_EXPIRES_AT_ENV, str(expires_at))

        return new_access_token

    # No valid token and no refresh token - user needs to authorize
    raise RuntimeError("Spotify access token is missing or expired. Run 'podcast-agent spotify-auth' to authorize.")


async def collect_spotify_releases(cfg: Config, client: httpx.AsyncClient) -> list[SpotifyRelease]:
    """Collect new releases from Spotify using OAuth 2.0."""
    client_id = get_secret(SPOTIFY_CLIENT_ID_ENV)
    client_secret = get_secret(SPOTIFY_CLIENT_SECRET_ENV)

    if not client_id or not client_secret:
        log.warning("Spotify credentials not set (%s, %s): skipping Spotify releases", SPOTIFY_CLIENT_ID_ENV, SPOTIFY_CLIENT_SECRET_ENV)
        return []

    try:
        # Get a valid access token (refresh if needed)
        access_token = await get_valid_access_token(client_id, client_secret)

        # Get new releases
        headers = {"Authorization": f"Bearer {access_token}"}
        releases_response = await client.get(
            "https://api.spotify.com/v1/browse/new-releases",
            headers=headers,
            params={"limit": 10},
        )
        releases_response.raise_for_status()
        data = releases_response.json()

        releases: list[SpotifyRelease] = []
        for item in data.get("albums", {}).get("items", []):
            album = item
            artists = ", ".join([a["name"] for a in album.get("artists", [])])
            releases.append(SpotifyRelease(
                title=album.get("name", ""),
                artist=artists,
                album_type=album.get("album_type", "album"),
                release_date=album.get("release_date", ""),
                link=album.get("external_urls", {}).get("spotify"),
            ))

        log.info("Found %d new Spotify releases", len(releases))
        return releases

    except RuntimeError as e:
        log.warning("Spotify authorization error: %r", e)
        return []
    except Exception as e:
        log.warning("Failed to collect Spotify releases: %r", e)
        return []
