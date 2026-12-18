import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from download_team_logos import download_image, eligible_candidates


def commons_page(title: str, license_name: str = "CC BY-SA 4.0") -> dict:
    return {
        "title": title,
        "imageinfo": [
            {
                "thumburl": "https://upload.wikimedia.org/example.png",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:example",
                "extmetadata": {
                    "LicenseShortName": {"value": license_name},
                    "ImageDescription": {"value": "Association football club crest"},
                    "Artist": {"value": "Example artist"},
                },
            }
        ],
    }


class EligibleCandidatesTests(unittest.TestCase):
    def test_accepts_exactly_named_openly_licensed_club_crest(self) -> None:
        candidates = eligible_candidates(
            "Arsenal",
            [commons_page("File:Arsenal F.C. crest.png")],
        )

        self.assertEqual(len(candidates), 1)

    def test_rejects_similarly_named_club_and_historical_crest(self) -> None:
        candidates = eligible_candidates(
            "Arsenal",
            [
                commons_page("File:Logo representativo de Arsenal de Sarandí.png"),
                commons_page("File:Arsenal crest 1950.svg"),
            ],
        )

        self.assertEqual(candidates, [])

    def test_rejects_noncommercial_license(self) -> None:
        candidates = eligible_candidates(
            "Arsenal",
            [commons_page("File:Arsenal F.C. crest.png", "CC BY-NC 4.0")],
        )

        self.assertEqual(candidates, [])

    def test_lenient_mode_accepts_name_with_additional_historical_terms(self) -> None:
        candidates = eligible_candidates(
            "Racing Santander",
            [
                commons_page(
                    "File:Real Racing Club de Santander historical crest.png"
                )
            ],
            lenient=True,
        )

        self.assertEqual(len(candidates), 1)

    def test_lenient_mode_keeps_license_and_distinctive_name_checks(self) -> None:
        candidates = eligible_candidates(
            "Newcastle United",
            [
                commons_page("File:Newcastle Jets football crest.png"),
                commons_page(
                    "File:Newcastle United crest.png",
                    "CC BY-NC 4.0",
                ),
            ],
            lenient=True,
        )

        self.assertEqual(candidates, [])

    def test_very_lenient_mode_uses_best_partial_name_match(self) -> None:
        candidates = eligible_candidates(
            "Newcastle United",
            [
                commons_page("File:Newcastle United Jets football crest.png"),
                commons_page("File:Newcastle Jets football crest.png"),
            ],
            very_lenient=True,
        )

        self.assertEqual(len(candidates), 1)
        self.assertIn("Newcastle United", candidates[0]["title"])

    def test_very_lenient_mode_rejects_single_token_false_match(self) -> None:
        candidates = eligible_candidates(
            "Arsenal",
            [commons_page("File:Arsenal de Sarandí football crest.png")],
            very_lenient=True,
        )

        self.assertEqual(candidates, [])

    def test_lenient_mode_rejects_single_token_false_match(self) -> None:
        candidates = eligible_candidates(
            "Liverpool",
            [commons_page("File:Liverpool Montevideo football crest.png")],
            lenient=True,
        )

        self.assertEqual(candidates, [])

    def test_very_lenient_mode_rejects_rival_club_designator(self) -> None:
        candidates = eligible_candidates(
            "Manchester United",
            [commons_page("File:Manchester City football crest.png")],
            very_lenient=True,
        )

        self.assertEqual(candidates, [])

    def test_very_lenient_mode_returns_ties_for_ambiguity_check(self) -> None:
        candidates = eligible_candidates(
            "Newcastle United",
            [
                commons_page("File:Newcastle Jets crest.png"),
                commons_page("File:Newcastle Falcons crest.png"),
            ],
            very_lenient=True,
        )

        self.assertEqual(len(candidates), 2)


class DownloadImageTests(unittest.TestCase):
    def test_downloads_svg_when_content_type_is_missing(self) -> None:
        response = MagicMock()
        response.__enter__.return_value = response
        response.__exit__.return_value = None
        response.read.return_value = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
        response.headers.get_content_type.return_value = "application/octet-stream"

        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "download_team_logos.open_commons_request",
                return_value=response,
            ):
                path = download_image(
                    "https://upload.wikimedia.org/example.svg",
                    Path(directory) / "team-123",
                )

            self.assertEqual(path.suffix, ".svg")
            self.assertEqual(path.read_bytes(), response.read.return_value)

    def test_infers_svg_when_both_content_type_and_extension_are_unknown(self) -> None:
        response = MagicMock()
        response.__enter__.return_value = response
        response.__exit__.return_value = None
        response.read.return_value = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
        response.headers.get_content_type.return_value = "application/octet-stream"

        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "download_team_logos.open_commons_request",
                return_value=response,
            ):
                path = download_image(
                    "https://upload.wikimedia.org/example",
                    Path(directory) / "team-123",
                )

            self.assertEqual(path.suffix, ".svg")
            self.assertEqual(path.read_bytes(), response.read.return_value)

    def test_converts_gif_to_png_before_import(self) -> None:
        response = MagicMock()
        response.__enter__.return_value = response
        response.__exit__.return_value = None
        response.read.return_value = b"GIF89a" + b"\x00" * 20
        response.headers.get_content_type.return_value = "image/gif"
        png_content = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20

        def fake_sips(command, **kwargs):
            Path(command[-1]).write_bytes(png_content)
            return subprocess.CompletedProcess(command, 0, "", "")

        with tempfile.TemporaryDirectory() as directory:
            with patch(
                "download_team_logos.open_commons_request",
                return_value=response,
            ):
                with patch(
                    "download_team_logos.subprocess.run",
                    side_effect=fake_sips,
                ):
                    path = download_image(
                        "https://upload.wikimedia.org/example.gif",
                        Path(directory) / "team-123",
                    )

            self.assertEqual(path.suffix, ".png")
            self.assertEqual(path.read_bytes(), png_content)


if __name__ == "__main__":
    unittest.main()
