"""French number spelling: every digit sequence is turned into words before it reaches a TTS engine."""

_SMALL = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze",
          "treize", "quatorze", "quinze", "seize"]
_TENS = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _below_100(n: int, final: bool) -> str:
    if n < 17:
        return _SMALL[n]
    if n < 20:
        return "dix-" + _SMALL[n - 10]
    t, u = divmod(n, 10)
    if t in _TENS:
        if u == 0:
            return _TENS[t]
        return f"{_TENS[t]} et un" if u == 1 else f"{_TENS[t]}-{_SMALL[u]}"
    if t == 7:
        return "soixante et onze" if u == 1 else "soixante-" + _below_100(10 + u, final)
    if t == 8:
        if u == 0:
            return "quatre-vingts" if final else "quatre-vingt"
        return f"quatre-vingt-{_SMALL[u]}"
    return "quatre-vingt-" + _below_100(10 + u, final)


def _below_1000(n: int, final: bool) -> str:
    h, r = divmod(n, 100)
    parts = []
    if h:
        parts.append("cent" if h == 1 else f"{_SMALL[h]} cent" + ("s" if r == 0 and final else ""))
    if r:
        parts.append(_below_100(r, final))
    return " ".join(parts)


def int_to_fr(n: int) -> str:
    """0 -> zéro, 80 -> quatre-vingts, 81 -> quatre-vingt-un, 2026 -> deux mille vingt-six. Up to 999 999 999 999."""
    if n == 0:
        return "zéro"
    if n < 0:
        return "moins " + int_to_fr(-n)
    if n >= 10**12:
        return " ".join(_SMALL[int(d)] for d in str(n))
    b, rest = divmod(n, 10**9)
    m, rest = divmod(rest, 10**6)
    k, u = divmod(rest, 1000)
    out = []
    if b:
        out.append(f"{_below_1000(b, True)} milliard{'s' if b > 1 else ''}")
    if m:
        out.append(f"{_below_1000(m, True)} million{'s' if m > 1 else ''}")
    if k:
        out.append("mille" if k == 1 else f"{_below_1000(k, False)} mille")
    if u:
        out.append(_below_1000(u, True))
    return " ".join(out)


def ordinal_fr(n: int) -> str:
    """1 -> premier, 2 -> deuxième, 5 -> cinquième, 21 -> vingt et unième, 80 -> quatre-vingtième."""
    if n == 1:
        return "premier"
    w = int_to_fr(n)
    if w.endswith("cinq"):
        return w + "uième"
    if w.endswith("neuf"):
        return w[:-1] + "vième"
    if w.endswith("trois"):
        return w + "ième"
    if w.endswith(("e", "s")):
        return w[:-1] + "ième"
    return w + "ième"


def decimal_to_fr(int_part: str, frac: str) -> str:
    """'10', '5' -> 'dix virgule cinq'; '0', '05' -> 'zéro virgule zéro cinq'."""
    zeros = len(frac) - len(frac.lstrip("0"))
    tail = int_to_fr(int(frac)) if frac.strip("0") else ""
    return f"{int_to_fr(int(int_part))} virgule " + " ".join(["zéro"] * zeros + ([tail] if tail else []))


def postal_code_fr(code: str) -> str:
    """75012 -> soixante-quinze zéro douze; 92100 -> quatre-vingt-douze cent; 13000 -> treize mille."""
    head, tail = int(code[:2]), code[2:]
    if tail == "000":
        return f"{int_to_fr(head)} mille"
    zeros = len(tail) - len(tail.lstrip("0"))
    return f"{int_to_fr(head)} " + " ".join(["zéro"] * zeros + [int_to_fr(int(tail))])
