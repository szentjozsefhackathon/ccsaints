"""Add or update one saint's translation in data/i18n/saints.{lang}.json.

Usage: python3 tools/add_translation.py --from-issue FILE
FILE is the body of a filled translate-saint issue.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import add_saint  # noqa: E402
import i18n  # noqa: E402
import sitedata  # noqa: E402

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(REPO, "data")


class TranslationError(Exception):
    pass


def translation_from_issue_body(text):
    """Returns (lang, saint_id, entry) from a translate-saint issue body."""
    sections = add_saint.parse_issue_body(text)
    lang = add_saint.field_value(sections, "Language code").strip().lower()
    saint_id = add_saint.field_value(sections, "Saint id").strip()
    entry = {
        "name": add_saint.field_value(sections, "Translated name with the status word").strip(),
        "era_and_role": add_saint.field_value(sections, "Origin, role and years (translated)").strip(),
    }
    recognition = add_saint.field_value(
        sections, "How to recognise the saint in a picture (translated), optional", required=False
    ).strip()
    if recognition:
        entry["recognition"] = recognition
    return lang, saint_id, entry


def apply_translation(data_dir, lang, saint_id, entry):
    langs = i18n.load_languages(data_dir)
    codes = {item["code"]: item for item in langs}
    if lang not in codes:
        raise TranslationError(f"unknown language {lang!r}: add it to data/i18n/languages.json first")
    if codes[lang].get("default"):
        raise TranslationError("the default language is written in saints.json, not as a translation")

    saints_doc = sitedata.load_json(os.path.join(data_dir, "saints.json"))
    by_id = {s["id"]: s for s in saints_doc["saints"]}
    if saint_id not in by_id:
        raise TranslationError(f"unknown saint id {saint_id!r}")
    if "recognition" in entry and not by_id[saint_id].get("recognition"):
        raise TranslationError(f"{saint_id} has no English recognition, so no translation is added for it")

    path = os.path.join(data_dir, "i18n", f"saints.{lang}.json")
    doc = {"saints": {}}
    if os.path.isfile(path):
        doc = i18n.read_json(path)
    doc["saints"][saint_id] = entry
    i18n.write_i18n_json(path, doc)
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-issue", metavar="FILE", required=True, help="body of a translate-saint issue")
    args = parser.parse_args(argv)
    with open(args.from_issue, encoding="utf-8") as f:
        lang, saint_id, entry = translation_from_issue_body(f.read())
    try:
        path = apply_translation(DATA, lang, saint_id, entry)
    except (TranslationError, add_saint.AddSaintError, i18n.I18nError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {os.path.relpath(path, REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
