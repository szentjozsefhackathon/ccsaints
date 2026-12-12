#!/usr/bin/env python3
"""Automatic portrait generation through the Gemini API (PROJECT_PLAN.md section 19).

Manual generation (the Add dialog) stays the main path; this script is optional
and off by default. It never falls back to another model, never publishes
directly (a human always merges the resulting pull request), and never prints
the API key.
"""

import argparse
import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import namedtuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import promptlib  # noqa: E402
import sitedata  # noqa: E402

try:
    from PIL import Image
    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(REPO_ROOT, "data")
STATE_PATH = os.path.join(DATA_DIR, "generation-state.json")
REJECTED_DIR = os.path.join(REPO_ROOT, "_rejected")
ISSUE_FORM_PATH = os.path.join(REPO_ROOT, ".github", "ISSUE_TEMPLATE", "submit-render.yml")
UPSTREAM_REPO = "szentjozsefhackathon/ccsaints"

DEFAULT_API_BASE = "https://generativelanguage.googleapis.com"
MAX_LIMIT_WITHOUT_YES = 50
MAX_PAIR_RETRIES = 3           # after the first attempt: up to 3 retries (4 attempts total)
MAX_FAILURES_BEFORE_SKIP = 3   # pairs with >= this many recorded failures are skipped
CONSECUTIVE_FAILURE_STOP = 3

EXIT_OK = 0
EXIT_FAILURES = 1
EXIT_BAD_KEY = 2
EXIT_QUOTA = 3
EXIT_MODEL_UNAVAILABLE = 4
EXIT_DATA = 5

PairResult = namedtuple("PairResult", ["ok", "reason"])


class QuotaOrBillingStop(Exception):
    pass


class BadKeyStop(Exception):
    pass


class ModelUnavailableError(Exception):
    pass


# ---------------------------------------------------------------------------
# HTTP (section 19.8: one function, replaced by a fake in tests)
# ---------------------------------------------------------------------------

def api_base():
    return os.environ.get("GEMINI_API_BASE", DEFAULT_API_BASE)


def http_request(method, url, headers, body, timeout):
    """Returns (status, headers_dict, parsed_json_or_bytes)."""
    req = urllib.request.Request(url, data=body, method=method)
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            resp_headers = dict(resp.headers.items())
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        status = exc.code
        resp_headers = dict(exc.headers.items()) if exc.headers else {}
        raw = exc.read()
    if raw:
        try:
            parsed = json.loads(raw)
        except (ValueError, TypeError):
            parsed = raw
    else:
        parsed = {}
    return status, resp_headers, parsed


def redact(text, key):
    if not key or not text:
        return text
    return text.replace(key, "***")


# ---------------------------------------------------------------------------
# Error classification (section 19.2 error table)
# ---------------------------------------------------------------------------

def _extract_retry_delay(error_obj, headers):
    details = error_obj.get("details", []) if isinstance(error_obj, dict) else []
    for detail in details:
        if isinstance(detail, dict) and detail.get("retryDelay"):
            match = re.match(r"^(\d+(?:\.\d+)?)s?$", str(detail["retryDelay"]))
            if match:
                return float(match.group(1))
    for key in ("Retry-After", "retry-after"):
        if headers and key in headers:
            try:
                return float(headers[key])
            except (TypeError, ValueError):
                pass
    return None


def classify_error(status, body, headers=None):
    """Classify a non-200 response. Returns (kind, retry_delay_or_None).

    kind is one of: rate_limit, quota, bad_key, model_unavailable, server_error, other.
    """
    headers = headers or {}
    error_obj = body.get("error", {}) if isinstance(body, dict) else {}
    message = str(error_obj.get("message", "")) if isinstance(error_obj, dict) else ""
    lower = message.lower()

    if status == 429:
        retry_delay = _extract_retry_delay(error_obj, headers)
        is_quota = (
            "quota" in lower or "billing" in lower or "limit: 0" in lower
            or (retry_delay is not None and retry_delay > 60)
        )
        if is_quota:
            return "quota", retry_delay
        return "rate_limit", retry_delay if retry_delay is not None else 60.0

    if status == 402:
        return "quota", None
    if status == 401:
        return "bad_key", None
    if status == 403:
        if "quota" in lower or "billing" in lower:
            return "quota", None
        return "bad_key", None
    if status == 400:
        if "api key" in lower or "api_key_invalid" in lower:
            return "bad_key", None
        if "not found" in lower or "not supported" in lower or "deprecated" in lower:
            return "model_unavailable", None
        return "other", None
    if status == 404:
        return "model_unavailable", None
    if status in (500, 502, 503, 504):
        return "server_error", None
    return "other", None


# ---------------------------------------------------------------------------
# Preflight
# ---------------------------------------------------------------------------

def preflight(api_id, api_key, timeout=30):
    """GET /v1beta/models/{api_id}. Returns (ok, reason_or_None). Costs no quota."""
    url = f"{api_base()}/v1beta/models/{api_id}"
    try:
        status, headers, parsed = http_request("GET", url, {"x-goog-api-key": api_key}, None, timeout)
    except (TimeoutError, OSError):
        return False, "network error during preflight"

    if status == 200 and isinstance(parsed, dict):
        methods = parsed.get("supportedGenerationMethods", [])
        if "generateContent" in methods:
            return True, None
        return False, "model does not support generateContent"
    if status == 404:
        return False, "model not found"

    kind, _ = classify_error(status, parsed, headers)
    if kind == "bad_key":
        raise BadKeyStop("API key was rejected during the model preflight check")
    return False, f"preflight failed with status {status}"


# ---------------------------------------------------------------------------
# Image parsing and validation (no Pillow required to read dimensions)
# ---------------------------------------------------------------------------

def _png_dimensions(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
        return None
    import struct
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def _jpeg_dimensions(data):
    import struct
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    length = len(data)
    while i + 4 <= length:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if i + 4 > length:
            break
        seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            if i + 9 > length:
                return None
            height, width = struct.unpack(">HH", data[i + 5:i + 9])
            return width, height
        i += 2 + seg_len
    return None


def image_format_and_size(data):
    dims = _png_dimensions(data)
    if dims:
        return "png", dims
    dims = _jpeg_dimensions(data)
    if dims:
        return "jpeg", dims
    return None, None


def _extract_image(parsed):
    if not isinstance(parsed, dict):
        return None
    for candidate in parsed.get("candidates", []) or []:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content", {})
        for part in (content.get("parts", []) if isinstance(content, dict) else []):
            if not isinstance(part, dict):
                continue
            inline = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline, dict) and inline.get("data"):
                try:
                    return base64.b64decode(inline["data"])
                except (ValueError, TypeError):
                    return None
    return None


def _atomic_write(dest_path, data):
    dest_dir = os.path.dirname(dest_path)
    os.makedirs(dest_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=dest_dir, prefix=".tmp-", suffix=".png")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp_path, dest_path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def _save_rejected(col_key, saint_id, raw_bytes, reason):
    os.makedirs(REJECTED_DIR, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    base = f"{col_key}-{saint_id}-{stamp}"
    with open(os.path.join(REJECTED_DIR, base + ".bin"), "wb") as f:
        f.write(raw_bytes)
    with open(os.path.join(REJECTED_DIR, base + ".reason.txt"), "w", encoding="utf-8") as f:
        f.write(reason + "\n")


def _validate_and_save(col_key, collection, saint_id, raw_bytes, shared_rules, aspect_ratio_text):
    fmt, dims = image_format_and_size(raw_bytes)
    if dims is None:
        reason = "not a valid PNG or JPEG image"
        _save_rejected(col_key, saint_id, raw_bytes, reason)
        return PairResult(False, reason)

    width, height = dims
    min_long_side = shared_rules.get("min_long_side", 1024)
    longer = max(width, height)
    if longer < min_long_side:
        reason = f"longer side is {longer}px, below the minimum {min_long_side}px"
        _save_rejected(col_key, saint_id, raw_bytes, reason)
        return PairResult(False, reason)

    target = sitedata.parse_aspect_ratio(aspect_ratio_text)
    actual = width / height
    diff = abs(actual - target) / target
    if diff > 0.03:
        reason = f"{width}x{height} differs from the required aspect ratio {aspect_ratio_text} by {diff * 100:.1f}%"
        _save_rejected(col_key, saint_id, raw_bytes, reason)
        return PairResult(False, reason)

    if fmt == "jpeg":
        if not HAS_PILLOW:
            reason = "received a JPEG and Pillow is not installed, cannot convert to PNG"
            _save_rejected(col_key, saint_id, raw_bytes, reason)
            return PairResult(False, reason)
        img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        png_bytes = buf.getvalue()
    else:
        png_bytes = raw_bytes

    dest_path = os.path.join(REPO_ROOT, collection["folder"], f"{saint_id}.png")
    _atomic_write(dest_path, png_bytes)
    return PairResult(True, None)


# ---------------------------------------------------------------------------
# Generation state (data/generation-state.json, git-ignored)
# ---------------------------------------------------------------------------

def load_state(path):
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_state(path, state):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def record_success(state, saint_id, col_key):
    state.pop(f"{saint_id}:{col_key}", None)


def record_failure(state, saint_id, col_key, reason, api_key):
    key = f"{saint_id}:{col_key}"
    entry = state.get(key, {"failures": 0})
    entry["failures"] = entry.get("failures", 0) + 1
    entry["last_error"] = redact(reason, api_key)
    entry["last_date"] = time.strftime("%Y-%m-%d", time.gmtime())
    state[key] = entry


# ---------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------

def select_pairs(collections_doc, saints_doc, state, args):
    """Missing (collection, saint) pairs, collection order then saints.json order."""
    pairs = []
    for col_key, col in collections_doc["collections"].items():
        if args.collection and col_key != args.collection:
            continue
        if not col.get("model", {}).get("api_id"):
            continue
        for saint in saints_doc["saints"]:
            if args.saint and saint["id"] != args.saint:
                continue
            render_path = os.path.join(REPO_ROOT, col["folder"], f"{saint['id']}.png")
            if os.path.isfile(render_path) and not args.overwrite:
                continue
            failures = state.get(f"{saint['id']}:{col_key}", {}).get("failures", 0)
            if failures >= MAX_FAILURES_BEFORE_SKIP and not args.retry_failed:
                continue
            pairs.append((col_key, saint))
    return pairs


def any_collection_has_api_id(collections_doc, args):
    return any(
        col.get("model", {}).get("api_id")
        for key, col in collections_doc["collections"].items()
        if not args.collection or key == args.collection
    )


def load_reference_bytes(col_key, collection, saints_by_id):
    reference_saint_id = collection["model"].get("reference_saint")
    if not reference_saint_id:
        return None
    ref_saint = saints_by_id.get(reference_saint_id)
    if not ref_saint:
        return None
    path = os.path.join(REPO_ROOT, collection["folder"], f"{reference_saint_id}.png")
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return f.read()


# ---------------------------------------------------------------------------
# One generation request, with retries (section 19.2 error table)
# ---------------------------------------------------------------------------

def build_prompt_text(saint, collection, shared_rules, reference_bytes):
    model = collection["model"]
    reference_saint_id = model.get("reference_saint")
    attach_reference = reference_bytes is not None and reference_saint_id != saint["id"]

    prompt_text = promptlib.build_prompt(saint, collection, shared_rules)
    negative = promptlib.build_negative(collection, saint)

    text = prompt_text
    if attach_reference:
        text = (
            "Use the attached image only as a style reference (palette, face modelling, "
            "line work, background). Do not copy its subject.\n\n" + text
        )
    text = text + f"\n\nAvoid: {negative}"
    return text, attach_reference


def generate_one_pair(col_key, collection, saint, shared_rules, api_key, reference_bytes):
    model = collection["model"]
    api_id = model["api_id"]
    aspect_ratio = shared_rules["aspect_ratio"]

    text, attach_reference = build_prompt_text(saint, collection, shared_rules, reference_bytes)

    parts = [{"text": text}]
    if attach_reference:
        parts.append({
            "inlineData": {
                "mimeType": "image/png",
                "data": base64.b64encode(reference_bytes).decode("ascii"),
            }
        })

    request_body = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": aspect_ratio},
        },
    }
    body_bytes = json.dumps(request_body).encode("utf-8")
    url = f"{api_base()}/v1beta/models/{api_id}:generateContent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

    attempt = 0
    backoff = 2.0
    while True:
        attempt += 1
        try:
            status, resp_headers, parsed = http_request("POST", url, headers, body_bytes, 60)
        except (TimeoutError, OSError):
            status, resp_headers, parsed = 504, {}, {}

        if status == 200:
            image_bytes = _extract_image(parsed)
            if image_bytes is None:
                return PairResult(False, "blocked or no image in the response")
            return _validate_and_save(col_key, collection, saint["id"], image_bytes, shared_rules, aspect_ratio)

        kind, retry_delay = classify_error(status, parsed, resp_headers)

        if kind == "quota":
            raise QuotaOrBillingStop()
        if kind == "bad_key":
            raise BadKeyStop()
        if kind == "model_unavailable":
            raise ModelUnavailableError(
                f"Model '{api_id}' is not available. Update model.api_id in data/collections.json."
            )
        if kind == "rate_limit":
            if attempt > MAX_PAIR_RETRIES:
                return PairResult(False, "rate limited repeatedly, giving up")
            time.sleep(min(retry_delay or 60.0, 60.0))
            continue
        if kind == "server_error":
            if attempt > MAX_PAIR_RETRIES:
                return PairResult(False, "server error repeatedly, giving up")
            time.sleep(backoff)
            backoff *= 2
            continue
        return PairResult(False, f"unexpected response (status {status})")


# ---------------------------------------------------------------------------
# --pr flow (section 19.3): validate, branch, commit, push, open a PR
# ---------------------------------------------------------------------------

def _run_git(*args, check=True):
    result = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def git_status_porcelain():
    result = _run_git("status", "--porcelain", "--untracked-files=all")
    return [line[3:].strip() for line in result.stdout.splitlines() if line.strip()]


def _parse_github_owner(remote_url):
    match = re.search(r"github\.com[:/]([^/]+)/", remote_url or "")
    return match.group(1) if match else None


def run_pr_flow(generated, collections_doc):
    if not generated:
        print("generate.py: nothing generated, skipping pull request.")
        return

    expected = set()
    for col_key, saint_id in generated:
        folder = collections_doc["collections"][col_key]["folder"]
        expected.add(os.path.join(folder, f"{saint_id}.png").replace(os.sep, "/"))

    dirty = set(git_status_porcelain())
    unrelated = dirty - expected
    if unrelated:
        print(
            "generate.py: refusing to create a pull request: the working tree has "
            f"unrelated uncommitted changes: {sorted(unrelated)}",
            file=sys.stderr,
        )
        return

    build_result = subprocess.run(
        [sys.executable, os.path.join("tools", "build.py")], cwd=REPO_ROOT, capture_output=True, text=True
    )
    if build_result.returncode != 0:
        print("generate.py: refusing to create a pull request: python3 tools/build.py failed:", file=sys.stderr)
        print(build_result.stdout + build_result.stderr, file=sys.stderr)
        return

    date = time.strftime("%Y-%m-%d", time.gmtime())
    branch = f"generate/{date}-{len(generated)}"
    _run_git("checkout", "-b", branch)
    _run_git("add", *sorted(expected))
    _run_git("commit", "-m", f"Add {len(generated)} generated portraits")
    _run_git("push", "-u", "origin", branch)

    body_lines = ["Generated portraits:", ""]
    for col_key, saint_id in generated:
        folder = collections_doc["collections"][col_key]["folder"]
        path = os.path.join(REPO_ROOT, folder, f"{saint_id}.png")
        try:
            width, height = sitedata.read_png_size(path)
            size_text = f"{width}x{height}"
        except (OSError, ValueError):
            size_text = "unknown size"
        body_lines.append(f"- {saint_id} / {col_key}: {size_text}")
    body = "\n".join(body_lines)

    pr_result = subprocess.run(
        ["gh", "pr", "create", "--repo", UPSTREAM_REPO,
         "--title", f"Add {len(generated)} generated portraits", "--body", body],
        cwd=REPO_ROOT, capture_output=True, text=True,
    )
    if pr_result.returncode == 0:
        print(pr_result.stdout.strip())
        return

    remote_result = _run_git("remote", "get-url", "origin", check=False)
    owner = _parse_github_owner(remote_result.stdout.strip())
    if owner:
        compare_url = f"https://github.com/{UPSTREAM_REPO}/compare/main...{owner}:{branch}?expand=1"
    else:
        compare_url = f"https://github.com/{UPSTREAM_REPO}/compare/main...{branch}?expand=1"
    print("generate.py: could not open a pull request automatically (gh failed or is missing).")
    print(f"Open a pull request yourself: {compare_url}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def load_dotenv_file(path=None):
    """Load KEY=VALUE lines from a local, git-ignored .env file into the
    environment, without overriding a value already set. The key is still
    only ever read from the environment (section 19.1); this just offers a
    local way to put it there without typing it on the command line."""
    if path is None:
        path = os.path.join(REPO_ROOT, ".env")
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, value)


def build_arg_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--collection")
    parser.add_argument("--saint")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--delay", type=float, default=3.0)
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Regenerate one existing render in place (requires --collection and --saint). "
             "The old file stays on disk until the new one is validated, then is replaced atomically.",
    )
    parser.add_argument("--check-models", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--pr", action="store_true")
    return parser


def print_dry_run(collections_doc, saints_doc, pairs):
    shared_rules = collections_doc["shared_rules"]
    if not pairs:
        print("Nothing to generate: no missing (saint, collection) pairs for the given filters.")
        return
    for col_key, saint in pairs:
        collection = collections_doc["collections"][col_key]
        prompt_text = promptlib.build_prompt(saint, collection, shared_rules)
        negative = promptlib.build_negative(collection, saint)
        print(f"=== {saint['id']} / {col_key} (model: {collection['model']['name']}) ===")
        print(prompt_text)
        print(f"Avoid: {negative}")
        print()


def check_models(collections_doc, args):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("generate.py: GEMINI_API_KEY is not set", file=sys.stderr)
        return EXIT_BAD_KEY

    results = {}
    exit_code = EXIT_OK
    for col_key, col in collections_doc["collections"].items():
        if args.collection and col_key != args.collection:
            continue
        api_id = col.get("model", {}).get("api_id")
        if not api_id:
            results[col_key] = {"available": None, "reason": "no api_id configured"}
            continue
        try:
            ok, reason = preflight(api_id, api_key)
        except BadKeyStop:
            return EXIT_BAD_KEY
        results[col_key] = {"available": ok, "reason": reason, "api_id": api_id}
        if not ok:
            exit_code = EXIT_MODEL_UNAVAILABLE

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for col_key, r in results.items():
            if r["available"] is True:
                status = "available"
            elif r["available"] is None:
                status = "unknown"
            else:
                status = "UNAVAILABLE"
            suffix = f" ({r['reason']})" if r.get("reason") else ""
            print(f"{col_key}: {status}{suffix}")
    return exit_code


def build_summary(generated, failed, unavailable_collections, stopped_reason, total_pairs):
    return {
        "generated": [{"collection": c, "saint": s} for c, s in generated],
        "failed": [{"collection": c, "saint": s, "reason": r} for c, s, r in failed],
        "unavailable_collections": sorted(unavailable_collections),
        "stopped_reason": stopped_reason,
        "remaining": max(0, total_pairs - len(generated) - len(failed)),
    }


def print_summary(summary, as_json):
    if as_json:
        print(json.dumps(summary, indent=2))
        return
    print(f"Generated: {len(summary['generated'])}")
    for item in summary["generated"]:
        print(f"  + {item['saint']} / {item['collection']}")
    print(f"Failed: {len(summary['failed'])}")
    for item in summary["failed"]:
        print(f"  - {item['saint']} / {item['collection']}: {item['reason']}")
    if summary["unavailable_collections"]:
        print(f"Unavailable collections: {', '.join(summary['unavailable_collections'])}")
    if summary["stopped_reason"]:
        print(f"Stopped early: {summary['stopped_reason']}")
    print(f"Remaining: {summary['remaining']}")


def main(argv=None):
    load_dotenv_file()
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if not args.check_models and args.limit is None:
        print("generate.py: --limit is required (unless --check-models)", file=sys.stderr)
        return 2
    if args.limit is not None and args.limit <= 0:
        print("generate.py: --limit must be a positive integer", file=sys.stderr)
        return 2
    if args.limit is not None and args.limit > MAX_LIMIT_WITHOUT_YES and not args.yes:
        print(
            f"generate.py: --limit {args.limit} is above {MAX_LIMIT_WITHOUT_YES}; pass --yes to confirm",
            file=sys.stderr,
        )
        return 2
    if args.overwrite and not (args.collection and args.saint):
        print(
            "generate.py: --overwrite requires both --collection and --saint, to name exactly one pair",
            file=sys.stderr,
        )
        return 2

    try:
        collections_doc, saints_doc = sitedata.load_data(DATA_DIR)
    except (OSError, ValueError) as exc:
        print(f"generate.py: {exc}", file=sys.stderr)
        return EXIT_DATA

    errors, _warnings = sitedata.validate(collections_doc, saints_doc, REPO_ROOT, ISSUE_FORM_PATH)
    if errors:
        for err in errors:
            print(f"generate.py: {err}", file=sys.stderr)
        return EXIT_DATA

    if args.check_models:
        return check_models(collections_doc, args)

    state = load_state(STATE_PATH)
    pairs = select_pairs(collections_doc, saints_doc, state, args)

    if not pairs and not any_collection_has_api_id(collections_doc, args):
        print(
            "No collection has an API model id (model.api_id) configured in "
            "data/collections.json; nothing can be generated via the API yet."
        )
        return EXIT_OK

    if args.dry_run:
        print_dry_run(collections_doc, saints_doc, pairs[: args.limit])
        return EXIT_OK

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("generate.py: GEMINI_API_KEY is not set", file=sys.stderr)
        return EXIT_BAD_KEY

    saints_by_id = {s["id"]: s for s in saints_doc["saints"]}
    reference_cache = {}
    unavailable_collections = set()
    generated = []
    failed = []
    consecutive_failures = 0
    stopped_reason = None
    first_pair = True

    for col_key, saint in pairs:
        if len(generated) >= args.limit:
            break
        if col_key in unavailable_collections:
            continue

        if col_key not in reference_cache:
            collection = collections_doc["collections"][col_key]
            try:
                ok, reason = preflight(collection["model"]["api_id"], api_key)
            except BadKeyStop:
                stopped_reason = "bad_key"
                break
            if not ok:
                unavailable_collections.add(col_key)
                print(
                    f"generate.py: model '{collection['model']['api_id']}' is not available "
                    f"for collection '{col_key}': {reason}",
                    file=sys.stderr,
                )
                continue
            reference_cache[col_key] = load_reference_bytes(col_key, collection, saints_by_id)

        if not first_pair:
            time.sleep(args.delay)
        first_pair = False

        collection = collections_doc["collections"][col_key]
        reference_bytes = reference_cache.get(col_key)

        try:
            result = generate_one_pair(
                col_key, collection, saint, collections_doc["shared_rules"], api_key, reference_bytes
            )
        except QuotaOrBillingStop:
            stopped_reason = "quota"
            break
        except BadKeyStop:
            stopped_reason = "bad_key"
            break
        except ModelUnavailableError as exc:
            unavailable_collections.add(col_key)
            print(f"generate.py: {exc}", file=sys.stderr)
            continue

        if result.ok:
            generated.append((col_key, saint["id"]))
            consecutive_failures = 0
            record_success(state, saint["id"], col_key)
        else:
            failed.append((col_key, saint["id"], result.reason))
            consecutive_failures += 1
            record_failure(state, saint["id"], col_key, result.reason, api_key)
            if consecutive_failures >= CONSECUTIVE_FAILURE_STOP:
                stopped_reason = "consecutive_failures"
                save_state(STATE_PATH, state)
                break
        save_state(STATE_PATH, state)

    if stopped_reason == "bad_key":
        exit_code = EXIT_BAD_KEY
    elif stopped_reason == "quota":
        exit_code = EXIT_QUOTA
    elif stopped_reason == "consecutive_failures":
        exit_code = EXIT_FAILURES
    elif unavailable_collections:
        exit_code = EXIT_MODEL_UNAVAILABLE
    elif failed:
        exit_code = EXIT_FAILURES
    else:
        exit_code = EXIT_OK

    summary = build_summary(generated, failed, unavailable_collections, stopped_reason, len(pairs))
    print_summary(summary, args.json)

    if args.pr:
        run_pr_flow(generated, collections_doc)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
