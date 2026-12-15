"""Titles, descriptions, JSON-LD and sitemap entries (PROJECT_PLAN.md section 9)."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import pages  # noqa: E402

MAX_TITLE = 60
MAX_DESC = 160
MIN_DESC = 100

KEYWORDS_BASE = ["Creative Commons", "CC0", "public domain", "free", "saint portraits"]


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


def home_title(t):
    return t("seo.home.title")


def home_description(t):
    return t("seo.home.description")


def contribute_title(t):
    return t("seo.contribute.title")


def contribute_description(t):
    return t("seo.contribute.description")


def not_found_title(t):
    return t("seo.not_found.title")


def not_found_description(t):
    return t("seo.not_found.description")


def translations_title(t):
    return t("seo.translations.title")


def translations_description(t):
    return t("seo.translations.description")


def collection_title(t, short_title):
    return shorten_title(t("seo.collection.title", short_title=short_title))


def collection_description(t, short_title, rendered_count, total_count, model_name):
    desc = t(
        "seo.collection.description",
        short_title=short_title, rendered=rendered_count, total=total_count, model=model_name,
    )
    if len(desc) <= MAX_DESC:
        return desc
    fallback = t(
        "seo.collection.description_short",
        short_title=short_title, rendered=rendered_count, total=total_count,
    )
    if len(fallback) <= MAX_DESC:
        return fallback
    return _trim_at_word_boundary(fallback, MAX_DESC)


def saint_title(t, name):
    return shorten_title(t("seo.saint.title", name=name))


def saint_description(t, name, era_and_role, collection_short_titles):
    desc = t("seo.saint.description", name=name, era=era_and_role)
    if len(desc) <= MAX_DESC:
        return desc
    fallback = t("seo.saint.description_collections", name=name, collections=", ".join(collection_short_titles))
    if len(fallback) <= MAX_DESC:
        return fallback
    fallback2 = t("seo.saint.description_bare", name=name)
    if len(fallback2) <= MAX_DESC:
        return fallback2
    return _trim_at_word_boundary(fallback2, MAX_DESC)


# ---------------------------------------------------------------------------
# JSON-LD (section 9.4)
# ---------------------------------------------------------------------------

def website_jsonld(t, lang):
    return {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": pages.SITE_NAME,
        "url": pages.absurl("", lang),
        "description": home_description(t),
        "inLanguage": lang,
    }


def organization_jsonld():
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": "szentjozsefhackathon",
        "url": "https://github.com/szentjozsefhackathon",
    }


def breadcrumb_jsonld(items, lang):
    """items: list of (name, path) pairs, path relative to the language root."""
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": pages.absurl(path, lang)}
            for i, (name, path) in enumerate(items)
        ],
    }


def image_alt(t, saint, collection):
    return t("image.alt", name=saint["display_name"], collection=collection["short_title"])


def image_object_jsonld(t, saint, collection, lang):
    render = saint["renders"][collection["key"]]
    image_path = f"images/{collection['key']}/{render['file']}"
    thumb_path = image_path.replace(".png", "-480.webp")
    person = {"@type": "Person", "name": saint["name"]}
    if saint.get("native_name"):
        person["alternateName"] = saint["native_name"]
    return {
        "@context": "https://schema.org",
        "@type": "ImageObject",
        "name": saint["display_name"],
        "description": image_alt(t, saint, collection),
        "contentUrl": pages.absurl(image_path),
        "thumbnailUrl": pages.absurl(thumb_path),
        "width": render["width"],
        "height": render["height"],
        "encodingFormat": "image/png",
        "license": pages.LICENSE_URL,
        "acquireLicensePage": pages.absurl("", lang),
        "creditText": "CCSaints (CC0)",
        "about": person,
        "keywords": KEYWORDS_BASE + [collection["title"], saint["name"]],
        "inLanguage": lang,
    }


def collection_page_jsonld(t, site, collection):
    rendered = site.saints_with_render(collection["key"])
    items = [
        {"@type": "ListItem", "position": i + 1, "item": image_object_jsonld(t, saint, collection, site.lang)}
        for i, saint in enumerate(rendered)
    ]
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": collection["title"],
        "description": collection["description"],
        "mainEntity": {"@type": "ItemList", "itemListElement": items},
        "keywords": KEYWORDS_BASE + [collection["title"]],
        "inLanguage": site.lang,
    }


def saint_image_objects(t, site, saint):
    return [
        image_object_jsonld(t, saint, site.collections[key], site.lang)
        for key in saint["renders"]
    ]


def webpage_jsonld(name, description, lang):
    return {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": name,
        "description": description,
        "inLanguage": lang,
    }
