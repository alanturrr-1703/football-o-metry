import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from import_statsbomb_stats import find_match, same_team, team_stats  # noqa: E402


def event(kind, team, period=1, **details):
    return {"type": {"name": kind}, "team": {"name": team}, "period": period, **details}


class TeamStatsTests(unittest.TestCase):
    def test_counts_each_statistic_for_the_right_team(self):
        events = [
            event("Shot", "Liverpool", shot={"outcome": {"name": "Goal"}}),
            event("Shot", "Liverpool", shot={"outcome": {"name": "Saved Off Target"}}),
            event("Shot", "Tottenham Hotspur", shot={"outcome": {"name": "Saved To Post"}}),
            event("Pass", "Liverpool", **{"pass": {"type": {"name": "Corner"}}}),
            event("Pass", "Liverpool", **{"pass": {"outcome": {"name": "Pass Offside"}}}),
            event("Offside", "Tottenham Hotspur"),
            event("Foul Committed", "Tottenham Hotspur", foul_committed={"card": {"name": "Yellow Card"}}),
            event("Foul Committed", "Tottenham Hotspur", foul_committed={"advantage": True}),
            event("Bad Behaviour", "Liverpool", bad_behaviour={"card": {"name": "Second Yellow"}}),
        ]
        stats = team_stats(events, "Tottenham Hotspur", "Liverpool")
        self.assertEqual(stats["away"], {
            "shots": 2, "shots_on_target": 1, "corners": 1, "fouls": 0,
            "offsides": 1, "yellow_cards": 1, "red_cards": 1,
        })
        self.assertEqual(stats["home"], {
            "shots": 1, "shots_on_target": 1, "corners": 0, "fouls": 1,
            "offsides": 1, "yellow_cards": 1, "red_cards": 0,
        })

    def test_ignores_penalty_shootout(self):
        events = [event("Shot", "Liverpool", period=5, shot={"outcome": {"name": "Goal"}})]
        self.assertEqual(team_stats(events, "Milan", "Liverpool")["away"]["shots"], 0)


class FindMatchTests(unittest.TestCase):
    ALIASES = {"Liverpool FC": {"Liverpool FC", "Liverpool"},
               "Tottenham Hotspur FC": {"Tottenham Hotspur FC", "Tottenham"}}
    OURS = {("UCL", "2019-06-01"): [{
        "match_id": 1, "home": "Tottenham Hotspur FC", "away": "Liverpool FC",
        "home_score": 0, "away_score": 2,
    }]}

    def sb_match(self, home_score=0, away_score=2):
        return {"match_date": "2019-06-01", "home_score": home_score, "away_score": away_score,
                "home_team": {"home_team_name": "Tottenham Hotspur"},
                "away_team": {"away_team_name": "Liverpool"}}

    def test_matches_by_date_teams_and_score(self):
        row, status = find_match(self.sb_match(), "UCL", self.OURS, self.ALIASES)
        self.assertEqual((row["match_id"], status), (1, "matched"))

    def test_rejects_when_scores_differ(self):
        row, status = find_match(self.sb_match(1, 2), "UCL", self.OURS, self.ALIASES)
        self.assertIsNone(row)
        self.assertIn("score differs", status)

    def test_same_team_does_not_confuse_clubs(self):
        self.assertFalse(same_team("Manchester City", "Manchester United FC",
                                   {"Manchester United FC": {"Man United"}}))


if __name__ == "__main__":
    unittest.main()
