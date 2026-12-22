"""Record eligibility shared by team and NFL player leaderboards."""


def scored(matchup: dict) -> bool:
    home, away = matchup.get("home_score"), matchup.get("away_score")
    return (matchup.get("home_team_id") is not None and matchup.get("away_team_id") is not None
            and home is not None and away is not None and (home > 0 or away > 0))


def regular_game(season: dict, matchup: dict) -> bool:
    limit = season["settings"]["reg_season_count"]
    return (limit is not None and matchup["week"] <= limit
            and not matchup.get("is_playoff") and matchup.get("matchup_type") in (None, "NONE"))


def playoff_game(season: dict, matchup: dict) -> bool:
    limit = season["settings"]["reg_season_count"]
    return (limit is not None and matchup["week"] > limit
            and matchup.get("matchup_type") == "WINNERS_BRACKET")
