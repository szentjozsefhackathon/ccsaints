# CCSaints

Free Creative Commons CC0 portraits of Catholic saints, blesseds and venerables,
grouped in collections of one consistent art style. Everything here — data, prompts and images — is
released under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/):
public domain, no attribution required, free to use for any purpose.

Each saint can have a portrait in one or more **collections** (currently
`byzantine` and `cartoon`). **One collection uses exactly one model**: every
portrait in a collection must be made with that collection's named model, so
the style stays consistent across saints.

## Data files

- `data/collections.json` — one object per collection: title, description,
  style prompt, negative prompt, aspect ratio, required model, and the
  `reference_saint` whose render is offered as a style reference when
  generating a new one in that collection. `shared_rules` holds framing,
  pose, background and palette rules common to every collection.
- `data/saints.json` — one object per saint: `id` (slug), `name` (with the
  correct status word — "Saint", "Blessed" or "Venerable"), `status`,
  `source` (a link supporting the name and status, when known),
  `era_and_role`, optional `native_name` (the name in the saint's own language,
  shown in brackets) and optional `recognition` (a list of 2-5 short English
  terms that identify the saint in a picture, such as `"sunflower"` or
  `"white choir mantle"`: no positions like "in hand", and the same wording
  wherever the same thing appears), `features` (the appearance description every prompt is
  built from) and `renders` (one entry per collection the saint already has
  a portrait in: `file` and `prompt`).

Both files are validated by `tools/sitedata.py` before every build: missing
fields, bad image files, duplicate ids, non-`https://` sources and similar
mistakes fail the build with a clear message rather than producing a broken
site.

## Adding things

**A new collection:** add an object under `collections` in
`data/collections.json` with all the required fields (including the
model's `name`), create `images/<name>/`, and add the key to the
`collection` dropdown in `.github/ISSUE_TEMPLATE/submit-render.yml`.

**A new saint:** either open a
[Propose a new saint](../../issues/new?template=propose-saint.yml) issue, or
run:

```sh
python3 tools/add_saint.py
```

for an interactive prompt, or

```sh
python3 tools/add_saint.py --from-issue body.md
```

to read a filled-in issue body directly. Either way the saint is appended to
`data/saints.json` with `"renders": {}` — no portrait yet.

The issue takes one JSON object: have an AI write it in the structure of one
`saints.json` entry, then read it through and fix the `attributes` yourself, as
they are often too generic. `.github/workflows/saint-issue.yml` appends it to
`data/saints.json` on a `saint/issue-<N>` branch, runs the tests and the build,
and opens a pull request. Merging accepts it and closes the issue; closing the
pull request rejects it and closes the issue as not planned. A bad JSON is
answered with a comment on the issue. Editing the issue re-runs the check.

**A new render (portrait):** make the image with the collection's required
model, then either open a
[Submit a render](../../issues/new?template=submit-render.yml) issue with the
image attached, or open a pull request that adds the PNG under
`images/<collection>/<saint-id>.png` and the matching `renders` entry in
`data/saints.json`. See `.github/pull_request_template.md` for the checklist.

A submit-render issue turns into a pull request by itself
(`.github/workflows/render-issue.yml`, `tools/render_from_issue.py`): the image
is downloaded from the GitHub upload, a JPG is converted to PNG, the size and
ratio are checked, and `images/<collection>/<saint-id>.png` is added or
overwritten on a `render/issue-<N>` branch. Merging the pull request accepts the
render and closes the issue; closing it without merging rejects the render and
closes the issue as not planned (`render-issue-closed.yml`). If the saint is not
in the data yet or the image is unusable, the bot comments on the issue instead.
Editing the issue re-runs the check and updates the pull request. The repository
setting *Settings → Actions → General → Allow GitHub Actions to create and
approve pull requests* must be on. Pull requests opened by the bot do not start
`pr-check.yml`; the workflow builds the site itself instead.

Image rules: PNG, 3:4 portrait, at least 1024 px on the longer side, named
`<saint-id>.png`, in the folder of its collection. Original images are never
modified or recompressed by the build.

## Building and previewing locally

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python3 tools/build.py
.venv/bin/python3 -m http.server -d _site 8000
```

Pillow is optional: without it the build still runs (producing a warning and
skipping WebP thumbnails and social images). Jinja2 is required.

Run the tests with:

```sh
.venv/bin/python3 -m unittest discover -s tests -v
```

## Languages

The site is built in English (the default, at `/`) and Hungarian (at `/hu/`).
Prompts and `data/saints.json` stay English; translations live in
`data/i18n/`:

- `languages.json` — the language list; exactly one language is the default.
- `ui.<lang>.json` — interface strings, keyed like `nav.contribute`.
- `saints.<lang>.json` — per saint id: `name`, `era_and_role` (and `source`).
  A missing entry or field falls back to English, marked with `lang="en"` and
  an "EN" badge.
- `attributes.<lang>.json` — the shared dictionary of recognition terms:
  `{"attributes": {"<English term>": "<translation>"}}`. Each term is
  translated once and used by every saint that has it. A missing term shows
  the English text in italics; a translated term that no saint uses is
  reported as a warning (build, tests and `i18n_report.py`) but never fails.
- `collections.<lang>.json` — collection `title`, `short_title`, `description`.

To add a translation, use the
[Translate a saint](../../issues/new?template=translate-saint.yml) issue, or
run `python3 tools/add_translation.py --from-issue body.md`. To see what is
still missing, run `python3 tools/i18n_report.py` (CI also prints it in the
job summary). The translation files are checked by `tests/test_i18n.py`.

## Pages are generated

Every page under `_site/` — including titles, meta descriptions, canonical
URLs, Open Graph tags, JSON-LD, the sitemap, `robots.txt` and `llms.txt` — is
generated by `tools/build.py` from the templates in `templates/` and the data
in `data/`. Don't hand-edit anything under `_site/`; it is rebuilt and
deployed by `.github/workflows/pages.yml` on every push to `main`.

## Licence

All data, prompts and images in this repository are released under
[CC0 1.0 Universal](LICENSE). The one exception is the bundled
`tools/fonts/DejaVuSerif-Bold.ttf`, under its own licence
(`tools/fonts/LICENSE.txt`), used only to render social-preview images.
