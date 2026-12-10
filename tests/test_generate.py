import base64
import copy
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import generate  # noqa: E402
import sitedata  # noqa: E402
from pngutil import write_png  # noqa: E402


def make_png_bytes(width, height, color=(200, 150, 100)):
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        write_png(path, width, height, color)
        with open(path, "rb") as f:
            return f.read()
    finally:
        os.remove(path)


def image_response(png_bytes):
    return {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png_bytes).decode()}}
                    ]
                }
            }
        ]
    }


def preflight_ok_response():
    return {"name": "models/fake-model", "supportedGenerationMethods": ["generateContent"]}


def error_response(message, status_text="", details=None):
    error = {"message": message, "status": status_text}
    if details:
        error["details"] = details
    return {"error": error}


class FakeHttp:
    """Scripted fake for generate.http_request: queue responses per (method, url substring)."""

    def __init__(self):
        self.queues = {}
        self.calls = []

    def add(self, method, url_contains, status, body=None, headers=None):
        self.queues.setdefault((method, url_contains), []).append((status, headers or {}, body if body is not None else {}))

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers or {}), "body": body})
        for (m, sub), queue in self.queues.items():
            if m == method and sub in url and queue:
                return queue.pop(0)
        raise AssertionError(f"FakeHttp: no response queued for {method} {url}")


def base_collections_doc(api_id="fake-model-a", reference_saint=None):
    return {
        "shared_rules": {
            "framing": "half-length portrait down to the waist",
            "pose": "frontal upright posture, head turned slightly to the left",
            "background": "Plain cream background.",
            "palette": ["ochre"],
            "min_long_side": 1000,
        },
        "collections": {
            "cola": {
                "title": "Collection A",
                "short_title": "A",
                "description": "Collection A.",
                "folder": "images/cola/",
                "model": {
                    "name": "Fake Model A",
                    "provider": "gemini",
                    "api_id": api_id,
                    "aspect_ratio": "3:4",
                    "reference_saint": reference_saint,
                    "reference_note": "note",
                },
                "opening": "opening",
                "proportions": "proportions",
                "style_prompt": "style",
                "negative": "no watermark",
            }
        },
    }


def saint_obj(sid, renders=None):
    return {
        "id": sid,
        "name": f"Saint {sid.title()}",
        "status": "saint",
        "era_and_role": "A test saint",
        "features": {
            "age_and_build": "young",
            "hair": "short",
            "facial_hair": "none",
            "expression": "calm",
            "vestments": "plain robe",
            "attributes": ["a wooden staff"],
        },
        "renders": renders or {},
    }


class GenerateTestCase(unittest.TestCase):
    """Base class: redirects generate.py's file paths into a temp fixture repo."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        os.makedirs(os.path.join(self.root, "data"))
        os.makedirs(os.path.join(self.root, ".github", "ISSUE_TEMPLATE"))

        self._orig = {
            "REPO_ROOT": generate.REPO_ROOT,
            "DATA_DIR": generate.DATA_DIR,
            "SAINTS_PATH": generate.SAINTS_PATH,
            "STATE_PATH": generate.STATE_PATH,
            "ISSUE_FORM_PATH": generate.ISSUE_FORM_PATH,
            "REJECTED_DIR": generate.REJECTED_DIR,
        }
        generate.REPO_ROOT = self.root
        generate.DATA_DIR = os.path.join(self.root, "data")
        generate.SAINTS_PATH = os.path.join(self.root, "data", "saints.json")
        generate.STATE_PATH = os.path.join(self.root, "data", "generation-state.json")
        generate.ISSUE_FORM_PATH = os.path.join(self.root, ".github", "ISSUE_TEMPLATE", "submit-render.yml")
        generate.REJECTED_DIR = os.path.join(self.root, "_rejected")

        self.sleep_calls = []
        self._sleep_patcher = patch.object(generate.time, "sleep", side_effect=self.sleep_calls.append)
        self._sleep_patcher.start()

        self._env_patcher = patch.dict(os.environ, {"GEMINI_API_KEY": "TESTKEY-12345"}, clear=False)
        self._env_patcher.start()

    def tearDown(self):
        self._env_patcher.stop()
        self._sleep_patcher.stop()
        for key, value in self._orig.items():
            setattr(generate, key, value)
        self._tmp.cleanup()

    def write_fixture(self, collections_doc, saints_doc, existing_renders=None):
        """existing_renders: list of (collection_key, saint_id, width, height) to create as real PNGs."""
        with open(os.path.join(self.root, "data", "collections.json"), "w", encoding="utf-8") as f:
            json.dump(collections_doc, f)
        with open(os.path.join(self.root, "data", "saints.json"), "w", encoding="utf-8") as f:
            json.dump(saints_doc, f)
        keys = list(collections_doc["collections"].keys())
        options_yaml = "\n".join(f"        - {k}" for k in keys)
        with open(generate.ISSUE_FORM_PATH, "w", encoding="utf-8") as f:
            f.write(
                "body:\n  - type: dropdown\n    id: collection\n    attributes:\n      options:\n"
                + options_yaml + "\n"
            )
        for col_key, sid, width, height in existing_renders or []:
            folder = collections_doc["collections"][col_key]["folder"]
            os.makedirs(os.path.join(self.root, folder), exist_ok=True)
            write_png(os.path.join(self.root, folder, f"{sid}.png"), width, height)

    def run_main(self, argv, fake_http=None):
        if fake_http is not None:
            patcher = patch.object(generate, "http_request", fake_http)
            patcher.start()
            self.addCleanup(patcher.stop)
        return generate.main(argv)


# ---------------------------------------------------------------------------
# 1. Selection
# ---------------------------------------------------------------------------

class SelectionTest(GenerateTestCase):
    def test_existing_images_skipped_and_api_id_null_ignored(self):
        cola = base_collections_doc()
        colb = base_collections_doc()["collections"]["cola"]
        colb = copy.deepcopy(colb)
        colb["model"]["api_id"] = None
        cola["collections"]["colb"] = colb
        saints = {
            "saints": [
                saint_obj("already-rendered", renders={"cola": {"file": "already-rendered.png", "prompt": None}}),
                saint_obj("missing-one"),
            ]
        }
        self.write_fixture(cola, saints, existing_renders=[("cola", "already-rendered", 1200, 1600)])
        collections_doc, saints_doc = sitedata.load_data(generate.DATA_DIR)
        state = {}
        args = generate.build_arg_parser().parse_args(["--limit", "5"])
        pairs = generate.select_pairs(collections_doc, saints_doc, state, args)
        self.assertEqual(pairs, [("cola", saints_doc["saints"][1])])

    def test_collection_and_saint_filters(self):
        cola = base_collections_doc()
        saints = {"saints": [saint_obj("a"), saint_obj("b")]}
        self.write_fixture(cola, saints)
        collections_doc, saints_doc = sitedata.load_data(generate.DATA_DIR)
        args = generate.build_arg_parser().parse_args(["--limit", "5", "--saint", "b"])
        pairs = generate.select_pairs(collections_doc, saints_doc, {}, args)
        self.assertEqual([s["id"] for _, s in pairs], ["b"])

    def test_three_failures_skipped_unless_retry_failed(self):
        cola = base_collections_doc()
        saints = {"saints": [saint_obj("a")]}
        self.write_fixture(cola, saints)
        collections_doc, saints_doc = sitedata.load_data(generate.DATA_DIR)
        state = {"a:cola": {"failures": 3}}
        args = generate.build_arg_parser().parse_args(["--limit", "5"])
        self.assertEqual(generate.select_pairs(collections_doc, saints_doc, state, args), [])
        args_retry = generate.build_arg_parser().parse_args(["--limit", "5", "--retry-failed"])
        pairs = generate.select_pairs(collections_doc, saints_doc, state, args_retry)
        self.assertEqual(len(pairs), 1)


# ---------------------------------------------------------------------------
# 2. Limit is mandatory
# ---------------------------------------------------------------------------

class LimitValidationTest(GenerateTestCase):
    def test_missing_limit_errors(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        code = self.run_main([])
        self.assertEqual(code, 2)

    def test_limit_above_50_requires_yes(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        code = self.run_main(["--limit", "51"])
        self.assertEqual(code, 2)

    def test_limit_above_50_with_yes_is_accepted(self):
        self.write_fixture(base_collections_doc(api_id=None), {"saints": [saint_obj("a")]})
        code = self.run_main(["--limit", "51", "--yes"])
        self.assertEqual(code, 0)


# ---------------------------------------------------------------------------
# 3. Dry run
# ---------------------------------------------------------------------------

class DryRunTest(GenerateTestCase):
    def test_dry_run_makes_no_http_call_and_writes_nothing(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        fake = FakeHttp()
        code = self.run_main(["--dry-run", "--limit", "5"], fake_http=fake)
        self.assertEqual(code, 0)
        self.assertEqual(fake.calls, [])
        self.assertFalse(os.path.isfile(os.path.join(self.root, "images", "cola", "a.png")))

    def test_no_api_id_message(self):
        self.write_fixture(base_collections_doc(api_id=None), {"saints": [saint_obj("a")]})
        with patch("sys.stdout") as _:
            pass
        import io
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            code = self.run_main(["--dry-run", "--limit", "5"])
        self.assertEqual(code, 0)
        self.assertIn("No collection has an API model id", buf.getvalue())


# ---------------------------------------------------------------------------
# 4 & 5. Success path + prompt equality (incl. reference image attach rule)
# ---------------------------------------------------------------------------

class SuccessPathTest(GenerateTestCase):
    def test_success_writes_png_and_render_entry_atomically(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("new-saint")]})
        png = make_png_bytes(1024, 1365)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "fake-model-a:generateContent", 200, image_response(png))
        code = self.run_main(["--limit", "1"], fake_http=fake)
        self.assertEqual(code, 0)
        dest = os.path.join(self.root, "images", "cola", "new-saint.png")
        self.assertTrue(os.path.isfile(dest))
        with open(os.path.join(self.root, "data", "saints.json"), encoding="utf-8") as f:
            saints = json.load(f)["saints"]
        self.assertEqual(saints[0]["renders"]["cola"], {"file": "new-saint.png", "prompt": None})

    def test_reference_image_attached_only_for_other_saints(self):
        collections_doc = base_collections_doc(reference_saint="ref-saint")
        saints = {
            "saints": [
                saint_obj("ref-saint", renders={"cola": {"file": "ref-saint.png", "prompt": None}}),
                saint_obj("other-saint"),
            ]
        }
        self.write_fixture(collections_doc, saints, existing_renders=[("cola", "ref-saint", 1200, 1600)])
        png = make_png_bytes(1024, 1365)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "fake-model-a:generateContent", 200, image_response(png))
        code = self.run_main(["--limit", "1", "--saint", "other-saint"], fake_http=fake)
        self.assertEqual(code, 0)
        post_calls = [c for c in fake.calls if c["method"] == "POST"]
        self.assertEqual(len(post_calls), 1)
        body = json.loads(post_calls[0]["body"])
        parts = body["contents"][0]["parts"]
        self.assertEqual(len(parts), 2)
        self.assertIn("style reference", parts[0]["text"])
        self.assertIn("Avoid: no watermark", parts[0]["text"])
        self.assertIn("inlineData", parts[1])

    def test_no_reference_image_when_saint_is_the_reference_saint(self):
        # A reference saint always already has a render in its own collection
        # (select_pairs would otherwise skip it as "already rendered"), so this
        # is tested as a pure function rather than through main()'s selection.
        collections_doc = base_collections_doc(reference_saint="ref-saint")
        collection = collections_doc["collections"]["cola"]
        shared_rules = collections_doc["shared_rules"]
        saint = saint_obj("ref-saint")
        reference_bytes = make_png_bytes(1024, 1365)
        text, attach_reference = generate.build_prompt_text(saint, collection, shared_rules, reference_bytes)
        self.assertFalse(attach_reference)
        self.assertNotIn("style reference", text)


# ---------------------------------------------------------------------------
# 6. Per-minute 429
# ---------------------------------------------------------------------------

class RateLimitTest(GenerateTestCase):
    def test_short_429_then_success(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        png = make_png_bytes(1024, 1365)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add(
            "POST", "generateContent", 429,
            error_response("Resource exhausted", "RESOURCE_EXHAUSTED", [{"retryDelay": "20s"}]),
        )
        fake.add("POST", "generateContent", 200, image_response(png))
        code = self.run_main(["--limit", "1"], fake_http=fake)
        self.assertEqual(code, 0)
        self.assertEqual(self.sleep_calls, [20.0])

    def test_four_consecutive_429s_fails_the_pair(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a"), saint_obj("b"), saint_obj("c")]})
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        for _ in range(4):
            fake.add(
                "POST", "generateContent", 429,
                error_response("Resource exhausted", "RESOURCE_EXHAUSTED", [{"retryDelay": "5s"}]),
            )
        code = self.run_main(["--limit", "1", "--saint", "a"], fake_http=fake)
        self.assertEqual(code, 1)
        self.assertEqual(len([c for c in fake.calls if c["method"] == "POST"]), 4)


# ---------------------------------------------------------------------------
# 7. Quota / billing 429
# ---------------------------------------------------------------------------

class QuotaTest(GenerateTestCase):
    def test_quota_stop_keeps_finished_images(self):
        saints = {"saints": [saint_obj("first"), saint_obj("second")]}
        self.write_fixture(base_collections_doc(), saints)
        png = make_png_bytes(1024, 1365)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "generateContent", 200, image_response(png))
        fake.add(
            "POST", "generateContent", 429,
            error_response(
                "Daily quota exceeded. Please check your billing plan. limit: 0",
                "RESOURCE_EXHAUSTED", [{"retryDelay": "3600s"}],
            ),
        )
        code = self.run_main(["--limit", "5"], fake_http=fake)
        self.assertEqual(code, 3)
        self.assertTrue(os.path.isfile(os.path.join(self.root, "images", "cola", "first.png")))
        post_calls = [c for c in fake.calls if c["method"] == "POST"]
        self.assertEqual(len(post_calls), 2)


# ---------------------------------------------------------------------------
# 8. Bad key
# ---------------------------------------------------------------------------

class BadKeyTest(GenerateTestCase):
    def test_bad_key_stops_with_no_further_requests(self):
        saints = {"saints": [saint_obj("first"), saint_obj("second")]}
        self.write_fixture(base_collections_doc(), saints)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "generateContent", 401, error_response("Request had invalid authentication credentials."))
        code = self.run_main(["--limit", "5"], fake_http=fake)
        self.assertEqual(code, 2)
        self.assertEqual(len([c for c in fake.calls if c["method"] == "POST"]), 1)


# ---------------------------------------------------------------------------
# 9. Model unavailable
# ---------------------------------------------------------------------------

class ModelUnavailableTest(GenerateTestCase):
    def test_preflight_404_means_zero_generation_requests(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 404, error_response("model not found"))
        code = self.run_main(["--limit", "5"], fake_http=fake)
        self.assertEqual(code, 4)
        self.assertEqual(len([c for c in fake.calls if c["method"] == "POST"]), 0)

    def test_generation_404_means_model_unavailable(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "generateContent", 404, error_response("models/fake-model-a is not found"))
        code = self.run_main(["--limit", "5"], fake_http=fake)
        self.assertEqual(code, 4)

    def test_second_collection_continues_after_first_model_gone(self):
        collections_doc = base_collections_doc(api_id="model-a")
        colb = copy.deepcopy(collections_doc["collections"]["cola"])
        colb["folder"] = "images/colb/"
        colb["model"]["api_id"] = "model-b"
        collections_doc["collections"]["colb"] = colb
        saints = {"saints": [saint_obj("a")]}
        self.write_fixture(collections_doc, saints)
        png = make_png_bytes(1024, 1365)
        fake = FakeHttp()
        fake.add("GET", "model-a", 404, error_response("model not found"))
        fake.add("GET", "model-b", 200, preflight_ok_response())
        fake.add("POST", "model-b:generateContent", 200, image_response(png))
        code = self.run_main(["--limit", "5"], fake_http=fake)
        self.assertEqual(code, 4)
        self.assertTrue(os.path.isfile(os.path.join(self.root, "images", "colb", "a.png")))

    def test_no_request_ever_uses_a_different_model_id(self):
        collections_doc = base_collections_doc(api_id="model-a")
        colb = copy.deepcopy(collections_doc["collections"]["cola"])
        colb["folder"] = "images/colb/"
        colb["model"]["api_id"] = "model-b"
        collections_doc["collections"]["colb"] = colb
        saints = {"saints": [saint_obj("a")]}
        self.write_fixture(collections_doc, saints)
        png = make_png_bytes(1024, 1365)
        fake = FakeHttp()
        fake.add("GET", "model-a", 200, preflight_ok_response())
        fake.add("POST", "model-a:generateContent", 200, image_response(png))
        fake.add("GET", "model-b", 200, preflight_ok_response())
        fake.add("POST", "model-b:generateContent", 200, image_response(png))
        self.run_main(["--limit", "5"], fake_http=fake)
        for call in fake.calls:
            self.assertTrue("model-a" in call["url"] or "model-b" in call["url"])


# ---------------------------------------------------------------------------
# 10. Server errors
# ---------------------------------------------------------------------------

class ServerErrorTest(GenerateTestCase):
    def test_503_twice_then_success_with_backoff_2_4(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        png = make_png_bytes(1024, 1365)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "generateContent", 503, error_response("unavailable"))
        fake.add("POST", "generateContent", 503, error_response("unavailable"))
        fake.add("POST", "generateContent", 200, image_response(png))
        code = self.run_main(["--limit", "1"], fake_http=fake)
        self.assertEqual(code, 0)
        self.assertEqual(self.sleep_calls, [2.0, 4.0])

    def test_four_503s_fails_the_pair(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        for _ in range(4):
            fake.add("POST", "generateContent", 503, error_response("unavailable"))
        code = self.run_main(["--limit", "1"], fake_http=fake)
        self.assertEqual(code, 1)
        self.assertEqual(self.sleep_calls, [2.0, 4.0, 8.0])

    def test_timeout_handled_like_server_error(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        png = make_png_bytes(1024, 1365)

        calls = {"n": 0}

        def fake_http(method, url, headers, body, timeout):
            if method == "GET":
                return 200, {}, preflight_ok_response()
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("timed out")
            return 200, {}, image_response(png)

        code = self.run_main(["--limit", "1"], fake_http=fake_http)
        self.assertEqual(code, 0)
        self.assertEqual(self.sleep_calls, [2.0])


# ---------------------------------------------------------------------------
# 11 & 12. Blocked / no image, bad images
# ---------------------------------------------------------------------------

class BlockedAndBadImageTest(GenerateTestCase):
    def test_blocked_response_fails_without_retry_and_continues(self):
        saints = {"saints": [saint_obj("a"), saint_obj("b")]}
        self.write_fixture(base_collections_doc(), saints)
        png = make_png_bytes(1024, 1365)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "generateContent", 200, {"candidates": [{"content": {"parts": [{"text": "no"}]}}]})
        fake.add("POST", "generateContent", 200, image_response(png))
        code = self.run_main(["--limit", "5"], fake_http=fake)
        self.assertEqual(code, 1)
        self.assertEqual(len([c for c in fake.calls if c["method"] == "POST"]), 2)

    def test_too_small_image_rejected(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        png = make_png_bytes(512, 683)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "generateContent", 200, image_response(png))
        code = self.run_main(["--limit", "1"], fake_http=fake)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.isfile(os.path.join(self.root, "images", "cola", "a.png")))
        rejected = os.listdir(generate.REJECTED_DIR)
        self.assertTrue(any(f.endswith(".bin") for f in rejected))

    def test_wrong_aspect_ratio_rejected(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        png = make_png_bytes(1200, 1200)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "generateContent", 200, image_response(png))
        code = self.run_main(["--limit", "1"], fake_http=fake)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.isfile(os.path.join(self.root, "images", "cola", "a.png")))


# ---------------------------------------------------------------------------
# 13. Three failures in a row
# ---------------------------------------------------------------------------

class ConsecutiveFailureTest(GenerateTestCase):
    def test_three_blocked_pairs_stop_the_run(self):
        saints = {"saints": [saint_obj("a"), saint_obj("b"), saint_obj("c"), saint_obj("d")]}
        self.write_fixture(base_collections_doc(), saints)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        for _ in range(3):
            fake.add("POST", "generateContent", 200, {"candidates": [{"content": {"parts": [{"text": "no"}]}}]})
        code = self.run_main(["--limit", "5"], fake_http=fake)
        self.assertEqual(code, 1)
        self.assertEqual(len([c for c in fake.calls if c["method"] == "POST"]), 3)


# ---------------------------------------------------------------------------
# 14. State file
# ---------------------------------------------------------------------------

class StateFileTest(GenerateTestCase):
    def test_failure_persisted_and_success_clears_it(self):
        saints = {"saints": [saint_obj("a")]}
        self.write_fixture(base_collections_doc(), saints)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake.add("POST", "generateContent", 200, {"candidates": [{"content": {"parts": [{"text": "no"}]}}]})
        self.run_main(["--limit", "1"], fake_http=fake)
        with open(generate.STATE_PATH, encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual(state["a:cola"]["failures"], 1)

        png = make_png_bytes(1024, 1365)
        fake2 = FakeHttp()
        fake2.add("GET", "fake-model-a", 200, preflight_ok_response())
        fake2.add("POST", "generateContent", 200, image_response(png))
        code = self.run_main(["--limit", "1", "--retry-failed"], fake_http=fake2)
        self.assertEqual(code, 0)
        with open(generate.STATE_PATH, encoding="utf-8") as f:
            state = json.load(f)
        self.assertNotIn("a:cola", state)


# ---------------------------------------------------------------------------
# 15. Key safety
# ---------------------------------------------------------------------------

class KeySafetyTest(GenerateTestCase):
    def test_key_never_appears_in_output_or_state(self):
        saints = {"saints": [saint_obj("a"), saint_obj("b"), saint_obj("c")]}
        self.write_fixture(base_collections_doc(), saints)
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        for _ in range(3):
            fake.add(
                "POST", "generateContent", 400,
                error_response("API key not valid: TESTKEY-12345", "INVALID_ARGUMENT"),
            )
        import io
        buf = io.StringIO()
        with patch("sys.stdout", buf), patch("sys.stderr", buf):
            code = self.run_main(["--limit", "5"], fake_http=fake)
        self.assertEqual(code, 2)
        self.assertNotIn("TESTKEY-12345", buf.getvalue())
        for call in fake.calls:
            self.assertNotIn("TESTKEY-12345", call["url"])
        if os.path.isfile(generate.STATE_PATH):
            with open(generate.STATE_PATH, encoding="utf-8") as f:
                self.assertNotIn("TESTKEY-12345", f.read())


# ---------------------------------------------------------------------------
# 16. Atomic write
# ---------------------------------------------------------------------------

class AtomicWriteTest(GenerateTestCase):
    def test_failed_write_leaves_no_partial_file(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        dest_dir = os.path.join(self.root, "images", "cola")
        os.makedirs(dest_dir, exist_ok=True)
        with patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                generate._atomic_write(os.path.join(dest_dir, "a.png"), b"not really a png")
        self.assertEqual(os.listdir(dest_dir), [])

    def test_saints_json_rewrite_is_all_or_nothing(self):
        collections_doc = base_collections_doc()
        saints = {"saints": [saint_obj("a")]}
        self.write_fixture(collections_doc, saints)
        with open(generate.SAINTS_PATH, "rb") as f:
            before = f.read()
        with patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                sitedata.write_saints_json(generate.SAINTS_PATH, saints["saints"])
        with open(generate.SAINTS_PATH, "rb") as f:
            after = f.read()
        self.assertEqual(before, after)


# ---------------------------------------------------------------------------
# 17. End-to-end with a local fake HTTP server
# ---------------------------------------------------------------------------

class EndToEndLocalServerTest(GenerateTestCase):
    def test_two_saints_one_success_one_quota(self):
        import http.server
        import threading

        png = make_png_bytes(1024, 1365)
        success_body = json.dumps(image_response(png)).encode()
        quota_body = json.dumps(
            error_response(
                "Daily quota exceeded, check your billing plan. limit: 0",
                "RESOURCE_EXHAUSTED", [{"retryDelay": "3600s"}],
            )
        ).encode()
        preflight_body = json.dumps(preflight_ok_response()).encode()
        state = {"calls": 0}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(preflight_body)

            def do_POST(self):
                state["calls"] += 1
                length = int(self.headers.get("Content-Length", 0))
                self.rfile.read(length)
                if state["calls"] == 1:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(success_body)
                else:
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(quota_body)

            def log_message(self, fmt, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever)
        thread.daemon = True
        thread.start()
        try:
            saints = {"saints": [saint_obj("first"), saint_obj("second")]}
            self.write_fixture(base_collections_doc(), saints)
            with patch.dict(os.environ, {"GEMINI_API_BASE": f"http://127.0.0.1:{port}"}):
                code = generate.main(["--limit", "5"])
            self.assertEqual(code, 3)
            self.assertTrue(os.path.isfile(os.path.join(self.root, "images", "cola", "first.png")))
            self.assertFalse(os.path.isfile(os.path.join(self.root, "images", "cola", "second.png")))
        finally:
            server.shutdown()
            thread.join(timeout=5)


# ---------------------------------------------------------------------------
# 18. --check-models
# ---------------------------------------------------------------------------

class CheckModelsTest(GenerateTestCase):
    def test_check_models_reports_without_generation_requests(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 200, preflight_ok_response())
        code = self.run_main(["--check-models"], fake_http=fake)
        self.assertEqual(code, 0)
        self.assertEqual(len([c for c in fake.calls if c["method"] == "POST"]), 0)
        self.assertEqual(len(fake.calls), 1)

    def test_check_models_reports_missing(self):
        self.write_fixture(base_collections_doc(), {"saints": [saint_obj("a")]})
        fake = FakeHttp()
        fake.add("GET", "fake-model-a", 404, error_response("not found"))
        code = self.run_main(["--check-models"], fake_http=fake)
        self.assertEqual(code, 4)


if __name__ == "__main__":
    unittest.main()
