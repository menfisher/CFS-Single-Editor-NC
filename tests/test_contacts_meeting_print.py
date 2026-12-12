import tempfile
import unittest
from pathlib import Path

import fitz

from app.database import initialize_database, set_request_db_path
from app.services.address_book_pdf_service import build_address_book_pdf, matching_contacts_meetings


def _meetings() -> list[dict]:
    return [
        {"name": "TRAPPE, MD", "contacts": [{"name": "Ada Trappe"}]},
        {"name": "CONTACTS, Trappe Area", "contacts": [{"name": "Bea Contact"}]},
        {"name": "VALE", "contacts": [{"name": "Cam Vale"}]},
        {"name": "VALDESE", "contacts": [{"name": "Dee Valdese"}]},
        {"name": "CONTACTS, Vale", "contacts": [{"name": "Eve Vale List"}]},
        {"name": "CONTACTS, Valdese", "contacts": [{"name": "Fay Valdese List"}]},
        {"name": "ROCK HILL (Brown)", "contacts": [{"name": "Gil Brown"}]},
        {"name": "CONTACTS, Rock Hill Area", "contacts": [{"name": "Hal Area"}]},
        {"name": "CONTACTS, Rock Hill, SC Area", "contacts": [{"name": "Ivy SC"}]},
        {"name": "SANFORD", "contacts": [{"name": "Jo Sanford"}]},
        {"name": "CONTACTS, Fayetteville & Sanford Areas", "contacts": [{"name": "Kim Shared"}]},
        {"name": "RALEIGH/WAKE FOREST", "contacts": [{"name": "Lee Raleigh"}]},
        {"name": "CONTACTS, Raleigh Area", "contacts": [{"name": "Mo Area"}]},
        {"name": "CONTACTS, Raleigh Field", "contacts": [{"name": "Ned Field"}]},
        {"name": "MILFORD, DE", "contacts": [{"name": "Ora Milford"}]},
        {"name": "CONTACTS, Delaware", "contacts": [{"name": "Pat Delaware"}]},
    ]


class ContactsMeetingMatchTests(unittest.TestCase):
    def test_trappe_matches_trappe_area_for_either_state(self) -> None:
        meetings = _meetings()
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("TRAPPE, MD", meetings)],
            ["CONTACTS, Trappe Area"],
        )
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("TRAPPE, ME", meetings)],
            ["CONTACTS, Trappe Area"],
        )

    def test_vale_does_not_match_valdese(self) -> None:
        meetings = _meetings()
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("VALE", meetings)],
            ["CONTACTS, Vale"],
        )
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("VALDESE", meetings)],
            ["CONTACTS, Valdese"],
        )

    def test_shared_area_name_matches_each_place(self) -> None:
        meetings = _meetings()
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("SANFORD", meetings)],
            ["CONTACTS, Fayetteville & Sanford Areas"],
        )

    def test_raleigh_field_is_not_the_raleigh_meeting_list(self) -> None:
        meetings = _meetings()
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("RALEIGH/WAKE FOREST", meetings)],
            ["CONTACTS, Raleigh Area"],
        )

    def test_state_name_does_not_match_a_city_meeting(self) -> None:
        meetings = _meetings()
        self.assertEqual(matching_contacts_meetings("MILFORD, DE", meetings), [])

    def test_contacts_list_is_not_paired_with_itself(self) -> None:
        meetings = _meetings()
        self.assertEqual(matching_contacts_meetings("CONTACTS, Trappe Area", meetings), [])

    def test_hyphen_worker_suffix_still_matches_the_city_contacts_list(self) -> None:
        meetings = _meetings() + [
            {"name": "FRANKLIN - GA WORKERS", "contacts": [{"name": "Ada Franklin"}]},
            {"name": "CONTACTS, Franklin Area", "contacts": [{"name": "Bea Host"}]},
        ]
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("FRANKLIN - GA WORKERS", meetings)],
            ["CONTACTS, Franklin Area"],
        )

    def test_hyphenated_contacts_list_pairs_with_the_same_hyphenated_meeting(self) -> None:
        meetings = _meetings() + [
            {"name": "WAKE FOREST - SPANISH", "contacts": [{"name": "Ada Spanish"}]},
            {
                "name": "CONTACTS, WAKE FOREST - SPANISH AREA",
                "contacts": [{"name": "Bea Area"}],
            },
            {"name": "FRANKLIN - GA WORKERS", "contacts": [{"name": "Cam Franklin"}]},
            {
                "name": "CONTACTS, FRANKLIN - GA WORKERS AREA",
                "contacts": [{"name": "Dee Area"}],
            },
        ]
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("WAKE FOREST - SPANISH", meetings)],
            ["CONTACTS, WAKE FOREST - SPANISH AREA"],
        )
        self.assertNotIn(
            "CONTACTS, WAKE FOREST - SPANISH AREA",
            [item["name"] for item in matching_contacts_meetings("RALEIGH/WAKE FOREST", meetings)],
        )
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("FRANKLIN - GA WORKERS", meetings)],
            ["CONTACTS, FRANKLIN - GA WORKERS AREA"],
        )

    def test_field_list_does_not_pair_with_a_city_contacts_list(self) -> None:
        meetings = _meetings() + [
            {
                "name": "CHARLOTTE/ROCK HILL UNION MEETINGS",
                "is_field_end_list": True,
                "contacts": [],
            },
            {"name": "CONTACTS, Charlotte Area", "contacts": [{"name": "Bailey"}]},
        ]
        self.assertEqual(
            matching_contacts_meetings("CHARLOTTE/ROCK HILL UNION MEETINGS", meetings),
            [],
        )


class ContactsMeetingPdfTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        set_request_db_path(Path(self._tempdir.name) / "app.sqlite3")
        initialize_database()

    def tearDown(self) -> None:
        set_request_db_path(None)
        self._tempdir.cleanup()

    def test_contacts_list_prints_on_the_meeting_page(self) -> None:
        pdf = build_address_book_pdf(
            fields=[
                {
                    "name": "Maryland and Delaware",
                    "meetings": [
                        {
                            "name": "TRAPPE, MD",
                            "contacts": [{"name": "Ada Trappe", "phones": [], "addresses": []}],
                        },
                        {
                            "name": "CONTACTS, Trappe Area",
                            "contacts": [{"name": "Bea Contact", "phones": [], "addresses": []}],
                        },
                        {
                            "name": "MILFORD, DE",
                            "contacts": [{"name": "Ora Milford", "phones": [], "addresses": []}],
                        },
                    ],
                }
            ],
            meeting_preview_sections=[],
            settings={"meeting_page_mode": "one_meeting", "include_bible_study_union_info": 0},
            layout={"trim_width_in": 8.5, "trim_height_in": 11, "base_font_size_pt": 10},
            print_order_mode="default",
            print_order_json="",
        )
        document = fitz.open(stream=pdf, filetype="pdf")
        pages = [page.get_text() for page in document]
        meeting_pages = [text for text in pages if text.startswith("TRAPPE, MD")]
        self.assertEqual(len(meeting_pages), 1)
        self.assertIn("Ada Trappe", meeting_pages[0])
        self.assertIn("CONTACTS, Trappe Area", meeting_pages[0])
        self.assertIn("Bea Contact", meeting_pages[0])
        self.assertNotIn("Ora Milford", meeting_pages[0])
        self.assertFalse(any(text.startswith("CONTACTS, Trappe Area") for text in pages))
        self.assertTrue(any(text.startswith("MILFORD, DE") and "Bea Contact" not in text for text in pages))
        meeting_page = next(page for page in document if page.get_text().startswith("TRAPPE, MD"))
        positions = {}
        boxes = {}
        for block in meeting_page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                if text in {"Ada Trappe", "CONTACTS, Trappe Area", "Bea Contact"} or text.startswith("Maryland and Delaware - Page"):
                    positions[text] = line["bbox"][1]
                    boxes[text] = line["bbox"]
        self.assertLess(positions["Ada Trappe"], positions["CONTACTS, Trappe Area"])
        gap = positions["CONTACTS, Trappe Area"] - positions["Ada Trappe"]
        self.assertGreater(gap, 80)
        self.assertLess(positions["CONTACTS, Trappe Area"], positions["Bea Contact"])
        footer_key = next(key for key in positions if key.startswith("Maryland and Delaware - Page"))
        self.assertLess(positions["Bea Contact"], positions[footer_key])
        self.assertLess(positions[footer_key] - positions["Bea Contact"], 80)
        self.assertGreaterEqual(boxes[footer_key][1] - boxes["Bea Contact"][3], (0.0625 * 72) - 1.0)

    def test_hyphenated_contacts_list_sits_on_its_meeting_page_above_the_footer(self) -> None:
        pdf = build_address_book_pdf(
            fields=[
                {
                    "name": "NC Eastern Field/Raleigh",
                    "meetings": [
                        {
                            "name": "WAKE FOREST - SPANISH",
                            "contacts": [{"name": "Ada Host", "phones": [], "addresses": []}],
                        },
                        {
                            "name": "CONTACTS, WAKE FOREST - SPANISH AREA",
                            "contacts": [
                                {
                                    "name": "BELTRAN, Adriana",
                                    "phones": [],
                                    "addresses": [{"text": "5620 Mial Plantation Rd, Raleigh, NC 27610-9766"}],
                                }
                            ],
                        },
                        {
                            "name": "RALEIGH/WAKE FOREST",
                            "contacts": [{"name": "Lee Raleigh", "phones": [], "addresses": []}],
                        },
                    ],
                }
            ],
            meeting_preview_sections=[],
            settings={"meeting_page_mode": "one_meeting", "include_bible_study_union_info": 0},
            layout={
                "trim_width_in": 2.91,
                "trim_height_in": 4.85,
                "base_font_size_pt": 6,
                "line_height": 1.08,
                "margin_bottom_in": 0,
                "font_family": "Verdana",
            },
            print_order_mode="default",
            print_order_json="",
        )
        document = fitz.open(stream=pdf, filetype="pdf")
        pages = [page.get_text() for page in document]
        spanish = next(text for text in pages if text.startswith("WAKE FOREST - SPANISH"))
        self.assertIn("CONTACTS, WAKE FOREST - SPANISH AREA", spanish)
        self.assertIn("BELTRAN, Adriana", spanish)
        self.assertFalse(any(text.startswith("CONTACTS, WAKE FOREST - SPANISH AREA") for text in pages))
        self.assertTrue(all("BELTRAN" not in text for text in pages if text.startswith("RALEIGH/WAKE FOREST")))
        meeting_page = next(page for page in document if page.get_text().startswith("WAKE FOREST - SPANISH"))
        footer = None
        beltran_bottom = 0.0
        for block in meeting_page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                if text.startswith("NC Eastern Field/Raleigh - Page"):
                    footer = line["bbox"]
                elif "27610" in text or text.startswith("BELTRAN"):
                    beltran_bottom = max(beltran_bottom, line["bbox"][3])
        self.assertIsNotNone(footer)
        gap = footer[1] - beltran_bottom
        self.assertGreaterEqual(gap, (0.0625 * 72) - 1.0)
        self.assertLess(gap, (0.0625 * 72) + 12.0)

    def test_contacts_list_keeps_a_sixteenth_inch_above_the_footer_when_the_page_is_full(self) -> None:
        contacts = [
            {
                "name": f"Host {index:02d}",
                "phones": [],
                "addresses": [{"text": f"{100 + index} Main St, Town, NC 28000"}],
            }
            for index in range(12)
        ]
        pdf = build_address_book_pdf(
            fields=[
                {
                    "name": "NC Western Field/Charlotte",
                    "meetings": [
                        {
                            "name": "GASTONIA",
                            "contacts": [{"name": "Ada Host", "phones": [], "addresses": []}],
                        },
                        {
                            "name": "CONTACTS, Gastonia Area",
                            "contacts": contacts,
                        },
                    ],
                }
            ],
            meeting_preview_sections=[],
            settings={"meeting_page_mode": "one_meeting", "include_bible_study_union_info": 0},
            layout={
                "trim_width_in": 2.91,
                "trim_height_in": 4.85,
                "base_font_size_pt": 6,
                "line_height": 1.08,
                "margin_bottom_in": 0,
            },
            print_order_mode="default",
            print_order_json="",
        )
        document = fitz.open(stream=pdf, filetype="pdf")
        found_contacts_page = False
        for page in document:
            lines = []
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                    if text:
                        lines.append((text, line["bbox"]))
            if not any(text.startswith("CONTACTS, Gastonia Area") for text, _ in lines):
                continue
            found_contacts_page = True
            footer = next(
                (bbox for text, bbox in lines if text.startswith("NC Western Field/Charlotte - Page")),
                None,
            )
            self.assertIsNotNone(footer)
            content = [bbox for text, bbox in lines if not text.startswith("NC Western Field/Charlotte - Page")]
            self.assertTrue(content)
            lowest_bottom = max(bbox[3] for bbox in content)
            self.assertGreaterEqual(footer[1] - lowest_bottom, (0.0625 * 72) - 1.0)
        self.assertTrue(found_contacts_page)

    def test_contacts_list_stays_on_the_meeting_page_when_footer_gap_is_reserved(self) -> None:
        area_contacts = [
            {
                "name": f"Host {index:02d}",
                "phones": [{"value": "704-555-0100", "type": "M"}],
                "addresses": [{"text": f"{4000 + index} Dallas Cherryville Hwy, Bessemer City, NC 28016-7726"}],
            }
            for index in range(5)
        ]
        pdf = build_address_book_pdf(
            fields=[
                {
                    "name": "NC Western Field/Charlotte",
                    "meetings": [
                        {
                            "name": "GASTONIA",
                            "contacts": [
                                {
                                    "name": "Ada Host",
                                    "phones": [],
                                    "addresses": [{"text": "116 Marquette Dr, Mt Holly, NC 28120"}],
                                }
                            ],
                        },
                        {
                            "name": "CONTACTS, Gastonia Area",
                            "contacts": area_contacts,
                        },
                    ],
                }
            ],
            meeting_preview_sections=[
                {
                    "field": "NC Western Field/Charlotte",
                    "meeting": "GASTONIA",
                    "rows": [
                        {
                            "kind": "cells",
                            "cells": [{"html": "Bible study alternates:", "col_start": 1, "col_span": 28}],
                        },
                        {
                            "kind": "cells",
                            "cells": [{"html": "Union Meeting see page 12", "col_start": 1, "col_span": 28}],
                        },
                    ],
                }
            ],
            settings={"meeting_page_mode": "one_meeting", "include_bible_study_union_info": 1},
            layout={
                "trim_width_in": 2.91,
                "trim_height_in": 4.85,
                "base_font_size_pt": 6,
                "line_height": 1.08,
                "margin_bottom_in": 0,
                "font_family": "Verdana",
            },
            print_order_mode="default",
            print_order_json="",
        )
        document = fitz.open(stream=pdf, filetype="pdf")
        pages = [page.get_text() for page in document]
        together = [
            text
            for text in pages
            if text.startswith("GASTONIA") and "CONTACTS, Gastonia Area" in text
        ]
        self.assertEqual(len(together), 1, pages)
        self.assertIn("Ada Host", together[0])
        self.assertIn("Host 00", together[0])
        self.assertIn("Host 04", together[0])

    def _pocket_contacts_pdf(self, area_contacts: list[dict], host_contacts: list[dict] | None = None):
        return build_address_book_pdf(
            fields=[
                {
                    "name": "NC Western Field/Charlotte",
                    "meetings": [
                        {
                            "name": "GASTONIA",
                            "contacts": host_contacts
                            or [
                                {
                                    "name": "Ada Host",
                                    "phones": [],
                                    "addresses": [{"text": "116 Marquette Dr, Mt Holly, NC 28120"}],
                                }
                            ],
                        },
                        {
                            "name": "CONTACTS, Gastonia Area",
                            "contacts": area_contacts,
                        },
                    ],
                }
            ],
            meeting_preview_sections=[
                {
                    "field": "NC Western Field/Charlotte",
                    "meeting": "GASTONIA",
                    "rows": [
                        {
                            "kind": "cells",
                            "cells": [{"html": "Bible study alternates:", "col_start": 1, "col_span": 28}],
                        },
                        {
                            "kind": "cells",
                            "cells": [{"html": "Union Meeting see page 64", "col_start": 1, "col_span": 28}],
                        },
                    ],
                }
            ],
            settings={"meeting_page_mode": "one_meeting", "include_bible_study_union_info": 1},
            layout={
                "trim_width_in": 2.91,
                "trim_height_in": 4.85,
                "base_font_size_pt": 6,
                "line_height": 1.08,
                "margin_bottom_in": 0,
                "font_family": "Verdana",
            },
            print_order_mode="default",
            print_order_json="",
        )

    def test_short_contacts_list_sits_just_above_the_footer(self) -> None:
        pdf = self._pocket_contacts_pdf(
            [
                {
                    "name": "BROTHERTON, Katie & Matt",
                    "children": ["Waylon", "Madilyn"],
                    "phones": [],
                    "addresses": [{"text": "220 St Paul Church Rd, Lawndale, NC 28090"}],
                }
            ]
        )
        page = next(
            item
            for item in fitz.open(stream=pdf, filetype="pdf")
            if item.get_text().startswith("GASTONIA") and "CONTACTS, Gastonia Area" in item.get_text()
        )
        footer = None
        lowest_bottom = 0.0
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                if text.startswith("NC Western Field/Charlotte - Page"):
                    footer = line["bbox"]
                elif text:
                    lowest_bottom = max(lowest_bottom, line["bbox"][3])
        self.assertIsNotNone(footer)
        gap = footer[1] - lowest_bottom
        self.assertGreaterEqual(gap, (0.0625 * 72) - 1.0)
        self.assertLess(gap, (0.0625 * 72) + 12.0)

    def test_extra_address_line_does_not_move_contacts_off_the_meeting_page(self) -> None:
        others = [
            {
                "name": f"Host {index:02d}",
                "phones": [{"value": "704-555-0100", "type": "M"}],
                "addresses": [{"text": f"{4000 + index} Dallas Cherryville Hwy, Bessemer City, NC 28016-7726"}],
            }
            for index in range(4)
        ]
        child_contact = {
            "name": "BROTHERTON, Katie & Matt",
            "children": ["Waylon", "Madilyn", "Test child"],
            "phones": [],
            "addresses": [{"text": "220 St Paul Church Rd, Lawndale, NC 28090"}],
        }
        address_contact = {
            "name": "BROTHERTON, Katie & Matt",
            "children": ["Waylon", "Madilyn"],
            "phones": [],
            "addresses": [
                {"text": "220 St Paul Church Rd, Lawndale, NC 28090"},
                {
                    "text": "123 Main, Test, NC 00000",
                    "address_type": "TEST",
                },
            ],
        }
        for contact in (child_contact, address_contact):
            pages = [page.get_text() for page in fitz.open(stream=self._pocket_contacts_pdf(others + [contact]), filetype="pdf")]
            together = [
                text
                for text in pages
                if text.startswith("GASTONIA") and "CONTACTS, Gastonia Area" in text
            ]
            self.assertEqual(len(together), 1, contact["name"])
            self.assertIn("BROTHERTON", together[0])

    def test_last_contacts_family_uses_the_empty_space_above_the_footer(self) -> None:
        hosts = [
            {
                "name": f"Host Family {index:02d}",
                "phones": [{"value": "704-555-0100", "type": "M"}],
                "addresses": [{"text": f"{100 + index} Marquette Dr, Mt Holly, NC 28120"}],
            }
            for index in range(10)
        ]
        area_contacts = [
            {
                "name": "BROTHERTON, Katie & Matt",
                "children": ["Waylon", "Madilyn", "Test child"],
                "phones": [{"value": "704-555-0147", "type": "M"}],
                "addresses": [
                    {"text": "220 St Paul Church Rd, Lawndale, NC 28090"},
                    {"text": "123 Main, Test, NC 00000", "address_type": "test"},
                    {"text": "1 Extra Line Rd, Test, NC 00000", "address_type": "x0"},
                ],
            },
            {
                "name": "PASOUR, Sam & Melissa",
                "phones": [{"value": "704-555-0540", "type": "S"}],
                "addresses": [
                    {"text": "4023 Dallas Cherryville Hwy/Hwy 279, Bessemer City, NC 28016-7726"}
                ],
            },
            {
                "name": "RUDISILL, Jim & Mary Anne",
                "phones": [{"value": "704-555-0775", "type": "J"}],
                "addresses": [{"text": "4028 Dallas Cherryville Hwy, Bessemer City, NC 28016-7726"}],
            },
            {
                "name": "RUDISILL, John & Angie",
                "children": ["Emily", "Sarah"],
                "phones": [{"value": "704-555-0351", "type": "J"}],
                "addresses": [{"text": "147 Pasour Mountain Rd, Bessemer City, NC 28016-7796"}],
            },
            {
                "name": "TODD, Deanna (Anderson) & Jeff",
                "phones": [{"value": "704-555-0513", "type": "D"}],
                "addresses": [{"text": "150 Pasour Mountain Rd, Bessemer City, NC 28016-7796"}],
            },
        ]
        pdf = self._pocket_contacts_pdf(area_contacts, host_contacts=hosts)
        document = fitz.open(stream=pdf, filetype="pdf")
        contacts_page = next(
            page
            for page in document
            if "CONTACTS, Gastonia Area" in page.get_text()
        )
        text = contacts_page.get_text()
        self.assertIn("TODD, Deanna", text)
        self.assertNotIn("GASTONIA - (continued)", text)
        footer = None
        lowest_bottom = 0.0
        for block in contacts_page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                line_text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                if line_text.startswith("NC Western Field/Charlotte - Page"):
                    footer = line["bbox"]
                elif line_text:
                    lowest_bottom = max(lowest_bottom, line["bbox"][3])
        self.assertIsNotNone(footer)
        gap = footer[1] - lowest_bottom
        self.assertGreaterEqual(gap, (0.0625 * 72) - 1.0)
        self.assertLess(gap, (0.0625 * 72) + 12.0)


if __name__ == "__main__":
    unittest.main()
