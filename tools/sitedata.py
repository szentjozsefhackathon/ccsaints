"""Load and validate data/*.json, and read small facts out of the GitHub issue forms (PROJECT_PLAN.md section 7, 7.2)."""

import json
import os
import re
import struct
import tempfile
from collections import OrderedDict

REQUIRED_COLLECTION_FIELDS = [
    "title", "short_title", "description", "folder", "model",
    "opening", "proportions", "style_prompt", "negative",
]
REQUIRED_MODEL_FIELDS = ["name", "provider", "api_id", "reference_saint", "reference_note"]
REQUIRED_SHARED_RULE_FIELDS = ["min_long_side", "aspect_ratio"]
SAINT_ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
VALID_STATUSES = {"saint", "blessed", "venerable"}

SAINT_KEY_ORDER = ["id", "name", "native_name", "status", "source", "era_and_role", "recognition", "features"]
FEATURE_KEY_ORDER = ["age_and_build", "hair", "facial_hair", "expression", "vestments", "attributes"]


class BuildError(Exception):
    """Raised when the data fails validation; the build must stop."""


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_data(data_dir):
    collections_doc = load_json(os.path.join(data_dir, "collections.json"))
    saints_doc = load_json(os.path.join(data_dir, "saints.json"))
    return collections_doc, saints_doc


def read_png_size(path):
    """Width and height from a PNG header, no Pillow required (section 7, step 3)."""
    with open(path, "rb") as f:
        header = f.read(33)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a valid PNG file")
    width, height = struct.unpack(">II", header[16:24])
    return width, height


def parse_aspect_ratio(text):
    w, h = text.split(":")
    return int(w) / int(h)


def check_render_image(path, min_long_side, aspect_ratio_text):
    """Section 7 step 1: size/aspect warnings for one render. Returns a list of warning strings."""
    width, height = read_png_size(path)
    warnings = []
    longer = max(width, height)
    if longer < min_long_side:
        warnings.append(
            f"{path}: longer side is {longer}px, below the minimum {min_long_side}px"
        )
    target = parse_aspect_ratio(aspect_ratio_text)
    actual = width / height
    diff = abs(actual - target) / target
    if diff > 0.03:
        warnings.append(
            f"{path}: {width}x{height} differs from the required aspect ratio {aspect_ratio_text} by {diff * 100:.1f}%"
        )
    return warnings


def validate(collections_doc, saints_doc, repo_root, issue_form_path):
    """Section 7 step 1. Returns (errors, warnings); both are lists of strings."""
    errors = []
    warnings = []

    shared_rules = collections_doc.get("shared_rules")
    if not isinstance(shared_rules, dict):
        errors.append("collections.json: missing 'shared_rules'")
        shared_rules = {}

    collections = collections_doc.get("collections")
    if not isinstance(collections, dict) or not collections:
        errors.append("collections.json: missing or empty 'collections'")
        collections = {}

    for field in REQUIRED_SHARED_RULE_FIELDS:
        if field not in shared_rules:
            errors.append(f"collections.json: shared_rules is missing field '{field}'")

    min_long_side = shared_rules.get("min_long_side", 1024)
    aspect_ratio = shared_rules.get("aspect_ratio")

    for key, col in collections.items():
        if not isinstance(col, dict):
            errors.append(f"collections.json: collection '{key}' is not an object")
            continue
        for field in REQUIRED_COLLECTION_FIELDS:
            if field not in col:
                errors.append(f"collections.json: collection '{key}' is missing field '{field}'")
        model = col.get("model")
        if not isinstance(model, dict):
            errors.append(f"collections.json: collection '{key}' model is not an object")
        else:
            for field in REQUIRED_MODEL_FIELDS:
                if field not in model:
                    errors.append(f"collections.json: collection '{key}' model is missing field '{field}'")

    try:
        options = issue_form_dropdown_options(issue_form_path, "collection")
        if set(options) != set(collections.keys()):
            errors.append(
                f"submit-render.yml: collection dropdown options {sorted(options)} "
                f"do not match collection keys {sorted(collections.keys())}"
            )
    except (OSError, ValueError) as exc:
        errors.append(f"submit-render.yml: {exc}")

    saints = saints_doc.get("saints")
    if not isinstance(saints, list):
        errors.append("saints.json: 'saints' must be a list")
        saints = []

    seen_ids = set()

    for saint in saints:
        sid = saint.get("id")
        if not isinstance(sid, str) or not SAINT_ID_RE.match(sid):
            errors.append(f"saints.json: saint id {sid!r} is not lowercase ASCII with hyphens")
        elif sid in seen_ids:
            errors.append(f"saints.json: duplicate saint id '{sid}'")
        seen_ids.add(sid)

        status = saint.get("status")
        if status not in VALID_STATUSES:
            errors.append(f"saints.json: saint '{sid}' has invalid status {status!r}")

        source = saint.get("source")
        if source is not None and not str(source).startswith("https://"):
            errors.append(f"saints.json: saint '{sid}' has a source that is not an https:// URL")

        features = saint.get("features", {})
        attributes = features.get("attributes", [])
        if not isinstance(attributes, list):
            errors.append(f"saints.json: saint '{sid}' features.attributes is not a list")

        # recognition is optional; when present it is a list of short non-empty terms.
        recognition = saint.get("recognition")
        if recognition is not None and (
            not isinstance(recognition, list)
            or not all(isinstance(t, str) and t.strip() for t in recognition)
        ):
            errors.append(f"saints.json: saint '{sid}' recognition is not a list of non-empty texts")

    # Render existence lives on disk, not in saints.json: every PNG inside a
    # collection's folder must be named after a known saint id (section 21:
    # the image file is the single source of truth for "is it rendered").
    renders_by_collection = {key: set() for key in collections}
    for key, col in collections.items():
        if not isinstance(col, dict):
            continue
        folder = col.get("folder", "")
        folder_path = os.path.join(repo_root, folder)
        if not os.path.isdir(folder_path):
            continue
        for filename in sorted(os.listdir(folder_path)):
            if not filename.endswith(".png"):
                continue
            sid = filename[: -len(".png")]
            if sid not in seen_ids:
                errors.append(f"images/{key}: '{filename}' does not match any saint id in saints.json")
                continue
            renders_by_collection[key].add(sid)

            full_path = os.path.join(folder_path, filename)
            if aspect_ratio:
                try:
                    warnings.extend(check_render_image(full_path, min_long_side, aspect_ratio))
                except ValueError as exc:
                    errors.append(str(exc))

    for key, col in collections.items():
        if not isinstance(col, dict):
            continue
        reference_saint = col.get("model", {}).get("reference_saint")
        if reference_saint is None:
            continue
        if reference_saint not in seen_ids:
            errors.append(f"collections.json: collection '{key}' reference_saint '{reference_saint}' does not exist")
        elif reference_saint not in renders_by_collection.get(key, set()):
            errors.append(
                f"collections.json: collection '{key}' reference_saint '{reference_saint}' has no render in that collection"
            )

    return errors, warnings


# ---------------------------------------------------------------------------
# Section 7.2: reading GitHub issue forms (YAML) without a PyYAML dependency.
# ---------------------------------------------------------------------------

_ID_RE = re.compile(r'^\s*id:\s*["\']?([A-Za-z0-9_-]+)["\']?\s*(?:#.*)?$')
_OPTIONS_HEADER_RE = re.compile(r'^(\s*)options:\s*(?:#.*)?$')
_LIST_ITEM_RE = re.compile(r'^(\s*)-\s*["\']?(.*?)["\']?\s*(?:#.*)?$')


def issue_form_field_ids(path):
    """Every "id: x" in document order. Raises if none are found."""
    ids = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            match = _ID_RE.match(line)
            if match:
                ids.append(match.group(1))
    if not ids:
        raise ValueError(f"{path}: no field ids found")
    return ids


def issue_form_dropdown_options(path, field_id):
    """The 'options' list of the field with this id. Raises if the field or its options are not found."""
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()

    target_index = None
    for i, line in enumerate(lines):
        match = _ID_RE.match(line)
        if match and match.group(1) == field_id:
            target_index = i
            break
    if target_index is None:
        raise ValueError(f"{path}: field '{field_id}' not found")

    i = target_index + 1
    while i < len(lines):
        line = lines[i]
        if _ID_RE.match(line):
            break
        header_match = _OPTIONS_HEADER_RE.match(line)
        if header_match:
            header_indent = len(header_match.group(1))
            options = []
            i += 1
            while i < len(lines):
                item_line = lines[i]
                if not item_line.strip():
                    i += 1
                    continue
                item_indent = len(item_line) - len(item_line.lstrip(" "))
                if item_indent <= header_indent:
                    break
                item_match = _LIST_ITEM_RE.match(item_line)
                if not item_match:
                    break
                options.append(item_match.group(2))
                i += 1
            return options
        i += 1

    raise ValueError(f"{path}: field '{field_id}' has no 'options' list")


# ---------------------------------------------------------------------------
# Canonical saints.json formatting (section 5.2), shared by add_saint.py and generate.py.
# ---------------------------------------------------------------------------

def canonical_saint(saint):
    ordered = OrderedDict()
    for key in SAINT_KEY_ORDER:
        if key == "features":
            features = saint.get("features", {})
            ordered_features = OrderedDict()
            for fkey in FEATURE_KEY_ORDER:
                if fkey in features:
                    ordered_features[fkey] = features[fkey]
            ordered["features"] = ordered_features
        elif key in saint:
            ordered[key] = saint[key]
    return ordered


def write_saints_json(path, saints_list):
    """Writes atomically (temp file + rename) so a crash mid-write never leaves a half-written file."""
    doc = OrderedDict()
    doc["saints"] = [canonical_saint(s) for s in saints_list]
    dest_dir = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=dest_dir, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
