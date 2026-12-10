#!/usr/bin/env python3
"""Pull request rules for outside contributors (PROJECT_PLAN.md section 19.7b).

    python3 tools/check_pr.py --base-ref origin/main --author-association OWNER|MEMBER|COLLABORATOR|CONTRIBUTOR|NONE

Exit code 0 means pass, 1 means one or more rules failed. Every failure is
printed as one line "path: reason". No GitHub API or network access is used:
changed paths come from `git diff` and old file content from `git show`.
"""

import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import add_saint  # noqa: E402
import sitedata  # noqa: E402

PRIVILEGED_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}
ALLOWED_RENDER_KEYS = {"file", "prompt"}
REQUIRED_FEATURE_FIELDS = ["age_and_build", "hair", "facial_hair", "expression", "vestments", "attributes"]
VALID_STATUSES = ("saint", "blessed", "venerable")


def git_diff_changed_paths(base_ref, repo_root):
    result = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=ACMRD", f"{base_ref}...HEAD"],
        cwd=repo_root, capture_output=True, text=True, check=True,
    )
    return [line for line in result.stdout.splitlines() if line.strip()]


def git_show(base_ref, path, repo_root):
    """Returns the file's content at base_ref, or None if it did not exist there."""
    result = subprocess.run(
        ["git", "show", f"{base_ref}:{path}"], cwd=repo_root, capture_output=True, text=True,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def _saints_by_id(doc_text):
    doc = json.loads(doc_text) if doc_text else {"saints": []}
    return {s["id"]: s for s in doc.get("saints", [])}


def _check_new_saint(saint):
    failures = []
    sid = saint.get("id", "")
    name = saint.get("name", "")
    status = saint.get("status", "")

    source = saint.get("source")
    if not source or not str(source).startswith("https://"):
        failures.append(("data/saints.json", f"new saint '{sid}' is missing a valid https:// source"))

    expected_id = add_saint.slugify(name)
    if sid != expected_id:
        failures.append(
            ("data/saints.json", f"new saint id '{sid}' does not match slugify(name) = '{expected_id}'")
        )

    if status not in VALID_STATUSES or not add_saint.status_word_matches(name, status):
        failures.append(
            ("data/saints.json", f"new saint '{sid}' has a status word in the name that contradicts status '{status}'")
        )

    features = saint.get("features", {}) if isinstance(saint.get("features"), dict) else {}
    for field in REQUIRED_FEATURE_FIELDS:
        if field not in features or features[field] in (None, "", []):
            failures.append(("data/saints.json", f"new saint '{sid}' is missing required feature '{field}'"))

    return failures


def _check_new_render(sid, col_key, render, collections, min_long_side, repo_root):
    failures = []
    if not isinstance(render, dict):
        return [("data/saints.json", f"saint '{sid}' render '{col_key}' is not an object")]

    extra_keys = set(render.keys()) - ALLOWED_RENDER_KEYS
    if extra_keys:
        failures.append(
            ("data/saints.json", f"saint '{sid}' render '{col_key}' has unknown key(s) {sorted(extra_keys)}")
        )

    filename = render.get("file")
    expected_filename = f"{sid}.png"
    if filename != expected_filename:
        failures.append(
            ("data/saints.json", f"saint '{sid}' render '{col_key}' file must be named '{expected_filename}'")
        )
        return failures

    collection = collections.get(col_key)
    if not collection:
        return failures + [("data/saints.json", f"saint '{sid}' render references unknown collection '{col_key}'")]

    folder = collection.get("folder", "")
    rel_path = os.path.join(folder, filename)
    full_path = os.path.join(repo_root, folder, filename)
    if not os.path.isfile(full_path):
        return failures + [(rel_path, "image file does not exist")]

    aspect_ratio = collection.get("model", {}).get("aspect_ratio")
    try:
        warnings = sitedata.check_render_image(full_path, min_long_side, aspect_ratio) if aspect_ratio else []
    except ValueError as exc:
        return failures + [(rel_path, str(exc))]

    failures.extend((rel_path, warning) for warning in warnings)
    return failures


def check_pr(base_ref, author_association, repo_root):
    """Returns a list of (path, reason) failures; empty means the pull request passes."""
    if author_association in PRIVILEGED_ASSOCIATIONS:
        return []

    failures = []
    changed_paths = git_diff_changed_paths(base_ref, repo_root)

    for path in changed_paths:
        if path == "data/saints.json" or path.startswith("images/"):
            continue
        failures.append((path, "outside contributors may only change images/** and data/saints.json"))

    old_saints = _saints_by_id(git_show(base_ref, "data/saints.json", repo_root))
    with open(os.path.join(repo_root, "data", "saints.json"), encoding="utf-8") as f:
        new_saints = {s["id"]: s for s in json.load(f).get("saints", [])}
    with open(os.path.join(repo_root, "data", "collections.json"), encoding="utf-8") as f:
        collections_doc = json.load(f)
    collections = collections_doc.get("collections", {})
    min_long_side = collections_doc.get("shared_rules", {}).get("min_long_side", 1024)

    old_render_paths = set()
    for old_saint in old_saints.values():
        old_renders = old_saint.get("renders", {}) if isinstance(old_saint.get("renders"), dict) else {}
        for col_key, render in old_renders.items():
            folder = collections.get(col_key, {}).get("folder", "")
            if isinstance(render, dict) and render.get("file"):
                old_render_paths.add(os.path.join(folder, render["file"]))
    for path in changed_paths:
        if path in old_render_paths:
            failures.append((path, "an existing render image may not be modified or replaced by an outside contributor"))

    for sid, old_saint in old_saints.items():
        if sid not in new_saints:
            failures.append(("data/saints.json", f"existing saint '{sid}' was removed"))

    for sid, new_saint in new_saints.items():
        old_saint = old_saints.get(sid)
        new_renders = new_saint.get("renders", {}) if isinstance(new_saint.get("renders"), dict) else {}

        if old_saint is None:
            failures.extend(_check_new_saint(new_saint))
            old_renders = {}
        else:
            non_render_old = {k: v for k, v in old_saint.items() if k != "renders"}
            non_render_new = {k: v for k, v in new_saint.items() if k != "renders"}
            if non_render_old != non_render_new:
                failures.append(("data/saints.json", f"existing saint '{sid}' data was changed"))
            old_renders = old_saint.get("renders", {}) if isinstance(old_saint.get("renders"), dict) else {}
            for col_key, old_render in old_renders.items():
                new_render = new_renders.get(col_key)
                if new_render is None:
                    failures.append(("data/saints.json", f"saint '{sid}' render '{col_key}' was removed"))
                elif new_render != old_render:
                    failures.append(("data/saints.json", f"saint '{sid}' render '{col_key}' was modified"))

        for col_key, render in new_renders.items():
            if col_key in old_renders:
                continue
            failures.extend(_check_new_render(sid, col_key, render, collections, min_long_side, repo_root))

    return failures


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", required=True)
    parser.add_argument("--author-association", required=True)
    args = parser.parse_args(argv)

    repo_root = os.getcwd()
    failures = check_pr(args.base_ref, args.author_association, repo_root)
    lines = [f"{path}: {reason}" for path, reason in failures]

    for line in lines:
        print(line)

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as f:
            for line in lines:
                f.write(line + "\n")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
