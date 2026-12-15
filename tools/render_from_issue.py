#!/usr/bin/env python3
"""Turn a filled submit-render issue into an image file (used by .github/workflows/render-issue.yml).

Usage:
    python3 tools/render_from_issue.py --issue-file BODY.md --pr-body-file OUT.md --comment-file OUT.txt

On success the PNG is written to images/<collection>/<saint-id>.png (an existing file is
overwritten), a pull request description is written to --pr-body-file and the exit code is 0.
On a problem the explanation for the contributor is written to --comment-file and the exit
code is 1. The issue body is untrusted input: it is only parsed here, never run.
"""

import argparse
import io
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import add_saint  # noqa: E402
import sitedata  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_HOSTS = ("github.com", "githubusercontent.com")

MARKDOWN_IMAGE_RE = re.compile(r"!\[[^\]]*\]\((https?://[^)\s]+)")
HTML_IMAGE_RE = re.compile(r"<img[^>]+src=[\"'](https?://[^\"']+)[\"']", re.IGNORECASE)
LINK_RE = re.compile(r"\]\((https?://[^)\s]+)")
BARE_URL_RE = re.compile(r"https?://[^\s<>\")]+")


class RenderIssueError(Exception):
    """A problem the contributor can fix; the message is posted on the issue."""


def extract_image_url(text):
    """The first image URL in the Image field: markdown image, <img>, markdown link or bare URL."""
    for pattern in (MARKDOWN_IMAGE_RE, HTML_IMAGE_RE, LINK_RE, BARE_URL_RE):
        match = pattern.search(text)
        if match:
            return match.group(1) if pattern.groups else match.group(0)
    raise RenderIssueError(
        "I could not find an image in the **Image** field. Please drag the PNG or JPG into the "
        "field so that GitHub uploads it, then edit this issue."
    )


def is_allowed_url(url):
    parts = urllib.parse.urlparse(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https":
        return False
    return any(host == allowed or host.endswith("." + allowed) for allowed in ALLOWED_HOSTS)


def resolve_saint(name, saints):
    """The saint dict whose name or id matches the submitted name, or None."""
    wanted = name.strip().casefold()
    for saint in saints:
        if saint["name"].casefold() == wanted:
            return saint
    wanted_id = add_saint.slugify(name)
    for saint in saints:
        if saint["id"] == wanted_id:
            return saint
    return None


def download(url):
    if not is_allowed_url(url):
        raise RenderIssueError(
            "The image link does not point to a GitHub upload. Please drag the file into the "
            "**Image** field instead of linking to another site."
        )
    request = urllib.request.Request(url, headers={"User-Agent": "ccsaints-render-bot"})
    with urllib.request.urlopen(request, timeout=60) as response:
        # GitHub user uploads redirect to a signed file host (e.g. S3), so only the final
        # scheme is checked here; the starting link is what must be a GitHub upload.
        if not response.geturl().startswith("https://"):
            raise RenderIssueError("The image was redirected to a non-https address, which is not allowed.")
        data = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise RenderIssueError("The image is larger than 25 MB.")
    return data


def to_png_bytes(data):
    """PNG bytes for a PNG or JPG upload (Pillow also strips metadata and re-encodes safely)."""
    from PIL import Image

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:  # Pillow raises several unrelated types for broken files
        raise RenderIssueError("The uploaded file is not a readable PNG or JPG image.") from exc
    if image.format not in ("PNG", "JPEG"):
        raise RenderIssueError(f"The image is a {image.format} file; please upload a PNG or JPG.")
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGB")
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()


def process_issue(body, repo_root, fetch=download):
    """Write the image for one issue body. Returns (png_path, saint, collection_key, replaced)."""
    sections = add_saint.parse_issue_body(body)
    saint_name = add_saint.field_value(sections, "Saint", required=False)
    collection_key = add_saint.field_value(sections, "Collection", required=False)
    image_field = add_saint.field_value(sections, "Image", required=False)
    if not saint_name or not collection_key or not image_field:
        raise RenderIssueError("The form is missing the Saint, Collection or Image field.")

    collections_doc, saints_doc = sitedata.load_data(os.path.join(repo_root, "data"))
    collections = collections_doc["collections"]
    if collection_key not in collections:
        raise RenderIssueError(f"Unknown collection {collection_key!r}.")

    saint = resolve_saint(saint_name, saints_doc["saints"])
    if saint is None:
        raise RenderIssueError(
            f"There is no saint named **{saint_name}** in the data yet. A maintainer has to add the "
            "saint first (see the *Propose a saint* form); this render will then be picked up."
        )

    png = to_png_bytes(fetch(extract_image_url(image_field)))

    rules = collections_doc["shared_rules"]
    folder = collections[collection_key]["folder"]
    target = os.path.join(repo_root, folder, saint["id"] + ".png")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    replaced = os.path.exists(target)
    with open(target, "wb") as f:
        f.write(png)
    try:
        problems = sitedata.check_render_image(target, rules["min_long_side"], rules["aspect_ratio"])
    except ValueError as exc:
        problems = [str(exc)]
    if problems:
        # The workflow stops here and commits nothing; only drop a brand-new bad file.
        if not replaced:
            os.remove(target)
        prefix = target[: -len(os.path.basename(target))]
        raise RenderIssueError(
            "The image does not meet the requirements:\n\n"
            + "\n".join("- " + p.replace(prefix, "") for p in problems)
            + f"\n\nIt must be {rules['aspect_ratio']} portrait and at least {rules['min_long_side']} px "
            "on the longer side. Please edit the issue with a corrected image."
        )
    return target, saint, collection_key, replaced


def pr_body(issue_number, saint, collection_key, replaced, rel_path):
    action = "Replaces the existing render" if replaced else "Adds a new render"
    return (
        f"{action} of **{saint['name']}** in the `{collection_key}` collection "
        f"(`{rel_path}`), submitted in #{issue_number}.\n\n"
        "- **Merge** to accept: the image goes live and the issue closes.\n"
        "- **Close** without merging to reject: the issue closes as not planned.\n\n"
        "Check the image and the prompt in the issue before merging.\n\n"
        f"Closes #{issue_number}\n"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--issue-file", required=True)
    parser.add_argument("--issue-number", required=True)
    parser.add_argument("--pr-body-file", required=True)
    parser.add_argument("--comment-file", required=True)
    parser.add_argument("--title-file", required=True)
    args = parser.parse_args(argv)

    with open(args.issue_file, encoding="utf-8") as f:
        body = f.read()
    try:
        target, saint, collection_key, replaced = process_issue(body, REPO_ROOT)
    except RenderIssueError as exc:
        with open(args.comment_file, "w", encoding="utf-8") as f:
            f.write(str(exc) + "\n")
        print(f"render issue rejected: {exc}", file=sys.stderr)
        return 1
    rel_path = os.path.relpath(target, REPO_ROOT)
    with open(args.pr_body_file, "w", encoding="utf-8") as f:
        f.write(pr_body(args.issue_number, saint, collection_key, replaced, rel_path))
    verb = "Replace" if replaced else "Add"
    with open(args.title_file, "w", encoding="utf-8") as f:
        f.write(f"{verb} {collection_key} render of {saint['name']}\n")
    print(rel_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
