# NBA Player Props Edge Engine – Project Status

## Overview
This project builds a **deterministic, event-safe NBA player props edge engine** that identifies **mispriced point totals** by comparing individual sportsbooks against a **multi-book market consensus**, then validating those signals with **minutes stability** and **defensive matchup context**.

The system is intentionally:
- **LLM-free** in the core logic
- **Event-safe** (no mixing games)
- **Explainable and auditable**
- Designed to later plug into **PrizePicks** as a pricing comparison layer

---

## What We Have Built (Completed)

### 1. Odds Ingestion (Player Points Props)
- Uses **The Odds API** with the correct pattern:
  - `/sports/{sport}/events`
  - `/sports/{sport}/events/{event_id}/odds`
- Robust parsing for player points markets
- Defensive handling of:
  - missing markets
  - sparse book coverage
  - inconsistent market keys
- Debug mode (`ODDS_DEBUG=1`) to surface:
  - available market keys
  - skipped markets
  - bookmaker coverage issues

**Output:**  
Normalized per-event, per-book player points lines with:
- `event_id`
- `player_norm`
- `book`
- `line`

---

### 2. Market Outliers Pipeline (`run_outliers.py`)
**Purpose:** Identify where a sportsbook is *off-market*.

**Key properties:**
- Event-safe consensus (no cross-game mixing)
- Fair line computed per `(event_id, player_norm)`
- Highlights:
  - which book
  - how far off (absolute delta)
- Includes minutes volatility penalty

**Use case:**  
👉 *“Where should I look more closely today?”*

---

### 3. Market Edges Pipeline (`run_edges.py`)
**Purpose:** Produce **actionable edges**, not just signals.

**Core logic:**
- Multi-book consensus (`fair_line`)
- Line delta vs consensus
- Minutes stability filter
- Final scoring system

**Important fixes completed:**
- Event-safe fair lines
- Book coverage enforcement
- Deterministic scoring (no hidden heuristics)

---

### 4. Minutes Stability Layer (NBA.com)
- Uses `nba_api` game logs
- Computes:
  - `minutes_last10_avg`
  - `minutes_last10_std`
- Flags high-variance rotation risk
- Penalizes unstable players in scoring

---

### 5. Matchup Validation Layer (Step #1 Complete)
**Added today**

- Player → team mapping via `CommonPlayerInfo`
- Opponent inference via home/away matching
- Team defensive context (last 15 games):
  - Defensive Rating (worst = bottom-5)
  - Pace (fastest = top-10)
- Matchup scoring added to final edge score

**Debug tooling added:**
- Explicit detection of team-name mismatches
- Alias normalization to align:
  - Odds API team names
  - NBA.com team names

---

### 6. Fully Event-Safe Architecture
Every calculation is now scoped to:

```text
(event_id, player_norm)
````

This prevents:

* Mixing games
* Fair-line drift
* Duplicate/conflicting player rows

This is **non-negotiable** and now locked in.

---

## What the System Produces Today

A ranked edge board with columns such as:

* `event_id`
* `player_norm`
* `book`
* `line`
* `fair_line`
* `line_delta_vs_fair`
* `minutes_risk`
* `opp_bottom5_drtg`
* `opp_top10_pace`
* `market_score`
* `matchup_score`
* `score`

**Interpretation rules:**

* **Negative delta** → Over-friendly
* **Positive delta** → Under-friendly
* **Score ≥ 2** → Investigate
* **Score ≥ 4** → Strong signal

---

## What We Plan to Complete Next

### 1. Collapse to One Row per Player per Game (Next)

Currently, edges are per-book.
We will:

* Keep only the *most off-market book*
* Produce **one decision row per `(event_id, player)`**

This makes the output decision-ready.

---

### 2. PrizePicks Integration

Add PrizePicks lines and compute:

```text
PP Edge = Fair Line − PP Line
```

At this point:

* Market consensus becomes the pricing engine
* PrizePicks becomes just another book to compare against

---

### 3. Advanced Matchup Enhancements (Optional)

* Position/role-based defensive splits
* Foul-rate driven scoring boosts
* Injury-based usage multipliers

---

### 4. Optional Summary Layer

Only after the model is stable:

* Auto-generate “Top 3 Overs / Unders”
* Explanations derived from existing signals
* LLMs used **outside the core logic**

---

## Design Principles (Locked)

* No LLMs in edge detection
* No cross-event aggregation
* No opaque heuristics
* Everything traceable to:
  * market
  * minutes
  * matchup

---

## Current Status

* Data ingestion stable
* Event-safe consensus
* Market + matchup scoring live
* Ready for output refinement and PrizePicks comparison

