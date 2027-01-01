"""Memory of the last few episodes, so recommendations are not repeated and each script is worded differently."""
import json
from datetime import date, timedelta

from ..config import Config

INSTRUCTION = {
    "fr": (
        "HISTORIQUE des derniers épisodes (du plus récent au plus ancien). Cet épisode doit sembler unique : n'en reprends ni les formules "
        "d'ouverture et de conclusion, ni les transitions, ni les tournures, ni le fil conducteur ; varie le vocabulaire et la construction des phrases. "
        "Ne recommande pas à nouveau une sortie déjà recommandée."
    ),
    "en": (
        "HISTORY of the latest episodes (most recent first). This episode must feel unique: do not reuse their opening and closing formulas, "
        "transitions, phrasing or theme; vary vocabulary and sentence structure. Do not recommend an outing that was already recommended."
    ),
}


def load_history(cfg: Config, today: date, days: int | None = None) -> list[dict]:
    """Past episodes (most recent first) from output_dir/<iso date>/{script.md,data.json}, excluding today."""
    days = cfg.script.history_days if days is None else days
    out = []
    for n in range(1, days + 1):
        d = today - timedelta(days=n)
        folder = cfg.output_dir / d.isoformat()
        script, data = folder / "script.md", folder / "data.json"
        if not script.exists():
            continue
        try:
            outings = json.loads(data.read_text(encoding="utf-8")).get("outings") or [] if data.exists() else []
        except ValueError:
            outings = []
        out.append({
            "date": d.isoformat(),
            "paragraphs": [p.strip() for p in script.read_text(encoding="utf-8").split("\n\n") if p.strip()],
            "titles": [o["title"] for o in outings],
            "picks": [o["pick"] for o in outings if o.get("pick")],
        })
    return out


def seen_titles(history: list[dict]) -> set[str]:
    return {t.lower() for h in history for t in h["titles"]}


def seen_picks(history: list[dict]) -> list[str]:
    return [p for h in history for p in h["picks"]]


def history_block(history: list[dict], language: str = "fr", scrub=None) -> str:
    """Opening, closing and outing paragraphs of each past episode, to be appended to the user prompt."""
    if not history:
        return ""
    parts = [INSTRUCTION.get(language, INSTRUCTION["fr"])]
    for h in history:
        paras = h["paragraphs"]
        keys = [p.split(" :")[0].lower() for p in h["picks"]]
        mid = [p for p in paras[1:-3] if any(k and k in p.lower() for k in keys)]
        chosen = paras[:1] + mid + paras[-3:-1] if len(paras) > 4 else paras
        text = "\n".join(chosen)
        parts.append(f"--- {h['date']} ---\n{scrub(text) if scrub else text}")
    return "\n\n".join(parts)
