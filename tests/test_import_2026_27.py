import sys
import unittest
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from import_2026_27 import CURRENT_ROOT, openfootball_records


class OpenFootballRecordsTests(unittest.TestCase):
    def test_skips_played_pair_even_when_schedule_still_lists_it_in_future(self) -> None:
        source = {
            "competition_code": "SP1",
            "path": CURRENT_ROOT / "openfootball/raw/SP1.txt",
            "text": (
                "# Matches 2\n"
                "Sun Feb 7 2027\n"
                "Real Sociedad de Fútbol v Real Madrid CF\n"
                "Mon Dec 14 2026\n"
                "CA Osasuna v FC Barcelona\n"
            ),
            "expected_matches": 2,
            "url": "https://example.test/fixtures",
            "retrieved_at": "2026-12-15T00:00:00+00:00",
        }
        played_records = [
            {"home_team": "Sociedad", "away_team": "Real Madrid"},
        ]

        records, total = openfootball_records(
            source,
            date(2026, 12, 15),
            played_records,
        )

        self.assertEqual(total, 2)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["home_team"], "CA Osasuna")
        self.assertEqual(records[0]["status"], "postponed")


if __name__ == "__main__":
    unittest.main()
