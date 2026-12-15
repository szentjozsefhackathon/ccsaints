"""Print the translation coverage matrix as Markdown (used as the CI job summary).

Usage: python3 tools/i18n_report.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n  # noqa: E402
import sitedata  # noqa: E402

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(REPO, "data")


def render(rows, ui_counts):
    lines = [
        "## Translation coverage",
        "",
        "| Language | UI strings | Saints fully translated | Name | Origin and role | Recognition terms | Collections |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        total = row["saints_total"]
        fields = row["saint_fields"]
        ui_done, ui_total = ui_counts[row["code"]]
        label = row["name"] + (" (default)" if row["default"] else "")
        lines.append(
            f"| {label} | {ui_done}/{ui_total} | {row['saints_complete']}/{total} "
            f"| {fields['name']}/{total} | {fields['era_and_role']}/{total} "
            f"| {row['terms_translated']}/{row['terms_total']} "
            f"| {row['collections_translated']}/{row['collections_total']} |"
        )
    lines.append("")
    for row in rows:
        if row["default"]:
            continue
        if row["missing_saints"]:
            lines.append(f"Saints without a {row['code']} translation: {len(row['missing_saints'])}")
        if row["missing_terms"]:
            lines.append(
                f"Recognition terms without a {row['code']} translation: {len(row['missing_terms'])}"
                f" ({', '.join(row['missing_terms'][:10])}{', ...' if len(row['missing_terms']) > 10 else ''})"
            )
        if row["unused_terms"]:
            lines.append(
                f"Warning: {len(row['unused_terms'])} translated {row['code']} term(s) that no saint uses: "
                + ", ".join(row["unused_terms"])
            )
    return "\n".join(lines) + "\n"


def main():
    saints_doc = sitedata.load_json(os.path.join(DATA, "saints.json"))
    collections_doc = sitedata.load_json(os.path.join(DATA, "collections.json"))
    langs = i18n.load_languages(DATA)
    rows = i18n.coverage(saints_doc, collections_doc, langs, DATA)
    en_keys = set(i18n.load_ui(DATA, i18n.default_language(langs)).keys())
    ui_counts = {}
    for lang in langs:
        ui_keys = set(i18n.load_ui(DATA, lang["code"]).keys()) & en_keys
        ui_counts[lang["code"]] = (len(ui_keys), len(en_keys))
    sys.stdout.write(render(rows, ui_counts))


if __name__ == "__main__":
    main()
