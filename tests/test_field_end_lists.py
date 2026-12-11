import json
import tempfile
import unittest
from pathlib import Path

import fitz

from app.database import fetch_all, fetch_one, get_connection, initialize_database, set_request_db_path
from app.routes.address_book import _address_book_pdf_fields_from_context
from app.services.address_book_pdf_service import (
    build_address_book_pdf,
    matching_contacts_meetings,
    order_address_book_fields,
)
from app.services.field_end_list_service import (
    add_field_end_list,
    convert_meetings_to_field_end_lists,
    delete_field_end_list,
    is_field_end_list,
    rename_field_end_list,
    reorder_field_end_lists,
)
from app.services.field_list_service import _field_list_picker_payload
from app.services.backup_service import restore_meetingdata_backup_payload
from app.services.meeting_v2_service import (
    add_meeting_v2_cell,
    create_meeting_v2_section,
    delete_meeting_v2_section,
    get_meeting_v2_filter_options,
    get_meeting_v2_section_editor,
    list_meeting_v2_sections,
)


class FieldEndListServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        set_request_db_path(Path(self._tempdir.name) / "app.sqlite3")
        initialize_database()

    def tearDown(self) -> None:
        set_request_db_path(None)
        self._tempdir.cleanup()

    def test_add_and_reorder_field_lists(self) -> None:
        add_field_end_list("NC Western Field", "Workers")
        add_field_end_list("NC Western Field", "Friends")
        add_field_end_list("NC Western Field", "Contacts")
        lists = reorder_field_end_lists(
            "NC Western Field",
            ["Friends", "Contacts", "Workers"],
        )
        self.assertEqual(
            [item["list_name"] for item in lists],
            ["Friends", "Contacts", "Workers"],
        )

    def test_add_field_list_opens_a_meetingdata_section(self) -> None:
        saved = add_field_end_list("NC Western Field", "Workers")
        section_id = int(saved.get("section_id") or 0)
        self.assertGreater(section_id, 0)
        self.assertEqual(saved.get("editor_url"), f"/meetings/v2/sections/{section_id}/editor#row-1")
        section = fetch_one(
            """
            SELECT field_name, meeting_name
            FROM meeting_sections_v2
            WHERE id = ?
            """,
            (section_id,),
        )
        self.assertIsNotNone(section)
        self.assertEqual(section["field_name"], "NC Western Field")
        self.assertEqual(section["meeting_name"], "Workers")
        listed = list_meeting_v2_sections("", "NC Western Field", "")
        self.assertIn("Workers", [item["meeting_name"] for item in listed])
        self.assertEqual(
            fetch_all(
                """
                SELECT value
                FROM contact_assignment_options
                WHERE kind = 'meeting' AND value = ?
                """,
                ("Workers",),
            ),
            [],
        )

    def test_existing_meeting_converts_to_a_field_list_without_losing_rows(self) -> None:
        section_id = create_meeting_v2_section("Maryland/Delaware", "BIBLE STUDIES 2026")
        row_id = get_meeting_v2_section_editor(section_id)["rows"][0]["id"]
        add_meeting_v2_cell(section_id, row_id)
        cell_count = len(fetch_all("SELECT id FROM meeting_row_cells_v2 WHERE row_id = ?", (row_id,)))
        self.assertGreater(cell_count, 0)
        saved = add_field_end_list("Maryland/Delaware", "bible studies 2026")
        self.assertEqual(int(saved.get("section_id") or 0), section_id)
        self.assertEqual(saved.get("list_name"), "BIBLE STUDIES 2026")
        self.assertTrue(is_field_end_list("Maryland/Delaware", "BIBLE STUDIES 2026"))
        self.assertEqual(
            len(fetch_all("SELECT id FROM meeting_row_cells_v2 WHERE row_id = ?", (row_id,))),
            cell_count,
        )

    def test_convert_meetings_to_field_lists_keeps_requested_order(self) -> None:
        create_meeting_v2_section("Maryland/Delaware", "BIBLE STUDIES 2026")
        create_meeting_v2_section("Maryland/Delaware", "UNION MEETING - BALTIMORE & DC")
        create_meeting_v2_section("Maryland/Delaware", "UNION MEETING - EASTERN SHORE")
        create_meeting_v2_section("Maryland/Delaware", "UNION MEETING - NW VA")
        lists = convert_meetings_to_field_end_lists(
            "Maryland/Delaware",
            [
                "BIBLE STUDIES 2026",
                "UNION MEETING - BALTIMORE & DC",
                "UNION MEETING - EASTERN SHORE",
                "UNION MEETING - NW VA",
            ],
        )
        self.assertEqual(
            [item["list_name"] for item in lists],
            [
                "BIBLE STUDIES 2026",
                "UNION MEETING - BALTIMORE & DC",
                "UNION MEETING - EASTERN SHORE",
                "UNION MEETING - NW VA",
            ],
        )

    def test_orphaned_field_list_gets_a_meetingdata_section(self) -> None:
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO field_end_lists (field_name, list_name, sort_order)
                VALUES ('NC Eastern Field/Raleigh', 'Field list 1', 1)
                """
            )
            conn.commit()
        saved = add_field_end_list("NC Eastern Field/Raleigh", "Field List 1")
        section_id = int(saved.get("section_id") or 0)
        self.assertGreater(section_id, 0)
        self.assertEqual(saved.get("list_name"), "Field list 1")
        section = fetch_one(
            """
            SELECT field_name, meeting_name
            FROM meeting_sections_v2
            WHERE id = ?
            """,
            (section_id,),
        )
        self.assertEqual(section["field_name"], "NC Eastern Field/Raleigh")
        self.assertEqual(section["meeting_name"], "Field list 1")
        listed = list_meeting_v2_sections("", "NC Eastern Field/Raleigh", "")
        self.assertIn("Field list 1", [item["meeting_name"] for item in listed])

    def test_rename_and_delete_field_list_updates_meetingdata(self) -> None:
        add_field_end_list("NC Eastern Field/Raleigh", "Temp Organize List")
        renamed = rename_field_end_list(
            "NC Eastern Field/Raleigh",
            "Temp Organize List",
            "Temp Organize Renamed",
        )
        self.assertEqual(renamed["list_name"], "Temp Organize Renamed")
        self.assertEqual(renamed["old_list_name"], "Temp Organize List")
        listed = list_meeting_v2_sections("", "NC Eastern Field/Raleigh", "")
        names = [item["meeting_name"] for item in listed]
        self.assertIn("Temp Organize Renamed", names)
        self.assertNotIn("Temp Organize List", names)
        section = fetch_one(
            """
            SELECT meeting_name
            FROM meeting_sections_v2
            WHERE id = ?
            """,
            (int(renamed["section_id"]),),
        )
        self.assertEqual(section["meeting_name"], "Temp Organize Renamed")
        removed = delete_field_end_list("NC Eastern Field/Raleigh", "Temp Organize Renamed")
        self.assertEqual(removed["value"], "Temp Organize Renamed")
        listed_after = list_meeting_v2_sections("", "NC Eastern Field/Raleigh", "")
        self.assertNotIn("Temp Organize Renamed", [item["meeting_name"] for item in listed_after])
        self.assertIsNone(
            fetch_one(
                """
                SELECT id
                FROM meeting_sections_v2
                WHERE field_name = ? AND meeting_name = ?
                """,
                ("NC Eastern Field/Raleigh", "Temp Organize Renamed"),
            )
        )

    def test_deleting_meetingdata_section_removes_field_list_so_it_does_not_return(self) -> None:
        saved = add_field_end_list("Convention Dates", "2026 CALENDAR")
        section_id = int(saved.get("section_id") or 0)
        self.assertGreater(section_id, 0)
        delete_meeting_v2_section(section_id)
        listed = list_meeting_v2_sections("", "Convention Dates", "")
        self.assertNotIn("2026 CALENDAR", [item["meeting_name"] for item in listed])
        self.assertFalse(is_field_end_list("Convention Dates", "2026 CALENDAR"))

    def test_legacy_meetingdata_restore_drops_field_lists_missing_from_backup(self) -> None:
        keep = create_meeting_v2_section("Convention Dates", "VA & NC ANNUAL MEETINGS")
        add_field_end_list("Convention Dates", "2026 CALENDAR")
        add_field_end_list("Convention Dates", "2027 CALENDAR")
        add_field_end_list("Convention Dates", "2028 CALENDAR")
        restore_meetingdata_backup_payload(
            {
                "format": "contactsfreeshare.meetingdata.backup.v1",
                "backup_kind": "meetingdata",
                "tables": {
                    "meeting_sections_v2": [
                        {
                            "id": keep,
                            "field_name": "Convention Dates",
                            "meeting_name": "VA & NC ANNUAL MEETINGS",
                            "sort_order": 1,
                            "source_legacy_start_row": None,
                            "source_legacy_end_row": None,
                            "notes": "",
                        }
                    ],
                    "meeting_section_name_options": [
                        {"kind": "field", "value": "Convention Dates"},
                        {"kind": "meeting", "value": "VA & NC ANNUAL MEETINGS"},
                    ],
                },
            }
        )
        listed = list_meeting_v2_sections("", "Convention Dates", "")
        names = [item["meeting_name"] for item in listed]
        self.assertNotIn("2026 CALENDAR", names)
        self.assertNotIn("2027 CALENDAR", names)
        self.assertNotIn("2028 CALENDAR", names)
        self.assertFalse(is_field_end_list("Convention Dates", "2026 CALENDAR"))
        self.assertIsNotNone(
            fetch_one(
                """
                SELECT id
                FROM meeting_sections_v2
                WHERE field_name = ? AND meeting_name = ?
                """,
                ("Convention Dates", "VA & NC ANNUAL MEETINGS"),
            )
        )

    def test_meetingdata_dropdown_keeps_organized_field_list_order(self) -> None:
        create_meeting_v2_section("NC Western Field", "ASHEVILLE")
        add_field_end_list("NC Western Field", "Workers")
        add_field_end_list("NC Western Field", "Friends")
        add_field_end_list("NC Western Field", "Contacts")
        reorder_field_end_lists("NC Western Field", ["Friends", "Contacts", "Workers"])
        filters = get_meeting_v2_filter_options("NC Western Field")
        self.assertEqual(
            filters["meetings_by_field"]["NC Western Field"],
            ["ASHEVILLE", "Friends", "Contacts", "Workers"],
        )
        self.assertEqual(
            filters["meetings"][-3:],
            ["Friends", "Contacts", "Workers"],
        )
        listed = [item["meeting_name"] for item in list_meeting_v2_sections("", "NC Western Field", "")]
        self.assertEqual(
            [name for name in listed if name in {"Friends", "Contacts", "Workers"}],
            ["Friends", "Contacts", "Workers"],
        )
        self.assertNotEqual(
            [name for name in listed if name in {"Friends", "Contacts", "Workers"}],
            ["Contacts", "Friends", "Workers"],
        )

    def test_picker_prints_field_lists_after_meetings(self) -> None:
        add_field_end_list("NC Western Field", "Workers")
        add_field_end_list("NC Western Field", "Friends")
        reorder_field_end_lists("NC Western Field", ["Friends", "Workers"])
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO contacts (family_name, given_name, fields_text, meetings_text)
                VALUES
                  ('Avery', 'Ann', 'NC Western Field', 'ASHEVILLE'),
                  ('Baker', 'Ben', 'NC Western Field', 'GASTONIA'),
                  ('Cole', 'Cam', 'NC Western Field', 'Workers'),
                  ('Dale', 'Dee', 'NC Western Field', 'Friends')
                """
            )
            conn.commit()
        field = _field_list_picker_payload()["fields"][0]
        self.assertEqual(
            [meeting["name"] for meeting in field["meetings"]],
            ["ASHEVILLE", "GASTONIA", "Friends", "Workers"],
        )
        self.assertEqual(
            [bool(meeting.get("is_field_end_list")) for meeting in field["meetings"]],
            [False, False, True, True],
        )

    def test_picker_includes_field_lists_without_contacts(self) -> None:
        add_field_end_list("NC Western Field", "Workers")
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO contacts (family_name, given_name, fields_text, meetings_text)
                VALUES ('Avery', 'Ann', 'NC Western Field', 'ASHEVILLE')
                """
            )
            conn.commit()
        field = _field_list_picker_payload()["fields"][0]
        self.assertEqual(
            [meeting["name"] for meeting in field["meetings"]],
            ["ASHEVILLE", "Workers"],
        )
        workers = field["meetings"][1]
        self.assertTrue(workers.get("is_field_end_list"))
        self.assertEqual(workers.get("contacts"), [])


class FieldEndListPdfTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        set_request_db_path(Path(self._tempdir.name) / "app.sqlite3")
        initialize_database()

    def tearDown(self) -> None:
        set_request_db_path(None)
        self._tempdir.cleanup()

    def test_pdf_keeps_organized_field_list_order_when_payload_omits_it(self) -> None:
        add_field_end_list("NC Western Field", "Workers")
        add_field_end_list("NC Western Field", "Friends")
        reorder_field_end_lists("NC Western Field", ["Workers", "Friends"])
        ordered = order_address_book_fields(
            [
                {
                    "name": "NC Western Field",
                    "meetings": [
                        {"name": "ASHEVILLE", "contacts": []},
                        {"name": "Friends", "is_field_end_list": True, "contacts": []},
                        {"name": "Workers", "is_field_end_list": True, "contacts": []},
                    ],
                }
            ],
            "alphabetical",
            "",
        )
        self.assertEqual(
            [meeting["name"] for meeting in ordered[0]["meetings"]],
            ["ASHEVILLE", "Workers", "Friends"],
        )
        previewed = _address_book_pdf_fields_from_context(
            {
                "field_list_picker_json": json.dumps(
                    {
                        "fields": [
                            {
                                "name": "NC Western Field",
                                "meetings": [
                                    {
                                        "name": "Workers",
                                        "is_field_end_list": True,
                                        "field_end_list_order": 1,
                                        "contacts": [],
                                    },
                                    {
                                        "name": "Friends",
                                        "is_field_end_list": True,
                                        "field_end_list_order": 2,
                                        "contacts": [],
                                    },
                                ],
                            }
                        ]
                    }
                )
            }
        )
        self.assertEqual(previewed[0]["meetings"][0]["field_end_list_order"], 1)
        self.assertEqual(previewed[0]["meetings"][1]["field_end_list_order"], 2)
        pdf = build_address_book_pdf(
            fields=[
                {
                    "name": "NC Western Field",
                    "meetings": [
                        {
                            "name": "ASHEVILLE",
                            "contacts": [{"name": "Ann Avery", "phones": [], "addresses": []}],
                        },
                        {
                            "name": "Friends",
                            "is_field_end_list": True,
                            "contacts": [{"name": "Dee Dale", "phones": [], "addresses": []}],
                        },
                        {
                            "name": "Workers",
                            "is_field_end_list": True,
                            "contacts": [{"name": "Cam Cole", "phones": [], "addresses": []}],
                        },
                    ],
                }
            ],
            meeting_preview_sections=[],
            settings={"meeting_page_mode": "one_meeting", "include_bible_study_union_info": 0},
            layout={"trim_width_in": 8.5, "trim_height_in": 11, "base_font_size_pt": 10},
            print_order_mode="alphabetical",
            print_order_json="",
        )
        document = fitz.open(stream=pdf, filetype="pdf")
        headings = []
        for page in document:
            text = page.get_text().strip()
            first_line = text.splitlines()[0] if text else ""
            if first_line in {"ASHEVILLE", "GASTONIA", "Workers", "Friends"}:
                headings.append(first_line)
        self.assertEqual(headings, ["ASHEVILLE", "Workers", "Friends"])

    def test_field_lists_print_after_the_fields_meetings(self) -> None:
        pdf = build_address_book_pdf(
            fields=[
                {
                    "name": "NC Western Field",
                    "meetings": [
                        {
                            "name": "ASHEVILLE",
                            "contacts": [{"name": "Ann Avery", "phones": [], "addresses": []}],
                        },
                        {
                            "name": "GASTONIA",
                            "contacts": [{"name": "Ben Baker", "phones": [], "addresses": []}],
                        },
                        {
                            "name": "Friends",
                            "is_field_end_list": True,
                            "field_end_list_order": 1,
                            "contacts": [{"name": "Dee Dale", "phones": [], "addresses": []}],
                        },
                        {
                            "name": "Workers",
                            "is_field_end_list": True,
                            "field_end_list_order": 2,
                            "contacts": [{"name": "Cam Cole", "phones": [], "addresses": []}],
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
        headings = []
        for page in document:
            text = page.get_text().strip()
            first_line = text.splitlines()[0] if text else ""
            if first_line in {"ASHEVILLE", "GASTONIA", "Workers", "Friends"}:
                headings.append(first_line)
        self.assertEqual(headings, ["ASHEVILLE", "GASTONIA", "Friends", "Workers"])

    def test_field_end_contacts_list_is_not_folded_onto_a_meeting(self) -> None:
        meetings = [
            {"name": "ASHEVILLE", "contacts": [{"name": "Ann Avery"}]},
            {
                "name": "CONTACTS, Asheville Area",
                "is_field_end_list": True,
                "contacts": [{"name": "Cam Cole"}],
            },
        ]
        self.assertEqual(matching_contacts_meetings("ASHEVILLE", meetings), [])
        pdf = build_address_book_pdf(
            fields=[{"name": "NC Western Field", "meetings": meetings}],
            meeting_preview_sections=[],
            settings={"meeting_page_mode": "one_meeting", "include_bible_study_union_info": 0},
            layout={"trim_width_in": 8.5, "trim_height_in": 11, "base_font_size_pt": 10},
            print_order_mode="default",
            print_order_json="",
        )
        document = fitz.open(stream=pdf, filetype="pdf")
        pages = [page.get_text() for page in document]
        asheville_pages = [text for text in pages if text.startswith("ASHEVILLE")]
        self.assertEqual(len(asheville_pages), 1)
        self.assertNotIn("Cam Cole", asheville_pages[0])
        self.assertTrue(any(text.startswith("CONTACTS, Asheville Area") for text in pages))

    def test_union_meetings_field_list_does_not_reuse_charlotte_meeting(self) -> None:
        meetings = [
            {
                "name": "CHARLOTTE",
                "contacts": [{"name": "PRICE, Ed", "phones": [], "addresses": []}],
            },
            {
                "name": "CONTACTS, Charlotte Area",
                "contacts": [{"name": "BAILEY, Laura & Stephen", "phones": [], "addresses": []}],
            },
            {
                "name": "CHARLOTTE/ROCK HILL UNION MEETINGS",
                "is_field_end_list": True,
                "field_end_list_order": 1,
                "contacts": [],
            },
        ]
        self.assertEqual(matching_contacts_meetings("CHARLOTTE/ROCK HILL UNION MEETINGS", meetings), [])
        self.assertEqual(
            [item["name"] for item in matching_contacts_meetings("CHARLOTTE", meetings)],
            ["CONTACTS, Charlotte Area"],
        )
        pdf = build_address_book_pdf(
            fields=[{"name": "NC Western Field/Charlotte", "meetings": meetings}],
            meeting_preview_sections=[
                {
                    "field": "NC Western Field/Charlotte",
                    "meeting": "CHARLOTTE",
                    "rows": [
                        {
                            "kind": "cells",
                            "cells": [{"html": "7:30 Bible Study at E Price", "col_start": 1, "col_span": 28}],
                        }
                    ],
                },
                {
                    "field": "NC Western Field/Charlotte",
                    "meeting": "CHARLOTTE/ROCK HILL UNION MEETINGS",
                    "rows": [
                        {
                            "kind": "cells",
                            "is_table_start_row": True,
                            "is_table_end_row": True,
                            "cells": [{"html": "Rock Hill Union Table", "col_start": 1, "col_span": 28}],
                        }
                    ],
                },
            ],
            settings={"meeting_page_mode": "one_meeting", "include_bible_study_union_info": 1},
            layout={"trim_width_in": 8.5, "trim_height_in": 11, "base_font_size_pt": 10},
            print_order_mode="default",
            print_order_json="",
        )
        pages = [page.get_text().strip() for page in fitz.open(stream=pdf, filetype="pdf")]
        charlotte = next(text for text in pages if text.startswith("CHARLOTTE\n"))
        union = next(text for text in pages if text.startswith("CHARLOTTE/ROCK HILL UNION MEETINGS"))
        self.assertIn("7:30 Bible Study at E Price", charlotte)
        self.assertIn("BAILEY, Laura & Stephen", charlotte)
        self.assertNotIn("Rock Hill Union Table", charlotte)
        self.assertIn("Rock Hill Union Table", union)
        self.assertNotIn("7:30 Bible Study at E Price", union)
        self.assertNotIn("BAILEY, Laura & Stephen", union)
        self.assertNotIn("CONTACTS, Charlotte Area", union)


if __name__ == "__main__":
    unittest.main()
