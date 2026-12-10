#!/usr/bin/env python3
"""Append a researched batch of saints to data/saints.json.

Reuses add_saint.py's validation and append logic, so a batch entry has the
exact same shape as a filled propose-saint issue. Each entry may carry a
"draft_date" key (a date from data/2027_szentek_draft.json); on success that
draft day is marked with the resulting saint id, so a later run knows which
days of the calendar are already covered.

Usage:
    python3 tools/batch_add_saints.py tools/saints_queue.json

The queue file is a JSON array of entries shaped like:
    {
      "draft_date": "2027-01-01",
      "name": "Saint ...",
      "status": "saint",
      "source": "https://...",
      "era_and_role": "...",
      "features": {
        "age_and_build": "...", "hair": "...", "facial_hair": "...",
        "expression": "...", "vestments": "...", "attributes": ["...", "..."]
      }
    }

Entries that fail validation (duplicate id, bad status, ...) are left in the
queue file for a retry; successfully added entries are removed from it.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import add_saint  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRAFT_PATH = os.path.join(REPO_ROOT, "data", "2027_szentek_draft.json")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def mark_draft_done(draft_path, date, saint_id):
    draft = load_json(draft_path)
    for entry in draft:
        if entry["date"] == date:
            ids = entry.setdefault("saints_json_ids", [])
            if saint_id not in ids:
                ids.append(saint_id)
    write_json(draft_path, draft)


def process_entry(entry, saints_path):
    features = entry["features"]
    saint = add_saint.build_saint(
        entry["name"],
        entry["status"],
        entry["source"],
        entry["era_and_role"],
        features["age_and_build"],
        features["hair"],
        features["facial_hair"],
        features["expression"],
        features["vestments"],
        features["attributes"],
    )
    add_saint.append_saint(saints_path, saint)
    return saint


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queue_file")
    parser.add_argument("--saints-path", default=add_saint.SAINTS_PATH, help=argparse.SUPPRESS)
    parser.add_argument("--draft-path", default=DRAFT_PATH, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    queue = load_json(args.queue_file)
    added = []
    remaining = []
    for entry in queue:
        try:
            saint = process_entry(entry, args.saints_path)
        except add_saint.AddSaintError as exc:
            print(f"batch_add_saints.py: skip {entry.get('name')!r}: {exc}", file=sys.stderr)
            remaining.append(entry)
            continue
        draft_date = entry.get("draft_date")
        if draft_date:
            mark_draft_done(args.draft_path, draft_date, saint["id"])
        print(f"added {saint['id']!r} ({draft_date or 'no draft date'})")
        added.append(saint["id"])

    write_json(args.queue_file, remaining)
    print(f"\n{len(added)} saint(s) added, {len(remaining)} left in the queue.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
