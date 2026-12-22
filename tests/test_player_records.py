"""Season totals must preserve lineup roles and exclude postseason/future rows."""
import unittest

from unittest.mock import patch

from pipeline.players import compute, regular_season_records


def make_season(year=2025):
    return {
        "year": year,
        "settings": {"reg_season_count": 7},
        "teams": [
            {"team_id": i, "name": f"Team {i}", "owner_ids": [str(i)], "owner_names": [f"Owner {i}"]}
            for i in (1, 2)
        ],
        "matchups": [
            {"week": w, "home_team_id": 1, "away_team_id": 2,
             "home_score": 100 if w < 9 else 0, "away_score": 90 if w < 9 else 0,
             "is_playoff": w == 8} for w in range(1, 10)
        ],
        "box_scores": {},
    }


def player(points, slot="QB", team=1, pid=1):
    return {"player_id": pid, "player_name": f"Player {pid}", "position": "QB",
            "slot_position": slot, "team_id": team, "points": points, "pro_team": "BUF"}


class SeasonRecordTests(unittest.TestCase):
    def test_roles_transfers_duplicates_and_negative_scores(self):
        season = make_season()
        season["box_scores"] = {
            "1": [player(10), player(10)],
            "2": [player(20, "BE", team=2)],
            "3": [player(-2)],
            "4": [player(100, "IR")],
        }
        result = regular_season_records([season])
        row = result["top_by_position"]["QB"][0]
        self.assertEqual((row["total_points"], row["starting_points"], row["bench_points"]), (28, 8, 20))
        self.assertEqual((row["games_rostered"], row["games_started"], row["games_benched"]), (3, 2, 1))
        self.assertEqual(len(row["fantasy_teams"]), 2)
        self.assertEqual(result["most_bench_points"][0]["games_benched"], 1)
        self.assertEqual(result["lowest_starting_points"], [])

    def test_regular_season_boundary_even_when_playoff_flag_missing(self):
        season = make_season()
        season["matchups"][7]["is_playoff"] = False
        season["box_scores"] = {str(w): [player(w * 10)] for w in (1, 7, 8, 9)}
        row = regular_season_records([season])["top_by_position"]["QB"][0]
        self.assertEqual(row["total_points"], 80)
        self.assertEqual(row["games_rostered"], 2)

    def test_unplayed_and_missing_matchups_do_not_count(self):
        season = make_season()
        season["matchups"][0].update(home_score=0, away_score=0)
        season["matchups"][1]["home_score"] = None
        season["matchups"] = season["matchups"][:2]
        season["box_scores"] = {str(w): [player(50)] for w in (1, 2, 3)}
        self.assertEqual(regular_season_records([season])["top_by_position"]["QB"], [])

    def test_minimum_six_starts_and_separate_seasons(self):
        season = make_season()
        season["box_scores"] = {str(w): [player(10), player(1, pid=2)] for w in range(1, 7)}
        season["box_scores"]["7"] = [player(-20, pid=3)]
        later = make_season(2026)
        later["box_scores"] = {"1": [player(100)]}
        result = regular_season_records([season, later])
        self.assertEqual(len(result["top_by_position"]["QB"]), 4)
        self.assertEqual(result["lowest_starting_points"][0]["player_id"], 2)
        self.assertEqual(result["best_starter_ppg"][0]["ppg_started"], 10)
        self.assertEqual(result["worst_starter_ppg"][0]["ppg_started"], 1)

    def test_playoff_starters_separate_from_regular_boards_and_mvp(self):
        season = make_season()
        season["matchups"][7].update(matchup_type="WINNERS_BRACKET")
        season["matchups"][8].update(matchup_type="WINNERS_BRACKET", home_score=98, away_score=96)
        season["box_scores"] = {str(w): [player(10)] for w in range(1, 8)}
        season["box_scores"]["8"] = [player(24), player(24), player(65, "BE", pid=2),
                                      player(99, "IR", pid=3), player(72, team=2, pid=4)]
        season["box_scores"]["9"] = [player(8), player(1, team=2, pid=4)]
        for w, kind, opponent, score in [
            (10, "WINNERS_BRACKET", None, 100), (11, "WINNERS_CONSOLATION_LADDER", 2, 100),
            (12, "LOSERS_CONSOLATION_LADDER", 2, 100), (13, "WINNERS_BRACKET", 2, 0),
            (14, "NONE", 2, 100),
        ]:
            season["matchups"].append(dict(season["matchups"][7], week=w, matchup_type=kind,
                                           away_team_id=opponent, home_score=score, away_score=score))
            season["box_scores"][str(w)] = [player(999)]
        with patch("pipeline.players._load_seasons", return_value=[season, dict(season, year=2021)]):
            result = compute()
        self.assertEqual(result["regular_season_records"]["top_by_position"]["QB"][0]["total_points"], 70)
        self.assertEqual(len(result["all_time_top_by_position"]["QB"]), 7)
        self.assertEqual(result["biggest_bench_scores"], [])
        self.assertTrue(all(p["week"] <= 7 for p in result["biggest_carry_jobs"]))
        mvp = result["mvps_by_season"]["2025"]["regular_season"]["mvp"]
        self.assertEqual((mvp["team_games"], mvp["games_started"], mvp["starting_points"]), (7, 7, 70))
        playoffs = result["playoff_records"]
        self.assertEqual([p["points"] for p in playoffs["single_game"]], [72, 24, 8, 1])
        self.assertEqual(playoffs["single_game"], playoffs["single_game_by_position"]["QB"])
        self.assertEqual([(p["starting_points"], p["games_started"], p["last_week"])
                          for p in playoffs["totals_by_position"]["QB"]], [(73, 2, 9), (32, 2, 9)])

    def test_sleeper_season_excluded(self):
        season = make_season(2021)
        season["box_scores"] = {"1": [player(1000)]}
        self.assertEqual(regular_season_records([season])["top_by_position"]["QB"], [])


if __name__ == "__main__":
    unittest.main()
