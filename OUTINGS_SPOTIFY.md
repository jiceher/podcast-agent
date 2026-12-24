# Outings and Music Releases Features

## Overview

Two optional features have been added to the podcast agent:
1. **Outings**: Weekend outing suggestions (concerts, exhibitions, movies, theater)
2. **Music Releases**: New album releases from iTunes Search API

## Outings Feature

### What it does
Collects outing ideas for the upcoming weekend (Saturday-Sunday) from local event sources.

### Current Status
- **Placeholder implementation**: The collector exists but returns empty results
- **To enable**: Integrate with event APIs (Ticketmaster, Allociné, Spectacles.fr, etc.)

### Configuration (config.yaml)
```yaml
outings:
  enabled: false  # Set to true to enable
  categories: [concert, exhibition, movie, theater]
  max_items: 5
```

### Implementation Guide
To implement this feature, you'll need to:

1. **Get API credentials** from event providers:
   - Ticketmaster: https://developer.ticketmaster.com/
   - Allociné: https://api.allocine.fr/
   - Spectacles.fr: Check their API documentation

2. **Update `src/podcast_agent/collectors/outings.py`**:
   - Add API credentials to config (client_id, client_secret)
   - Implement API calls for each category
   - Filter by date (upcoming weekend)
   - Filter by location (near user's city)

3. **Example implementation** (pseudo-code):
```python
# In outings.py
async def collect_outings(cfg: Config, client: httpx.AsyncClient, city: str) -> list[Outing]:
    # Call Ticketmaster API for concerts
    # Call Allociné API for movies
    # Call local APIs for exhibitions/theater
    # Filter by date (weekend) and location
    return outings
```

## Music Releases Feature (iTunes)

### What it does
Collects new music releases from iTunes Search API (albums, singles, EPs).

### Current Status
- **Implemented**: Uses iTunes Search API
- **No authentication required**: Free, no API keys needed
- **Secure**: Uses HTTPS

### Configuration (config.yaml)
```yaml
itunes:
  enabled: true  # Set to true to enable
  max_releases: 5
```

### How it works
- Searches iTunes for recent albums
- Filters by release date (last 30 days)
- Deduplicates by album name + artist
- Returns top results (configurable)

### Advantages over Spotify
- No OAuth or authentication required
- No redirect URI configuration needed
- No API keys or credentials
- Free and simple to use
- Secure (HTTPS)

### Testing
```bash
uv run podcast-agent collect
```

Check the output:
```bash
cat output/YYYY-MM-DD/data.json | grep -A 10 "spotify"
```

Note: The data is stored under the "spotify" key for compatibility with script prompts.
