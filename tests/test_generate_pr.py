import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import generate  # noqa: E402

from test_generate import (  # noqa: E402
    GenerateTestCase,
    base_collections_doc,
    error_response,
    image_response,
    make_png_bytes,
    preflight_ok_response,
    saint_obj,
    FakeHttp,
)


def run_git(*args, cwd):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {args} failed: {result.stderr}")
    return result


class PrFlowTestCase(GenerateTestCase):
    """A real local git repo (with a local bare 'origin') on top of the data fixture,
    so the --pr flow's checkout/add/commit/push steps run against real git, with no network."""

    def setUp(self):
        super().setUp()
        self.remote_dir = tempfile.mkdtemp()
        run_git("init", "--bare", "-b", "main", cwd=self.remote_dir)

        run_git("init", "-b", "main", cwd=self.root)
        run_git("config", "user.email", "test@example.com", cwd=self.root)
        run_git("config", "user.name", "Test", cwd=self.root)
        run_git("remote", "add", "origin", self.remote_dir, cwd=self.root)

        # python3 tools/build.py is called to validate before committing;
        # stub it out since this fixture has no templates/assets of its own.
        os.makedirs(os.path.join(self.root, "tools"), exist_ok=True)
        with open(os.path.join(self.root, "tools", "build.py"), "w", encoding="utf-8") as f:
            f.write("import sys\nsys.exit(0)\n")

        # generation-state.json is git-ignored in the real repo (data/generation-state.json);
        # mirror that here so it never shows up as an "unrelated" dirty file.
        with open(os.path.join(self.root, ".gitignore"), "w", encoding="utf-8") as f:
            f.write("data/generation-state.json\n")

    def commit_all(self, message="base"):
        run_git("add", "-A", cwd=self.root)
        run_git("commit", "-m", message, cwd=self.root)

    def push_main(self):
        run_git("push", "-u", "origin", "main", cwd=self.root)

    def add_finished_render(self, collections_doc, col_key, sid):
        folder = collections_doc["collections"][col_key]["folder"]
        dest_dir = os.path.join(self.root, folder)
        os.makedirs(dest_dir, exist_ok=True)
        with open(os.path.join(dest_dir, f"{sid}.png"), "wb") as f:
            f.write(make_png_bytes(1024, 1365))
        with open(generate.SAINTS_PATH, encoding="utf-8") as f:
            saints_doc = json.load(f)
        for saint in saints_doc["saints"]:
            if saint["id"] == sid:
                saint.setdefault("renders", {})[col_key] = {"file": f"{sid}.png", "prompt": None}
        with open(generate.SAINTS_PATH, "w", encoding="utf-8") as f:
            json.dump(saints_doc, f)

    def make_fake_gh(self, succeed=True, log_path=None):
        fakebin = tempfile.mkdtemp()
        gh_path = os.path.join(fakebin, "gh")
        if succeed:
            script = (
                "#!/bin/sh\n"
                f"echo \"$@\" >> {log_path}\n"
                "echo 'https://github.com/szentjozsefhackathon/ccsaints/pull/999'\n"
                "exit 0\n"
            )
        else:
            script = "#!/bin/sh\nexit 1\n"
        with open(gh_path, "w", encoding="utf-8") as f:
            f.write(script)
        os.chmod(gh_path, 0o755)
        return fakebin


class HappyPathTest(PrFlowTestCase):
    def test_branch_commit_push_and_pr_create(self):
        collections_doc = base_collections_doc()
        saints = {"saints": [saint_obj("a")]}
        self.write_fixture(collections_doc, saints)
        self.commit_all()
        self.push_main()
        self.add_finished_render(collections_doc, "cola", "a")

        log_path = os.path.join(self.root, "gh-calls.log")
        fakebin = self.make_fake_gh(succeed=True, log_path=log_path)
        with patch.dict(os.environ, {"PATH": fakebin + os.pathsep + os.environ["PATH"]}):
            generate.run_pr_flow([("cola", "a")], collections_doc)

        branches = run_git("branch", "--list", cwd=self.root).stdout
        self.assertIn("generate/", branches)

        log_line = run_git("log", "--oneline", "-1", cwd=self.root).stdout
        self.assertIn("Add 1 generated portraits", log_line)

        remote_branches = run_git("branch", cwd=self.remote_dir).stdout
        self.assertTrue(any("generate/" in line for line in remote_branches.splitlines()))

        with open(log_path, encoding="utf-8") as f:
            gh_call = f.read()
        self.assertIn("--repo szentjozsefhackathon/ccsaints", gh_call)
        self.assertIn("a / cola", gh_call)


class DirtyTreeTest(PrFlowTestCase):
    def test_refuses_with_unrelated_dirty_file(self):
        collections_doc = base_collections_doc()
        saints = {"saints": [saint_obj("a")]}
        self.write_fixture(collections_doc, saints)
        self.commit_all()
        self.push_main()
        self.add_finished_render(collections_doc, "cola", "a")

        with open(os.path.join(self.root, "NOTES.txt"), "w", encoding="utf-8") as f:
            f.write("unrelated scratch notes\n")

        buf = io.StringIO()
        with patch("sys.stderr", buf):
            generate.run_pr_flow([("cola", "a")], collections_doc)
        self.assertIn("unrelated uncommitted changes", buf.getvalue())

        branches = run_git("branch", "--list", cwd=self.root).stdout
        self.assertNotIn("generate/", branches)


class GhFallbackTest(PrFlowTestCase):
    def test_fallback_to_compare_url_when_gh_fails(self):
        collections_doc = base_collections_doc()
        saints = {"saints": [saint_obj("a")]}
        self.write_fixture(collections_doc, saints)
        self.commit_all()
        self.push_main()
        self.add_finished_render(collections_doc, "cola", "a")

        fakebin = self.make_fake_gh(succeed=False)
        buf = io.StringIO()
        with patch.dict(os.environ, {"PATH": fakebin + os.pathsep + os.environ["PATH"]}):
            with patch("sys.stdout", buf):
                generate.run_pr_flow([("cola", "a")], collections_doc)
        self.assertIn("compare/main...", buf.getvalue())

        branches = run_git("branch", "--list", cwd=self.root).stdout
        self.assertIn("generate/", branches)


class QuotaStopStillCommitsTest(PrFlowTestCase):
    def test_images_before_quota_stop_are_committed_with_pr(self):
        collections_doc = base_collections_doc()
        saints = {"saints": [saint_obj("first"), saint_obj("second")]}
        self.write_fixture(collections_doc, saints)
        self.commit_all()
        self.push_main()

        png = make_png_bytes(1024, 1365)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "generateContent", 200, image_response(png))
        fake.add(
            "POST", "generateContent", 429,
            error_response(
                "Daily quota exceeded, check your billing plan. limit: 0",
                "RESOURCE_EXHAUSTED", [{"retryDelay": "3600s"}],
            ),
        )

        log_path = os.path.join(self.root, "gh-calls.log")
        fakebin = self.make_fake_gh(succeed=True, log_path=log_path)
        with patch.object(generate, "http_request", fake), \
                patch.dict(os.environ, {"PATH": fakebin + os.pathsep + os.environ["PATH"]}):
            code = generate.main(["--limit", "5", "--pr"])

        self.assertEqual(code, 3)
        log_line = run_git("log", "--oneline", "-1", cwd=self.root).stdout
        self.assertIn("Add 1 generated portraits", log_line)
        remote_branches = run_git("branch", cwd=self.remote_dir).stdout
        self.assertTrue(any("generate/" in line for line in remote_branches.splitlines()))


class ParseGithubOwnerTest(unittest.TestCase):
    def test_https_url(self):
        self.assertEqual(
            generate._parse_github_owner("https://github.com/someuser/ccsaints.git"), "someuser"
        )

    def test_ssh_url(self):
        self.assertEqual(generate._parse_github_owner("git@github.com:someuser/ccsaints.git"), "someuser")

    def test_non_github_url(self):
        self.assertIsNone(generate._parse_github_owner("/tmp/some/local/path"))


if __name__ == "__main__":
    unittest.main()
