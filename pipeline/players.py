"""Compute player-level stats and per-season MVPs from box scores.

Inputs: data/seasons/<year>.json (only years with box_scores → 2019+).
Output: data/players.json with:
  - regular_season_records: player-season totals, bench points, and starter averages
  - all_time_top_by_position: regular-season single-week performances per position
  - playoff_records: winners-bracket starter scores and playoff totals
  - season_top_by_position: top performances per season per position
  - winning_team_appearances: players most often on winning weekly rosters
  - mvps_by_season: regular-season + playoff MVP per season with methodology
"""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from .matchups import scored, regular_game, playoff_game
from .config import YEARS, DATA_DIR, SEASONS_DIR, EXCLUDED_RECORD_YEARS

# Slot codes that mean "this player was in the starting lineup" for the week.
# Anything else (BE, IR) is bench / not contributing to the team's box score.
BENCH_SLOTS = {"BE", "IR"}

# Standard positions we surface in leaderboards. Anything else is grouped as
# OTHER (rare — DL/LB/etc. from defensive leagues, occasional 'HC' coaches).
POSITION_ORDER = ["QB", "RB", "WR", "TE", "K", "D/ST"]


def _started(slot: str | None) -> bool:
    if not slot:
        return False
    return slot not in BENCH_SLOTS


def _load_seasons():
    out = []
    for y in YEARS:
        p = SEASONS_DIR / f"{y}.json"
        if not p.exists():
            continue
        out.append(json.loads(p.read_text()))
    return out


def _matchup_winners_for_season(season: dict) -> dict[tuple[int, int], dict]:
    """Return {(week, team_id): {won: bool, opp_team_id, team_score, is_playoff}}.

    Lets us look up "did this team win this week and was it a playoff game".
    """
    out: dict[tuple[int, int], dict] = {}
    for m in season.get("matchups", []):
        if not scored(m) or not (regular_game(season, m) or playoff_game(season, m)):
            continue
        hs, as_ = m["home_score"], m["away_score"]
        hid, aid = m["home_team_id"], m["away_team_id"]
        wk = m["week"]
        is_playoff = playoff_game(season, m)
        out[(wk, hid)] = {
            "won": hs > as_,
            "tied": hs == as_,
            "opp_team_id": aid,
            "team_score": hs,
            "is_playoff": is_playoff,
        }
        out[(wk, aid)] = {
            "won": as_ > hs,
            "tied": hs == as_,
            "opp_team_id": hid,
            "team_score": as_,
            "is_playoff": is_playoff,
        }
    return out


def _team_lookup(season: dict) -> dict[int, dict]:
    return {t["team_id"]: t for t in season["teams"]}


def _team_meta(team: dict | None) -> dict:
    if not team:
        return {"team_id": None, "team_name": None, "owner_ids": [], "owner_names": []}
    return {
        "team_id": team["team_id"],
        "team_name": team["name"],
        "owner_ids": list(team.get("owner_ids", [])),
        "owner_names": list(team.get("owner_names", [])),
    }


def _enrich_perf(row: dict, season: dict, week: int, winners: dict) -> dict:
    teams = _team_lookup(season)
    t = teams.get(row.get("team_id"))
    info = _team_meta(t)
    res = winners.get((week, row.get("team_id"))) or {}
    return {
        "year": season["year"],
        "week": week,
        "player_id": row.get("player_id"),
        "player_name": row.get("player_name"),
        "position": row.get("position"),
        "slot_position": row.get("slot_position"),
        "pro_team": row.get("pro_team"),
        "points": float(row.get("points") or 0),
        "started": _started(row.get("slot_position")),
        "team_id": info["team_id"],
        "team_name": info["team_name"],
        "owner_ids": info["owner_ids"],
        "owner_names": info["owner_names"],
        "team_won": res.get("won"),
        "is_playoff": res.get("is_playoff", False),
    }


def _performances(season: dict, winners: dict) -> list[dict]:
    """One eligible lineup per player-week. Prefer a start over a duplicate bench row."""
    unique = {}
    for week_key, rows in (season.get("box_scores") or {}).items():
        week = int(week_key)
        for row in rows:
            if (week, row.get("team_id")) not in winners:
                continue
            if not row.get("player_id") or not row.get("slot_position") or row["slot_position"] == "IR":
                continue
            perf = _enrich_perf(row, season, week, winners)
            key = (week, perf["player_id"])
            if key not in unique or perf["started"]:
                unique[key] = perf
    return list(unique.values())


def _season_totals(performances: list[dict]) -> list[dict]:
    """Combine team changes within a season, keeping lineup roles distinct."""
    grouped = {}
    for perf in performances:
        rec = grouped.setdefault((perf["year"], perf["player_id"]), {
            "year": perf["year"], "player_id": perf["player_id"],
            "player_name": perf["player_name"], "position": perf["position"],
            "total_points": 0.0, "starting_points": 0.0, "bench_points": 0.0,
            "games_rostered": 0, "games_started": 0, "games_benched": 0,
            "fantasy_teams": [],
        })
        if perf["is_playoff"]:
            rec["last_week"] = max(rec.get("last_week", 0), perf["week"])
        rec["total_points"] += perf["points"]
        rec["games_rostered"] += 1
        bucket = "starting_points" if perf["started"] else "bench_points"
        games = "games_started" if perf["started"] else "games_benched"
        rec[bucket] += perf["points"]
        rec[games] += 1
        if all(t["team_id"] != perf["team_id"] for t in rec["fantasy_teams"]):
            rec["fantasy_teams"].append({k: perf[k] for k in ("team_id", "team_name", "owner_ids", "owner_names")})
    for rec in grouped.values():
        rec["ppg_started"] = round(rec["starting_points"] / rec["games_started"], 2) if rec["games_started"] else 0
        for key in ("total_points", "starting_points", "bench_points"):
            rec[key] = round(rec[key], 2)
    return list(grouped.values())


def rank(rows, metric, descending=True, limit=15):
    return sorted(rows, key=lambda r: (
        -r[metric] if descending else r[metric], -r["year"], r["player_id"]
    ))[:limit]


def regular_season_records(seasons: list[dict]) -> dict:
    return _regular_boards([
        p for season in seasons if season["year"] not in EXCLUDED_RECORD_YEARS
        for p in _performances(season, _matchup_winners_for_season(season))
        if not p["is_playoff"]
    ])


def _regular_boards(performances: list[dict]) -> dict:
    totals = _season_totals(performances)
    qualified = [r for r in totals if r["games_started"] >= 6]
    return {
        "top_by_position": {
            pos: rank([r for r in totals if r["position"] == pos], "total_points")
            for pos in POSITION_ORDER
        },
        "most_bench_points": rank([r for r in totals if r["games_benched"]], "bench_points"),
        "lowest_starting_points": rank(qualified, "starting_points", False),
        "best_starter_ppg": rank(qualified, "ppg_started"),
        "worst_starter_ppg": rank(qualified, "ppg_started", False),
        "minimum_starts": 6,
    }


def _by_position(rows: list[dict], metric: str, limit: int = 15) -> dict:
    groups = defaultdict(list)
    for row in rows:
        pos = row["position"]
        groups[pos if pos in POSITION_ORDER else "OTHER"].append(row)
    return {pos: rank(groups[pos], metric, limit=limit) for pos in [*POSITION_ORDER, "OTHER"] if groups[pos]}


def _playoff_boards(starts: list[dict]) -> dict:
    totals = _season_totals(starts)
    return {
        "single_game": rank(starts, "points"),
        "single_game_by_position": _by_position(starts, "points"),
        "totals": rank(totals, "starting_points"),
        "totals_by_position": _by_position(totals, "starting_points"),
    }


def compute() -> dict[str, Any]:
    seasons = _load_seasons()

    regular_roster = []
    playoff_starts = []
    team_week_scores = {}
    for s in seasons:
        if s["year"] in EXCLUDED_RECORD_YEARS or not s.get("box_scores"):
            continue
        winners = _matchup_winners_for_season(s)
        for (week, team_id), result in winners.items():
            team_week_scores[(s["year"], week, team_id)] = result["team_score"]
        for perf in _performances(s, winners):
            if not perf["is_playoff"]:
                regular_roster.append(perf)
            elif perf["started"]:
                playoff_starts.append(perf)
    regular_starts = [p for p in regular_roster if p["started"]]

    # Fun-record leaderboards that work as recurring weekly editorial hooks.
    opening_week_top = sorted(
        [p for p in regular_starts if p["week"] == 1],
        key=lambda x: x["points"],
        reverse=True,
    )[:20]
    biggest_bench_scores = sorted(
        [p for p in regular_roster if p["slot_position"] == "BE" and p["points"] > 0],
        key=lambda x: x["points"],
        reverse=True,
    )[:20]
    carry_jobs = []
    for p in regular_starts:
        team_score = team_week_scores.get((p["year"], p["week"], p["team_id"]))
        if not team_score or team_score <= 0 or p["points"] <= 0:
            continue
        carry_jobs.append({
            **p,
            "team_score": team_score,
            "team_share": round(p["points"] / team_score, 4),
        })
    biggest_carry_jobs = sorted(
        carry_jobs,
        key=lambda x: (x["team_share"], x["points"]),
        reverse=True,
    )[:20]

    all_time_top_by_position = _by_position(regular_starts, "points")
    season_top_by_position = {
        str(s["year"]): _by_position([p for p in regular_starts if p["year"] == s["year"]], "points", 5)
        for s in seasons if s.get("box_scores") and s["year"] not in EXCLUDED_RECORD_YEARS
    }

    # ─── Most frequently on winning teams ─────────────────────────────────
    # Career wins include regular-season and winners-bracket starts.
    player_agg: dict[int, dict] = {}
    for p in regular_starts + playoff_starts:
        pid = p["player_id"]
        if pid is None:
            continue
        rec = player_agg.setdefault(
            pid,
            {
                "player_id": pid,
                "player_name": p["player_name"],
                "position": p["position"],
                "weeks_rostered": 0,
                "weeks_started": 0,
                "wins_when_rostered": 0,
                "wins_when_started": 0,
                "total_points": 0.0,
                "seasons": set(),
                "teams_appeared_on": set(),  # (year, team_id, team_name)
                "last_year": p["year"],
            },
        )
        rec["weeks_rostered"] += 1
        rec["seasons"].add(p["year"])
        if p["team_id"] and p["team_name"]:
            rec["teams_appeared_on"].add((p["year"], p["team_id"], p["team_name"]))
        if p["year"] > rec["last_year"]:
            rec["last_year"] = p["year"]
        if p["team_won"]:
            rec["wins_when_rostered"] += 1
        if p["started"]:
            rec["weeks_started"] += 1
            rec["total_points"] += p["points"]
            if p["team_won"]:
                rec["wins_when_started"] += 1
    winning_team_appearances = []
    for rec in player_agg.values():
        if rec["weeks_started"] < 5:  # filter out tiny samples
            continue
        winning_team_appearances.append(
            {
                "player_id": rec["player_id"],
                "player_name": rec["player_name"],
                "position": rec["position"],
                "weeks_started": rec["weeks_started"],
                "wins_when_started": rec["wins_when_started"],
                "win_rate_when_started": round(
                    rec["wins_when_started"] / rec["weeks_started"], 4
                ),
                "total_starting_points": round(rec["total_points"], 2),
                "ppg_started": round(
                    rec["total_points"] / rec["weeks_started"], 2
                ),
                "seasons_count": len(rec["seasons"]),
                "last_year": rec["last_year"],
            }
        )
    winning_team_appearances.sort(
        key=lambda x: (-x["wins_when_started"], -x["win_rate_when_started"])
    )
    winning_team_appearances = winning_team_appearances[:50]

    # ─── MVP per season ───────────────────────────────────────────────────
    mvps_by_season: dict[str, dict] = {}
    for s in seasons:
        if s["year"] in EXCLUDED_RECORD_YEARS:
            continue
        bx = s.get("box_scores") or {}
        if not bx:
            continue
        year = s["year"]
        year_perfs = [p for p in regular_starts if p["year"] == year]
        teams = _team_lookup(s)

        reg_team_wins = defaultdict(lambda: {"wins": 0, "games": 0})
        for (_, tid), result in _matchup_winners_for_season(s).items():
            if not result["is_playoff"]:
                reg_team_wins[tid]["games"] += 1
                reg_team_wins[tid]["wins"] += int(result["won"])

        # Precompute team-week starting totals so winning_share is O(1) per row.
        team_week_total: dict[tuple[int, int], float] = defaultdict(float)
        for q in year_perfs:
            if q["team_id"] is None:
                continue
            team_week_total[(q["team_id"], q["week"])] += q["points"]

        # Regular season MVP candidates: aggregate by player_id over reg games only.
        reg_agg: dict[int, dict] = {}
        for p in year_perfs:
            pid = p["player_id"]
            if pid is None:
                continue
            rec = reg_agg.setdefault(
                pid,
                {
                    "player_id": pid,
                    "player_name": p["player_name"],
                    "position": p["position"],
                    "team_id": p["team_id"],
                    "team_name": p["team_name"],
                    "owner_ids": p["owner_ids"],
                    "owner_names": p["owner_names"],
                    "starting_points": 0.0,
                    "games_started": 0,
                    "team_wins_when_started": 0,
                    "team_winning_share_sum": 0.0,
                },
            )
            rec["starting_points"] += p["points"]
            rec["games_started"] += 1
            if p["team_won"]:
                rec["team_wins_when_started"] += 1
            total = team_week_total.get((p["team_id"], p["week"]), 0)
            if total > 0:
                rec["team_winning_share_sum"] += p["points"] / total

        # Compose MVP score: weighted sum balancing volume + value-on-winners.
        # mvp_score = starting_points * (1 + 0.5 * team_win_rate) + 30 * winning_share_sum
        # Justification:
        #   - starting_points = the floor: you can't be MVP without scoring.
        #   - team_win_rate boost: scoring matters more if your scoring helped a winning roster.
        #   - winning_share_sum (× 30 weight, ~one full game): rewards being the
        #     biggest single contributor each week, not just having a high ceiling.
        reg_candidates = []
        for rec in reg_agg.values():
            if rec["games_started"] < 6:  # need at least a half-season to qualify
                continue
            team_id = rec["team_id"]
            team_stats = reg_team_wins.get(team_id, {"wins": 0, "games": 0})
            team_win_rate = (
                team_stats["wins"] / team_stats["games"] if team_stats["games"] else 0
            )
            ppg = rec["starting_points"] / rec["games_started"] if rec["games_started"] else 0
            mvp_score = (
                rec["starting_points"] * (1 + 0.5 * team_win_rate)
                + 30 * rec["team_winning_share_sum"]
            )
            reg_candidates.append(
                {
                    **rec,
                    "starting_points": round(rec["starting_points"], 2),
                    "ppg_started": round(ppg, 2),
                    "team_wins": team_stats["wins"],
                    "team_games": team_stats["games"],
                    "team_win_rate": round(team_win_rate, 4),
                    "team_winning_share_sum": round(rec["team_winning_share_sum"], 4),
                    "mvp_score": round(mvp_score, 2),
                }
            )
        reg_candidates.sort(key=lambda x: x["mvp_score"], reverse=True)

        # Playoff MVP — restrict to playoff weeks AND to the championship team.
        champ_team_id = None
        for t in s["teams"]:
            if t.get("final_standing") == 1:
                champ_team_id = t["team_id"]
                break
        playoff_mvp = None
        playoff_runners = []
        if champ_team_id is not None:
            playoff_agg: dict[int, dict] = {}
            for p in playoff_starts:
                if p["year"] != year or p["team_id"] != champ_team_id:
                    continue
                pid = p["player_id"]
                if pid is None:
                    continue
                rec = playoff_agg.setdefault(
                    pid,
                    {
                        "player_id": pid,
                        "player_name": p["player_name"],
                        "position": p["position"],
                        "team_id": p["team_id"],
                        "team_name": p["team_name"],
                        "owner_ids": p["owner_ids"],
                        "owner_names": p["owner_names"],
                        "starting_points": 0.0,
                        "games_started": 0,
                    },
                )
                rec["starting_points"] += p["points"]
                rec["games_started"] += 1
            # Compute best/worst single-week points per player during the playoff run
            best_week: dict[int, float] = defaultdict(lambda: float("-inf"))
            for p in playoff_starts:
                if p["year"] != year or p["team_id"] != champ_team_id:
                    continue
                if p["player_id"] in playoff_agg:
                    if p["points"] > best_week[p["player_id"]]:
                        best_week[p["player_id"]] = p["points"]

            playoff_list = sorted(
                [
                    {
                        **rec,
                        "starting_points": round(rec["starting_points"], 2),
                        "best_week_points": round(best_week[rec["player_id"]], 2) if rec["player_id"] in best_week else None,
                    }
                    for rec in playoff_agg.values()
                ],
                key=lambda x: x["starting_points"],
                reverse=True,
            )
            if playoff_list:
                playoff_mvp = playoff_list[0]
                playoff_runners = playoff_list[1:5]

        mvps_by_season[str(year)] = {
            "regular_season": {
                "mvp": reg_candidates[0] if reg_candidates else None,
                "runners_up": reg_candidates[1:5],
            },
            "playoff": {
                "mvp": playoff_mvp,
                "runners_up": playoff_runners,
                "champion_team_id": champ_team_id,
                "champion_team_name": teams.get(champ_team_id, {}).get("name") if champ_team_id else None,
            },
        }

    methodology = {
        "regular_season_mvp": (
            "MVP score = (total starting points across regular season) × "
            "(1 + 0.5 × team_win_rate) + 30 × Σ(weekly_winning_share). "
            "weekly_winning_share = player_points / team_total_starting_points for that week. "
            "Min 6 starting weeks to qualify. Bench points are excluded."
        ),
        "playoff_mvp": (
            "Highest total starting points on the championship-winning team during "
            "the playoff weeks. Simple and decisive — the player who carried them to the chip."
        ),
        "notes": (
            "Player data is sourced from ESPN box scores and is available from 2019 onward. "
            f"Excluded seasons: {sorted(EXCLUDED_RECORD_YEARS.keys())} (Sleeper)."
        ),
    }

    return {
        "regular_season_records": _regular_boards(regular_roster),
        "playoff_records": _playoff_boards(playoff_starts),
        "all_time_top_by_position": all_time_top_by_position,
        "season_top_by_position": season_top_by_position,
        "winning_team_appearances": winning_team_appearances,
        "opening_week_top": opening_week_top,
        "biggest_bench_scores": biggest_bench_scores,
        "biggest_carry_jobs": biggest_carry_jobs,
        "mvps_by_season": mvps_by_season,
        "methodology": methodology,
        "coverage": {
            "first_year_with_box_scores": min(
                (
                    s["year"]
                    for s in seasons
                    if s.get("box_scores") and s["year"] not in EXCLUDED_RECORD_YEARS
                ),
                default=None,
            ),
            "last_year_with_box_scores": max(
                (
                    s["year"]
                    for s in seasons
                    if s.get("box_scores") and s["year"] not in EXCLUDED_RECORD_YEARS
                ),
                default=None,
            ),
        },
    }


def main():
    print("Computing player stats + MVPs…")
    out = compute()
    (DATA_DIR / "players.json").write_text(json.dumps(out, indent=2, default=str))
    summary = {
        "positions_with_top": list(out["all_time_top_by_position"].keys()),
        "seasons_with_mvp": list(out["mvps_by_season"].keys()),
        "winning_team_leaders": len(out["winning_team_appearances"]),
        "coverage": out["coverage"],
    }
    print(f"  wrote {DATA_DIR / 'players.json'}: {summary}")


if __name__ == "__main__":
    main()
