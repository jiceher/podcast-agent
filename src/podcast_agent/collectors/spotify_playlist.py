"""Collect playlist items from Spotify and select random tracks for podcast."""
import base64
import hashlib
import logging
import random
import secrets
from datetime import datetime
from urllib.parse import urlencode

import httpx

from ..config import Config
from ..models import SpotifyRelease
from ..secrets import get_secret, set_secret

log = logging.getLogger("podcast_agent")


SPOTIFY_CLIENT_ID_ENV = "SPOTIFY_CLIENT_ID"
SPOTIFY_CLIENT_SECRET_ENV = "SPOTIFY_CLIENT_SECRET"
SPOTIFY_ACCESS_TOKEN_ENV = "SPOTIFY_ACCESS_TOKEN"
SPOTIFY_REFRESH_TOKEN_ENV = "SPOTIFY_REFRESH_TOKEN"
SPOTIFY_TOKEN_EXPIRES_AT_ENV = "SPOTIFY_TOKEN_EXPIRES_AT"

# User's playlist ID for music releases
PLAYLIST_ID = "5oXFlMFTmq3LvXXQCrpMB6"

# PKCE redirect URI (must be added to Spotify Developer Dashboard)
REDIRECT_URI = "http://127.0.0.1:8080/callback"


def generate_pkce() -> tuple[str, str]:
    """Generate PKCE code verifier and challenge."""
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = base64.urlsafe_b64encode(
        hashlib.sha256(code_verifier.encode()).digest()
    ).rstrip(b"=").decode()
    return code_verifier, code_challenge


def get_auth_url(client_id: str, code_challenge: str) -> str:
    """Generate the Spotify authorization URL using PKCE flow."""
    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": "user-read-private user-read-email user-read-playback-state user-modify-playback-state",
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "show_dialog": "true",
    }
    return f"https://accounts.spotify.com/authorize?{urlencode(params)}"


async def exchange_code_for_tokens(client_id: str, client_secret: str, code: str, code_verifier: str) -> dict:
    """Exchange authorization code for access and refresh tokens using PKCE flow."""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT_URI,
                "client_id": client_id,
                "code_verifier": code_verifier,
            },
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


async def collect_spotify_playlist_tracks(cfg: Config, client: httpx.AsyncClient) -> list[SpotifyRelease]:
    """Collect tracks from the user's Spotify playlist."""
    client_id = get_secret(SPOTIFY_CLIENT_ID_ENV)
    client_secret = get_secret(SPOTIFY_CLIENT_SECRET_ENV)

    if not client_id or not client_secret:
        log.warning("Spotify credentials not set (%s, %s): skipping Spotify playlist", SPOTIFY_CLIENT_ID_ENV, SPOTIFY_CLIENT_SECRET_ENV)
        return []

    try:
        # Get a valid access token (refresh if needed)
        access_token = await get_valid_access_token(client_id, client_secret)

        # Get playlist items
        headers = {"Authorization": f"Bearer {access_token}"}
        response = await client.get(
            f"https://api.spotify.com/v1/playlists/{PLAYLIST_ID}/items",
            headers=headers,
            params={"limit": 50},
        )
        response.raise_for_status()
        data = response.json()

        releases: list[SpotifyRelease] = []
        for item in data.get("items", []):
            # New Spotify API structure: track is under 'item' key
            track = item.get("item", {}) or item.get("track", {})
            if not track or track.get("type") != "track":
                continue

            artists = ", ".join([a["name"] for a in track.get("artists", [])])
            releases.append(SpotifyRelease(
                title=track.get("name", ""),
                artist=artists,
                album_type="track",
                release_date="",  # Playlist items don't include release date
                link=track.get("external_urls", {}).get("spotify"),
            ))

        log.info("Found %d tracks in Spotify playlist", len(releases))
        return releases

    except RuntimeError as e:
        log.warning("Spotify authorization error: %r", e)
        return []
    except Exception as e:
        log.warning("Failed to collect Spotify playlist tracks: %r", e)
        return []


def select_random_track(tracks: list[SpotifyRelease] | list[dict]) -> SpotifyRelease | dict | None:
    """Select a random track from the playlist."""
    if not tracks:
        return None
    track = random.choice(tracks)
    # If it's a dict, convert to SpotifyRelease
    if isinstance(track, dict):
        return SpotifyRelease(**track)
    return track
