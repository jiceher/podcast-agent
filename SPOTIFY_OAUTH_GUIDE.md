# Spotify OAuth 2.0 Setup Guide

## Overview
Spotify's Browse API requires OAuth 2.0 user authorization. This guide walks you through setting it up using the **out-of-band (OOB) method**, which is secure and doesn't require redirect URIs.

## Quick Setup

### 1. Get Spotify Developer Credentials
1. Go to https://developer.spotify.com/dashboard/
2. Log in with your Spotify account
3. Click "Create App"
4. Fill in:
   - App name: e.g., "podcast-agent"
   - App description: e.g., "Personal podcast agent"
5. Click "Save"
6. Copy the **Client ID** and **Client Secret**

**No redirect URI needed!** The OOB method uses `urn:ietf:wg:oauth:2.0:oob` which is built into OAuth 2.0.

### 2. Add Credentials to .env
```bash
SPOTIFY_CLIENT_ID=your_client_id_here
SPOTIFY_CLIENT_SECRET=your_client_secret_here
```

### 3. Authorize the App
```bash
uv run podcast-agent spotify-auth
```

This will:
- Open Spotify's authorization page in your browser
- Display instructions

Then:
1. Log in to Spotify if prompted
2. Click 'Authorize' to grant permission
3. Spotify will display an authorization code on the page
4. Copy that code and run:
   ```bash
   uv run podcast-agent spotify-auth --code YOUR_CODE
   ```

This will:
- Exchange the code for access/refresh tokens
- Store tokens securely in the macOS Keychain

### 4. Test
```bash
uv run podcast-agent collect
```

Check the output for Spotify releases:
```bash
cat output/YYYY-MM-DD/data.json | grep -A 10 "spotify"
```

## Commands

### `spotify-auth`
Authorize the app with Spotify using the OOB method. Opens a browser, displays code, prompts for input.

### `spotify-deauth`
Remove stored Spotify tokens from the keychain. Use this to revoke authorization.

### `secret-check`
Check which secrets are set (includes Spotify tokens).

## How It Works

1. **Authorization Flow (OOB Method)**:
   - User runs `spotify-auth`
   - Browser opens to Spotify's authorization page
   - User logs in and grants permission
   - Spotify displays an authorization code on the page (no redirect)
   - User copies the code and pastes it in the terminal
   - System exchanges the code for access/refresh tokens
   - Tokens are stored in the OS keychain

2. **Token Management**:
   - Access tokens expire after 1 hour
   - Refresh tokens are long-lived
   - The system automatically refreshes access tokens when they expire
   - A 5-minute buffer ensures tokens are always valid

3. **Security**:
   - Uses the official OAuth 2.0 out-of-band flow (RFC 7636)
   - No redirect URI needed (eliminates security concerns)
   - Tokens are stored in the OS keychain (encrypted)
   - Tokens never appear in config files or logs
   - Client secret is stored in `.env` or keychain

## Troubleshooting

### "Spotify credentials not set"
Make sure `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` are set in `.env`.

### "Invalid authorization code"
Make sure you copied the entire code from the Spotify page. Try authorizing again.

### "Spotify access token is missing or expired"
Run `uv run podcast-agent spotify-auth` to authorize again.

### Token keeps expiring
The system should auto-refresh tokens. If it fails, run `spotify-deauth` then `spotify-auth` again.

## Security Notes

- The OOB method is a secure, standardized OAuth 2.0 flow (RFC 7636)
- No web server or redirect URI needed
- Tokens are stored in the OS keychain, which is encrypted
- Never share your Client Secret
- You can revoke access at any time from your Spotify account settings
