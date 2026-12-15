#!/usr/bin/env python3
"""Add a new saint to data/saints.json (PROJECT_PLAN.md section 8.8).

Usage:
    python3 tools/add_saint.py                  interactive prompts
    python3 tools/add_saint.py --from-issue FILE reads a filled propose-saint issue body (a JSON field)
"""

import argparse
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sitedata  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAINTS_PATH = os.path.join(REPO_ROOT, "data", "saints.json")

STATUS_PREFIXES = ["Saint", "St.", "St", "Blessed", "Bl.", "Venerable", "Ven."]
STATUS_WORDS = {
    "saint": ["saint", "st"],
    "blessed": ["blessed", "bl"],
    "venerable": ["venerable", "ven"],
}
VALID_STATUSES = ("saint", "blessed", "venerable")


class AddSaintError(Exception):
    pass


def slugify(name):
    """id generation rule (8.8): strip status word, transliterate, lowercase, hyphenate."""
    text = name.strip()
    for prefix in STATUS_PREFIXES:
        if text.startswith(prefix + " "):
            text = text[len(prefix):].strip()
            break
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def status_word(name):
    """The leading status word of a name, lowercased and without trailing dot, or None."""
    first = name.strip().split(" ", 1)[0] if name.strip() else ""
    return first.rstrip(".").lower() or None


def status_word_matches(name, status):
    word = status_word(name)
    if word is None:
        return False
    return word in STATUS_WORDS.get(status, [])


def strip_bullet(line):
    """Remove a leading bullet or numbering marker from one attributes line."""
    return re.sub(r"^\s*(?:[-*]|\d+[.)])\s+", "", line).strip()


def parse_attributes(text):
    lines = [strip_bullet(line) for line in text.splitlines()]
    return [line for line in lines if line]


MIN_RECOGNITION, MAX_RECOGNITION = 2, 5


def clean_recognition(recognition):
    """The optional recognition terms as a clean list; [] when there are none."""
    if recognition is None or recognition == []:
        return []
    if (not isinstance(recognition, list) or not all(isinstance(t, str) and t.strip() for t in recognition)):
        raise AddSaintError("recognition must be a list of short non-empty texts")
    terms = [t.strip() for t in recognition]
    if not MIN_RECOGNITION <= len(terms) <= MAX_RECOGNITION:
        raise AddSaintError(f"recognition must have {MIN_RECOGNITION}-{MAX_RECOGNITION} terms, not {len(terms)}")
    if len(set(terms)) != len(terms):
        raise AddSaintError("recognition terms must be different from each other")
    return terms


def build_saint(name, status, source, era_and_role, age_and_build, hair,
                 facial_hair, expression, vestments, attributes, native_name="", recognition=None):
    if status not in VALID_STATUSES:
        raise AddSaintError(f"invalid status {status!r}: must be one of {VALID_STATUSES}")
    if not source:
        raise AddSaintError("source is required")
    if not source.startswith("https://"):
        raise AddSaintError(f"source must start with https://: {source!r}")
    if not status_word_matches(name, status):
        raise AddSaintError(
            f"name {name!r} does not start with a status word matching status {status!r}"
        )

    saint_id = slugify(name)
    if not saint_id:
        raise AddSaintError(f"name {name!r} produced an empty id")

    saint = {
        "id": saint_id,
        "name": name.strip(),
    }
    # Optional fields are left out entirely when empty, so the record stays as it was before.
    if native_name.strip():
        saint["native_name"] = native_name.strip()
    saint.update({
        "status": status,
        "source": source.strip(),
        "era_and_role": era_and_role.strip(),
    })
    terms = clean_recognition(recognition)
    if terms:
        saint["recognition"] = terms
    saint["features"] = {
        "age_and_build": age_and_build.strip(),
        "hair": hair.strip(),
        "facial_hair": facial_hair.strip(),
        "expression": expression.strip(),
        "vestments": vestments.strip(),
        "attributes": attributes,
    }
    return saint


def load_saints(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["saints"]


def append_saint(path, saint):
    saints = load_saints(path)
    if any(s["id"] == saint["id"] for s in saints):
        raise AddSaintError(f"a saint with id {saint['id']!r} already exists")
    saints.append(saint)
    sitedata.write_saints_json(path, saints)


def parse_issue_body(text):
    """Split a GitHub issue-form body into {label: content} by '### {label}' headers."""
    text = text.replace("\r\n", "\n")
    sections = {}
    label = None
    lines = []
    for line in text.split("\n"):
        match = re.match(r"^###\s+(.+?)\s*$", line)
        if match:
            if label is not None:
                sections[label] = "\n".join(lines).strip()
            label = match.group(1)
            lines = []
        else:
            lines.append(line)
    if label is not None:
        sections[label] = "\n".join(lines).strip()
    return sections


def field_value(sections, label, required=True):
    value = sections.get(label, "")
    if value == "_No response_":
        value = ""
    if required and not value:
        raise AddSaintError(f"missing required field: {label!r}")
    return value


JSON_FIELD_LABEL = "Saint JSON"
TOP_LEVEL_KEYS = {"id", "name", "native_name", "status", "source", "era_and_role", "recognition", "features"}
REQUIRED_TOP_LEVEL_KEYS = ("name", "status", "source", "era_and_role", "features")
FEATURE_KEYS = ("age_and_build", "hair", "facial_hair", "expression", "vestments", "attributes")
MIN_ATTRIBUTES, MAX_ATTRIBUTES = 2, 4


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise AddSaintError(f"{label} must be a non-empty text")
    return value


def saint_from_json_text(text):
    """Build a saint from the JSON a contributor pasted (the shape of one saints.json entry).

    Strict on purpose: unknown keys are errors, so nothing but the documented fields can
    reach saints.json. An "id" may be given but must equal the one derived from the name.
    """
    fenced = re.search(r"```[a-zA-Z]*\s*\n(.*?)\n\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise AddSaintError(f"the saint JSON is not valid JSON: {exc}")
    if not isinstance(data, dict):
        raise AddSaintError("the saint JSON must be one object")
    unknown = sorted(set(data) - TOP_LEVEL_KEYS)
    if unknown:
        raise AddSaintError(f"unknown field(s): {', '.join(unknown)}")
    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in data:
            raise AddSaintError(f"missing field: {key}")
    features = data["features"]
    if not isinstance(features, dict):
        raise AddSaintError("features must be an object")
    unknown = sorted(set(features) - set(FEATURE_KEYS))
    if unknown:
        raise AddSaintError(f"unknown field(s) in features: {', '.join(unknown)}")
    for key in FEATURE_KEYS:
        if key not in features:
            raise AddSaintError(f"missing field in features: {key}")
    attributes = features["attributes"]
    if (not isinstance(attributes, list) or not all(isinstance(a, str) and a.strip() for a in attributes)
            or not MIN_ATTRIBUTES <= len(attributes) <= MAX_ATTRIBUTES):
        raise AddSaintError(
            f"features.attributes must be a list of {MIN_ATTRIBUTES}-{MAX_ATTRIBUTES} non-empty texts"
        )
    native_name = data.get("native_name", "")
    if not isinstance(native_name, str):
        raise AddSaintError("native_name must be a text")
    saint = build_saint(
        _text(data["name"], "name"),
        _text(data["status"], "status").strip().lower(),
        _text(data["source"], "source"),
        _text(data["era_and_role"], "era_and_role"),
        _text(features["age_and_build"], "features.age_and_build"),
        _text(features["hair"], "features.hair"),
        _text(features["facial_hair"], "features.facial_hair"),
        _text(features["expression"], "features.expression"),
        _text(features["vestments"], "features.vestments"),
        [a.strip() for a in attributes],
        native_name=native_name, recognition=data.get("recognition"),
    )
    given_id = data.get("id", "")
    if given_id and given_id != saint["id"]:
        raise AddSaintError(f"id {given_id!r} does not match the id from the name: {saint['id']!r}")
    return saint


def saint_from_issue_body(text):
    sections = parse_issue_body(text)
    return saint_from_json_text(field_value(sections, JSON_FIELD_LABEL))


def prompt(label):
    return input(f"{label}: ").strip()


def prompt_lines(label):
    print(f"{label} (one per line, empty line to finish):")
    lines = []
    while True:
        line = input("  ")
        if not line.strip():
            break
        lines.append(strip_bullet(line))
    return lines


def saint_from_interactive():
    name = prompt("Full name with the correct status word")
    status = prompt("Status (saint, blessed or venerable)").lower()
    source = prompt("Source (https:// link)")
    era_and_role = prompt("Origin, role and years")
    age_and_build = prompt("How old and how built the portrait should show the saint")
    hair = prompt("Hair or head covering")
    facial_hair = prompt("Beard or moustache (write 'none' when there is none)")
    expression = prompt("Typical expression")
    vestments = prompt("Clothing as in the best-known portraits")
    attributes = prompt_lines("2-4 items held, worn or traditionally shown")
    native_name = prompt("Name in the saint's own language or time (optional, Enter to skip)")
    recognition = prompt_lines("How to recognise the saint in a picture (optional, 2-5 short terms, empty line to skip)")
    return build_saint(
        name, status, source, era_and_role, age_and_build, hair,
        facial_hair, expression, vestments, attributes,
        native_name=native_name, recognition=recognition,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-issue", metavar="FILE", help="read a filled propose-saint issue body")
    parser.add_argument("--saints-path", default=SAINTS_PATH, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        if args.from_issue:
            with open(args.from_issue, encoding="utf-8") as f:
                text = f.read()
            saint = saint_from_issue_body(text)
        else:
            saint = saint_from_interactive()
        append_saint(args.saints_path, saint)
    except AddSaintError as exc:
        print(f"add_saint.py: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(saint, indent=2, ensure_ascii=False))
    print(f"Added {saint['id']!r} to {args.saints_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
