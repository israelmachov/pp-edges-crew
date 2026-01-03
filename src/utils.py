import re
import unicodedata
from typing import Dict

DEFAULT_ALIASES: Dict[str, str] = {
    # Add any edge cases you discover
    # "nicolas claxton": "nic claxton",
}

_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}

def normalize_player_name(name: str, aliases: Dict[str, str] | None = None) -> str:
    """
    Normalize player names across sources to improve join rate.
    - lowercase
    - remove punctuation/diacritics
    - strip suffixes like Jr, III
    - collapse whitespace
    - apply aliases mapping (normalized->normalized)
    """
    if not name:
        return ""

    # unicode normalize (e.g., accents)
    s = unicodedata.normalize("NFKD", name)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))

    s = s.lower().strip()

    # Replace punctuation with space
    s = re.sub(r"[^\w\s]", " ", s)

    # Collapse whitespace
    s = re.sub(r"\s+", " ", s).strip()

    # Remove suffix if present
    parts = s.split()
    if parts and parts[-1] in _SUFFIXES:
        parts = parts[:-1]
    s = " ".join(parts)

    # Apply aliases
    amap = DEFAULT_ALIASES.copy()
    if aliases:
        amap.update({normalize_player_name(k): normalize_player_name(v) for k, v in aliases.items()})

    return amap.get(s, s)

def coerce_float(x):
    try:
        if x is None:
            return None
        return float(x)
    except Exception:
        return None
