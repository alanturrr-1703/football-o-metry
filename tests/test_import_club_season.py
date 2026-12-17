import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import import_club_season as ics  # noqa: E402

BOX = """
==Competitions==
===La Liga===
{{footballbox collapsible
|round      = 2
|date       = 26 August 2026
|time       = {{UTZ|21:00|2}}
|team1      = Real Madrid
|score      = 4–1
|team2      = [[Real Sociedad]]
|goals1     =
*[[Kylian Mbappé|Mbappé]] {{goal|40||60|pen.|80}}
*[[Alfonso Herrero|Herrero]] {{goal|26|o.g.}}
|goals2     = [[Luka Sučić|Sučić]] {{goal|44}}
|stadium    = [[Bernabéu (stadium)|Bernabéu]]
|attendance = 72,226
|referee    = Mateo Busquets Ferrer
}}
"""


class ClubSeasonTest(unittest.TestCase):
    def test_competition_names(self):
        self.assertEqual(ics.competition_name('<abbr title="Copa del Rey">CdR</abbr>'), "Copa del Rey")
        self.assertEqual(ics.competition_name("[[2026–27 UEFA Champions League|Champions League]]"), "Champions League")
        self.assertEqual(ics.competition_name("Supercopa de España"), "Supercopa de España")
        self.assertEqual(ics.competition_name("La Liga"), "La Liga")

    def test_match_box(self):
        [match] = ics.match_boxes(BOX, ["Real Madrid"])
        self.assertEqual((match.match_date, match.competition, match.opponent), (date(2026, 8, 26), "La Liga", "Real Sociedad"))
        self.assertTrue(match.home)
        self.assertEqual((match.team_score, match.opponent_score, match.result, match.attendance), (4, 1, "W", 72226))
        ours = [(g.scorer, g.minute, g.penalty, g.own_goal) for g in match.goals if g.for_team]
        self.assertEqual(ours, [("Mbappé", "40", False, False), ("Mbappé", "60", True, False),
                                ("Mbappé", "80", False, False), ("Herrero", "26", False, True)])
        self.assertEqual([g.scorer for g in match.goals if not g.for_team], ["Sučić"])

    def test_squad_statistics(self):
        text = ("{{Efs start|[[2026–27 La Liga|La Liga]]|[[2026–27 UEFA Champions League|Champions League]]}}\n"
                "{{Efs player2|no=10|pos=FW|nat=FRA|name=[[Kylian Mbappé]] |17|15|6|8}}")
        rows = {}
        ics.squad_statistics(text, rows)
        row = rows["Kylian Mbappé"]
        self.assertEqual((row.number, row.position), (10, "FW"))
        self.assertEqual(row.by_competition["Champions League"], {"appearances": 6, "goals": 8})


if __name__ == "__main__":
    unittest.main()


def test_scorer_after_goal_template():
    goals = ics.parse_goals("{{goal|14}}, {{yel|90}} [[Raúl (footballer)|Raúl]] <br>{{yel|35}} [[Pepe]] <br>{{goal|81|pen.}} [[Wesley Sneijder|Sneijder]]", True)
    assert [(g.scorer, g.minute, g.penalty) for g in goals] == [("Raúl", "14", False), ("Sneijder", "81", True)]


def test_numbered_fb_ss_templates():
    text = (
        "{{fb ss header 4|c1=[[2009–10 La Liga|La Liga]]|c2=[[2009–10 UEFA Champions League|UEFA Champions League]]}}\n"
        "{{fb ss player 3|bg= |p=[[Iker Casillas]] |nb=ESP |n=1 |pos=GK |gs=46 |min=4326|c1a=38|c1g=0 |c2a=8 |c2g=0 |nt= }}\n"
    )
    rows = {}
    ics.squad_statistics(text, rows)
    assert len(rows) == 1 and "Casillas" in next(iter(rows))


def test_sortname_becomes_a_link():
    assert ics.expand_sortname("{{sortname|Iker|Casillas}}") == "[[Iker Casillas]]"
    assert ics.expand_sortname("{{sortname|Ángel|Di María||Di Maria, Angel}}") == "[[Ángel Di María]]"
    assert ics.expand_sortname("{{sortname|Pepe||Pepe (footballer, born 1983)}}") == "[[Pepe (footballer, born 1983)|Pepe]]"
