import json
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import import_api_football as af  # noqa: E402

FIXTURE = {
    "fixture": {"id": 1035, "referee": "J. Martínez", "date": "2023-08-25T19:30:00+00:00",
                "venue": {"id": 1456, "name": "Estadio Santiago Bernabéu", "city": "Madrid"},
                "status": {"short": "FT"}},
    "league": {"id": 140, "name": "La Liga", "season": 2023, "round": "Regular Season - 3"},
    "teams": {"home": {"id": 541, "name": "Real Madrid"}, "away": {"id": 538, "name": "Celta Vigo"}},
    "goals": {"home": 3, "away": 1},
    "lineups": [{
        "team": {"id": 541}, "formation": "4-3-1-2",
        "startXI": [{"player": {"id": 18907, "name": "J. Bellingham", "number": 5, "pos": "M", "grid": "3:2"}}],
        "substitutes": [{"player": {"id": 762, "name": "Vinícius Júnior", "number": 7, "pos": "F", "grid": None}}],
    }],
    "players": [{"team": {"id": 541}, "players": [
        {"player": {"id": 18907, "name": "J. Bellingham"}, "statistics": [{
            "games": {"minutes": 90, "number": 5, "position": "M", "rating": "8.4", "captain": False,
                      "substitute": False},
            "offsides": None, "shots": {"total": 3, "on": 2},
            "goals": {"total": 2, "conceded": 0, "assists": None, "saves": None},
            "passes": {"total": 51, "key": 2, "accuracy": "45"}, "tackles": {"total": 1, "blocks": None,
                                                                              "interceptions": 2},
            "duels": {"total": 12, "won": 7}, "dribbles": {"attempts": 3, "success": 2, "past": None},
            "fouls": {"drawn": 2, "committed": 1}, "cards": {"yellow": 1, "red": 0},
            "penalty": {"won": None, "commited": None, "scored": 0, "missed": 0, "saved": None}}]},
        {"player": {"id": 762, "name": "Vinícius Júnior"}, "statistics": [{
            "games": {"minutes": 25, "number": 7, "position": "F", "rating": None, "substitute": True},
            "goals": {"total": None, "assists": 1}, "cards": {"yellow": 0, "red": 0}}]},
    ]}],
    "events": [{"time": {"elapsed": 51, "extra": None}, "team": {"id": 541}, "player": {"id": 18907, "name": "J. Bellingham"},
                "assist": {"id": None, "name": None}, "type": "Goal", "detail": "Normal Goal", "comments": None}],
}


def test_parses_lineups_player_statistics_and_events():
    f = af.parse_fixture(FIXTURE)
    assert (f.season, f.league_id, f.home_goals, f.formations[541]) == ("2023/24", 140, 3, "4-3-1-2")
    jude, vini = f.players
    assert jude["started"] and jude["grid"] == "3:2" and jude["goals"] == 2 and jude["rating"] == 8.4
    assert jude["pass_accuracy"] == 45 and jude["yellow_cards"] == 1
    assert not vini["started"] and vini["minutes"] == 25 and vini["assists"] == 1 and vini["rating"] is None
    assert f.events[0]["event_type"] == "Goal" and f.events[0]["elapsed"] == 51


def test_player_names_match_deterministically():
    candidates = [(1, ["Jude Bellingham"]), (2, ["Vinícius Júnior", "Vinícius Jr."]), (3, ["Rodrygo"]),
                  (4, ["Lucas Vázquez"]), (5, ["Lucas Silva"])]
    assert af.match_player("J. Bellingham", candidates) == 1
    assert af.match_player("Vinícius Júnior", candidates) == 2
    assert af.match_player("Rodrygo", candidates) == 3
    assert af.match_player("L. Vázquez", candidates) == 4
    assert af.match_player("Lucas", candidates) is None  # ambiguous: two Lucases
    assert af.match_player("K. Mbappé", candidates) is None


def test_plan_error_gives_the_season_range():
    error = af.PlanRestricted("Free plans do not have access to this season, try from 2022 to 2024.")
    assert (error.first, error.last) == (2022, 2024)


def test_cache_first_and_budget(tmp_path):
    client = af.Client("k", tmp_path, reserve=3)
    body = {"errors": [], "response": [FIXTURE]}
    with mock.patch.object(client, "_request", return_value=(body, {"x-ratelimit-requests-remaining": "50"})) as call:
        assert client.get("/fixtures", {"ids": "1035"}) == body
        assert client.get("/fixtures", {"ids": "1035"}) == body  # second time from the cache
    assert call.call_count == 1 and client.used == 1 and client.cached == 1 and client.remaining == 50
    client.remaining = 3
    try:
        client.get("/fixtures", {"ids": "999"})
        raise AssertionError("expected the reserve to stop the call")
    except af.BudgetExhausted:
        pass


def test_errors_are_never_cached(tmp_path):
    client = af.Client("k", tmp_path)
    plan = {"errors": {"plan": "Free plans do not have access to this season, try from 2022 to 2024."}}
    with mock.patch.object(client, "_request", return_value=(plan, {})):
        try:
            client.get("/fixtures", {"team": 541, "season": 2015})
        except af.PlanRestricted as error:
            client.remember_plan(error)
    assert not list((tmp_path / "fixtures").glob("*.json")) if (tmp_path / "fixtures").exists() else True
    assert client.allows(2023) and not client.allows(2015)
    assert json.loads((tmp_path / "plan.json").read_text())["first"] == 2022


def test_unfinished_season_lists_are_not_cached(tmp_path):
    client = af.Client("k", tmp_path)
    upcoming = json.loads(json.dumps(FIXTURE))
    upcoming["fixture"]["status"]["short"] = "NS"
    body = {"errors": [], "response": [FIXTURE, upcoming]}
    with mock.patch.object(client, "_request", return_value=(body, {})) as call:
        client.get("/fixtures", {"team": 541, "season": 2026}, keep=af.finished_list)
        client.get("/fixtures", {"team": 541, "season": 2026}, keep=af.finished_list)
    assert call.call_count == 2
