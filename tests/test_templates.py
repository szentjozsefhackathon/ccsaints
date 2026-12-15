import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from pngutil import write_png  # noqa: E402
import build  # noqa: E402
import i18n  # noqa: E402
import pages  # noqa: E402
import seo  # noqa: E402

XSS_NAME = "Saint <script>alert(1)</script>"
DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def make_fixture_site(tmp_root, lang="en", saint_texts=None, collection_texts=None, attribute_texts=None):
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
            "aspect_ratio": "3:4",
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
            },
            {
                "id": "normal-saint",
                "name": "Saint Normal",
                "status": "saint",
                "source": "https://example.org/normal",
                "era_and_role": "Another test saint",
                "recognition": ["rosary", "sunflower"],
                "features": {
                    "age_and_build": "",
                    "hair": "",
                    "facial_hair": "none",
                    "expression": "",
                    "vestments": "",
                    "attributes": [],
                },
            },
        ]
    }

    return pages.Site(
        collections_doc, saints_doc, tmp_root, lang=lang,
        saint_texts=saint_texts or {}, collection_texts=collection_texts or {},
        attribute_texts=attribute_texts or {},
    )


class TestTemplates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.t = i18n.load_translator(DATA, "en")
        cls.site = make_fixture_site(cls._tmp.name)
        cls.env = build.make_jinja_env(translator=cls.t)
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
        page = build.make_page(seo.home_title(self.t), seo.home_description(self.t), "", [], "og/home.jpg", "alt")
        html = self.render("home.html", page=page, **ctx)
        self.assert_one_h1(html, "home")
        self.assert_no_unescaped_script(html, "home")
        self.assert_internal_links_use_base_path(html, "home")

    def test_home_and_collection_pages_have_a_working_search_setup(self):
        count = len(self.site.saints)
        home_ctx = build.build_home_context(self.site, has_webp=False)
        home_page = build.make_page("T", "D", "", [], "og/home.jpg", "alt")
        pages_html = {"home": self.render("home.html", page=home_page, **home_ctx)}
        key = next(iter(self.site.collections))
        col_ctx = build.build_collection_context(self.site, key, has_webp=False, t=self.t)
        col_page = build.make_page("T", "D", f"collections/{key}/", [], "og/x.jpg", "alt")
        pages_html["collection"] = self.render("collection.html", page=col_page, **col_ctx)
        for label, html in pages_html.items():
            with self.subTest(page=label):
                self.assertIn('data-search-for="saints-grid"', html)
                self.assertIn('id="saints-grid"', html)
                self.assertIn('id="empty-saints-grid"', html)
                self.assertEqual(html.count('data-search="'), count)
                self.assertEqual(html.count('role="option"'), count)  # one suggestion per saint
                self.assertNotIn("<datalist", html)  # the native one opens in browser-dependent places
                self.assert_no_unescaped_script(html, label)

    def test_collection_page_escapes_and_has_one_h1(self):
        for key in self.site.collections:
            ctx = build.build_collection_context(self.site, key, has_webp=False, t=self.t)
            page = build.make_page("Title", "Description", f"collections/{key}/", [], "og/x.jpg", "alt")
            html = self.render("collection.html", page=page, **ctx)
            self.assert_one_h1(html, f"collection:{key}")
            self.assert_no_unescaped_script(html, f"collection:{key}")
            self.assert_internal_links_use_base_path(html, f"collection:{key}")

    def test_saint_page_escapes_and_has_one_h1(self):
        for saint in self.site.saints:
            ctx = build.build_saint_context(self.site, saint, has_webp=False, t=self.t)
            page = build.make_page("Title", "Description", f"saints/{saint['id']}/", [], "og/x.jpg", "alt")
            html = self.render("saint.html", page=page, **ctx)
            self.assert_one_h1(html, f"saint:{saint['id']}")
            self.assert_internal_links_use_base_path(html, f"saint:{saint['id']}")
        xss_saint = self.site.saint_by_id("xss-saint")
        ctx = build.build_saint_context(self.site, xss_saint, has_webp=False, t=self.t)
        page = build.make_page("Title", "Description", "saints/xss-saint/", [], "og/x.jpg", "alt")
        html = self.render("saint.html", page=page, **ctx)
        self.assert_no_unescaped_script(html, "saint:xss-saint")

    def test_contribute_page(self):
        ctx = build.build_contribute_context(self.site, self.t)
        page = build.make_page(seo.contribute_title(self.t), seo.contribute_description(self.t),
                               "contribute/", [], "og/contribute.jpg", "alt")
        html = self.render("contribute.html", page=page, **ctx)
        self.assert_one_h1(html, "contribute")
        self.assert_no_unescaped_script(html, "contribute")
        self.assert_internal_links_use_base_path(html, "contribute")

    def test_404_page(self):
        page = build.make_page(seo.not_found_title(self.t), seo.not_found_description(self.t),
                               "404.html", [], "assets/social-default.png", "alt")
        html = self.render("404.html", page=page)
        self.assert_one_h1(html, "404")

    def test_jsonld_cannot_break_out_of_script_tag(self):
        xss_saint = self.site.saint_by_id("xss-saint")
        jsonld_list = [{"@type": "Thing", "name": xss_saint["name"]}]
        page = build.make_page("Title", "Description", "saints/xss-saint/", jsonld_list, "og/x.jpg", "alt")
        ctx = build.build_saint_context(self.site, xss_saint, has_webp=False, t=self.t)
        html = self.render("saint.html", page=page, **ctx)
        self.assertNotIn("</script><script>alert(1)</script>", html)
        match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(match)
        parsed = json.loads(match.group(1))
        self.assertEqual(parsed["name"], XSS_NAME)


class TestHungarianVersion(unittest.TestCase):
    """The Hungarian variant uses the same templates with translated strings and its own URL prefix."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.t = i18n.load_translator(DATA, "hu")
        cls.site = make_fixture_site(
            cls._tmp.name, lang="hu",
            saint_texts={"normal-saint": {"name": "Normál Szent"}},
        )
        cls.env = build.make_jinja_env(lang="hu", translator=cls.t)
        cls.site_dict = pages.base_site_dict(cls.site)
        cls.site_dict["google_site_verification"] = ""

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_home_page_is_hungarian(self):
        ctx = build.build_home_context(self.site, has_webp=False)
        page = build.make_page(seo.home_title(self.t), seo.home_description(self.t), "hu/", [], "og/hu/home.jpg", "alt",
                               lang="hu")
        html = self.env.get_template("home.html").render(site=self.site_dict, page=page, **ctx)
        self.assertIn('<html lang="hu"', html)
        self.assertIn("szabad Creative Commons portréi", html)
        self.assertIn("Normál Szent", html)

    def test_search_text_also_contains_the_english_name_and_id_words(self):
        saint = self.site.saint_by_id("normal-saint")
        self.assertIn("Normál Szent", saint["search_text"])
        self.assertIn("Saint Normal", saint["search_text"])
        self.assertIn("normal saint", saint["search_text"])

    def test_untranslated_name_is_marked_and_translated_name_is_not(self):
        def render_saint(saint_id):
            saint = self.site.saint_by_id(saint_id)
            ctx = build.build_saint_context(self.site, saint, has_webp=False, t=self.t)
            page = build.make_page("T", "D", f"hu/saints/{saint_id}/", [], "og/hu/x.jpg", "alt", lang="hu")
            return self.env.get_template("saint.html").render(site=self.site_dict, page=page, **ctx)

        self.assertIn('<em lang="en">', render_saint("xss-saint"))
        self.assertNotIn('<em lang="en">', render_saint("normal-saint"))

    def render_normal_saint(self, lang, attribute_texts):
        with tempfile.TemporaryDirectory() as tmp:
            site = make_fixture_site(tmp, lang=lang, attribute_texts=attribute_texts)
            t = i18n.load_translator(DATA, lang)
            saint = site.saint_by_id("normal-saint")
            ctx = build.build_saint_context(site, saint, has_webp=False, t=t)
            page = build.make_page("T", "D", f"{lang}/saints/normal-saint/", [], "og/x.jpg", "alt", lang=lang)
            env = build.make_jinja_env(lang=lang, translator=t)
            return env.get_template("saint.html").render(
                site=pages.base_site_dict(site) | {"google_site_verification": ""}, page=page, **ctx,
            )

    def test_recognition_terms_come_from_the_shared_dictionary(self):
        html = self.render_normal_saint("hu", {"rosary": "rózsafüzér"})
        self.assertIn("rózsafüzér", html)
        # The untranslated term stays English and is marked in italics; the translated one is plain.
        box = re.search(r'<div class="recognition-box">.*?</div>', html, re.S).group(0)
        self.assertRegex(box, r'<em lang="en" title="[^"]*">sunflower</em>')
        self.assertNotIn(">rosary</em>", box)
        self.assertNotIn("fallback-badge", box)  # the missing term is marked in italics, not with a badge

    def test_english_page_shows_the_terms_without_marking(self):
        html = self.render_normal_saint("en", {})
        self.assertIn("rosary, sunflower", html)
        self.assertNotIn("<em lang=\"en\"", html)

    def test_untranslated_source_link_alone_does_not_show_the_en_badge(self):
        """The source link is never shown as text, so only visible fields may carry the EN badge."""
        with tempfile.TemporaryDirectory() as tmp:
            site = make_fixture_site(
                tmp, lang="hu",
                saint_texts={"normal-saint": {"name": "Normál Szent", "era_and_role": "egy másik szent"}},
            )
            saint = site.saint_by_id("normal-saint")
            self.assertEqual(saint["fallback"], ["source"])
            ctx = build.build_saint_context(site, saint, has_webp=False, t=self.t)
            page = build.make_page("T", "D", "hu/saints/normal-saint/", [], "og/hu/x.jpg", "alt", lang="hu")
            html = self.env.get_template("saint.html").render(
                site=pages.base_site_dict(site) | {"google_site_verification": ""}, page=page, **ctx,
            )
        self.assertNotIn("fallback-badge", html)

    def test_untranslated_saint_falls_back_to_english(self):
        saint = self.site.saint_by_id("xss-saint")
        self.assertTrue(saint["fallback"])
        ctx = build.build_saint_context(self.site, saint, has_webp=False, t=self.t)
        page = build.make_page("Title", "Description", "hu/saints/xss-saint/", [], "og/hu/x.jpg", "alt", lang="hu")
        html = self.env.get_template("saint.html").render(site=self.site_dict, page=page, **ctx)
        self.assertIn(self.t.t("fallback.title"), html)


if __name__ == "__main__":
    unittest.main()
