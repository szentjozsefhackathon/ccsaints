#!/usr/bin/env python3
"""Build the static site into _site/ (PROJECT_PLAN.md section 7)."""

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
FALLBACK_OG_ALT = "CCSaints — free Creative Commons CC0 saint portraits"


# ---------------------------------------------------------------------------
# Jinja environment
# ---------------------------------------------------------------------------

def jsonld_filter(obj):
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def make_jinja_env():
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(TEMPLATES_DIR),
        autoescape=jinja2.select_autoescape(["html", "xml"]),
        undefined=jinja2.StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["url"] = lambda path="": pages.url(path)
    env.filters["absurl"] = lambda path="": pages.absurl(path)
    env.filters["jsonld"] = jsonld_filter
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

def make_page(title, description, path, jsonld_list, og_image_path, og_alt, robots=None, og_type="website"):
    robots = robots or "index,follow,max-image-preview:large"
    mime = "image/jpeg" if og_image_path.endswith(".jpg") else "image/png"
    return {
        "title": title,
        "description": description,
        "path": path,
        "robots": robots,
        "og": {
            "image_path": og_image_path,
            "width": 1200,
            "height": 630,
            "alt": og_alt,
            "type": og_type,
            "mime": mime,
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


def build_collection_context(site, key, has_webp):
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
        "saint_fields": pages.SAINT_FIELDS,
        "breadcrumb_items": [("Home", pages.url("")), (col["title"], pages.url(f"collections/{key}/"))],
    }


def build_saint_context(site, saint, has_webp):
    sections = []
    eager_assigned = False
    for key, col in site.collections.items():
        render = saint["renders"].get(key)
        prompt_text = site.prompt_for(saint, key)
        negative_text = site.negative_for(saint, key)
        if render is None:
            issue_url, omitted = pages.submit_issue_url(saint, col, prompt_text)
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
        "breadcrumb_items": [("Home", pages.url("")), (saint["name"], pages.url(f"saints/{saint['id']}/"))],
    }


def build_contribute_context(site):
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
                "saint_name": saint["name"],
                "collection_title": col["title"],
                "dialog_url": pages.url(f"saints/{saint['id']}/") + f"#dlg-{key}",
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
        "saint_fields": pages.SAINT_FIELDS,
        "saint_skeleton_json": json.dumps(skeleton, indent=2),
    }


# ---------------------------------------------------------------------------
# Social images (section 9.8)
# ---------------------------------------------------------------------------

def generate_social_images(site, warnings):
    """Returns dict: page key -> relative og image path (e.g. "og/home.jpg")."""
    og_paths = {}
    if not HAS_PILLOW:
        warnings.append("Pillow is not installed: social images were skipped, using assets/social-default.png")
        return og_paths

    cache_path = os.path.join(OUTPUT_DIR, "og", ".hashes.json")
    cache = socialimage.load_cache(cache_path)

    def src_path(collection_key, render):
        return os.path.join(REPO_ROOT, site.collections[collection_key]["folder"], render["file"])

    # Home: first render of each collection, then more up to 8.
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

    out = os.path.join(OUTPUT_DIR, "og", "home.jpg")
    socialimage.render_cached(cache, "home", home_sources, "CCSaints", "Saint portrait collections", out)
    og_paths["home"] = "og/home.jpg"

    out = os.path.join(OUTPUT_DIR, "og", "contribute.jpg")
    socialimage.render_cached(cache, "contribute", home_sources, "Contribute", "Contribute free CC0 saint portraits", out)
    og_paths["contribute"] = "og/contribute.jpg"

    for key, col in site.collections.items():
        rendered = site.saints_with_render(key)
        sources = [src_path(key, s["renders"][key]) for s in rendered]
        line2 = f"{len(rendered)} saints · made with {col['model']['name']}"
        out = os.path.join(OUTPUT_DIR, "og", "collections", f"{key}.jpg")
        socialimage.render_cached(cache, f"collection:{key}", sources, col["title"], line2, out)
        og_paths[f"collection:{key}"] = f"og/collections/{key}.jpg"

    for saint in site.saints:
        sources = [src_path(key, saint["renders"][key]) for key in saint["renders"]]
        short_titles = [site.collections[key]["short_title"] for key in saint["renders"]]
        line2 = " · ".join(short_titles) if short_titles else "Portrait wanted"
        out = os.path.join(OUTPUT_DIR, "og", "saints", f"{saint['id']}.jpg")
        socialimage.render_cached(cache, f"saint:{saint['id']}", sources, saint["name"], line2, out)
        og_paths[f"saint:{saint['id']}"] = f"og/saints/{saint['id']}.jpg"

    socialimage.save_cache(cache_path, cache)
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
# Main build
# ---------------------------------------------------------------------------

def main():
    errors_total = []
    warnings = []

    collections_doc, saints_doc = sitedata.load_data(DATA_DIR)
    errors, data_warnings = sitedata.validate(collections_doc, saints_doc, REPO_ROOT, ISSUE_FORM_PATH)
    warnings.extend(data_warnings)
    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    site = pages.Site(collections_doc, saints_doc, REPO_ROOT)

    if os.path.isdir(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    os.makedirs(OUTPUT_DIR)

    # Copy assets/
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

    # Copy original PNGs unchanged
    images_processed = 0
    for key, col in site.collections.items():
        dst_dir = os.path.join(OUTPUT_DIR, "images", key)
        os.makedirs(dst_dir, exist_ok=True)
        for saint in site.saints_with_render(key):
            render = saint["renders"][key]
            src = os.path.join(REPO_ROOT, col["folder"], render["file"])
            shutil.copy2(src, os.path.join(dst_dir, render["file"]))
            images_processed += 1

    has_webp = HAS_PILLOW
    if HAS_PILLOW:
        generate_webp_thumbnails(site)
    else:
        warnings.append("Pillow is not installed: using the original PNGs, no WebP thumbnails were generated.")

    og_paths = generate_social_images(site, warnings)

    def og_for(page_key):
        return og_paths.get(page_key, SOCIAL_DEFAULT_REL)

    env = make_jinja_env()
    site_dict = pages.base_site_dict(site)
    site_dict["google_site_verification"] = GOOGLE_SITE_VERIFICATION

    rendered_pages = []  # (template_name, out_rel_path, context)
    page_meta = []  # (path, title, description) for duplicate/length checks

    # --- Home ---
    home_ctx = build_home_context(site, has_webp)
    home_jsonld = [seo.website_jsonld(), seo.organization_jsonld()]
    home_page = make_page(seo.HOME_TITLE, seo.HOME_DESCRIPTION, "", home_jsonld, og_for("home"), FALLBACK_OG_ALT)
    rendered_pages.append(("home.html", "index.html", {**home_ctx, "site": site_dict, "page": home_page}))
    page_meta.append(("/", seo.HOME_TITLE, seo.HOME_DESCRIPTION))

    # --- Collections ---
    for key, col in site.collections.items():
        ctx = build_collection_context(site, key, has_webp)
        title = seo.collection_title(col["short_title"])
        description = seo.collection_description(col["short_title"], col["rendered_count"], col["total_count"], col["model"]["name"])
        jsonld_list = [seo.collection_page_jsonld(site, col), seo.breadcrumb_jsonld([("Home", ""), (col["title"], f"collections/{key}/")])]
        alt = f"{col['title']} — free CC0 saint portraits"
        page = make_page(title, description, f"collections/{key}/", jsonld_list, og_for(f"collection:{key}"), alt)
        rendered_pages.append(("collection.html", f"collections/{key}/index.html", {**ctx, "site": site_dict, "page": page}))
        page_meta.append((f"/collections/{key}/", title, description))

    # --- Saints ---
    for saint in site.saints:
        ctx = build_saint_context(site, saint, has_webp)
        short_titles = [site.collections[k]["short_title"] for k in saint["renders"]]
        title = seo.saint_title(saint["name"])
        description = seo.saint_description(saint["name"], saint["era_and_role"], short_titles)
        jsonld_list = seo.saint_image_objects(site, saint) + [
            seo.breadcrumb_jsonld([("Home", ""), (saint["name"], f"saints/{saint['id']}/")])
        ]
        alt = f"{saint['name']} — free CC0 saint portraits"
        page = make_page(title, description, f"saints/{saint['id']}/", jsonld_list, og_for(f"saint:{saint['id']}"), alt)
        rendered_pages.append(("saint.html", f"saints/{saint['id']}/index.html", {**ctx, "site": site_dict, "page": page}))
        page_meta.append((f"/saints/{saint['id']}/", title, description))

    # --- Contribute ---
    ctx = build_contribute_context(site)
    jsonld_list = [
        seo.webpage_jsonld(seo.CONTRIBUTE_TITLE, seo.CONTRIBUTE_DESCRIPTION),
        seo.breadcrumb_jsonld([("Home", ""), ("Contribute", "contribute/")]),
    ]
    page = make_page(seo.CONTRIBUTE_TITLE, seo.CONTRIBUTE_DESCRIPTION, "contribute/", jsonld_list, og_for("contribute"), FALLBACK_OG_ALT)
    rendered_pages.append(("contribute.html", "contribute/index.html", {**ctx, "site": site_dict, "page": page}))
    page_meta.append(("/contribute/", seo.CONTRIBUTE_TITLE, seo.CONTRIBUTE_DESCRIPTION))

    # --- 404 ---
    page = make_page(
        seo.NOT_FOUND_TITLE, seo.NOT_FOUND_DESCRIPTION, "404.html", [], SOCIAL_DEFAULT_REL, FALLBACK_OG_ALT, robots="noindex,follow"
    )
    rendered_pages.append(("404.html", "404.html", {"site": site_dict, "page": page}))

    # --- Title/description duplicate + length checks (section 9.2) ---
    seen_titles = {}
    seen_descriptions = {}
    for path, title, description in page_meta:
        if len(title) > seo.MAX_TITLE:
            errors_total.append(f"{path}: title is {len(title)} characters, over the {seo.MAX_TITLE} limit")
        if len(description) > seo.MAX_DESC:
            errors_total.append(f"{path}: description is {len(description)} characters, over the {seo.MAX_DESC} limit")
        if len(description) < seo.MIN_DESC:
            warnings.append(f"{path}: description is only {len(description)} characters, below the recommended {seo.MIN_DESC}")
        if title in seen_titles:
            errors_total.append(f"{path}: title duplicates the title of {seen_titles[title]}")
        seen_titles[title] = path
        if description in seen_descriptions:
            errors_total.append(f"{path}: description duplicates the description of {seen_descriptions[description]}")
        seen_descriptions[description] = path

    if errors_total:
        for e in errors_total:
            print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    # --- Render HTML pages ---
    pages_written = 0
    for template_name, out_rel_path, context in rendered_pages:
        template = env.get_template(template_name)
        html = template.render(**context)
        out_path = os.path.join(OUTPUT_DIR, out_rel_path)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html)
        pages_written += 1

    # --- SEO files: sitemap.xml, robots.txt, llms.txt ---
    sitemap_entries = []

    sitemap_entries.append(
        {
            "loc": pages.absurl(""),
            "lastmod": lastmod_for([os.path.join(DATA_DIR, "collections.json"), os.path.join(DATA_DIR, "saints.json")]),
            "images": [],
        }
    )
    for key, col in site.collections.items():
        rendered = site.saints_with_render(key)
        image_files = [os.path.join(REPO_ROOT, col["folder"], s["renders"][key]["file"]) for s in rendered]
        sitemap_entries.append(
            {
                "loc": pages.absurl(f"collections/{key}/"),
                "lastmod": lastmod_for([os.path.join(DATA_DIR, "collections.json"), os.path.join(DATA_DIR, "saints.json")] + image_files),
                "images": [
                    {
                        "loc": pages.absurl(f"images/{key}/{s['renders'][key]['file']}"),
                        "title": seo.image_alt(s, col),
                    }
                    for s in rendered
                ],
            }
        )
    for saint in site.saints:
        image_files = [
            os.path.join(REPO_ROOT, site.collections[k]["folder"], saint["renders"][k]["file"]) for k in saint["renders"]
        ]
        sitemap_entries.append(
            {
                "loc": pages.absurl(f"saints/{saint['id']}/"),
                "lastmod": lastmod_for([os.path.join(DATA_DIR, "saints.json")] + image_files),
                "images": [
                    {
                        "loc": pages.absurl(f"images/{k}/{saint['renders'][k]['file']}"),
                        "title": seo.image_alt(saint, site.collections[k]),
                    }
                    for k in saint["renders"]
                ],
            }
        )
    sitemap_entries.append(
        {
            "loc": pages.absurl("contribute/"),
            "lastmod": lastmod_for([os.path.join(DATA_DIR, "collections.json"), os.path.join(DATA_DIR, "saints.json")]),
            "images": [],
        }
    )

    sitemap_xml = env.get_template("sitemap.xml").render(entries=sitemap_entries)
    with open(os.path.join(OUTPUT_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(sitemap_xml)

    robots_txt = env.get_template("robots.txt").render(sitemap_url=pages.absurl("sitemap.xml"))
    with open(os.path.join(OUTPUT_DIR, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(robots_txt)

    llms_txt = env.get_template("llms.txt").render(
        license_url=pages.LICENSE_URL,
        site_url=pages.SITE_URL,
        collection_keys=", ".join(site.collections.keys()),
    )
    with open(os.path.join(OUTPUT_DIR, "llms.txt"), "w", encoding="utf-8") as f:
        f.write(llms_txt)

    with open(os.path.join(OUTPUT_DIR, ".nojekyll"), "w", encoding="utf-8"):
        pass

    google_verification_file = "googled94ee23508bf15f4.html"
    with open(os.path.join(OUTPUT_DIR, google_verification_file), "w", encoding="utf-8") as f:
        f.write(f"google-site-verification: {google_verification_file}\n")

    print(f"Pages written: {pages_written}")
    print(f"Images processed: {images_processed}")
    print(f"Warnings: {len(warnings)}")
    for w in warnings:
        print(f"  - {w}")


if __name__ == "__main__":
    main()
