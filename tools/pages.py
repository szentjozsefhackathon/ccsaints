"""View models: the data each template receives (PROJECT_PLAN.md section 7.1)."""

import os
import sys
from collections import OrderedDict
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(__file__))
import i18n  # noqa: E402
import promptlib  # noqa: E402
import sitedata  # noqa: E402

SITE_NAME = "CCSaints"
SITE_URL = "https://szentjozsefhackathon.github.io/ccsaints"
BASE_PATH = "/ccsaints/"
DEFAULT_LANG = "en"
UPSTREAM_REPO = "szentjozsefhackathon/ccsaints"
REPO_URL = f"https://github.com/{UPSTREAM_REPO}"
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
ISSUE_URL_LENGTH_GUARD = 6000

# Section 8.8: single source of truth for the "describe a saint" field table,
# shared by the contribute page, propose-saint.yml and add_saint.py.
SAINT_FIELDS = [
    {
        "id": "name",
        "label": "Full name with the correct status word",
        "example": "Saint Teresa of Calcutta",
        "rule": "“Saint”, “Blessed” or “Venerable” must match the Church's recognition.",
    },
    {
        "id": "native_name",
        "label": "Name in the saint's own language or time, optional",
        "example": "Kalkuttai Szent Teréz",
        "rule": "Shown in brackets after the name. Leave empty when there is nothing to add.",
    },
    {
        "id": "status",
        "label": "saint, blessed or venerable",
        "example": "saint",
        "rule": "",
    },
    {
        "id": "source",
        "label": "One link that supports the name and status",
        "example": "a Vatican, diocesan or reputable biography page",
        "rule": "Required, https:// only.",
    },
    {
        "id": "era_and_role",
        "label": "Origin, role and years",
        "example": "Albanian-born founder of the Missionaries of Charity in Calcutta, 1910–1997",
        "rule": "One short line.",
    },
    {
        "id": "age_and_build",
        "label": "How old and how built the portrait should show the saint",
        "example": "elderly small frail woman of about 80 with deep gentle wrinkles drawn as fine lines",
        "rule": "Appearance only.",
    },
    {
        "id": "hair",
        "label": "Hair or head covering",
        "example": "head covered by the sari, no hair visible",
        "rule": "",
    },
    {
        "id": "facial_hair",
        "label": "Beard or moustache",
        "example": "none",
        "rule": "Write “none” when there is none.",
    },
    {
        "id": "expression",
        "label": "Typical expression",
        "example": "calm compassionate gaze",
        "rule": "",
    },
    {
        "id": "vestments",
        "label": "Clothing as in the best-known portraits",
        "example": "white cotton sari with three blue stripes along the border, covering her head like a veil",
        "rule": "",
    },
    {
        "id": "attributes",
        "label": "2-4 items held, worn or traditionally shown, one per line",
        "example": "small wooden crucifix pinned on the left shoulder / plain rosary hanging from the waist",
        "rule": "Each line a short noun phrase.",
    },
    {
        "id": "recognition",
        "label": "How to recognise the saint in a picture, optional",
        "example": "[\"white sari with blue stripes\", \"crucifix\", \"rosary\"]",
        "rule": "A list of 2-5 short terms: only what identifies this saint, without positions like \"in hand\". Leave out to skip.",
    },
]


def url(path="", lang=DEFAULT_LANG):
    """Root-relative page link, prefixed with the language code unless it is the default (section 3)."""
    prefix = "" if lang == DEFAULT_LANG else f"{lang}/"
    return BASE_PATH + prefix + path.lstrip("/")


def asset(path=""):
    """Root-relative link to a file shared by every language (images, styles, social cards)."""
    return BASE_PATH + path.lstrip("/")


def absurl(path="", lang=DEFAULT_LANG):
    """Absolute link with SITE_URL (section 3)."""
    prefix = "" if lang == DEFAULT_LANG else f"{lang}/"
    path = prefix + path.lstrip("/")
    return f"{SITE_URL}/{path}" if path else f"{SITE_URL}/"


def display_name(name, native_name):
    return f"{name} ({native_name})" if native_name else name


class Site:
    """The enriched content of data/collections.json + data/saints.json in one language (section 5)."""

    def __init__(self, collections_doc, saints_doc, repo_root, lang=DEFAULT_LANG,
                 saint_texts=None, collection_texts=None, attribute_texts=None):
        self.repo_root = repo_root
        self.lang = lang
        self.is_default = lang == DEFAULT_LANG
        self.languages = []
        self.og_locale = "en_US"
        self.shared_rules = collections_doc["shared_rules"]
        saint_texts = saint_texts or {}
        collection_texts = collection_texts or {}
        attribute_texts = attribute_texts or {}

        self.collections = OrderedDict()
        for key, col in collections_doc["collections"].items():
            entry = dict(col)
            entry["key"] = key
            values, fallback = i18n.localize_fields(
                col, collection_texts.get(key, {}), i18n.TRANSLATABLE_COLLECTION_FIELDS, self.is_default
            )
            entry.update(values)
            entry["fallback"] = fallback
            self.collections[key] = entry

        self._raw = {s["id"]: s for s in saints_doc["saints"]}

        self.saints = []
        # Newest first: saints.json is append-only, so the last entry is the newest.
        for raw in reversed(saints_doc["saints"]):
            values, fallback = i18n.localize_fields(
                raw, saint_texts.get(raw["id"], {}), i18n.TRANSLATABLE_SAINT_FIELDS, self.is_default
            )
            shown_name = display_name(values["name"], raw.get("native_name"))
            # What the on-page search matches: the shown name, the English name and the id words.
            search_text = " ".join(dict.fromkeys([shown_name, raw["name"], raw["id"].replace("-", " ")]))
            enriched = {
                "id": raw["id"],
                "name": values["name"],
                "native_name": raw.get("native_name"),
                "display_name": shown_name,
                "search_text": search_text,
                "status": raw["status"],
                "source": values.get("source"),
                "era_and_role": values["era_and_role"],
                "recognition": i18n.localize_terms(raw.get("recognition", []), attribute_texts, self.is_default),
                "features": raw["features"],
                "renders": {},
                "fallback": fallback,
            }
            for col_key, col in self.collections.items():
                filename = f"{raw['id']}.png"
                full_path = os.path.join(repo_root, col["folder"], filename)
                if not os.path.isfile(full_path):
                    continue
                width, height = sitedata.read_png_size(full_path)
                enriched["renders"][col_key] = {"file": filename, "width": width, "height": height}
            self.saints.append(enriched)

        for key, col in self.collections.items():
            rendered = self.saints_with_render(key)
            col["rendered_count"] = len(rendered)
            col["total_count"] = len(self.saints)
            col["palette_display"] = promptlib.build_palette_sentence(col, self.shared_rules)

    def english(self, saint):
        """The canonical English record of a saint, used for prompts and the issue link."""
        return self._raw[saint["id"]]

    def saint_by_id(self, saint_id):
        for s in self.saints:
            if s["id"] == saint_id:
                return s
        return None

    def saints_with_render(self, collection_key):
        return [s for s in self.saints if collection_key in s["renders"]]

    def prompt_for(self, saint, collection_key):
        return promptlib.build_prompt(self.english(saint), self.collections[collection_key], self.shared_rules)

    def negative_for(self, saint, collection_key):
        return promptlib.build_negative(self.collections[collection_key], self.english(saint))

    def reference_info(self, collection_key):
        """The reference saint's render, if it has one, for the Add/Prompt dialog."""
        col = self.collections[collection_key]
        ref_id = col["model"].get("reference_saint")
        if not ref_id:
            return None
        ref_saint = self.saint_by_id(ref_id)
        if not ref_saint or collection_key not in ref_saint["renders"]:
            return None
        render = ref_saint["renders"][collection_key]
        return {
            "saint_id": ref_id,
            "name": ref_saint["name"],
            "download_url": asset(f"images/{collection_key}/{render['file']}"),
        }

    def missing_pairs(self):
        pairs = []
        for saint in self.saints:
            for key in self.collections:
                if key not in saint["renders"]:
                    pairs.append((saint, key))
        return pairs

    def more_in_collection(self, saint, collection_key, limit=3):
        """Section 8.4: up to `limit` other saints rendered in this collection, wrapping from saints.json order."""
        all_ids = [s["id"] for s in self.saints]
        idx = all_ids.index(saint["id"])
        n = len(all_ids)
        others = []
        for offset in range(1, n):
            candidate = self.saints[(idx + offset) % n]
            if candidate["id"] == saint["id"]:
                continue
            if collection_key in candidate["renders"]:
                others.append(candidate)
            if len(others) >= limit:
                break
        return others


def submit_issue_url(saint, collection, prompt_text):
    """Section 8.6: the pre-filled GitHub issue link, with the 6,000-character length guard."""
    base = f"https://github.com/{UPSTREAM_REPO}/issues/new"
    params = OrderedDict(
        [
            ("template", "submit-render.yml"),
            ("title", f"[Render] {saint['name']} — {collection['title']}"),
            ("saint", saint["name"]),
            ("collection", collection["key"]),
            ("prompt", prompt_text),
        ]
    )
    full = base + "?" + urlencode(params)
    if len(full) <= ISSUE_URL_LENGTH_GUARD:
        return full, False
    params.pop("prompt")
    full = base + "?" + urlencode(params)
    return full, True


def nav_collections(site):
    return [
        {"key": key, "short_title": col["short_title"], "url": url(f"collections/{key}/", site.lang)}
        for key, col in site.collections.items()
    ]


def base_site_dict(site):
    return {
        "name": SITE_NAME,
        "url": SITE_URL,
        "base_path": BASE_PATH,
        "repo_url": REPO_URL,
        "nav_collections": nav_collections(site),
        "license_url": LICENSE_URL,
        "lang": site.lang,
        "html_lang": site.lang,
        "og_locale": site.og_locale,
        "languages": site.languages,
    }
