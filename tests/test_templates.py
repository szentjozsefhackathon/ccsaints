import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from pngutil import write_png  # noqa: E402
import build  # noqa: E402
import pages  # noqa: E402
import seo  # noqa: E402

XSS_NAME = "Saint <script>alert(1)</script>"


def make_fixture_site(tmp_root):
    os.makedirs(os.path.join(tmp_root, "images", "byzantine"))
    os.makedirs(os.path.join(tmp_root, "images", "cartoon"))
    write_png(os.path.join(tmp_root, "images", "byzantine", "xss-saint.png"), 300, 400)
    write_png(os.path.join(tmp_root, "images", "byzantine", "normal-saint.png"), 300, 400)

    collections_doc = {
        "shared_rules": {
            "framing": "half-length portrait down to the waist",
            "pose": "frontal upright posture",
            "background": "Plain cream background.",
            "palette": ["ochre"],
            "min_long_side": 100,
        },
        "collections": {
            "byzantine": {
                "title": "Byzantine",
                "short_title": "Byzantine icons",
                "description": "A test collection.",
                "folder": "images/byzantine/",
                "model": {
                    "name": "Test Model",
                    "provider": "test",
                    "api_id": None,
                    "aspect_ratio": "3:4",
                    "reference_saint": None,
                    "reference_note": "note",
                },
                "opening": "opening",
                "proportions": "proportions",
                "style_prompt": "style",
                "negative": "negative",
            },
            "cartoon": {
                "title": "Cartoon",
                "short_title": "Cartoon portraits",
                "description": "Another test collection.",
                "folder": "images/cartoon/",
                "model": {
                    "name": "Test Model",
                    "provider": "test",
                    "api_id": None,
                    "aspect_ratio": "3:4",
                    "reference_saint": None,
                    "reference_note": "note",
                },
                "opening": "opening",
                "proportions": "proportions",
                "style_prompt": "style",
                "negative": "negative",
            },
        },
    }

    saints_doc = {
        "saints": [
            {
                "id": "xss-saint",
                "name": XSS_NAME,
                "status": "saint",
                "era_and_role": "A test saint",
                "features": {
                    "age_and_build": "",
                    "hair": "",
                    "facial_hair": "none",
                    "expression": "",
                    "vestments": "",
                    "attributes": [],
                },
                "renders": {"byzantine": {"file": "xss-saint.png", "prompt": None}},
            },
            {
                "id": "normal-saint",
                "name": "Saint Normal",
                "status": "saint",
                "era_and_role": "Another test saint",
                "features": {
                    "age_and_build": "",
                    "hair": "",
                    "facial_hair": "none",
                    "expression": "",
                    "vestments": "",
                    "attributes": [],
                },
                "renders": {"byzantine": {"file": "normal-saint.png", "prompt": None}},
            },
        ]
    }

    return pages.Site(collections_doc, saints_doc, tmp_root)


class TestTemplates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.site = make_fixture_site(cls._tmp.name)
        cls.env = build.make_jinja_env()
        cls.site_dict = pages.base_site_dict(cls.site)
        cls.site_dict["google_site_verification"] = ""

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def render(self, template_name, **context):
        template = self.env.get_template(template_name)
        return template.render(site=self.site_dict, **context)

    def assert_one_h1(self, html, label):
        count = len(re.findall(r"<h1[ >]", html))
        self.assertEqual(count, 1, f"{label}: expected exactly one <h1>, found {count}")

    def assert_no_unescaped_script(self, html, label):
        self.assertNotIn("<script>alert(1)</script>", html, f"{label}: saint name was not escaped")

    def assert_internal_links_use_base_path(self, html, label):
        for val in re.findall(r'(?:href|src)="([^"]+)"', html):
            if val.startswith("http") or val.startswith("#") or val.startswith("mailto:"):
                continue
            self.assertTrue(val.startswith(pages.BASE_PATH), f"{label}: link {val!r} does not start with {pages.BASE_PATH}")

    def test_home_page(self):
        ctx = build.build_home_context(self.site, has_webp=False)
        page = build.make_page(seo.HOME_TITLE, seo.HOME_DESCRIPTION, "", [], "og/home.jpg", "alt")
        html = self.render("home.html", page=page, **ctx)
        self.assert_one_h1(html, "home")
        self.assert_no_unescaped_script(html, "home")
        self.assert_internal_links_use_base_path(html, "home")

    def test_collection_page_escapes_and_has_one_h1(self):
        for key in self.site.collections:
            ctx = build.build_collection_context(self.site, key, has_webp=False)
            col = self.site.collections[key]
            page = build.make_page("Title", "Description", f"collections/{key}/", [], "og/x.jpg", "alt")
            html = self.render("collection.html", page=page, **ctx)
            self.assert_one_h1(html, f"collection:{key}")
            self.assert_no_unescaped_script(html, f"collection:{key}")
            self.assert_internal_links_use_base_path(html, f"collection:{key}")

    def test_saint_page_escapes_and_has_one_h1(self):
        for saint in self.site.saints:
            ctx = build.build_saint_context(self.site, saint, has_webp=False)
            page = build.make_page("Title", "Description", f"saints/{saint['id']}/", [], "og/x.jpg", "alt")
            html = self.render("saint.html", page=page, **ctx)
            self.assert_one_h1(html, f"saint:{saint['id']}")
            self.assert_internal_links_use_base_path(html, f"saint:{saint['id']}")
        xss_saint = self.site.saint_by_id("xss-saint")
        ctx = build.build_saint_context(self.site, xss_saint, has_webp=False)
        page = build.make_page("Title", "Description", "saints/xss-saint/", [], "og/x.jpg", "alt")
        html = self.render("saint.html", page=page, **ctx)
        self.assert_no_unescaped_script(html, "saint:xss-saint")

    def test_contribute_page(self):
        ctx = build.build_contribute_context(self.site)
        page = build.make_page(seo.CONTRIBUTE_TITLE, seo.CONTRIBUTE_DESCRIPTION, "contribute/", [], "og/contribute.jpg", "alt")
        html = self.render("contribute.html", page=page, **ctx)
        self.assert_one_h1(html, "contribute")
        self.assert_no_unescaped_script(html, "contribute")
        self.assert_internal_links_use_base_path(html, "contribute")

    def test_404_page(self):
        page = build.make_page(seo.NOT_FOUND_TITLE, seo.NOT_FOUND_DESCRIPTION, "404.html", [], "assets/social-default.png", "alt")
        html = self.render("404.html", page=page)
        self.assert_one_h1(html, "404")

    def test_jsonld_cannot_break_out_of_script_tag(self):
        xss_saint = self.site.saint_by_id("xss-saint")
        jsonld_list = [{"@type": "Thing", "name": xss_saint["name"]}]
        page = build.make_page("Title", "Description", "saints/xss-saint/", jsonld_list, "og/x.jpg", "alt")
        ctx = build.build_saint_context(self.site, xss_saint, has_webp=False)
        html = self.render("saint.html", page=page, **ctx)
        self.assertNotIn("</script><script>alert(1)</script>", html)
        match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(match)
        parsed = json.loads(match.group(1))
        self.assertEqual(parsed["name"], XSS_NAME)


if __name__ == "__main__":
    unittest.main()
