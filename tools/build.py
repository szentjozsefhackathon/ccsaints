#!/usr/bin/env python3
"""Build the static site into _site/ (PROJECT_PLAN.md section 7), once per language."""

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SITE_URL = "https://szentjozsefhackathon.github.io/ccsaints"   # no trailing slash
BASE_PATH = "/ccsaints/"                                       # "/" if a custom domain is used later
GOOGLE_SITE_VERIFICATION = ""  # TODO(owner), section 18 item 3

try:
    import jinja2
except ImportError:
    print("run: pip install -r requirements.txt")
    sys.exit(1)

HAS_PILLOW = False
if not os.environ.get("CCSAINTS_FORCE_NO_PILLOW"):
    try:
        from PIL import Image

        HAS_PILLOW = True
    except ImportError:
        HAS_PILLOW = False

import i18n  # noqa: E402
import pages  # noqa: E402
import promptlib  # noqa: E402
import seo  # noqa: E402
import sitedata  # noqa: E402

if HAS_PILLOW:
    import socialimage  # noqa: E402

DATA_DIR = os.path.join(REPO_ROOT, "data")
TEMPLATES_DIR = os.path.join(REPO_ROOT, "templates")
ASSETS_DIR = os.path.join(REPO_ROOT, "assets")
ISSUE_FORM_PATH = os.path.join(REPO_ROOT, ".github", "ISSUE_TEMPLATE", "submit-render.yml")
OUTPUT_DIR = os.path.join(REPO_ROOT, "_site")
SOCIAL_DEFAULT_REL = "assets/social-default.png"
TRANSLATE_ISSUE_URL = f"{pages.REPO_URL}/issues/new?template=translate-saint.yml"


# ---------------------------------------------------------------------------
# Jinja environment (one per language, so url() and t() are bound to it)
# ---------------------------------------------------------------------------

def jsonld_filter(obj):
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def make_jinja_env(lang=pages.DEFAULT_LANG, translator=None):
    translator = translator or i18n.load_translator(DATA_DIR, lang)
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(TEMPLATES_DIR),
        autoescape=jinja2.select_autoescape(["html", "xml"]),
        undefined=jinja2.StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["url"] = lambda path="": pages.url(path, lang)
    env.filters["asset"] = lambda path="": pages.asset(path)
    env.filters["absurl"] = lambda path="": pages.absurl(path)
    env.filters["jsonld"] = jsonld_filter
    env.globals["t"] = translator.t
    env.globals["lang"] = lang
    return env


# ---------------------------------------------------------------------------
# git lastmod (section 9.6)
# ---------------------------------------------------------------------------

def _now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def lastmod_for(paths):
    existing = [p for p in paths if os.path.isfile(p)]
    if existing:
        try:
            result = subprocess.run(
                ["git", "log", "-1", "--format=%cI", "--", *existing],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                timeout=5,
            )
            date = result.stdout.strip()
            if date:
                return date
        except (OSError, subprocess.SubprocessError):
            pass
    return _now_iso()


# ---------------------------------------------------------------------------
# Page metadata helper
# ---------------------------------------------------------------------------

def site_dict_for(site):
    """Site-wide template variables for one language version."""
    site_dict = pages.base_site_dict(site)
    site_dict["google_site_verification"] = GOOGLE_SITE_VERIFICATION
    return site_dict


def make_page(title, description, path, jsonld_list, og_image_path, og_alt, robots=None, og_type="website",
              lang=pages.DEFAULT_LANG, alternates=None, og_locale="en_US"):
    robots = robots or "index,follow,max-image-preview:large"
    mime = "image/jpeg" if og_image_path.endswith(".jpg") else "image/png"
    return {
        "title": title,
        "description": description,
        "path": path,
        "canonical_url": pages.absurl(path, lang),
        "x_default_url": pages.absurl(path),
        "alternates": alternates or [],
        "robots": robots,
        "og": {
            "image_path": og_image_path,
            "width": 1200,
            "height": 630,
            "alt": og_alt,
            "type": og_type,
            "mime": mime,
            "locale": og_locale,
        },
        "jsonld": jsonld_list,
    }


# ---------------------------------------------------------------------------
# View-model builders (thin glue around pages.py, section 7.1 table)
# ---------------------------------------------------------------------------

def build_home_context(site, has_webp):
    eager_assigned = False

    def next_lazy():
        nonlocal eager_assigned
        if eager_assigned:
            return True
        eager_assigned = True
        return False

    collections_list = []
    for key, col in site.collections.items():
        rendered = site.saints_with_render(key)
        thumbs = []
        for s in rendered[:4]:
            r = s["renders"][key]
            thumbs.append(
                {"png_path": f"images/{key}/{r['file']}", "width": r["width"], "height": r["height"], "lazy": next_lazy()}
            )
        collections_list.append({"collection": col, "thumbnails": thumbs})

    saints_list = []
    for s in site.saints:
        if not s["renders"]:
            continue
        first_render = None
        for key in site.collections:
            if key in s["renders"]:
                r = s["renders"][key]
                first_render = {
                    "png_path": f"images/{key}/{r['file']}",
                    "width": r["width"],
                    "height": r["height"],
                    "lazy": next_lazy(),
                }
                break
        saints_list.append(
            {
                "saint": s,
                "first_render": first_render,
                "rendered_count": len(s["renders"]),
                "total_count": len(site.collections),
            }
        )

    return {"collections": collections_list, "saints": saints_list, "has_webp": has_webp}


def build_collection_context(site, key, has_webp, t):
    col = site.collections[key]
    # Rendered saints first, then missing ones; alphabetical by name within
    # each group. `id` is the slugified name without its status word, so
    # sorting by it already gives the right order with no extra lookup.
    ordered_saints = sorted(site.saints, key=lambda s: (s["renders"].get(key) is None, s["id"]))
    eager_assigned = False
    cards = []
    for s in ordered_saints:
        render = s["renders"].get(key)
        lazy = True
        if render is not None and not eager_assigned:
            lazy = False
            eager_assigned = True
        cards.append({"saint": s, "render": render, "lazy": lazy})
    has_missing_here = any(c["render"] is None for c in cards)
    return {
        "collection": col,
        "cards": cards,
        "reference": site.reference_info(key),
        "has_webp": has_webp,
        "has_missing_here": has_missing_here,
        "saint_fields": localized_saint_fields(t),
        "breadcrumb_items": [(t("nav.home"), pages.url("", site.lang)), (col["title"], pages.url(f"collections/{key}/", site.lang))],
    }


def build_saint_context(site, saint, has_webp, t):
    sections = []
    eager_assigned = False
    english = site.english(saint)
    for key, col in site.collections.items():
        render = saint["renders"].get(key)
        prompt_text = site.prompt_for(saint, key)
        negative_text = site.negative_for(saint, key)
        if render is None:
            issue_url, omitted = pages.submit_issue_url(english, col, prompt_text)
        else:
            issue_url, omitted = None, False
        lazy = True
        if render is not None and not eager_assigned:
            lazy = False
            eager_assigned = True
        sections.append(
            {
                "collection": col,
                "render": render,
                "prompt": prompt_text,
                "negative": negative_text,
                "issue_url": issue_url,
                "issue_url_prompt_omitted": omitted,
                "reference": site.reference_info(key),
                "lazy": lazy,
            }
        )
    return {
        "saint": saint,
        "sections": sections,
        "rendered_count": len(saint["renders"]),
        "aspect_ratio": site.shared_rules["aspect_ratio"],
        "has_webp": has_webp,
        "breadcrumb_items": [(t("nav.home"), pages.url("", site.lang)), (saint["name"], pages.url(f"saints/{saint['id']}/", site.lang))],
    }


def localized_saint_fields(t):
    fields = []
    for f in pages.SAINT_FIELDS:
        fields.append({
            "id": f["id"],
            "label": t(f"field.{f['id']}.label"),
            "example": f["example"],
            "rule": t(f"field.{f['id']}.rule"),
        })
    return fields


def build_contribute_context(site, t):
    models = [
        {
            "title": col["title"],
            "model_name": col["model"]["name"],
        }
        for col in site.collections.values()
    ]
    missing = []
    for saint, key in site.missing_pairs():
        col = site.collections[key]
        missing.append(
            {
                "saint_name": saint["display_name"],
                "collection_title": col["title"],
                "dialog_url": pages.url(f"saints/{saint['id']}/", site.lang) + f"#dlg-{key}",
            }
        )
    skeleton = {
        "id": "",
        "name": "",
        "status": "",
        "source": "",
        "era_and_role": "",
        "features": {
            "age_and_build": "",
            "hair": "",
            "facial_hair": "",
            "expression": "",
            "vestments": "",
            "attributes": [],
        },
    }
    return {
        "models": models,
        "missing": missing,
        "aspect_ratio": site.shared_rules["aspect_ratio"],
        "min_long_side": site.shared_rules["min_long_side"],
        "saint_fields": localized_saint_fields(t),
        "saint_skeleton_json": json.dumps(skeleton, indent=2),
    }


def build_translations_context(rows, t, lang):
    return {
        "rows": rows,
        "translate_issue_url": TRANSLATE_ISSUE_URL,
        "breadcrumb_items": [(t("nav.home"), pages.url("", lang)), (t("translations.h1"), pages.url("translations/", lang))],
    }


# ---------------------------------------------------------------------------
# Social images (section 9.8), one set per language
# ---------------------------------------------------------------------------

def og_rel(lang, name):
    if lang == pages.DEFAULT_LANG:
        return f"og/{name}"
    return f"og/{lang}/{name}"


def generate_social_images(site, t, warnings, cache):
    """Returns dict: page key -> relative og image path for this language."""
    og_paths = {}
    if not HAS_PILLOW:
        return og_paths

    def src_path(collection_key, render):
        return os.path.join(REPO_ROOT, site.collections[collection_key]["folder"], render["file"])

    lang = site.lang
    home_sources = []
    seen = set()
    for key in site.collections:
        for s in site.saints_with_render(key):
            token = (s["id"], key)
            if token not in seen:
                home_sources.append(src_path(key, s["renders"][key]))
                seen.add(token)
                break
    for key in site.collections:
        for s in site.saints_with_render(key):
            token = (s["id"], key)
            if token not in seen and len(home_sources) < socialimage.MAX_CARDS:
                home_sources.append(src_path(key, s["renders"][key]))
                seen.add(token)

    out = os.path.join(OUTPUT_DIR, og_rel(lang, "home.jpg"))
    home_line2 = t("og.home.line2", count=len(site.saints), styles=len(site.collections))
    socialimage.render_cached(cache, f"home:{lang}", home_sources, t("og.home.line1"), home_line2, out)
    og_paths["home"] = og_rel(lang, "home.jpg")

    out = os.path.join(OUTPUT_DIR, og_rel(lang, "contribute.jpg"))
    socialimage.render_cached(cache, f"contribute:{lang}", home_sources, t("og.contribute.line1"), t("og.contribute.line2"), out)
    og_paths["contribute"] = og_rel(lang, "contribute.jpg")

    for key, col in site.collections.items():
        rendered = site.saints_with_render(key)
        sources = [src_path(key, s["renders"][key]) for s in rendered]
        line2 = t("og.collection.line2", count=len(rendered), model=col["model"]["name"])
        out = os.path.join(OUTPUT_DIR, og_rel(lang, f"collections/{key}.jpg"))
        socialimage.render_cached(cache, f"collection:{key}:{lang}", sources, col["title"], line2, out)
        og_paths[f"collection:{key}"] = og_rel(lang, f"collections/{key}.jpg")

    for saint in site.saints:
        sources = [src_path(key, saint["renders"][key]) for key in saint["renders"]]
        short_titles = [site.collections[key]["short_title"] for key in saint["renders"]]
        line2 = " · ".join(short_titles) if short_titles else t("og.saint.empty")
        out = os.path.join(OUTPUT_DIR, og_rel(lang, f"saints/{saint['id']}.jpg"))
        socialimage.render_cached(cache, f"saint:{saint['id']}:{lang}", sources, saint["display_name"], line2, out)
        og_paths[f"saint:{saint['id']}"] = og_rel(lang, f"saints/{saint['id']}.jpg")

    return og_paths


# ---------------------------------------------------------------------------
# WebP thumbnails (section 7, step 3)
# ---------------------------------------------------------------------------

def generate_webp_thumbnails(site):
    for key, col in site.collections.items():
        for saint in site.saints_with_render(key):
            render = saint["renders"][key]
            src = os.path.join(REPO_ROOT, col["folder"], render["file"])
            dst_dir = os.path.join(OUTPUT_DIR, "images", key)
            os.makedirs(dst_dir, exist_ok=True)
            stem = render["file"][:-4]
            img = Image.open(src).convert("RGB")
            for target_width, suffix in ((480, "-480.webp"), (960, "-960.webp")):
                ratio = target_width / img.width
                target_height = round(img.height * ratio)
                resized = img.resize((target_width, target_height), Image.LANCZOS)
                resized.save(os.path.join(dst_dir, f"{stem}{suffix}"), "WEBP", quality=82)


# ---------------------------------------------------------------------------
# Per-language pages
# ---------------------------------------------------------------------------

def page_alternates(langs, path):
    return [
        {
            "lang": lang["code"],
            "name": lang["name"],
            "href": pages.url(path, lang["code"]),
            "abs": pages.absurl(path, lang["code"]),
        }
        for lang in langs
    ]


def language_pages(site, t, langs, has_webp, og_paths, coverage_rows, default_lang):
    """Returns (rendered_pages, page_meta) for one language; output paths are relative to the language root."""
    lang = site.lang
    site_dict = site_dict_for(site)

    def og_for(page_key):
        return og_paths.get(page_key, SOCIAL_DEFAULT_REL)

    def alt(path):
        return page_alternates(langs, path)

    rendered = []
    meta = []
    site_title = seo.home_title(t)
    site_desc = seo.home_description(t)

    home_ctx = build_home_context(site, has_webp)
    home_jsonld = [seo.website_jsonld(t, lang), seo.organization_jsonld()]
    page = make_page(site_title, site_desc, "", home_jsonld, og_for("home"), t("og.home.alt"),
                     lang=lang, alternates=alt(""), og_locale=site.og_locale)
    rendered.append(("home.html", "index.html", {**home_ctx, "site": site_dict, "page": page}))
    meta.append(("/", site_title, site_desc))

    for key, col in site.collections.items():
        ctx = build_collection_context(site, key, has_webp, t)
        title = seo.collection_title(t, col["short_title"])
        description = seo.collection_description(t, col["short_title"], col["rendered_count"], col["total_count"], col["model"]["name"])
        path = f"collections/{key}/"
        jsonld_list = [
            seo.collection_page_jsonld(t, site, col),
            seo.breadcrumb_jsonld([(t("nav.home"), ""), (col["title"], path)], lang),
        ]
        alt_text = t("og.collection.alt", title=col["title"])
        page = make_page(title, description, path, jsonld_list, og_for(f"collection:{key}"), alt_text,
                         lang=lang, alternates=alt(path), og_locale=site.og_locale)
        rendered.append(("collection.html", f"collections/{key}/index.html", {**ctx, "site": site_dict, "page": page}))
        meta.append((f"/collections/{key}/", title, description))

    for saint in site.saints:
        ctx = build_saint_context(site, saint, has_webp, t)
        short_titles = [site.collections[k]["short_title"] for k in saint["renders"]]
        title = seo.saint_title(t, saint["name"])
        description = seo.saint_description(t, saint["name"], saint["era_and_role"], short_titles)
        path = f"saints/{saint['id']}/"
        jsonld_list = seo.saint_image_objects(t, site, saint) + [
            seo.breadcrumb_jsonld([(t("nav.home"), ""), (saint["name"], path)], lang)
        ]
        alt_text = t("og.saint.alt", name=saint["display_name"])
        page = make_page(title, description, path, jsonld_list, og_for(f"saint:{saint['id']}"), alt_text,
                         lang=lang, alternates=alt(path), og_locale=site.og_locale)
        rendered.append(("saint.html", f"saints/{saint['id']}/index.html", {**ctx, "site": site_dict, "page": page}))
        meta.append((f"/saints/{saint['id']}/", title, description))

    ctx = build_contribute_context(site, t)
    contribute_title = seo.contribute_title(t)
    contribute_desc = seo.contribute_description(t)
    jsonld_list = [
        seo.webpage_jsonld(contribute_title, contribute_desc, lang),
        seo.breadcrumb_jsonld([(t("nav.home"), ""), (t("nav.contribute"), "contribute/")], lang),
    ]
    page = make_page(contribute_title, contribute_desc, "contribute/", jsonld_list, og_for("contribute"),
                     t("og.contribute.alt"), lang=lang, alternates=alt("contribute/"), og_locale=site.og_locale)
    rendered.append(("contribute.html", "contribute/index.html", {**ctx, "site": site_dict, "page": page}))
    meta.append(("/contribute/", contribute_title, contribute_desc))

    tr_title = seo.translations_title(t)
    tr_desc = seo.translations_description(t)
    tr_ctx = build_translations_context(coverage_rows, t, lang)
    page = make_page(tr_title, tr_desc, "translations/", [
        seo.webpage_jsonld(tr_title, tr_desc, lang),
        seo.breadcrumb_jsonld([(t("nav.home"), ""), (t("translations.h1"), "translations/")], lang),
    ], SOCIAL_DEFAULT_REL, t("og.contribute.alt"), lang=lang, alternates=alt("translations/"), og_locale=site.og_locale)
    rendered.append(("translations.html", "translations/index.html", {**tr_ctx, "site": site_dict, "page": page}))
    meta.append(("/translations/", tr_title, tr_desc))

    return rendered, meta


def check_meta(meta, label, errors):
    seen_titles = {}
    seen_descriptions = {}
    for path, title, description in meta:
        where = f"[{label}] {path}"
        if len(title) > seo.MAX_TITLE:
            errors.append(f"{where}: title is {len(title)} characters, over the {seo.MAX_TITLE} limit")
        if len(description) > seo.MAX_DESC:
            errors.append(f"{where}: description is {len(description)} characters, over the {seo.MAX_DESC} limit")
        if len(description) < seo.MIN_DESC:
            print(f"WARNING: {where}: description is only {len(description)} characters, below the recommended {seo.MIN_DESC}")
        if title in seen_titles:
            errors.append(f"{where}: title duplicates the title of {seen_titles[title]}")
        seen_titles[title] = path
        if description in seen_descriptions:
            errors.append(f"{where}: description duplicates the description of {seen_descriptions[description]}")
        seen_descriptions[description] = path


def sitemap_entries(site, langs, t):
    """Sitemap entries for one language's pages, each with its hreflang alternates."""
    lang = site.lang
    lastmod_data = [os.path.join(DATA_DIR, "collections.json"), os.path.join(DATA_DIR, "saints.json")]
    entries = []

    def entry(path, lastmod_paths, images):
        return {
            "loc": pages.absurl(path, lang),
            "lastmod": lastmod_for(lastmod_paths),
            "images": images,
            "alternates": [{"lang": a["lang"], "href": a["abs"]} for a in page_alternates(langs, path)],
        }

    entries.append(entry("", lastmod_data, []))
    for key, col in site.collections.items():
        rendered = site.saints_with_render(key)
        image_files = [os.path.join(REPO_ROOT, col["folder"], s["renders"][key]["file"]) for s in rendered]
        entries.append(entry(
            f"collections/{key}/",
            lastmod_data + image_files,
            [
                {
                    "loc": pages.absurl(f"images/{key}/{s['renders'][key]['file']}"),
                    "title": seo.image_alt(t, s, col),
                }
                for s in rendered
            ],
        ))
    for saint in site.saints:
        image_files = [
            os.path.join(REPO_ROOT, site.collections[k]["folder"], saint["renders"][k]["file"]) for k in saint["renders"]
        ]
        entries.append(entry(
            f"saints/{saint['id']}/",
            [os.path.join(DATA_DIR, "saints.json")] + image_files,
            [
                {
                    "loc": pages.absurl(f"images/{k}/{saint['renders'][k]['file']}"),
                    "title": seo.image_alt(t, saint, site.collections[k]),
                }
                for k in saint["renders"]
            ],
        ))
    entries.append(entry("contribute/", lastmod_data, []))
    entries.append(entry("translations/", lastmod_data, []))
    return entries


# ---------------------------------------------------------------------------
# Main build
# ---------------------------------------------------------------------------

def main():
    errors_total = []
    warnings = []

    collections_doc, saints_doc = sitedata.load_data(DATA_DIR)
    errors, data_warnings = sitedata.validate(collections_doc, saints_doc, REPO_ROOT, ISSUE_FORM_PATH)
    warnings.extend(data_warnings)
    langs = i18n.load_languages(DATA_DIR)
    i18n_errors, i18n_warnings = i18n.validate_i18n(DATA_DIR, saints_doc, collections_doc, langs)
    errors.extend(i18n_errors)
    warnings.extend(i18n_warnings)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    default = i18n.default_language(langs)
    sites = {}
    translators = {}
    for lang in langs:
        code = lang["code"]
        translators[code] = i18n.load_translator(DATA_DIR, code)
        site = pages.Site(
            collections_doc, saints_doc, REPO_ROOT, lang=code,
            saint_texts=i18n.load_saint_texts(DATA_DIR, code),
            collection_texts=i18n.load_collection_texts(DATA_DIR, code),
            attribute_texts=i18n.load_attribute_texts(DATA_DIR, code),
        )
        site.languages = [{"code": l["code"], "name": l["name"]} for l in langs]
        site.og_locale = lang["og_locale"]
        sites[code] = site
    default_site = sites[default]
    coverage_rows = i18n.coverage(saints_doc, collections_doc, langs, DATA_DIR)

    if os.path.isdir(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    os.makedirs(OUTPUT_DIR)

    if os.path.isdir(ASSETS_DIR):
        shutil.copytree(ASSETS_DIR, os.path.join(OUTPUT_DIR, "assets"))

    social_default_path = os.path.join(OUTPUT_DIR, SOCIAL_DEFAULT_REL)
    if not os.path.isfile(social_default_path):
        if HAS_PILLOW:
            os.makedirs(os.path.dirname(social_default_path), exist_ok=True)
            card = Image.new("RGB", (1200, 630), (245, 238, 219))
            from PIL import ImageDraw, ImageFont

            draw = ImageDraw.Draw(card)
            try:
                font = ImageFont.truetype(os.path.join(REPO_ROOT, "tools", "fonts", "DejaVuSerif-Bold.ttf"), 72)
            except OSError:
                font = ImageFont.load_default()
            draw.text((600, 315), "CCSaints", font=font, fill=(58, 42, 26), anchor="mm")
            card.save(social_default_path, "PNG")
            warnings.append(
                "assets/social-default.png was missing: generated a plain placeholder (TODO(owner): replace with a designed image)."
            )
        else:
            warnings.append(
                "assets/social-default.png is missing and Pillow is not installed, so it could not be generated (TODO(owner))."
            )

    # Original PNGs are shared by every language: copied once.
    images_processed = 0
    for key, col in default_site.collections.items():
        dst_dir = os.path.join(OUTPUT_DIR, "images", key)
        os.makedirs(dst_dir, exist_ok=True)
        for saint in default_site.saints_with_render(key):
            render = saint["renders"][key]
            src = os.path.join(REPO_ROOT, col["folder"], render["file"])
            shutil.copy2(src, os.path.join(dst_dir, render["file"]))
            images_processed += 1

    has_webp = HAS_PILLOW
    if HAS_PILLOW:
        generate_webp_thumbnails(default_site)
    else:
        warnings.append("Pillow is not installed: using the original PNGs, no WebP thumbnails were generated.")

    cache = socialimage.load_cache(os.path.join(OUTPUT_DIR, "og", ".hashes.json")) if HAS_PILLOW else {}
    og_by_lang = {}
    for code, site in sites.items():
        og_by_lang[code] = generate_social_images(site, translators[code], warnings, cache) if HAS_PILLOW else {}
    if HAS_PILLOW:
        socialimage.save_cache(os.path.join(OUTPUT_DIR, "og", ".hashes.json"), cache)

    meta_errors = []
    rendered_all = {}
    for code, site in sites.items():
        rendered, meta = language_pages(
            site, translators[code], langs, has_webp, og_by_lang[code], coverage_rows, default,
        )
        check_meta(meta, code, meta_errors)
        rendered_all[code] = rendered

    if meta_errors:
        for e in meta_errors:
            print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    pages_written = 0
    for code, rendered in rendered_all.items():
        env = make_jinja_env(code, translators[code])
        root = "" if code == default else f"{code}/"
        for template_name, out_rel_path, context in rendered:
            template = env.get_template(template_name)
            html = template.render(**context)
            out_path = os.path.join(OUTPUT_DIR, root + out_rel_path)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(html)
            pages_written += 1

    default_env = make_jinja_env(default, translators[default])
    not_found_title = seo.not_found_title(translators[default].t)
    not_found_desc = seo.not_found_description(translators[default].t)
    not_found_page = make_page(
        not_found_title, not_found_desc, "404.html", [], SOCIAL_DEFAULT_REL, "CCSaints", robots="noindex,follow",
        lang=default, og_locale=default_site.og_locale,
    )
    html = default_env.get_template("404.html").render(
        site=site_dict_for(default_site), page=not_found_page,
    )
    with open(os.path.join(OUTPUT_DIR, "404.html"), "w", encoding="utf-8") as f:
        f.write(html)
    pages_written += 1

    sitemap_all = []
    for code, site in sites.items():
        sitemap_all.extend(sitemap_entries(site, langs, translators[code].t))
    sitemap_xml = default_env.get_template("sitemap.xml").render(entries=sitemap_all)
    with open(os.path.join(OUTPUT_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(sitemap_xml)

    robots_txt = default_env.get_template("robots.txt").render(sitemap_url=pages.absurl("sitemap.xml"))
    with open(os.path.join(OUTPUT_DIR, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(robots_txt)

    llms_txt = default_env.get_template("llms.txt").render(
        license_url=pages.LICENSE_URL,
        site_url=pages.SITE_URL,
        collection_keys=", ".join(default_site.collections.keys()),
        languages=langs,
    )
    with open(os.path.join(OUTPUT_DIR, "llms.txt"), "w", encoding="utf-8") as f:
        f.write(llms_txt)

    with open(os.path.join(OUTPUT_DIR, ".nojekyll"), "w", encoding="utf-8"):
        pass

    google_verification_file = "googled94ee23508bf15f4.html"
    with open(os.path.join(OUTPUT_DIR, google_verification_file), "w", encoding="utf-8") as f:
        f.write(f"google-site-verification: {google_verification_file}\n")

    print(f"Pages written: {pages_written}")
    print(f"Languages: {', '.join(sites.keys())}")
    print(f"Images processed: {images_processed}")
    print(f"Warnings: {len(warnings)}")
    for w in warnings:
        print(f"  - {w}")


if __name__ == "__main__":
    main()
