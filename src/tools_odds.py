import os
import requests
import pandas as pd
from typing import Dict, List, Optional, Tuple

from .utils import normalize_player_name, coerce_float

DEFAULT_BOOKS = ["draftkings", "fanduel"]


def test_bookmakers_for_event_props(
    api_key: Optional[str] = None,
    sport_key: str = "basketball_nba",
    region: str = "us",
    markets: str = "player_points",
    bookmakers: Optional[List[str]] = None,
    timeout: int = 15,
) -> Dict[str, bool]:
    """
    Tests which bookmakers return ANY data for player props on the first upcoming event.
    This is the reliable way to validate books for your plan.
    """
    api_key = api_key or os.getenv("ODDS_API_KEY")
    if not api_key:
        raise ValueError("ODDS_API_KEY not found in env and not provided.")

    if bookmakers is None:
        bookmakers = [
            "draftkings",
            "fanduel",
            "betmgm",
            "caesars",
            "pointsbetus",
            "betrivers",
            "barstool",
            "unibet_us",
            "bet365",
        ]

    # Get upcoming events
    events_url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/events"
    er = requests.get(events_url, params={"apiKey": api_key}, timeout=timeout)
    er.raise_for_status()
    events = er.json()
    if not events:
        return {b: False for b in bookmakers}

    event_id = events[0].get("id")
    if not event_id:
        return {b: False for b in bookmakers}

    results: Dict[str, bool] = {}
    for book in bookmakers:
        odds_url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/events/{event_id}/odds"
        params = {
            "apiKey": api_key,
            "regions": region,
            "markets": markets,
            "bookmakers": book,
        }
        try:
            r = requests.get(odds_url, params=params, timeout=timeout)
            if r.status_code != 200:
                results[book] = False
                continue

            j = r.json()
            results[book] = bool(j.get("bookmakers"))  # True if any bookmakers returned
        except Exception:
            results[book] = False

    return results


def fetch_odds_api_player_points_props(
    api_key: Optional[str] = None,
    sport_key: str = "basketball_nba",
    region: Optional[str] = None,
    markets: str = "player_points",
    odds_format: Optional[str] = None,
    date_format: Optional[str] = None,
    books: Optional[List[str]] = None,
    aliases: Optional[Dict[str, str]] = None,
    timeout: int = 20,
    max_events: int = 20,
) -> pd.DataFrame:
    """
    Fetch NBA player points props using:
      1) /v4/sports/{sport}/events
      2) /v4/sports/{sport}/events/{eventId}/odds?markets=player_points

    Returns columns:
      event_id, commence_time, home_team, away_team,
      player, player_norm, market, book, line,
      over_odds, under_odds
    """

    api_key = api_key or os.getenv("ODDS_API_KEY")
    if not api_key:
        raise ValueError("ODDS_API_KEY not found in env and not provided.")

    region = region or os.getenv("ODDS_API_REGION", "us")
    odds_format = odds_format or os.getenv("ODDS_API_ODDS_FORMAT", "american")
    date_format = date_format or os.getenv("ODDS_API_DATE_FORMAT", "iso")

    books_env = os.getenv("ODDS_API_BOOKS")
    if books is None:
        books = [b.strip() for b in (books_env.split(",") if books_env else DEFAULT_BOOKS)]

    DEBUG = os.getenv("ODDS_DEBUG", "0") == "1"

    # Step 1: Fetch upcoming events
    events_url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/events"
    events_params = {
        "apiKey": api_key,
        "dateFormat": date_format,
    }

    events_resp = requests.get(events_url, params=events_params, timeout=timeout)
    if events_resp.status_code != 200:
        try:
            error_data = events_resp.json()
            error_msg = error_data.get("message", str(error_data))  # best effort
        except Exception:
            error_msg = events_resp.text[:300] if events_resp.text else "No error details"
        raise ValueError(f"Failed to fetch events: status {events_resp.status_code}. Error: {error_msg}")

    events = events_resp.json() or []
    if not events:
        return pd.DataFrame(columns=[
            "event_id", "commence_time", "home_team", "away_team",
            "player", "player_norm", "market", "book", "line",
            "over_odds", "under_odds"
        ])

    rows: List[dict] = []
    all_seen_markets: set = set()

    # Limit events to avoid hammering rate limits
    for event in events[:max_events]:
        event_id = event.get("id")
        if not event_id:
            continue

        odds_url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/events/{event_id}/odds"
        odds_params = {
            "apiKey": api_key,
            "regions": region,
            "markets": markets,
            "oddsFormat": odds_format,
            "dateFormat": date_format,
            "bookmakers": ",".join(books),
        }

        try:
            odds_resp = requests.get(odds_url, params=odds_params, timeout=timeout)
            if odds_resp.status_code != 200:
                if DEBUG:
                    print(f"[DEBUG] event {event_id} status {odds_resp.status_code}: {odds_resp.text[:200]}")
                continue

            event_data = odds_resp.json() or {}

            # Collect seen markets even if parsing yields nothing
            for bm in event_data.get("bookmakers", []) or []:
                for m in bm.get("markets", []) or []:
                    mk = m.get("key")
                    if mk:
                        all_seen_markets.add(mk)

            event_rows, _seen = _extract_player_points_from_event(event_data, aliases=aliases)
            rows.extend(event_rows)

        except Exception as e:
            if DEBUG:
                print(f"[DEBUG] event {event_id} exception: {repr(e)}")
            continue

    # Helpful warning if nothing is found
    if not rows:
        if DEBUG:
            print(f"[DEBUG] No player points rows parsed. Seen markets sample: {sorted(all_seen_markets)[:30]}")
        # Return empty DF with expected schema
        return pd.DataFrame(columns=[
            "event_id", "commence_time", "home_team", "away_team",
            "player", "player_norm", "market", "book", "line",
            "over_odds", "under_odds"
        ])

    df = pd.DataFrame(rows)
    # Standardize
    df["market"] = df["market"].astype(str).str.lower().str.strip()
    df["book"] = df["book"].astype(str).str.lower().str.strip()
    df["line"] = df["line"].apply(coerce_float)
    df["over_odds"] = df["over_odds"].apply(coerce_float)
    df["under_odds"] = df["under_odds"].apply(coerce_float)

    df = df.dropna(subset=["player_norm", "line"])
    return df.reset_index(drop=True)


def _extract_player_points_from_event(
    event: dict,
    aliases: Optional[Dict[str, str]] = None
) -> Tuple[List[dict], set]:
    """
    Parse player points props from a single-event odds response.

    We only accept market keys that look like player points:
      - 'player_points'
      - 'playerpoints'
    (NOT generic 'points')
    """
    event_id = event.get("id")
    commence_time = event.get("commence_time")
    home_team = event.get("home_team")
    away_team = event.get("away_team")

    rows: List[dict] = []
    seen_markets: set = set()

    for bm in event.get("bookmakers", []) or []:
        book = bm.get("key")
        if not book:
            continue

        for m in bm.get("markets", []) or []:
            market_key = m.get("key", "") or ""
            mk = market_key.lower()
            seen_markets.add(market_key)

            # DEBUG: show which markets are being skipped
            if os.getenv("ODDS_DEBUG", "0") == "1":
                if market_key and ("player_points" not in mk) and ("playerpoints" not in mk):
                    print(f"[DEBUG] Skipping market_key='{market_key}' for book='{book}'")

            # Only accept actual player points markets
            if ("player_points" not in mk) and ("playerpoints" not in mk):
                continue

            outcomes = m.get("outcomes", []) or []
            if not outcomes:
                continue

            # bucket by (player_norm, line)
            bucket: Dict[tuple, dict] = {}

            for o in outcomes:
                name = (o.get("name") or "").strip()
                desc = (o.get("description") or "").strip()
                point = o.get("point")
                price = o.get("price")

                side = None
                player = None

                # Pattern A: name=Over/Under, description=Player
                if name.lower() in ("over", "under"):
                    side = name.lower()
                    player = desc

                # Pattern B: description=Over/Under, name=Player
                elif desc.lower() in ("over", "under"):
                    side = desc.lower()
                    player = name

                else:
                    continue

                if not player:
                    continue

                player_norm = normalize_player_name(player, aliases=aliases)
                line = coerce_float(point)
                odds = coerce_float(price)
                if line is None or odds is None:
                    continue

                k = (player_norm, line)
                if k not in bucket:
                    bucket[k] = {
                        "player": player,
                        "player_norm": player_norm,
                        "line": line,
                        "over": None,
                        "under": None,
                    }
                bucket[k][side] = odds

            for (_player_norm, _line), d in bucket.items():
                rows.append({
                    "event_id": event_id,
                    "commence_time": commence_time,
                    "home_team": home_team,
                    "away_team": away_team,
                    "player": d["player"],
                    "player_norm": d["player_norm"],
                    "market": "points",
                    "book": book,
                    "line": d["line"],
                    "over_odds": d["over"],
                    "under_odds": d["under"],
                })

    return rows, seen_markets
