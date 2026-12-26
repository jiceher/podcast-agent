"""Look up iTunes preview URLs for tracks and download audio excerpts."""
import logging
import subprocess
import wave
from pathlib import Path

import httpx

log = logging.getLogger("podcast_agent")

# Target audio format matching TTS output: mono, 22050Hz, 64kbps MP3
TARGET_SAMPLE_RATE = 22050
TARGET_CHANNELS = 1
TARGET_BITRATE = 64


async def find_itunes_preview_url(
    client: httpx.AsyncClient,
    title: str,
    artist: str,
) -> str | None:
    """Find an iTunes preview URL for a track by title and artist."""
    try:
        # Use iTunes Search API to find the track
        # iTunes Search API doesn't return preview URLs, so we use Lookup API
        # First, search for the track to get the track ID
        search_response = await client.get(
            "https://itunes.apple.com/search",
            params={
                "term": f"{title} {artist}",
                "media": "music",
                "entity": "song",
                "limit": 5,
                "country": "FR",
            },
        )
        search_response.raise_for_status()
        search_data = search_response.json()

        # Find the best matching track
        best_match = None
        best_score = 0

        for item in search_data.get("results", []):
            item_title = item.get("trackName", "").lower()
            item_artist = item.get("artistName", "").lower()
            search_title = title.lower()
            search_artist = artist.lower()

            # Calculate a simple match score
            score = 0
            if search_title in item_title or item_title in search_title:
                score += 2
            if search_artist in item_artist or item_artist in search_artist:
                score += 2
            if item.get("previewUrl"):
                score += 1

            if score > best_score:
                best_score = score
                best_match = item

        if best_match and best_match.get("previewUrl"):
            log.info("Found iTunes preview for '%s' by '%s': %s", title, artist, best_match["previewUrl"])
            return best_match["previewUrl"]

        log.warning("No iTunes preview found for '%s' by '%s'", title, artist)
        return None

    except Exception as e:
        log.warning("Failed to find iTunes preview: %r", e)
        return None


async def download_preview(
    client: httpx.AsyncClient,
    preview_url: str,
    output_path: Path,
) -> bool:
    """Download an audio preview and convert it to MP3."""
    try:
        response = await client.get(preview_url)
        response.raise_for_status()

        # iTunes previews are typically M4A files, save with correct extension
        temp_path = output_path.with_suffix(".m4a")
        temp_path.write_bytes(response.content)
        log.info("Downloaded preview to %s (%d bytes)", temp_path, len(response.content))

        # Convert to MP3
        if convert_audio_to_mp3(temp_path, output_path):
            # Cleanup temp file
            temp_path.unlink(missing_ok=True)
            return True
        else:
            log.warning("Failed to convert preview to MP3")
            return False

    except Exception as e:
        log.warning("Failed to download preview: %r", e)
        return False


def convert_audio_to_mp3(
    input_path: Path,
    output_path: Path,
    sample_rate: int = TARGET_SAMPLE_RATE,
    channels: int = TARGET_CHANNELS,
    bitrate: int = TARGET_BITRATE,
) -> bool:
    """Convert any audio file (M4A, WAV, etc.) to MP3 using afconvert + lameenc."""
    try:
        # Step 1: Convert to WAV using afconvert (macOS built-in)
        # Handle both M4A and other formats
        wav_path = output_path.with_suffix(".wav")

        # afconvert syntax: afconvert -f WAVE -d LEI16@sample_rate -c channels input output
        cmd = [
            "afconvert",
            "-f", "WAVE",
            "-d", f"LEI16@{sample_rate}",
            "-c", str(channels),
            str(input_path),
            str(wav_path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            log.warning("afconvert failed: %s", result.stderr)
            return False

        # Step 2: Convert WAV to MP3 using lameenc
        with wave.open(str(wav_path), "rb") as wav:
            frames = wav.readframes(wav.getnframes())

        import lameenc
        enc = lameenc.Encoder()
        enc.set_bit_rate(bitrate)
        enc.set_in_sample_rate(sample_rate)
        enc.set_channels(channels)
        enc.set_quality(2)

        mp3_data = enc.encode(frames) + enc.flush()
        output_path.write_bytes(mp3_data)

        # Cleanup WAV file
        wav_path.unlink(missing_ok=True)

        log.info("Converted %s to MP3 (%d bytes)", input_path, len(mp3_data))
        return True

    except Exception as e:
        log.warning("Failed to convert audio to MP3: %r", e)
        return False


def generate_silence_mp3(
    sample_rate: int = TARGET_SAMPLE_RATE,
    duration_seconds: float = 2.0,
    bitrate: int = TARGET_BITRATE,
) -> bytes:
    """Generate a silence MP3 of given duration."""
    import lameenc

    enc = lameenc.Encoder()
    enc.set_bit_rate(bitrate)
    enc.set_in_sample_rate(sample_rate)
    enc.set_channels(TARGET_CHANNELS)
    enc.set_quality(2)

    # Generate silence PCM (16-bit mono)
    num_samples = int(sample_rate * duration_seconds)
    silence_pcm = b'\x00\x00' * num_samples  # 16-bit mono silence

    mp3_data = enc.encode(silence_pcm) + enc.flush()
    return mp3_data


def concatenate_mp3s(mp3_files: list[Path], output_path: Path) -> bool:
    """Concatenate multiple MP3 files by binary concatenation.

    Note: This is a simple concatenation that works for most MP3 players.
    For more robust concatenation with sample rate conversion, ffmpeg would be needed.
    """
    try:
        with open(output_path, "wb") as out:
            for mp3_file in mp3_files:
                if mp3_file.exists():
                    out.write(mp3_file.read_bytes())
                    log.info("Appended %s to output", mp3_file)
        log.info("Concatenated %d MP3 files to %s", len(mp3_files), output_path)
        return True
    except Exception as e:
        log.warning("Failed to concatenate MP3s: %r", e)
        return False


def _decode_pcm(path: Path, sample_rate: int | None = None) -> tuple[bytes, int]:
    """Decode any audio file to 16-bit mono PCM (afconvert); returns (pcm, sample_rate)."""
    wav_path = path.with_suffix(".decoded.wav")
    fmt = f"LEI16@{sample_rate}" if sample_rate else "LEI16"
    cmd = ["afconvert", "-f", "WAVE", "-d", fmt, "-c", "1", str(path), str(wav_path)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"afconvert failed: {r.stderr}")
    try:
        with wave.open(str(wav_path), "rb") as w:
            return w.readframes(w.getnframes()), w.getframerate()
    finally:
        wav_path.unlink(missing_ok=True)


def apply_fades(pcm: bytes, rate: int, fade_in_s: float = 2.0, fade_out_s: float = 2.0) -> bytes:
    """Linear fade in/out on 16-bit mono PCM."""
    from array import array

    a = array("h")
    a.frombytes(pcm)
    n = len(a)
    fi, fo = min(int(rate * fade_in_s), n // 2), min(int(rate * fade_out_s), n // 2)
    for i in range(fi):
        a[i] = int(a[i] * i / fi)
    for i in range(fo):
        a[n - 1 - i] = int(a[n - 1 - i] * i / fo)
    return a.tobytes()


def append_excerpt(voice_mp3: Path, preview: Path, output_path: Path, gap_seconds: float = 1.5, tail_seconds: float = 0.5, fade_seconds: float = 2.0) -> bool:
    """Decode voice + preview to PCM at the voice sample rate and re-encode as ONE mp3.

    Binary MP3 concatenation breaks when sample rates differ (voice 24 kHz vs preview 22.05 kHz): players keep the
    first header, so the excerpt is silent/garbled and the end of the voice is cut."""
    try:
        from ..tts.audio import pcm_to_mp3

        voice, rate = _decode_pcm(voice_mp3)
        music, _ = _decode_pcm(preview, rate)
        music = apply_fades(music, rate, fade_seconds, fade_seconds)
        silence = b"\x00\x00" * int(rate * gap_seconds)
        tail = b"\x00\x00" * int(rate * tail_seconds)
        output_path.write_bytes(pcm_to_mp3(voice + tail + silence + music, rate))
        return True
    except Exception as e:
        log.warning("Failed to append excerpt: %r", e)
        return False
