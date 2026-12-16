"""Catalog of voices per (language, gender). Override with tts.voice / tts.piper_model in config.yaml."""

AZURE_VOICES = {
    ("fr", "female"): "fr-FR-DeniseNeural",
    ("fr", "male"): "fr-FR-HenriNeural",
    ("en", "female"): "en-US-JennyNeural",
    ("en", "male"): "en-US-GuyNeural",
}

# (HuggingFace path in rhasspy/piper-voices, file stem)
PIPER_VOICES = {
    ("fr", "female"): "fr/fr_FR/siwis/medium/fr_FR-siwis-medium",
    ("fr", "male"): "fr/fr_FR/tom/medium/fr_FR-tom-medium",
    ("en", "female"): "en/en_US/lessac/medium/en_US-lessac-medium",
    ("en", "male"): "en/en_US/ryan/medium/en_US-ryan-medium",
}

AZURE_LOCALE = {"fr": "fr-FR", "en": "en-US"}
PIPER_BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"

# Kyutai Pocket TTS: language model + built-in voice (embedding downloaded on first use).
# Only "estelle" (fr) and "alba" (en) are language-native defaults; the others are the library's catalog voices,
# which the model speaks in the chosen language. Listen and override with tts.pocket_voice if needed.
POCKET_LANGUAGES = {"fr": "french", "en": "english"}
POCKET_VOICES = {
    ("fr", "female"): "estelle",
    ("fr", "male"): "marius",
    ("en", "female"): "alba",
    ("en", "male"): "charles",
}
