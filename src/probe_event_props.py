import os
import json
import requests

def main():
    api_key = os.getenv("ODDS_API_KEY")
    if not api_key:
        raise ValueError("Set ODDS_API_KEY in your environment or .env file.")

    sport = "basketball_nba"

    # 1) fetch upcoming events
    events_url = f"https://api.the-odds-api.com/v4/sports/{sport}/events"
    er = requests.get(events_url, params={"apiKey": api_key}, timeout=20)
    print("events status:", er.status_code)
    er.raise_for_status()
    events = er.json()

    if not events:
        print("No upcoming events found.")
        return

    eid = events[0]["id"]
    print("first event id:", eid)

    # 2) fetch props for first event (no bookmakers filter first)
    odds_url = f"https://api.the-odds-api.com/v4/sports/{sport}/events/{eid}/odds"
    params = {
        "apiKey": api_key,
        "regions": "us",
        "markets": "player_points",
        "oddsFormat": "american",
        "dateFormat": "iso",
    }
    r = requests.get(odds_url, params=params, timeout=20)
    print("event odds status:", r.status_code)

    try:
        j = r.json()
    except Exception:
        print(r.text[:2000])
        return

    # Print a small slice
    print(json.dumps(j, indent=2)[:2000])

    # Summarize what we got
    books = [b.get("key") for b in (j.get("bookmakers") or []) if b.get("key")]
    markets = set()
    for bm in j.get("bookmakers") or []:
        for m in bm.get("markets") or []:
            if m.get("key"):
                markets.add(m["key"])

    print("\nSummary:")
    print("bookmakers returned:", books[:20])
    print("markets returned:", sorted(list(markets))[:40])
    print("num bookmakers:", len(books))
    print("num markets:", len(markets))

if __name__ == "__main__":
    main()
