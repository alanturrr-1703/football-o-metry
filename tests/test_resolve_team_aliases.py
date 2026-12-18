import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from resolve_team_aliases import (  # noqa: E402
    FOOTBALL_DATA,
    OPENFOOTBALL,
    WIKIPEDIA,
    NameRecord,
    Overrides,
    name_key,
    read_overrides,
    resolve,
)

NO_OVERRIDES = Overrides([], set(), {})


def record(name, source, competition, *seasons, matches=10):
    item = NameRecord(name, matches=matches)
    item.sources.add(source)
    item.competitions.add(competition)
    for season in seasons:
        item.appearances.add((source, competition, season))
    item.last_season = max(seasons)
    return item


def clubs(records, overrides=NO_OVERRIDES):
    result = resolve({r.name: r for r in records}, overrides)
    return result, {name: result.canonical[name] for name in result.canonical}


class NameKeyTests(unittest.TestCase):
    def test_strips_legal_forms_country_codes_and_accents(self):
        self.assertEqual(name_key("Manchester City FC (ENG)"), name_key("Man City"))
        self.assertEqual(name_key("Bayern München (GER)"), name_key("Bayern Munich"))
        self.assertEqual(name_key("Club Atlético de Madrid"), name_key("Atlético Madrid"))
        self.assertEqual(name_key("Paris SG"), name_key("Paris Saint-Germain FC"))
        self.assertEqual(name_key("FK Bodø/Glimt (NOR)"), frozenset({"bodo", "glimt"}))

    def test_keeps_distinguishing_words(self):
        self.assertNotEqual(name_key("Sheffield United"), name_key("Sheffield Weds"))
        self.assertNotEqual(name_key("AC Milan"), name_key("FC Internazionale Milano"))


class ResolveTests(unittest.TestCase):
    def test_merges_all_spellings_and_prefers_official_long_name(self):
        _, canonical = clubs([
            record("Man City", FOOTBALL_DATA, "E0", 2024, 2025, 2026),
            record("Manchester City FC", OPENFOOTBALL, "E0", 2026),
            record("Manchester City FC (ENG)", OPENFOOTBALL, "UCL", 2024),
            record("Manchester City", WIKIPEDIA, "UCL", 2003),
            record("Man United", FOOTBALL_DATA, "E0", 2024, 2025, 2026),
        ])
        for name in ("Man City", "Manchester City FC (ENG)", "Manchester City"):
            self.assertEqual(canonical[name], "Manchester City FC")
        self.assertEqual(canonical["Man United"], "Man United")

    def test_containment_merges_short_name_into_unique_longer_name(self):
        _, canonical = clubs([
            record("Leeds", FOOTBALL_DATA, "E0", 2020),
            record("Leeds United FC", OPENFOOTBALL, "E0", 2026),
        ])
        self.assertEqual(canonical["Leeds"], "Leeds United FC")

    def test_never_merges_clubs_that_played_in_the_same_season(self):
        _, canonical = clubs([
            record("AC Milan", OPENFOOTBALL, "I1", 2026),
            record("FC Internazionale Milano", OPENFOOTBALL, "I1", 2026),
            record("Inter", FOOTBALL_DATA, "I1", 2025),
        ])
        self.assertEqual(canonical["AC Milan"], "AC Milan")
        self.assertEqual(canonical["Inter"], "FC Internazionale Milano")

    def test_never_joins_two_football_data_names_automatically(self):
        _, canonical = clubs([
            record("Ajaccio", FOOTBALL_DATA, "F1", 2012),
            record("Ajaccio GFCO", FOOTBALL_DATA, "F1", 2015),
        ])
        self.assertNotEqual(canonical["Ajaccio"], canonical["Ajaccio GFCO"])

    def test_longer_name_containing_two_clubs_is_ambiguous(self):
        result, canonical = clubs([
            record("Roma", FOOTBALL_DATA, "I1", 2020),
            record("Lazio", FOOTBALL_DATA, "I1", 2020),
            record("Lazio Roma (ITA)", OPENFOOTBALL, "UCL", 2020),
        ])
        self.assertEqual(canonical["Lazio Roma (ITA)"], "Lazio Roma")
        self.assertTrue(any(d["status"] == "ambiguous" for d in result.decisions))

    def test_nested_chain_is_not_ambiguous(self):
        _, canonical = clubs([
            record("Betis", FOOTBALL_DATA, "SP1", 2020),
            record("Real Betis", WIKIPEDIA, "UCL", 2005),
            record("Real Betis Balompié", OPENFOOTBALL, "SP1", 2026),
        ])
        self.assertEqual(canonical["Betis"], "Real Betis Balompié")
        self.assertEqual(canonical["Real Betis"], "Real Betis Balompié")

    def test_countries_must_match(self):
        _, canonical = clubs([
            record("Arsenal", FOOTBALL_DATA, "E0", 2020),
            record("Arsenal de Sarandí (ARG)", OPENFOOTBALL, "UCL", 2020),
        ])
        self.assertEqual(canonical["Arsenal"], "Arsenal")

    def test_overrides_merge_separate_and_rename(self):
        overrides = Overrides(
            merges=[("Ath Madrid", "Club Atlético de Madrid", "")],
            separations={frozenset(("Paris FC", "Paris Saint-Germain FC"))},
            canonical={"Chaves": "Chaves"},
        )
        _, canonical = clubs([
            record("Ath Madrid", FOOTBALL_DATA, "SP1", 2020),
            record("Club Atlético de Madrid", OPENFOOTBALL, "SP1", 2026),
            record("Paris FC", OPENFOOTBALL, "F1", 2027),
            record("Paris Saint-Germain FC", OPENFOOTBALL, "F1", 2026),
            record("Chaves", FOOTBALL_DATA, "P1", 2020),
        ], overrides)
        self.assertEqual(canonical["Ath Madrid"], "Club Atlético de Madrid")
        self.assertEqual(canonical["Paris FC"], "Paris FC")

    def test_result_does_not_depend_on_input_order(self):
        records = [
            record("Betis", FOOTBALL_DATA, "SP1", 2020),
            record("Real Betis", WIKIPEDIA, "UCL", 2005),
            record("Real Betis Balompié", OPENFOOTBALL, "SP1", 2026),
            record("Leeds", FOOTBALL_DATA, "E0", 2020),
            record("Leeds United FC", OPENFOOTBALL, "E0", 2026),
        ]
        _, forward = clubs(records)
        _, backward = clubs(list(reversed(records)))
        self.assertEqual(forward, backward)


class OverrideFileTests(unittest.TestCase):
    def test_repository_override_file_is_valid(self):
        overrides = read_overrides(ROOT / "db/team_alias_overrides.csv")
        self.assertTrue(overrides.merges)


if __name__ == "__main__":
    unittest.main()
