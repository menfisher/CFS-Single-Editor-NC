import tempfile
import unittest
from pathlib import Path

import fitz

from app.database import initialize_database, set_request_db_path
from app.services.address_book_pdf_service import (
    _address_label_print_runs,
    _styled_address_label_width,
    _text_width,
    build_address_book_pdf,
)
from app.services.address_format import (
    ADDRESS_BOOK_LABEL_SEPARATOR,
    address_display_lines,
    address_label_html,
    address_label_plain,
    address_label_stored,
    address_label_style_runs,
    normalize_address_label,
)
from app.services.google_sync_service import _prefer_local_address_label


class AddressLabelFormatTests(unittest.TestCase):
    def test_plain_label_drops_markup(self) -> None:
        self.assertEqual(address_label_plain("<strong>Lake</strong> &amp; <em>Cabin</em>"), "Lake & Cabin")
        self.assertEqual(address_label_plain("  Home  "), "Home")

    def test_stored_label_keeps_bold_italic_underline_only(self) -> None:
        self.assertEqual(
            address_label_stored("<b>Lake</b> <i>House</i> <u>Mail</u>"),
            "<strong>Lake</strong> <em>House</em> <u>Mail</u>",
        )
        self.assertEqual(address_label_stored("<script>alert(1)</script>Lake"), "Lake")
        self.assertEqual(address_label_stored("<img src=x onerror=alert(1)>Work"), "Work")
        self.assertEqual(address_label_stored("<strong></strong>"), "")
        self.assertEqual(address_label_stored("Home"), "Home")

    def test_html_renderer_is_safe_markup(self) -> None:
        rendered = address_label_html("<em>Cabin</em><script>nope</script>")
        self.assertEqual(str(rendered), "<em>Cabin</em>")
        self.assertIn("Markup", type(rendered).__name__)

    def test_print_label_uses_plain_text(self) -> None:
        self.assertEqual(normalize_address_label("<strong>Work</strong>"), "Work")
        self.assertEqual(normalize_address_label("<em>Home</em>"), "")
        lines = address_display_lines(
            street_address="1 Main St",
            city="Austin",
            region="TX",
            postal_code="78701",
            label="<strong>Lake</strong>",
        )
        self.assertTrue(lines)
        self.assertTrue(lines[0].startswith("Lake:"))
        self.assertNotIn("<", "\n".join(lines))
        book_lines = address_display_lines(
            street_address="1 Main St",
            city="Austin",
            region="TX",
            postal_code="78701",
            label="<strong>Cabin</strong>",
            separator=ADDRESS_BOOK_LABEL_SEPARATOR,
        )
        self.assertTrue(book_lines[0].startswith("Cabin - "))
        self.assertNotIn("<", "\n".join(book_lines))

    def test_style_runs_keep_bold_italic_and_underline(self) -> None:
        self.assertEqual(address_label_style_runs("Lake House"), [])
        self.assertEqual(address_label_style_runs("<em>Home</em>"), [
            {"text": "Home", "bold": False, "italic": True, "underline": False},
        ])
        self.assertEqual(
            address_label_style_runs("<strong>Lake</strong> <em><u>House</u></em>"),
            [
                {"text": "Lake", "bold": True, "italic": False, "underline": False},
                {"text": " ", "bold": False, "italic": False, "underline": False},
                {"text": "House", "bold": False, "italic": True, "underline": True},
            ],
        )

    def test_print_runs_omit_home_and_measure_bold_wider(self) -> None:
        self.assertEqual(_address_label_print_runs("<strong>Home</strong>"), ("", []))
        plain, runs = _address_label_print_runs("<strong>Lake</strong> <em><u>House</u></em>")
        self.assertEqual(plain, "Lake House")
        self.assertTrue(runs[0]["bold"])
        self.assertTrue(runs[2]["underline"])
        line = "Lake House - 1 Main St"
        plain_width = _text_width(line, 10, "Arial")
        styled_width = _styled_address_label_width(
            line,
            plain,
            runs,
            10,
            "Arial",
            lambda value, size: _text_width(value, size, "Arial"),
        )
        self.assertGreater(styled_width, plain_width)

    def test_pdf_prints_formatted_address_label(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        set_request_db_path(Path(self._tempdir.name) / "app.sqlite3")
        initialize_database()
        label = "<strong>Lake</strong> <em><u>House</u></em>"
        try:
            pdf = build_address_book_pdf(
                fields=[
                    {
                        "name": "NC Eastern",
                        "meetings": [
                            {
                                "name": "OXFORD",
                                "contacts": [
                                    {
                                        "name": "GREEN, Ward",
                                        "phones": [],
                                        "addresses": [],
                                        "address_entries": [
                                            {
                                                "text": "2424 Woods Loop, Hurdle Mills NC 27541",
                                                "address_type": "Lake House",
                                                "address_type_html": label,
                                                "street_address": "2424 Woods Loop",
                                                "city": "Hurdle Mills",
                                                "region": "NC",
                                                "postal_code": "27541",
                                            },
                                            {
                                                "text": "1 Oak St, Durham NC 27701",
                                                "address_type": "<em>Home</em>",
                                                "address_type_html": "<em>Home</em>",
                                                "street_address": "1 Oak St",
                                                "city": "Durham",
                                                "region": "NC",
                                                "postal_code": "27701",
                                            },
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
                meeting_preview_sections=[],
                settings={
                    "meeting_page_mode": "one_meeting",
                    "include_bible_study_union_info": 0,
                    "address_italic": 0,
                    "address_align": "left",
                },
                layout={"trim_width_in": 8.5, "trim_height_in": 11, "base_font_size_pt": 10, "font_family": "Arial"},
                print_order_mode="default",
                print_order_json="",
            )
        finally:
            set_request_db_path(None)
            self._tempdir.cleanup()
        document = fitz.open(stream=pdf, filetype="pdf")
        page = next(item for item in document if "GREEN" in item.get_text())
        text = page.get_text()
        self.assertIn("Lake", text)
        self.assertIn("House", text)
        self.assertIn(" - ", text)
        self.assertNotIn("Lake:", text)
        self.assertNotIn("Home:", text)
        self.assertNotIn("Home -", text)
        spans = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                spans.extend(line.get("spans", []))

        def flags(span: dict) -> int:
            return int(span.get("flags") or 0)

        lake = next(span for span in spans if span.get("text") == "Lake")
        house = next(span for span in spans if span.get("text") == "House")
        street = next(span for span in spans if "2424" in str(span.get("text") or ""))
        self.assertTrue(str(street.get("text") or "").startswith(" - "), street)
        self.assertTrue(flags(lake) & 16, lake)
        self.assertFalse(flags(lake) & 2, lake)
        self.assertTrue(flags(house) & 2, house)
        self.assertFalse(flags(house) & 16, house)
        self.assertFalse(flags(street) & 2, street)
        self.assertFalse(flags(street) & 16, street)
        house_box = fitz.Rect(house["bbox"])
        underline = False
        for drawing in page.get_drawings():
            rect = drawing.get("rect")
            if rect is None:
                continue
            if abs(rect.y0 - rect.y1) > 1.5:
                continue
            if rect.x0 >= house_box.x0 - 1 and rect.x1 <= house_box.x1 + 1 and house_box.y0 - 2 <= rect.y0 <= house_box.y1 + 3:
                underline = True
                break
        self.assertTrue(underline, "expected an underline rule under House")

    def test_google_import_keeps_matching_formatted_label(self) -> None:
        used: set[int] = set()
        local = [{"address_type": "<em>Summer</em>"}, {"address_type": "Mail"}]
        self.assertEqual(_prefer_local_address_label("Summer", local, used), "<em>Summer</em>")
        self.assertEqual(_prefer_local_address_label("Mail", local, used), "Mail")
        self.assertEqual(_prefer_local_address_label("Winter", local, used), "Winter")


if __name__ == "__main__":
    unittest.main()
