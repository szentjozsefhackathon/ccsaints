#!/usr/bin/env python3
"""Add a new saint to data/saints.json (PROJECT_PLAN.md section 8.8).

Usage:
    python3 tools/add_saint.py                  interactive prompts
    python3 tools/add_saint.py --from-issue FILE reads a filled propose-saint issue body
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


def build_saint(name, status, source, era_and_role, age_and_build, hair,
                 facial_hair, expression, vestments, attributes, native_name="", recognition=""):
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
    if recognition.strip():
        saint["recognition"] = recognition.strip()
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


def saint_from_issue_body(text):
    sections = parse_issue_body(text)
    name = field_value(sections, "Full name with the correct status word")
    status = field_value(sections, "saint, blessed or venerable").strip().lower()
    source = field_value(sections, "One link that supports the name and status")
    era_and_role = field_value(sections, "Origin, role and years")
    age_and_build = field_value(sections, "How old and how built the portrait should show the saint")
    hair = field_value(sections, "Hair or head covering")
    facial_hair = field_value(sections, "Beard or moustache")
    expression = field_value(sections, "Typical expression")
    vestments = field_value(sections, "Clothing as in the best-known portraits")
    attributes_text = field_value(sections, "2-4 items held, worn or traditionally shown, one per line")
    attributes = parse_attributes(attributes_text)
    native_name = field_value(sections, "Name in the saint's own language or time, optional", required=False)
    recognition = field_value(sections, "How to recognise the saint in a picture, optional", required=False)
    return build_saint(
        name, status, source, era_and_role, age_and_build, hair,
        facial_hair, expression, vestments, attributes,
        native_name=native_name, recognition=recognition,
    )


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
    recognition = prompt("How to recognise the saint in a picture (optional, 3-5 items, Enter to skip)")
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
