import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import i18n  # noqa: E402
import seo  # noqa: E402

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
T = i18n.load_translator(DATA, "en")


class TestTitleShortening(unittest.TestCase):
    def test_short_title_untouched(self):
        self.assertEqual(seo.shorten_title("Short – CCSaints"), "Short – CCSaints")

    def test_long_title_drops_ccsaints_suffix(self):
        title = seo.collection_title(T, "A Very Long Collection Short Title That Overflows")
        self.assertLessEqual(len(title), seo.MAX_TITLE)
        self.assertNotIn("CCSaints", title)

    def test_saint_title_never_exceeds_limit(self):
        title = seo.saint_title(T, "Saint Someone With An Extremely Long Name That Goes On And On And On")
        self.assertLessEqual(len(title), seo.MAX_TITLE)


class TestDescriptionFallbacks(unittest.TestCase):
    def test_collection_description_normal(self):
        desc = seo.collection_description(T, "Byzantine icons", 3, 3, "Nano Banana 3 (Gemini)")
        self.assertLessEqual(len(desc), seo.MAX_DESC)
        self.assertIn("Byzantine icons", desc)

    def test_collection_description_falls_back_when_long(self):
        long_title = "An Extremely Long Collection Short Title That Will Never Fit In The Normal Pattern At All"
        desc = seo.collection_description(T, long_title, 1, 3, "An Extremely Long Model Name Indeed")
        self.assertLessEqual(len(desc), seo.MAX_DESC)
        self.assertNotIn("Download the PNG", desc)  # the long-form sentence was replaced by the fallback
        self.assertFalse(desc.endswith(" "))

    def test_saint_description_normal(self):
        desc = seo.saint_description(T, "Saint Teresa of Calcutta", "Albanian-born founder, 1910–1997", ["Byzantine icons"])
        self.assertLessEqual(len(desc), seo.MAX_DESC)
        self.assertIn("Saint Teresa of Calcutta", desc)

    def test_saint_description_falls_back_to_collections_list(self):
        long_era = "A " + "very " * 40 + "long era and role description that overflows the normal pattern"
        desc = seo.saint_description(T, "Saint Someone", long_era, ["Byzantine icons", "Cartoon portraits"])
        self.assertLessEqual(len(desc), seo.MAX_DESC)
        self.assertIn("Public domain", desc)

    def test_saint_description_falls_back_to_bare_name_when_still_long(self):
        long_era = "A " + "very " * 40 + "long era and role description that overflows the normal pattern"
        long_lists = ["A Very Long Collection Short Title " + str(i) for i in range(5)]
        desc = seo.saint_description(T, "Saint Someone With A Rather Long Name Too", long_era, long_lists)
        self.assertLessEqual(len(desc), seo.MAX_DESC)

    def test_description_never_ends_mid_word(self):
        long_era = "word " * 100
        desc = seo.saint_description(T, "Saint X", long_era, [])
        self.assertFalse(desc.endswith(" "))
        # no fallback text should be truncated inside a word (crude check: last char is alnum, punctuation or closing paren)
        self.assertTrue(desc[-1] in ".!?" or desc[-1].isalnum())


class TestKeywords(unittest.TestCase):
    def test_base_keywords_present(self):
        for kw in ["Creative Commons", "CC0", "public domain", "free", "saint portraits"]:
            self.assertIn(kw, seo.KEYWORDS_BASE)


if __name__ == "__main__":
    unittest.main()
