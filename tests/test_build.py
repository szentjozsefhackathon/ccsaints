import copy
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from pngutil import write_png  # noqa: E402
import sitedata  # noqa: E402


def base_collections_doc():
    return {
        "shared_rules": {
            "framing": "half-length portrait down to the waist",
            "pose": "frontal upright posture, head turned slightly to the left",
            "background": "Plain cream background.",
            "palette": ["ochre"],
            "min_long_side": 100,
        },
        "collections": {
            "testcol": {
                "title": "Test Collection",
                "short_title": "Test",
                "description": "A test collection.",
                "folder": "images/testcol/",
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
            }
        },
    }


def base_saints_doc():
    return {
        "saints": [
            {
                "id": "test-saint",
                "name": "Saint Test",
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
                "renders": {
                    "testcol": {"file": "test-saint.png", "prompt": None},
                },
            }
        ]
    }


class FixtureTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        os.makedirs(os.path.join(self.root, "images", "testcol"))
        write_png(os.path.join(self.root, "images", "testcol", "test-saint.png"), 300, 400)
        self.issue_form_path = os.path.join(self.root, "submit-render.yml")
        with open(self.issue_form_path, "w", encoding="utf-8") as f:
            f.write("body:\n  - type: dropdown\n    id: collection\n    attributes:\n      options:\n        - testcol\n")

    def tearDown(self):
        self._tmp.cleanup()

    def validate(self, collections_doc, saints_doc):
        return sitedata.validate(collections_doc, saints_doc, self.root, self.issue_form_path)


class TestValidFixture(FixtureTestCase):
    def test_no_errors_no_warnings(self):
        errors, warnings = self.validate(base_collections_doc(), base_saints_doc())
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])


class TestValidationFailures(FixtureTestCase):
    def test_collection_missing_required_field(self):
        doc = base_collections_doc()
        del doc["collections"]["testcol"]["style_prompt"]
        errors, _ = self.validate(doc, base_saints_doc())
        self.assertTrue(any("style_prompt" in e for e in errors))

    def test_unknown_collection_key_in_renders(self):
        saints = base_saints_doc()
        saints["saints"][0]["renders"]["ghostcol"] = {"file": "test-saint.png", "prompt": None}
        errors, _ = self.validate(base_collections_doc(), saints)
        self.assertTrue(any("ghostcol" in e for e in errors))

    def test_missing_image_file(self):
        saints = base_saints_doc()
        os.remove(os.path.join(self.root, "images", "testcol", "test-saint.png"))
        errors, _ = self.validate(base_collections_doc(), saints)
        self.assertTrue(any("does not exist" in e for e in errors))

    def test_bad_reference_saint_missing(self):
        doc = base_collections_doc()
        doc["collections"]["testcol"]["model"]["reference_saint"] = "nobody"
        errors, _ = self.validate(doc, base_saints_doc())
        self.assertTrue(any("reference_saint 'nobody'" in e for e in errors))

    def test_reference_saint_without_render_in_collection(self):
        doc = base_collections_doc()
        doc["collections"]["testcol"]["model"]["reference_saint"] = "second-saint"
        saints = base_saints_doc()
        second = copy.deepcopy(saints["saints"][0])
        second["id"] = "second-saint"
        second["renders"] = {}
        saints["saints"].append(second)
        errors, _ = self.validate(doc, saints)
        self.assertTrue(any("has no render in that collection" in e for e in errors))

    def test_duplicate_saint_ids(self):
        saints = base_saints_doc()
        dup = copy.deepcopy(saints["saints"][0])
        saints["saints"].append(dup)
        errors, _ = self.validate(base_collections_doc(), saints)
        self.assertTrue(any("duplicate saint id" in e for e in errors))

    def test_attributes_not_a_list(self):
        saints = base_saints_doc()
        saints["saints"][0]["features"]["attributes"] = "not a list"
        errors, _ = self.validate(base_collections_doc(), saints)
        self.assertTrue(any("attributes is not a list" in e for e in errors))

    def test_saint_id_not_lowercase_hyphenated(self):
        saints = base_saints_doc()
        saints["saints"][0]["id"] = "Test_Saint"
        errors, _ = self.validate(base_collections_doc(), saints)
        self.assertTrue(any("not lowercase ASCII with hyphens" in e for e in errors))

    def test_render_file_wrong_name(self):
        saints = base_saints_doc()
        saints["saints"][0]["renders"]["testcol"]["file"] = "wrong-name.png"
        errors, _ = self.validate(base_collections_doc(), saints)
        self.assertTrue(any("must be named" in e for e in errors))

    def test_render_unknown_key(self):
        saints = base_saints_doc()
        saints["saints"][0]["renders"]["testcol"]["contributor"] = "@someone"
        errors, _ = self.validate(base_collections_doc(), saints)
        self.assertTrue(any("unknown key" in e for e in errors))

    def test_source_not_https(self):
        saints = base_saints_doc()
        saints["saints"][0]["source"] = "http://example.com"
        errors, _ = self.validate(base_collections_doc(), saints)
        self.assertTrue(any("not an https://" in e for e in errors))

    def test_dropdown_mismatch(self):
        with open(self.issue_form_path, "w", encoding="utf-8") as f:
            f.write("body:\n  - type: dropdown\n    id: collection\n    attributes:\n      options:\n        - wrongkey\n")
        errors, _ = self.validate(base_collections_doc(), base_saints_doc())
        self.assertTrue(any("dropdown options" in e for e in errors))


class TestSizeWarnings(FixtureTestCase):
    def test_small_image_warns(self):
        write_png(os.path.join(self.root, "images", "testcol", "test-saint.png"), 30, 40)
        errors, warnings = self.validate(base_collections_doc(), base_saints_doc())
        self.assertEqual(errors, [])
        self.assertTrue(any("below the minimum" in w for w in warnings))

    def test_wrong_aspect_ratio_warns(self):
        write_png(os.path.join(self.root, "images", "testcol", "test-saint.png"), 300, 300)
        errors, warnings = self.validate(base_collections_doc(), base_saints_doc())
        self.assertEqual(errors, [])
        self.assertTrue(any("differs from the required aspect ratio" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
