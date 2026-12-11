import json
import tempfile
import unittest
from pathlib import Path

import fitz

from app.database import initialize_database, set_request_db_path
from app.services.address_book_pdf_service import build_address_book_pdf
from app.services.contact_service import delete_contact_assignment_option, rename_contact_assignment_option
from app.services.field_list_service import get_address_book_settings, save_address_book_settings
from app.services.field_map_url_service import (
    lookup_field_map_url,
    normalize_field_map_viewer_url,
    parse_field_map_urls,
    rename_field_map_url_key,
)


EDIT_URL = "https://www.google.com/maps/d/u/0/edit?mid=1C25gmzB4izUEJrS7S_MLXVgr5G1H2K8&usp=sharing"
VIEWER_URL = "https://www.google.com/maps/d/u/0/viewer?mid=1C25gmzB4izUEJrS7S_MLXVgr5G1H2K8&usp=sharing"


class FieldMapUrlNormalizeTests(unittest.TestCase):
    def test_edit_url_becomes_viewer_url(self) -> None:
        self.assertEqual(normalize_field_map_viewer_url(EDIT_URL), VIEWER_URL)

    def test_viewer_url_is_kept(self) -> None:
        self.assertEqual(normalize_field_map_viewer_url(VIEWER_URL), VIEWER_URL)

    def test_blank_and_non_http_are_dropped(self) -> None:
        self.assertEqual(normalize_field_map_viewer_url(""), "")
        self.assertEqual(normalize_field_map_viewer_url("javascript:alert(1)"), "")

    def test_lookup_ignores_spacing_and_punctuation(self) -> None:
        mapping = parse_field_map_urls(json.dumps({"NC Eastern Field/Raleigh": VIEWER_URL}))
        self.assertEqual(
            lookup_field_map_url("NC Eastern Field/ Raleigh", mapping),
            VIEWER_URL,
        )

    def test_rename_keeps_the_url_on_the_new_field_name(self) -> None:
        raw = json.dumps({"NC Eastern Field/Raleigh": VIEWER_URL})
        updated = json.loads(rename_field_map_url_key(raw, "NC Eastern Field/Raleigh", "NC East"))
        self.assertEqual(updated, {"NC East": VIEWER_URL})


class FieldMapUrlPdfTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        set_request_db_path(Path(self._tempdir.name) / "app.sqlite3")
        initialize_database()

    def tearDown(self) -> None:
        set_request_db_path(None)
        self._tempdir.cleanup()

    def test_toc_field_heading_gets_the_viewer_link(self) -> None:
        pdf = build_address_book_pdf(
            fields=[
                {
                    "name": "NC Eastern Field/Raleigh",
                    "meetings": [
                        {
                            "name": "APEX",
                            "contacts": [{"name": "Ada Apex", "phones": [], "addresses": []}],
                        }
                    ],
                },
                {
                    "name": "South Carolina",
                    "meetings": [
                        {
                            "name": "MYRTLE BEACH",
                            "contacts": [{"name": "Bea Beach", "phones": [], "addresses": []}],
                        }
                    ],
                },
            ],
            meeting_preview_sections=[],
            settings={
                "meeting_page_mode": "one_meeting",
                "include_bible_study_union_info": 0,
                "field_map_urls_json": json.dumps({"NC Eastern Field/Raleigh": EDIT_URL}),
            },
            layout={"trim_width_in": 8.5, "trim_height_in": 11, "base_font_size_pt": 10},
            print_order_mode="default",
            print_order_json="",
        )
        document = fitz.open(stream=pdf, filetype="pdf")
        toc_page = next(page for page in document if "Table of Contents" in page.get_text())
        self.assertIn("NC Eastern Field/Raleigh", toc_page.get_text())
        self.assertIn("South Carolina", toc_page.get_text())
        uris = [link.get("uri") or "" for link in toc_page.get_links() if link.get("uri")]
        self.assertEqual(uris, [VIEWER_URL])

    def test_rename_and_delete_update_saved_urls(self) -> None:
        save_address_book_settings(
            {"field_map_urls_json": json.dumps({"NC Eastern Field/Raleigh": VIEWER_URL})}
        )
        rename_contact_assignment_option("field", "NC Eastern Field/Raleigh", "NC East")
        settings = get_address_book_settings()
        self.assertEqual(parse_field_map_urls(settings.get("field_map_urls_json")), {"NC East": VIEWER_URL})
        delete_contact_assignment_option("field", "NC East")
        settings = get_address_book_settings()
        self.assertEqual(parse_field_map_urls(settings.get("field_map_urls_json")), {})

    def test_pdf_page_has_the_field_maps_modal(self) -> None:
        html = Path("app/templates/address_book/pdf.html").read_text()
        js = Path("app/static/js/address_book_pdf.js").read_text()
        self.assertIn("data-address-book-pdf-field-maps-open", html)
        self.assertIn("data-address-book-pdf-field-maps-modal", html)
        self.assertIn("name=\"field_map_urls_json\"", html)
        self.assertIn("installAddressBookPdfFieldMapsModal", js)
        self.assertIn("/address-book/pdf/field-maps", js)


if __name__ == "__main__":
    unittest.main()
