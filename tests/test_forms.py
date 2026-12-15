import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import sitedata  # noqa: E402
import pages  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ISSUE_TEMPLATE_DIR = os.path.join(REPO_ROOT, ".github", "ISSUE_TEMPLATE")
PROPOSE_SAINT_PATH = os.path.join(ISSUE_TEMPLATE_DIR, "propose-saint.yml")
SUBMIT_RENDER_PATH = os.path.join(ISSUE_TEMPLATE_DIR, "submit-render.yml")
COLLECTIONS_PATH = os.path.join(REPO_ROOT, "data", "collections.json")

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


def minimal_yaml_structure_check(path):
    """Fallback structural check when PyYAML is not installed (stdlib only).

    Not a full YAML parse: just checks that every non-blank, non-comment line
    is either a 'key:' mapping entry, a '- value' or '- key: value' sequence
    item, or a continuation of a block scalar, with consistent indentation.
    """
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    # A value that starts with a quote must be one fully quoted string; GitHub drops a form
    # with `description: "Saint", "Blessed" or ...` as invalid YAML.
    broken_quote = re.compile(r'^\s*[\w.\-]+:\s+"(?:[^"\\]|\\.)*"\s*[^\s#]')
    for i, line in enumerate(lines, start=1):
        if broken_quote.match(line.rstrip("\n")):
            raise AssertionError(f"{path}:{i}: quoted value is followed by more text: {line.strip()!r}")
    ok_line = re.compile(r"^\s*(#.*)?$|^\s*-(\s.*)?$|^\s*[\w.\-]+:(\s.*)?$")
    for i, line in enumerate(lines, start=1):
        stripped = line.rstrip("\n")
        if not ok_line.match(stripped) and stripped.strip() != "":
            # Could still be a continuation line of a '>' block scalar; accept
            # any line that is more indented than a mapping/sequence marker.
            if not re.match(r"^\s+\S", stripped):
                raise AssertionError(f"{path}:{i}: line does not look like YAML: {stripped!r}")


class FormStructureTest(unittest.TestCase):
    def test_propose_saint_is_well_formed(self):
        if HAS_YAML:
            with open(PROPOSE_SAINT_PATH, encoding="utf-8") as f:
                yaml.safe_load(f)
        else:
            minimal_yaml_structure_check(PROPOSE_SAINT_PATH)

    def test_submit_render_is_well_formed(self):
        if HAS_YAML:
            with open(SUBMIT_RENDER_PATH, encoding="utf-8") as f:
                yaml.safe_load(f)
        else:
            minimal_yaml_structure_check(SUBMIT_RENDER_PATH)


class ProposeSaintFieldsTest(unittest.TestCase):
    def test_form_is_one_json_field_plus_confirmations(self):
        ids = sitedata.issue_form_field_ids(PROPOSE_SAINT_PATH)
        self.assertEqual(ids, ["saint_json", "confirm"])

    def test_json_field_label_matches_parser(self):
        import add_saint

        with open(PROPOSE_SAINT_PATH, encoding="utf-8") as f:
            self.assertIn(f"label: {add_saint.JSON_FIELD_LABEL}\n", f.read())

    def test_json_skeleton_keys_are_known_to_the_parser(self):
        import add_saint

        for field in pages.SAINT_FIELDS:
            self.assertIn(field["id"], add_saint.TOP_LEVEL_KEYS | set(add_saint.FEATURE_KEYS))


class SubmitRenderFieldsTest(unittest.TestCase):
    def test_no_contributor_field(self):
        ids = sitedata.issue_form_field_ids(SUBMIT_RENDER_PATH)
        self.assertNotIn("contributor", ids)

    def test_collection_options_match_collections_json(self):
        with open(COLLECTIONS_PATH, encoding="utf-8") as f:
            collections_doc = json.load(f)
        expected_keys = list(collections_doc["collections"].keys())
        options = sitedata.issue_form_dropdown_options(SUBMIT_RENDER_PATH, "collection")
        self.assertEqual(options, expected_keys)


if __name__ == "__main__":
    unittest.main()
