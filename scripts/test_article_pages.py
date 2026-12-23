import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import HTTPException

import app
from build import load_content, render_reader, render_site


class ArticlePrivacyTests(unittest.TestCase):
    def setUp(self):
        self.content = load_content()
        self.content["projects"] = [
            {"id": 201, "title": "Published project", "category": "Work", "details": "Public body."},
            {"id": 202, "title": "Private project", "category": "Work", "details": "Private body.", "status": "draft"},
        ]
        self.content["blogs"] = [
            {"id": 301, "title": "Published article", "category": "Writing", "content": "Public article text."},
            {"id": 302, "title": "Private article", "category": "Writing", "content": "Private article text.", "status": "draft"},
        ]

    def test_published_pages_exclude_drafts_and_preview_links_stay_private(self):
        pages = render_site(self.content)
        self.assertIn("/read/project-201.html", pages["work.html"])
        self.assertIn("/read/writing-301.html", pages["blogs.html"])
        self.assertNotIn("read/project-202.html", pages)
        self.assertNotIn("read/writing-302.html", pages)
        self.assertNotIn("Private article", pages["blogs.html"])

        with patch.object(app, "load_content", return_value=self.content):
            with patch.object(app, "editor_state", return_value={"content": self.content}):
                with self.assertRaises(HTTPException) as error:
                    app.public_reader("project-202.html")
                self.assertEqual(error.exception.status_code, 404)
                archive = app.preview("blogs.html")
                self.assertIn("/preview/read/writing-302.html", archive.body.decode())
                draft = app.preview_reader("writing-302.html")
                self.assertIn("Private article text.", draft.body.decode())
                self.assertEqual(draft.headers["x-robots-tag"], "noindex")
                self.assertEqual(draft.headers["cache-control"], "no-store")

    def test_preparing_a_draft_removes_its_previous_public_article(self):
        with TemporaryDirectory() as workspace:
            folder = Path(workspace)
            readers = folder / "read"
            readers.mkdir()
            stale = readers / "writing-302.html"
            stale.write_text("Previous public HTML.", encoding="utf-8")
            unrelated = readers / "index.html"
            unrelated.write_text("Keep this file.", encoding="utf-8")

            with patch.object(app, "ROOT", folder):
                with patch.object(app, "DRAFT_FILE", folder / "editor" / "content.json"):
                    state = {"revision": "mock", "content": self.content}
                    with patch.object(app, "editor_state", return_value=state):
                        app.prepare_site(app.Revision(revision="mock"))

            self.assertFalse(stale.exists())
            self.assertTrue(unrelated.exists())
            self.assertTrue((readers / "writing-301.html").exists())


class ReportReaderTests(unittest.TestCase):
    def test_report_headings_drive_contents_and_tables_have_anchors(self):
        content = load_content()
        content["projects"] = [{
            "id": 200,
            "title": "Converter",
            "details": (
                "## Abstract\n\nA **verified** figure <script>unsafe</script>.\n\n"
                "## I. Setup\n\n## II. Setup\n\n"
                "Table I. Dynamic metrics\n\n| Parameter | Value |\n| --- | --- |\n| SNDR | 84 dB |"
            ),
        }]
        report = render_reader("project-200.html", content)
        for anchor in ("section-setup", "section-setup-2"):
            self.assertIn(f'href="#{anchor}"', report)
            self.assertIn(f'id="{anchor}"', report)
        self.assertIn('id="table-I"', report)
        self.assertIn("<strong>verified</strong>", report)
        self.assertIn("&lt;script&gt;unsafe&lt;/script&gt;", report)
        self.assertNotIn("<script>unsafe</script>", report)


if __name__ == "__main__":
    unittest.main()
