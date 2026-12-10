import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import check_pr  # noqa: E402
from pngutil import write_png  # noqa: E402


def run_git(*args, cwd):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {args} failed: {result.stderr}")
    return result


def base_collections_doc():
    return {
        "shared_rules": {
            "framing": "half-length portrait down to the waist",
            "pose": "frontal upright posture, head turned slightly to the left",
            "background": "Plain cream background.",
            "palette": ["ochre"],
            "min_long_side": 1000,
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


def existing_saint():
    return {
        "id": "existing-saint",
        "name": "Saint Existing",
        "status": "saint",
        "era_and_role": "A test saint",
        "features": {
            "age_and_build": "young",
            "hair": "short",
            "facial_hair": "none",
            "expression": "calm",
            "vestments": "plain robe",
            "attributes": ["a staff"],
        },
        "renders": {
            "testcol": {"file": "existing-saint.png", "prompt": None},
        },
    }


def new_saint(sid="new", name="Saint New", renders=None):
    return {
        "id": sid,
        "name": name,
        "status": "saint",
        "source": "https://example.org/" + sid,
        "era_and_role": "Another test saint",
        "features": {
            "age_and_build": "old",
            "hair": "grey",
            "facial_hair": "none",
            "expression": "serene",
            "vestments": "simple tunic",
            "attributes": ["a book"],
        },
        "renders": renders or {},
    }


class CheckPrTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        run_git("init", "-b", "main", cwd=self.root)
        run_git("config", "user.email", "test@example.com", cwd=self.root)
        run_git("config", "user.name", "Test", cwd=self.root)

        os.makedirs(os.path.join(self.root, "data"))
        os.makedirs(os.path.join(self.root, "images", "testcol"))
        os.makedirs(os.path.join(self.root, ".github", "workflows"))
        os.makedirs(os.path.join(self.root, "tools"))

        self.write_saints([existing_saint()])
        self.write_collections(base_collections_doc())
        write_png(os.path.join(self.root, "images", "testcol", "existing-saint.png"), 1200, 1600)
        with open(os.path.join(self.root, ".github", "workflows", "dummy.yml"), "w") as f:
            f.write("name: dummy\non: push\njobs: {}\n")
        with open(os.path.join(self.root, "tools", "dummy.py"), "w") as f:
            f.write("# a dummy script\n")

        run_git("add", "-A", cwd=self.root)
        run_git("commit", "-m", "base", cwd=self.root)
        run_git("tag", "base", cwd=self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def write_saints(self, saints_list):
        with open(os.path.join(self.root, "data", "saints.json"), "w", encoding="utf-8") as f:
            json.dump({"saints": saints_list}, f, indent=2)

    def write_collections(self, doc):
        with open(os.path.join(self.root, "data", "collections.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2)

    def commit_pr(self, message="pr change"):
        run_git("add", "-A", cwd=self.root)
        run_git("commit", "-m", message, cwd=self.root)

    def check(self, author_association="CONTRIBUTOR"):
        return check_pr.check_pr("base", author_association, self.root)


class AllowedAdditionTest(CheckPrTestCase):
    def test_adding_a_new_saint_with_no_render_passes(self):
        self.write_saints([existing_saint(), new_saint()])
        self.commit_pr()
        self.assertEqual(self.check(), [])

    def test_adding_a_valid_new_render_passes(self):
        write_png(os.path.join(self.root, "images", "testcol", "new.png"), 1200, 1600)
        self.write_saints(
            [existing_saint(), new_saint(renders={"testcol": {"file": "new.png", "prompt": None}})]
        )
        self.commit_pr()
        self.assertEqual(self.check(), [])


class WorkflowChangeTest(CheckPrTestCase):
    def test_workflow_change_fails_for_outside_contributor(self):
        with open(os.path.join(self.root, ".github", "workflows", "dummy.yml"), "a") as f:
            f.write("# changed\n")
        self.commit_pr()
        failures = self.check(author_association="NONE")
        self.assertTrue(any(".github/workflows/dummy.yml" in path for path, _ in failures))

    def test_workflow_change_passes_for_maintainer(self):
        with open(os.path.join(self.root, ".github", "workflows", "dummy.yml"), "a") as f:
            f.write("# changed\n")
        self.commit_pr()
        self.assertEqual(self.check(author_association="OWNER"), [])


class ReplacedImageTest(CheckPrTestCase):
    def test_replacing_an_existing_render_image_fails(self):
        write_png(os.path.join(self.root, "images", "testcol", "existing-saint.png"), 1300, 1700, (10, 20, 30))
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("existing-saint.png" in path for path, _ in failures))

    def test_removing_an_existing_render_entry_fails(self):
        saint = existing_saint()
        saint["renders"] = {}
        self.write_saints([saint])
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("removed" in reason for _, reason in failures))


class WrongNameTest(CheckPrTestCase):
    def test_new_render_with_wrong_filename_fails(self):
        write_png(os.path.join(self.root, "images", "testcol", "wrong-name.png"), 1200, 1600)
        self.write_saints(
            [existing_saint(), new_saint(renders={"testcol": {"file": "wrong-name.png", "prompt": None}})]
        )
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("must be named" in reason for _, reason in failures))


class TooSmallImageTest(CheckPrTestCase):
    def test_new_render_below_min_long_side_fails(self):
        write_png(os.path.join(self.root, "images", "testcol", "new.png"), 400, 533)
        self.write_saints(
            [existing_saint(), new_saint(renders={"testcol": {"file": "new.png", "prompt": None}})]
        )
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("below the minimum" in reason for _, reason in failures))


class ExtraKeyTest(CheckPrTestCase):
    def test_contributor_key_in_render_fails(self):
        write_png(os.path.join(self.root, "images", "testcol", "new.png"), 1200, 1600)
        self.write_saints(
            [
                existing_saint(),
                new_saint(renders={"testcol": {"file": "new.png", "prompt": None, "contributor": "me"}}),
            ]
        )
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("unknown key" in reason for _, reason in failures))


class NewSaintValidationTest(CheckPrTestCase):
    def test_missing_source_fails(self):
        saint = new_saint()
        del saint["source"]
        self.write_saints([existing_saint(), saint])
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("source" in reason for _, reason in failures))

    def test_non_https_source_fails(self):
        saint = new_saint()
        saint["source"] = "http://example.org/x"
        self.write_saints([existing_saint(), saint])
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("source" in reason for _, reason in failures))

    def test_id_not_matching_slugify_fails(self):
        saint = new_saint(sid="wrong-id")
        self.write_saints([existing_saint(), saint])
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("slugify" in reason for _, reason in failures))

    def test_contradictory_status_word_fails(self):
        saint = new_saint(name="Blessed New")
        self.write_saints([existing_saint(), saint])
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("status word" in reason for _, reason in failures))

    def test_missing_feature_field_fails(self):
        saint = new_saint()
        del saint["features"]["vestments"]
        self.write_saints([existing_saint(), saint])
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("vestments" in reason for _, reason in failures))


class ExistingSaintUnchangedTest(CheckPrTestCase):
    def test_existing_saint_data_changed_fails(self):
        saint = existing_saint()
        saint["era_and_role"] = "Changed role"
        self.write_saints([saint])
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("was changed" in reason for _, reason in failures))

    def test_existing_saint_removed_fails(self):
        self.write_saints([])
        self.commit_pr()
        failures = self.check()
        self.assertTrue(any("was removed" in reason for _, reason in failures))


class MaintainerScriptChangeTest(CheckPrTestCase):
    def test_maintainer_association_passes_script_change(self):
        with open(os.path.join(self.root, "tools", "dummy.py"), "a") as f:
            f.write("# modified\n")
        self.commit_pr()
        for association in ("OWNER", "MEMBER", "COLLABORATOR"):
            self.assertEqual(self.check(author_association=association), [])

    def test_contributor_association_fails_script_change(self):
        with open(os.path.join(self.root, "tools", "dummy.py"), "a") as f:
            f.write("# modified\n")
        self.commit_pr()
        failures = self.check(author_association="CONTRIBUTOR")
        self.assertTrue(any("tools/dummy.py" in path for path, _ in failures))


class CliTest(CheckPrTestCase):
    def test_cli_exit_code_and_output(self):
        with open(os.path.join(self.root, "tools", "dummy.py"), "a") as f:
            f.write("# modified\n")
        self.commit_pr()
        check_pr_path = os.path.join(os.path.dirname(__file__), "..", "tools", "check_pr.py")
        result = subprocess.run(
            [sys.executable, check_pr_path, "--base-ref", "base", "--author-association", "NONE"],
            cwd=self.root, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("tools/dummy.py", result.stdout)

    def test_cli_passes_with_only_an_addition(self):
        self.write_saints([existing_saint(), new_saint()])
        self.commit_pr()
        check_pr_path = os.path.join(os.path.dirname(__file__), "..", "tools", "check_pr.py")
        result = subprocess.run(
            [sys.executable, check_pr_path, "--base-ref", "base", "--author-association", "NONE"],
            cwd=self.root, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
