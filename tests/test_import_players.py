import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import import_players as ip  # noqa: E402

ARTICLE = """
==History==
{{Fs player|no=99|nat=ENG|pos=FW|name=[[Old Legend]]}}
==Players==
===First-team squad===
{{Fs start}}
{{Fs player|no=1|nat=ESP|pos=GK|name=[[David Raya]]}}
{{Fs player|no=4|nat=ENG|pos=DF|name=[[Ben White (footballer)|Ben White]]|other=[[Captain (association football)|vice-captain]]}}
{{Fs player|no=9|nat=BRA|pos=FW|name={{sortname|Gabriel|Jesus}}|other=on loan from [[Club B F.C.|Club B]]}}
{{Fs end}}
===Under-21s and Academy===
{{Fs player|no=45|nat=ENG|pos=MF|name=Theo Julienne}}
;Out on loan
{{Fs player|no=46|nat=NED|pos=FW|name=[[Ismeal Kabia]]|other=on loan to [[St Mirren F.C.|St Mirren]] until 30 June 2027}}
===Retired numbers===
{{Fs player|no=10|nat=ENG|pos=FW|name=[[Retired Star]]}}
==Club officials==
"""


class SquadParsingTest(unittest.TestCase):
    def test_reads_blocks_and_skips_other_sections(self):
        entries = ip.squad_entries(ARTICLE, team_id=1)
        names = [(e.name, e.block) for e in entries]
        self.assertEqual(names, [
            ("David Raya", "first_team"),
            ("Ben White", "first_team"),
            ("Gabriel Jesus", "first_team"),
            ("Theo Julienne", "academy"),
            ("Ismeal Kabia", "loaned_out"),
        ])
        white = entries[1]
        self.assertEqual((white.title, white.number, white.nationality, white.position),
                         ("Ben White (footballer)", 4, "ENG", "DF"))
        self.assertIsNone(entries[3].title)  # no article link

    def test_split_params_ignores_nested_pipes(self):
        self.assertEqual(ip.split_params("a|b=[[x|y]]|c={{t|1}}"), ["a", "b=[[x|y]]", "c={{t|1}}"])


class LoanTest(unittest.TestCase):
    def setUp(self):
        self.clubs = {
            1: ip.Club(1, "Club A FC", ["E0"], title="Club A F.C."),
            2: ip.Club(2, "Club B FC", ["E0"], title="Club B F.C."),
        }
        self.titles = {
            "Club B F.C.": ("Club B F.C.", "Q2"),
            "St Mirren F.C.": ("St Mirren F.C.", "Q3"),
            "Loanee": ("Loanee", "Q10"),
        }

    def entry(self, club, block, other=""):
        return ip.SquadEntry(club, block, "Loanee", "Loanee", 7, "ENG", "FW", other)

    def test_borrowing_club_listing_wins_and_keeps_end_date(self):
        entries = [
            self.entry(2, "loaned_out", "on loan to [[Club A F.C.|Club A]] until 30 June 2027"),
            self.entry(1, "first_team", "on loan from [[Club B F.C.|Club B]]"),
        ]
        self.titles["Club A F.C."] = ("Club A F.C.", "Q1")
        players, conflicts = ip.build_players(entries, self.clubs, self.titles)
        player = players["Loanee"]
        self.assertEqual((player.current_team_id, player.loan_from_team_id), (1, 2))
        self.assertTrue(player.on_loan)
        self.assertEqual(player.loan_until, "30 June 2027")
        self.assertEqual(player.number, 7)
        self.assertEqual(conflicts, [])

    def test_loan_to_club_outside_database_keeps_name(self):
        entries = [self.entry(1, "loaned_out", "on loan to [[St Mirren F.C.|St Mirren]] until 30 June 2027")]
        player = ip.build_players(entries, self.clubs, self.titles)[0]["Loanee"]
        self.assertEqual((player.current_team_id, player.current_team_name), (None, "St Mirren"))
        self.assertEqual(player.loan_from_team_name, "Club A FC")
        self.assertIsNone(player.number)

    def test_loaned_out_note_without_the_word_loan(self):
        self.titles["Club A F.C."] = ("Club A F.C.", "Q1")
        entries = [self.entry(2, "loaned_out", "at [[Club A F.C. |Club A]] until 30 June 2027")]
        player = ip.build_players(entries, self.clubs, self.titles)[0]["Loanee"]
        self.assertEqual((player.current_team_id, player.loan_from_team_id), (1, 2))
        self.assertEqual(player.loan_until, "30 June 2027")

    def test_result_does_not_depend_on_order(self):
        self.titles["Club A F.C."] = ("Club A F.C.", "Q1")
        entries = [
            self.entry(2, "loaned_out", "on loan to [[Club A F.C.|Club A]] until 2027"),
            self.entry(1, "first_team", "on loan from [[Club B F.C.|Club B]]"),
        ]
        forward = ip.build_players(entries, self.clubs, self.titles)[0]["Loanee"]
        backward = ip.build_players(entries[::-1], self.clubs, self.titles)[0]["Loanee"]
        self.assertEqual(forward, backward)


if __name__ == "__main__":
    unittest.main()
