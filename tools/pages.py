"""View models: the data each template receives (PROJECT_PLAN.md section 7.1)."""

import os
import sys
from collections import OrderedDict
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(__file__))
import promptlib  # noqa: E402
import sitedata  # noqa: E402

SITE_NAME = "CCSaints"
SITE_URL = "https://szentjozsefhackathon.github.io/ccsaints"
BASE_PATH = "/ccsaints/"
UPSTREAM_REPO = "szentjozsefhackathon/ccsaints"
REPO_URL = f"https://github.com/{UPSTREAM_REPO}"
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
LICENSE_SENTENCE = (
    "Free to use under Creative Commons CC0 1.0: all CCSaints portraits, "
    "data and code are in the public domain."
)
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
]


def url(path=""):
    """Root-relative link with BASE_PATH (section 3)."""
    return BASE_PATH + path.lstrip("/")


def absurl(path=""):
    """Absolute link with SITE_URL (section 3)."""
    path = path.lstrip("/")
    return f"{SITE_URL}/{path}" if path else f"{SITE_URL}/"


class Site:
    """The enriched content of data/collections.json + data/saints.json (section 5)."""

    def __init__(self, collections_doc, saints_doc, repo_root):
        self.repo_root = repo_root
        self.shared_rules = collections_doc["shared_rules"]

        self.collections = OrderedDict()
        for key, col in collections_doc["collections"].items():
            entry = dict(col)
            entry["key"] = key
            self.collections[key] = entry

        self.saints = []
        for saint in saints_doc["saints"]:
            enriched = {
                "id": saint["id"],
                "name": saint["name"],
                "status": saint["status"],
                "source": saint.get("source"),
                "era_and_role": saint["era_and_role"],
                "features": saint["features"],
                "renders": {},
            }
            for col_key, render in saint.get("renders", {}).items():
                col = self.collections[col_key]
                full_path = os.path.join(repo_root, col["folder"], render["file"])
                width, height = sitedata.read_png_size(full_path)
                enriched["renders"][col_key] = {
                    "file": render["file"],
                    "width": width,
                    "height": height,
                    "prompt_override": render.get("prompt"),
                }
            self.saints.append(enriched)

        for key, col in self.collections.items():
            rendered = self.saints_with_render(key)
            col["rendered_count"] = len(rendered)
            col["total_count"] = len(self.saints)
            col["palette_display"] = promptlib.build_palette_sentence(col, self.shared_rules)

    def saint_by_id(self, saint_id):
        for s in self.saints:
            if s["id"] == saint_id:
                return s
        return None

    def saints_with_render(self, collection_key):
        return [s for s in self.saints if collection_key in s["renders"]]

    def prompt_for(self, saint, collection_key):
        render = saint["renders"].get(collection_key)
        if render and render.get("prompt_override"):
            return render["prompt_override"]
        return promptlib.build_prompt(saint, self.collections[collection_key], self.shared_rules)

    def negative_for(self, collection_key):
        return promptlib.build_negative(self.collections[collection_key])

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
            "download_url": url(f"images/{collection_key}/{render['file']}"),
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


def status_label(status):
    return status.capitalize()


def feature_list(features):
    """A readable list of attributes for the saint page paragraph (8.4)."""
    return list(features.get("attributes") or [])


def nav_collections(site):
    return [
        {"key": key, "short_title": col["short_title"], "url": url(f"collections/{key}/")}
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
        "license_sentence": LICENSE_SENTENCE,
    }
