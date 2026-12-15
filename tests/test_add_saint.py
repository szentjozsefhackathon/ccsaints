import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import add_saint  # noqa: E402
import sitedata  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAINTS_PATH = os.path.join(REPO_ROOT, "data", "saints.json")

SAMPLE_ISSUE_BODY = (
    "### Full name with the correct status word\n"
    "\n"
    "Saint Francis of Assisi\n"
    "\n"
    "### saint, blessed or venerable\n"
    "\n"
    "saint\n"
    "\n"
    "### One link that supports the name and status\n"
    "\n"
    "https://example.org/francis-of-assisi\n"
    "\n"
    "### Origin, role and years\n"
    "\n"
    "Italian friar, founder of the Franciscans, 1181-1226\n"
    "\n"
    "### How old and how built the portrait should show the saint\n"
    "\n"
    "young slender man of about 30\n"
    "\n"
    "### Hair or head covering\n"
    "\n"
    "short dark tonsured hair\n"
    "\n"
    "### Beard or moustache\n"
    "\n"
    "none\n"
    "\n"
    "### Typical expression\n"
    "\n"
    "gentle joyful gaze\n"
    "\n"
    "### Clothing as in the best-known portraits\n"
    "\n"
    "plain brown hooded habit tied with a knotted white cord\n"
    "\n"
    "### 2-4 items held, worn or traditionally shown, one per line\n"
    "\n"
    "- small brown bird resting on one hand\n"
    "- wooden cross held in the other hand\n"
    "\n"
    "### References\n"
    "\n"
    "_No response_\n"
)


class SlugifyTest(unittest.TestCase):
    def test_examples_from_plan(self):
        self.assertEqual(add_saint.slugify("Saint Teresa of Calcutta"), "teresa-of-calcutta")
        self.assertEqual(
            add_saint.slugify("Blessed László Batthyány-Strattmann"),
            "laszlo-batthyany-strattmann",
        )
        self.assertEqual(add_saint.slugify("Saint John Paul II"), "john-paul-ii")

    def test_more_prefixes(self):
        self.assertEqual(add_saint.slugify("St. Francis of Assisi"), "francis-of-assisi")
        self.assertEqual(add_saint.slugify("Saint Thérèse of Lisieux"), "therese-of-lisieux")


class StatusWordTest(unittest.TestCase):
    def test_matches(self):
        self.assertTrue(add_saint.status_word_matches("Saint Francis", "saint"))
        self.assertTrue(add_saint.status_word_matches("St. Francis", "saint"))
        self.assertTrue(add_saint.status_word_matches("Blessed László", "blessed"))
        self.assertTrue(add_saint.status_word_matches("Venerable Fulton Sheen", "venerable"))

    def test_contradiction_rejected(self):
        self.assertFalse(add_saint.status_word_matches("Blessed Francis", "saint"))


class BuildSaintTest(unittest.TestCase):
    def valid_kwargs(self):
        return dict(
            name="Saint Francis of Assisi",
            status="saint",
            source="https://example.org/francis",
            era_and_role="Italian friar, 1181-1226",
            age_and_build="young slender man",
            hair="short dark hair",
            facial_hair="none",
            expression="gentle gaze",
            vestments="brown habit",
            attributes=["wooden cross"],
        )

    def test_valid_saint(self):
        saint = add_saint.build_saint(**self.valid_kwargs())
        self.assertEqual(saint["id"], "francis-of-assisi")

    def test_rejects_invalid_status(self):
        kwargs = self.valid_kwargs()
        kwargs["status"] = "pope"
        with self.assertRaises(add_saint.AddSaintError):
            add_saint.build_saint(**kwargs)

    def test_rejects_missing_source(self):
        kwargs = self.valid_kwargs()
        kwargs["source"] = ""
        with self.assertRaises(add_saint.AddSaintError):
            add_saint.build_saint(**kwargs)

    def test_rejects_non_https_source(self):
        kwargs = self.valid_kwargs()
        kwargs["source"] = "http://example.org/francis"
        with self.assertRaises(add_saint.AddSaintError):
            add_saint.build_saint(**kwargs)

    def test_rejects_contradictory_status_word(self):
        kwargs = self.valid_kwargs()
        kwargs["name"] = "Blessed Francis of Assisi"
        kwargs["status"] = "saint"
        with self.assertRaises(add_saint.AddSaintError):
            add_saint.build_saint(**kwargs)


class ParseAttributesTest(unittest.TestCase):
    def test_strips_bullets_and_numbers(self):
        text = "- first item\n* second item\n1. third item\nfourth item\n"
        self.assertEqual(
            add_saint.parse_attributes(text),
            ["first item", "second item", "third item", "fourth item"],
        )


class ParseIssueBodyTest(unittest.TestCase):
    def test_windows_line_endings(self):
        body = SAMPLE_ISSUE_BODY.replace("\n", "\r\n")
        sections = add_saint.parse_issue_body(body)
        self.assertEqual(sections["Full name with the correct status word"], "Saint Francis of Assisi")

    def test_no_response_becomes_empty(self):
        saint = add_saint.saint_from_issue_body(SAMPLE_ISSUE_BODY)
        self.assertEqual(saint["id"], "francis-of-assisi")

    def test_attributes_bullets_stripped(self):
        saint = add_saint.saint_from_issue_body(SAMPLE_ISSUE_BODY)
        self.assertEqual(
            saint["features"]["attributes"],
            ["small brown bird resting on one hand", "wooden cross held in the other hand"],
        )


class AppendSaintTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "saints.json")
        existing = {
            "saints": [
                {
                    "id": "existing",
                    "name": "Saint Existing",
                    "status": "saint",
                    "era_and_role": "role",
                    "features": {
                        "age_and_build": "x",
                        "hair": "x",
                        "facial_hair": "x",
                        "expression": "x",
                        "vestments": "x",
                        "attributes": ["x"],
                    },
                }
            ]
        }
        sitedata.write_saints_json(self.path, existing["saints"])

    def test_appends_new_saint(self):
        saint = add_saint.build_saint(
            name="Saint Francis of Assisi",
            status="saint",
            source="https://example.org/francis",
            era_and_role="Italian friar, 1181-1226",
            age_and_build="young slender man",
            hair="short dark hair",
            facial_hair="none",
            expression="gentle gaze",
            vestments="brown habit",
            attributes=["wooden cross"],
        )
        add_saint.append_saint(self.path, saint)
        saints = add_saint.load_saints(self.path)
        self.assertEqual([s["id"] for s in saints], ["existing", "francis-of-assisi"])

    def test_refuses_duplicate_id(self):
        saint = add_saint.build_saint(
            name="Saint Existing",
            status="saint",
            source="https://example.org/existing",
            era_and_role="role",
            age_and_build="x",
            hair="x",
            facial_hair="x",
            expression="x",
            vestments="x",
            attributes=["x"],
        )
        with self.assertRaises(add_saint.AddSaintError):
            add_saint.append_saint(self.path, saint)

    def test_unchanged_rewrite_is_byte_identical(self):
        with open(self.path, "rb") as f:
            before = f.read()
        saints = add_saint.load_saints(self.path)
        sitedata.write_saints_json(self.path, saints)
        with open(self.path, "rb") as f:
            after = f.read()
        self.assertEqual(before, after)


class InteractiveFlowTest(unittest.TestCase):
    def test_scripted_input_builds_saint(self):
        answers = iter([
            "Saint Francis of Assisi",
            "saint",
            "https://example.org/francis",
            "Italian friar, 1181-1226",
            "young slender man of about 30",
            "short dark tonsured hair",
            "none",
            "gentle joyful gaze",
            "plain brown hooded habit",
            "- small brown bird on one hand",
            "- wooden cross in the other hand",
            "",
            "Francesco d'Assisi",
            "brown habit, small bird, wooden cross",
        ])
        with patch("builtins.input", lambda *a: next(answers)):
            saint = add_saint.saint_from_interactive()
        self.assertEqual(saint["id"], "francis-of-assisi")
        self.assertEqual(
            saint["features"]["attributes"],
            ["small brown bird on one hand", "wooden cross in the other hand"],
        )
        self.assertEqual(saint["native_name"], "Francesco d'Assisi")
        self.assertEqual(saint["recognition"], "brown habit, small bird, wooden cross")

    def test_optional_fields_are_omitted_when_empty(self):
        saint = add_saint.build_saint(
            "Saint Test", "saint", "https://example.org/t", "x", "a", "b", "c", "d", "e", ["f"],
        )
        self.assertNotIn("native_name", saint)
        self.assertNotIn("recognition", saint)


class RealDataFileTest(unittest.TestCase):
    def test_real_saints_json_is_canonical(self):
        saints = add_saint.load_saints(SAINTS_PATH)
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            tmp_path = f.name
        try:
            sitedata.write_saints_json(tmp_path, saints)
            with open(SAINTS_PATH, "rb") as f:
                original = f.read()
            with open(tmp_path, "rb") as f:
                rewritten = f.read()
            self.assertEqual(original, rewritten)
        finally:
            os.remove(tmp_path)


if __name__ == "__main__":
    unittest.main()
