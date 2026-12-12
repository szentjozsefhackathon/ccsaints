"""Titles, descriptions, JSON-LD and sitemap entries (PROJECT_PLAN.md section 9)."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import pages  # noqa: E402

MAX_TITLE = 60
MAX_DESC = 160
MIN_DESC = 100

KEYWORDS_BASE = ["Creative Commons", "CC0", "public domain", "free", "saint portraits"]

HOME_TITLE = "CCSaints – Free Creative Commons (CC0) Saint Portraits"
HOME_DESCRIPTION = (
    "Free Creative Commons CC0 portraits of Catholic saints, blesseds and venerables, "
    "grouped by art style. Download PNG, copy the exact AI prompt, add one."
)
CONTRIBUTE_TITLE = "Contribute Free CC0 Saint Portraits – CCSaints"
CONTRIBUTE_DESCRIPTION = (
    "Add a missing saint, blessed or venerable portrait to CCSaints: copy the exact "
    "prompt, generate it with the collection's model, and open a pull request. Everything is public domain."
)
NOT_FOUND_TITLE = "Page not found – CCSaints"
NOT_FOUND_DESCRIPTION = (
    "This CCSaints page does not exist. Browse the free Creative Commons CC0 "
    "collections of Catholic saint, blessed and venerable portraits from the home page."
)


def _trim_at_word_boundary(text, max_len):
    if len(text) <= max_len:
        return text
    truncated = text[:max_len]
    last_space = truncated.rfind(" ")
    if last_space > 0:
        truncated = truncated[:last_space]
    return truncated.rstrip(" ,.;:")


def shorten_title(title):
    if len(title) <= MAX_TITLE:
        return title
    candidate = title.replace(" – CCSaints", "")
    if len(candidate) <= MAX_TITLE:
        return candidate
    candidate = candidate.replace("Free CC0 Portraits", "CC0 Portraits")
    if len(candidate) <= MAX_TITLE:
        return candidate
    return _trim_at_word_boundary(candidate, MAX_TITLE)


def collection_title(short_title):
    return shorten_title(f"{short_title}: Free CC0 Saint Portraits – CCSaints")


def collection_description(short_title, rendered_count, total_count, model_name):
    desc = (
        f"Free CC0 saint, blessed and venerable portraits in the {short_title} style: "
        f"{rendered_count} of {total_count}, made with {model_name}. Download the PNG, copy the prompt."
    )
    if len(desc) <= MAX_DESC:
        return desc
    fallback = (
        f"Free CC0 saint, blessed and venerable portraits in the {short_title} style, {rendered_count} of "
        f"{total_count} rendered. Public domain, no attribution needed."
    )
    if len(fallback) <= MAX_DESC:
        return fallback
    return _trim_at_word_boundary(fallback, MAX_DESC)


def saint_title(name):
    return shorten_title(f"{name} – Free CC0 Portraits – CCSaints")


def saint_description(name, era_and_role, collection_short_titles):
    desc = f"Free CC0 portraits of {name}, {era_and_role}. Download the PNG, copy the prompt."
    if len(desc) <= MAX_DESC:
        return desc
    fallback = (
        f"Free CC0 portraits of {name} in {', '.join(collection_short_titles)}. "
        "Public domain, no attribution needed."
    )
    if len(fallback) <= MAX_DESC:
        return fallback
    fallback2 = f"Free CC0 portraits of {name}. Public domain, no attribution needed."
    if len(fallback2) <= MAX_DESC:
        return fallback2
    return _trim_at_word_boundary(fallback2, MAX_DESC)


# ---------------------------------------------------------------------------
# JSON-LD (section 9.4)
# ---------------------------------------------------------------------------

def website_jsonld():
    return {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": pages.SITE_NAME,
        "url": pages.absurl(""),
        "description": HOME_DESCRIPTION,
        "inLanguage": "en",
    }


def organization_jsonld():
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": "szentjozsefhackathon",
        "url": "https://github.com/szentjozsefhackathon",
    }


def breadcrumb_jsonld(items):
    """items: list of (name, path) pairs, path relative (no leading slash)."""
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": pages.absurl(path)}
            for i, (name, path) in enumerate(items)
        ],
    }


def image_alt(saint, collection):
    return f"{saint['name']}, {collection['short_title']} portrait"


def image_object_jsonld(saint, collection):
    render = saint["renders"][collection["key"]]
    image_path = f"images/{collection['key']}/{render['file']}"
    thumb_path = image_path.replace(".png", "-480.webp")
    return {
        "@context": "https://schema.org",
        "@type": "ImageObject",
        "name": saint["name"],
        "description": image_alt(saint, collection),
        "contentUrl": pages.absurl(image_path),
        "thumbnailUrl": pages.absurl(thumb_path),
        "width": render["width"],
        "height": render["height"],
        "encodingFormat": "image/png",
        "license": pages.LICENSE_URL,
        "acquireLicensePage": pages.absurl(""),
        "creditText": "CCSaints (CC0)",
        "about": {"@type": "Person", "name": saint["name"]},
        "keywords": KEYWORDS_BASE + [collection["title"], saint["name"]],
    }


def collection_page_jsonld(site, collection):
    rendered = site.saints_with_render(collection["key"])
    items = [
        {"@type": "ListItem", "position": i + 1, "item": image_object_jsonld(saint, collection)}
        for i, saint in enumerate(rendered)
    ]
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": collection["title"],
        "description": collection["description"],
        "mainEntity": {"@type": "ItemList", "itemListElement": items},
        "keywords": KEYWORDS_BASE + [collection["title"]],
    }


def saint_image_objects(site, saint):
    return [
        image_object_jsonld(saint, site.collections[key])
        for key in saint["renders"]
    ]


def webpage_jsonld(name, description):
    return {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": name,
        "description": description,
    }
