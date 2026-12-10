import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import pages  # noqa: E402
import sitedata  # noqa: E402

REPO_ROOT = os.path.join(os.path.dirname(__file__), "..")


def load_real_site():
    collections_doc, saints_doc = sitedata.load_data(os.path.join(REPO_ROOT, "data"))
    return pages.Site(collections_doc, saints_doc, REPO_ROOT)


class TestSite(unittest.TestCase):
    def setUp(self):
        self.site = load_real_site()

    def test_collection_counts(self):
        # Counts must match the real saints.json, whatever its current length
        # (saints are added over time, section 21: "no code change must be
        # needed" when that happens, so the test must not pin a saint count).
        total = len(self.site.saints)
        for key, col in self.site.collections.items():
            expected_rendered = sum(1 for s in self.site.saints if key in s["renders"])
            self.assertEqual(col["rendered_count"], expected_rendered)
            self.assertEqual(col["total_count"], total)

    def test_missing_pairs(self):
        missing = self.site.missing_pairs()
        missing_ids = {(s["id"], key) for s, key in missing}
        expected = {
            (s["id"], key)
            for s in self.site.saints
            for key in self.site.collections
            if key not in s["renders"]
        }
        self.assertEqual(missing_ids, expected)
        # the two pairs deliberately left missing at launch (5.2) must still be missing
        self.assertIn(("elizabeth-of-hungary", "cartoon"), missing_ids)
        self.assertIn(("teresa-of-calcutta", "cartoon"), missing_ids)

    def test_reference_info_byzantine_points_to_elizabeth(self):
        ref = self.site.reference_info("byzantine")
        self.assertIsNotNone(ref)
        self.assertEqual(ref["saint_id"], "elizabeth-of-hungary")

    def test_reference_info_cartoon_points_to_batthyany(self):
        ref = self.site.reference_info("cartoon")
        self.assertIsNotNone(ref)
        self.assertEqual(ref["saint_id"], "laszlo-batthyany-strattmann")

    def test_prompt_for_missing_pair_is_generated(self):
        teresa = self.site.saint_by_id("teresa-of-calcutta")
        prompt = self.site.prompt_for(teresa, "cartoon")
        self.assertIn("Simple 2D flat vector-style cartoon illustration", prompt)
        self.assertIn("Saint Teresa of Calcutta", prompt)

    def test_more_in_collection_wraps_around(self):
        batthyany = self.site.saint_by_id("laszlo-batthyany-strattmann")
        others = self.site.more_in_collection(batthyany, "byzantine")
        other_ids = [s["id"] for s in others]
        self.assertNotIn("laszlo-batthyany-strattmann", other_ids)
        self.assertEqual(set(other_ids), {"elizabeth-of-hungary", "teresa-of-calcutta", "mary-mother-of-god"})

    def test_more_in_collection_differs_per_saint(self):
        elizabeth = self.site.saint_by_id("elizabeth-of-hungary")
        others = self.site.more_in_collection(elizabeth, "byzantine")
        other_ids = [s["id"] for s in others]
        # starts after Elizabeth and wraps: Teresa, then Batthyany
        self.assertEqual(other_ids[0], "teresa-of-calcutta")

    def test_saints_with_render(self):
        rendered = self.site.saints_with_render("cartoon")
        self.assertEqual(
            [s["id"] for s in rendered],
            ["laszlo-batthyany-strattmann", "therese-of-lisieux", "boldizsar-marton-father-marcell"],
        )


class TestSubmitIssueUrl(unittest.TestCase):
    def setUp(self):
        self.site = load_real_site()

    def test_url_has_no_model_key_and_right_params(self):
        teresa = self.site.saint_by_id("teresa-of-calcutta")
        collection = self.site.collections["cartoon"]
        prompt = self.site.prompt_for(teresa, "cartoon")
        url, omitted = pages.submit_issue_url(teresa, collection, prompt)
        self.assertFalse(omitted)
        self.assertTrue(url.startswith("https://github.com/szentjozsefhackathon/ccsaints/issues/new?template=submit-render.yml"))
        self.assertIn("saint=", url)
        self.assertIn("collection=cartoon", url)
        self.assertIn("prompt=", url)
        self.assertNotIn("model=", url)
        self.assertLess(len(url), 6000)

    def test_length_guard_omits_prompt(self):
        teresa = self.site.saint_by_id("teresa-of-calcutta")
        collection = self.site.collections["cartoon"]
        huge_prompt = "x" * 7000
        url, omitted = pages.submit_issue_url(teresa, collection, huge_prompt)
        self.assertTrue(omitted)
        self.assertNotIn("prompt=", url)
        self.assertLess(len(url), pages.ISSUE_URL_LENGTH_GUARD + 200)


class TestUrlHelpers(unittest.TestCase):
    def test_url_filter(self):
        self.assertEqual(pages.url(""), "/ccsaints/")
        self.assertEqual(pages.url("collections/byzantine/"), "/ccsaints/collections/byzantine/")
        self.assertEqual(pages.url("/assets/style.css"), "/ccsaints/assets/style.css")

    def test_absurl_filter(self):
        self.assertEqual(pages.absurl(""), "https://szentjozsefhackathon.github.io/ccsaints/")
        self.assertEqual(
            pages.absurl("saints/teresa-of-calcutta/"),
            "https://szentjozsefhackathon.github.io/ccsaints/saints/teresa-of-calcutta/",
        )


if __name__ == "__main__":
    unittest.main()
