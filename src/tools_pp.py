import pandas as pd
from pathlib import Path
from typing import Dict, Optional

from .utils import normalize_player_name, coerce_float

def fetch_prizepicks_lines_csv(
    csv_path: str = "data/prizepicks_lines.csv",
    market: str = "points",
    aliases: Optional[Dict[str, str]] = None,
) -> pd.DataFrame:
    """
    Reads PrizePicks lines from a CSV.
    Required columns: player, market, pp_line
    Returns: player, player_norm, market, pp_line
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"PrizePicks CSV not found at: {csv_path}")

    df = pd.read_csv(path)
    needed = {"player", "market", "pp_line"}
    missing = needed - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns in {csv_path}: {missing}")

    df["market"] = df["market"].astype(str).str.lower().str.strip()
    df = df[df["market"] == market].copy()

    df["player"] = df["player"].astype(str).str.strip()
    df["player_norm"] = df["player"].apply(lambda x: normalize_player_name(x, aliases=aliases))
    df["pp_line"] = df["pp_line"].apply(coerce_float)

    df = df.dropna(subset=["player_norm", "pp_line"])
    return df[["player", "player_norm", "market", "pp_line"]].reset_index(drop=True)
