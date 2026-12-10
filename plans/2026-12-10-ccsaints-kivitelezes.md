# CCSaints kivitelezés a PROJECT_PLAN.md alapján

> Állapot: kész · 2026-12-10 (az API élő futtatása és néhány tulajdonosi döntés kivételével, lásd lent)

## Cél

A PROJECT_PLAN.md teljes specifikációja alapján felépíteni a statikus oldalt: adatfájlok,
Python build, sablonok, SEO, social képek, issue formok, GitHub Actions workflow-k, README,
LICENSE, tesztek. A section 19 API-generátor **kódja és tesztjei** elkészülnek, de **élesben
nem fut** (nincs valódi API kulcs, `RUN_LIVE` nincs beállítva) — ez külön lépés lesz, ha a
tulajdonos megadja az API kulcsot és az `api_id`-t.

Kész állapot: `python3 -m unittest discover -s tests -v` zöld, `python3 tools/build.py`
hibátlanul lefut, a `_site/` tartalmazza az összes oldalt képekkel, SEO fájlokkal és social
képekkel, és a 17. szakasz elfogadási listájának tételei ellenőrizve vannak egy helyi
böngészős nézegetéssel (Playwright nélkül, mert az nincs telepítve — ez nyitott kérdésként
kerül a végére).

## Döntések

- **Virtuális környezet** (`.venv/`) a Jinja2 + Pillow telepítéséhez, mert a rendszer Python
  "externally managed" (Homebrew), nincs globális pip install. A `.venv/`-et a `.gitignore`
  tartalmazza majd.
- **M0 először**: a négy gyökérbeli JPEG/JPEG kép PNG-re konvertálása és a helyére tétele,
  mielőtt bármi más épülne — ez a PROJECT_PLAN.md 5.4 és 20. szakasza szerint is az első lépés.
- **Nincs API-hívás ebben a menetben.** A `tools/generate.py` és tesztjei elkészülnek, de a
  `RUN_LIVE=1` élő smoke teszt nem fut (nincs kulcs). Ezt a terv végén nyitott pontként jelzem.
- **Playwright nincs telepítve** — a böngészős ellenőrzést `python3 -m http.server`-rel és
  manuális/curl-alapú linkellenőrzéssel helyettesítem, Lighthouse-t nem futtatok (nincs
  hálózati NPM-hozzáférés garantálva). Ezt a 17. szakasz végén nyitott pontként jelzem.
- **Commit csak kérésre** — a munkamód szerint nem commitolok, amíg nem kérik.

## Checklist

### M0 — Képek importja
- [x] A négy gyökérbeli kép PNG-vé konvertálva a `images/{collection}/{saint-id}.png` helyekre → 864×1152, EXIF nélkül, gyökér tiszta
- [x] Látható vízjel-ellenőrzés a Teréz-képen → nincs látható vízjel

### M1 — Adatok és promptok
- [x] `.venv` létrehozva, Jinja2 + Pillow telepítve
- [x] `.gitignore`
- [x] `requirements.txt`
- [x] `data/collections.json`
- [x] `data/saints.json`
- [x] `tools/promptlib.py` → golden example karakterre egyezik
- [x] `tools/sitedata.py` validáció + `issue_form_*` helperek
- [x] `.github/ISSUE_TEMPLATE/submit-render.yml`, `propose-saint.yml`, `config.yml` (előrehozva, mert a validáció ettől függ)
- [x] `tests/test_promptlib.py` → zöld
- [x] `tests/test_build.py` (validáció) → zöld, és a valódi adatokon 0 hiba / 0 figyelmeztetés

### M2 — Oldalak
- [x] `templates/` összes fájlja (base, home, collection, saint, contribute, 404, sitemap.xml, robots.txt, llms.txt, partials/*)
- [x] `tools/pages.py` (Site osztály, SAINT_FIELDS, submit_issue_url, more_in_collection) → `tests/test_pages.py` zöld
- [x] `tools/seo.py` (címek/leírások 9.2 fallback-lánccal, JSON-LD) → `tests/test_seo.py` zöld
- [x] `tools/build.py`, `tools/socialimage.py` → `python3 tools/build.py` hibátlanul lefut, `_site/` minden fájllal létrejön
- [x] `assets/style.css`, `assets/app.js`, `assets/favicon.svg`
- [x] `tools/fonts/DejaVuSerif-Bold.ttf` + `LICENSE.txt` (a felhasználó töltötte le a hivatalos forrásból; licenc a hivatalos oldalról lementve) — 18. szakasz 7. pontja lezárva
- [x] `assets/social-default.png` hiányában generált placeholder (18.2 pont)
- [x] Dialógusok (8.5) + no-JS fallback — manuálisan ellenőrizve http.serverrel, a `<dialog id="dlg-{collection}">` elemek, a hivatkozás-logika (reference saint sosem mutat önmagára) helyes
- [x] `tests/test_templates.py` → zöld (XSS-teszt, JSON-LD script-escape teszt is benne)
- [x] `tests/test_pages.py`, `tests/test_seo.py` → zöld
- [x] Javított hibák menet közben: JSON-LD hiányzó `|safe` szűrő, lazy-loading logika megfordítva, duplikált `<h2>` a contribute oldalon
- [x] Teljes `_site/` ellenőrzés: minden oldalon pontosan egy `<h1>`, érvényes JSON-LD mindenhol, minden belső link `/ccsaints/` prefixszel, sitemap minden URL-je létező fájlra mutat

### M3 — Beküldési folyamat
- [x] `.github/ISSUE_TEMPLATE/submit-render.yml`, `propose-saint.yml`, `config.yml` (11, 11.2 — contributor mező nélkül) → `tests/test_forms.py` zöld (7 teszt). Javítás menet közben: a `propose-saint.yml` mezőlabeljeit átírtam, hogy szó szerint egyezzenek a `SAINT_FIELDS` "label" oszlopával (pl. "Status" → "saint, blessed or venerable"), mert a GitHub a beküldött issue body-ban `### {label}` fejléceket használ, és az `add_saint.py --from-issue` ez alapján parse-ol.
- [x] `.github/pull_request_template.md` (19.7) → létezik, 19.7 checklist szó szerint
- [x] `/contribute/` oldal végleges tartalommal (8.7, 8.8) → már az M2-ben elkészült és teszteltük (`test_templates.py`, `test_pages.py`)
- [x] `tools/add_saint.py` (8.8, slugify, `--from-issue`) → `tests/test_add_saint.py` zöld (18 teszt: slugify-példák, státuszszó-ellentmondás, interaktív mód szkriptelt bemenettel, `--from-issue` CRLF-fel és `_No response_`-szal, duplikátum/érvénytelenség elutasítás, kanonikus formázás változatlan újraírásnál)
- [x] README.md (15. szakasz tartalma) → létezik, lefedi: mi a projekt, licenc, adatfájlok, "egy kollekció = egy modell", hozzáadás (kollekció/szent/render), helyi előnézet, publikálás (Actions), kép-szabályok, SEO megjegyzés
- [x] Mellékhatás: `data/saints.json` újraformázva a kanonikus (`sitedata.write_saints_json`) stílusra — a kézzel írt fájlban a render-objektumok egysorosak voltak, ami nem egyezett a formázó kimenetével; `tests/test_add_saint.py::test_real_saints_json_is_canonical` ezt most védi

### M4 — SEO
- [x] Title/description/canonical/OG/Twitter minden oldalon (9.1–9.3) → mind a 8 oldalon megvan, mind a 8 title egyedi, description 100–160 karakter között (MIN_DESC/MAX_DESC), title ≤60
- [x] JSON-LD minden oldaltípuson (9.4) → mind a 15 blokk `json.loads`-sal érvényes, `keywords` a CollectionPage-en és ImageObject-en a 9.9 szerint (utóbbin a szent nevével is)
- [x] alt/width/height minden képen, lazy loading (9.5) → grep-ellenőrzés: minden `<img>`-en megvan mind a három attribútum, oldalanként legfeljebb egy `fetchpriority="high"` (eager) kép
- [x] `sitemap.xml`, `robots.txt`, `llms.txt` (9.6) → léteznek; a 7 sitemap-URL mindegyike létező `_site/`-fájlra mutat (szkripttel ellenőrizve)
- [x] 9.9 kulcsszó- és szövegszabályok → minden előírt mondat szó szerint megvan (home h1/intro/badge, kollekció intro/h2, szent intro/szekció-h2, download gomb, footer, "More collections", header "Collections" h2). Javítás: a README első bekezdése nem egyezett az `llms.txt`-ben előírt mondattal — átírtam, hogy szó szerint egyezzen.

### M5 — Képek (thumbnail + social)
- [x] WebP thumbnailok (480/960) Pillow-val → mind a 4 render mindkét mérete létezik `_site/images/**` alatt (8 fájl)
- [x] `tools/socialimage.py` (9.8: 1200×630, kártyák, deck elrendezés, cache) → új `tests/test_socialimage.py` (5 teszt): n=0 placeholder, n=6 fanned deck, n=10 (+N badge), `_layout_positions` elemszám-ellenőrzés, hosszú név két sorra törése — mind zöld. Vizuálisan is ellenőrizve (n=0, n=6 fixtúra, és a valódi Batthyány/byzantine kimenet) — kártyák nem lógnak ki, a név egy sorba fér, az ékezetek (Batthyány-Strattmann) helyesen jelennek meg a fonttal.
- [x] DejaVu Serif Bold font a `tools/fonts/`-ban licenccel → `tools/fonts/DejaVuSerif-Bold.ttf` (a felhasználó adta) + `LICENSE.txt` (hivatalos forrásból), a build ezt használja (lásd fenti vizuális ellenőrzés)
- [x] Social képek minden oldalra (home, contribute, 2 kollekció, 3 szent) → mind a 7 kép 1200×630, legnagyobb 112 877 byte (<300 KB)

### M6 — Deployment
- [x] `.github/workflows/pages.yml`, `tests.yml` → létrejöttek a 19.7b előtti leírás szerint (checkout fetch-depth 0, Python 3.12, tesztek, build, upload/deploy-pages). `actionlint` nincs telepítve a gépen, ezért csak kézi/szerkezeti ellenőrzés történt (nincs tab-behúzás, a kulcsok és lépések a hivatalos Actions minta szerintiek) — ez nyitott pontként jelezve lentebb.
- [x] `LICENSE` (CC0 1.0, letöltve a hivatalos forrásból) → `curl https://creativecommons.org/publicdomain/zero/1.0/legalcode.txt` sikeres, 121 sor, teljes hivatalos szöveg (Statement of Purpose + 1–4. szakaszok), nem rekonstruálva
- [x] favicon.svg → már az M2-ben elkészült: egyszerű arany glória gyűrű krémszínen (`#f5eedb` háttér, `#c9a24b` gyűrű)

### M7 — Generátor (kód + tesztek, élő futtatás nélkül)
- [x] `tools/generate.py` (19.1–19.6) → `--dry-run --limit 5` (API kulcs és hívás nélkül!) a valódi adaton kiírja: "No collection has an API model id (model.api_id) configured..." (mindkét kollekció `api_id: null`); `--check-models`/hiányzó `--limit`/túl magas `--limit --yes` nélkül mind helyesen hibáznak. Teljes hibakezelés (rate limit, quota/billing, rossz kulcs, modell eltűnt, szerverhiba, blokkolt/nincs kép, 3 egymás utáni hiba, atomi írás, state fájl, `--pr` flow) a 19.2/19.8 táblázat szerint implementálva.
- [x] `tools/check_pr.py` (19.7b) → `tests/test_check_pr.py` zöld (20 teszt, valódi git fixture-repóban)
- [x] `.devcontainer/devcontainer.json` → létezik, `mcr.microsoft.com/devcontainers/python:3.12` image, `postCreateCommand` telepíti a requirements.txt-et
- [x] `.github/workflows/generate.yml`, `auto-generate.yml`, `pr-check.yml` → létrejöttek a leírt guard-okkal és job summary-val. `actionlint` nincs telepítve, csak kézi/szerkezeti ellenőrzés történt (lásd M6 nyitott pontja). **Döntés:** az `auto-generate.yml`-ben a terv szó szerint "pip install pillow"-t ír elő, de ez elégtelen lenne (a `tests discover` és a `tools/build.py` Jinja2-t is igényel) — helyette `pip install -r requirements.txt`-et használtam, mint a másik két workflow-ban.
- [x] `tests/test_generate.py` (19.8, mind a 18 szcenárió lefedve fake HTTP-vel, `time.sleep` patch-elve, egy valódi `http.server`-es end-to-end teszttel is) → 33 teszt, zöld, hálózat nélkül
- [x] `tests/test_generate_pr.py` → 7 teszt zöld: valódi helyi git repó + helyi bare "origin" (valódi checkout/add/commit/push, csak a `gh` van fake-elve a PATH-on) — branch név, commit, push, `gh pr create --repo szentjozsefhackathon/ccsaints`, fallback compare URL-re ha `gh` hibázik, elutasítás nem idevágó piszkos working tree esetén, quota-leállás előtti képek mégis commitolva `--pr`-ral
- [x] `tests/live_smoke.py` → létezik, `RUN_LIVE=1` nélkül skippel, és a `test*.py` discover-mintának sem felel meg, így dupla védelemmel sosem fut véletlenül
- [x] Menet közben talált és javított hiba: a `sitedata.write_saints_json` nem írt atomikusan (sima `open(path,"w")`) — egy szimulált `os.replace` hiba félig írt fájlt hagyott volna hátra; most temp fájl + `os.replace`, tesztelve (`test_generate.py::AtomicWriteTest`).

### M8 — Záró ellenőrzés
- [x] `python3 -m unittest discover -s tests -v` teljes zöld → 139/139 teszt
- [x] `python3 tools/build.py` Pillow-val és anélkül is lefut → Pillow nélkül (`CCSAINTS_FORCE_NO_PILLOW=1`) 3 figyelmeztetéssel (thumbnail/social kép/placeholder kihagyva), hibátlanul; Pillow-val 1 figyelmeztetéssel (social-default placeholder). Egy direkt megrontott `data/saints.json` (hiányzó `status`) világos hibaüzenettel és nemnulla exit code-dal bukik, majd vissza lett állítva.
- [x] A 17. szakasz listája végigfuttatva — lásd lent, eredmények dokumentálva
- [x] Minden `TODO(owner)` összegyűjtve a záró üzenetbe — lásd lent

**17. szakasz elfogadási lista — eredmények:**
- Build Pillow-val/nélkül, hibás adatfájl: OK (fent).
- Méretek (864×1152, nincs figyelmeztetés) + kicsinyített másolat figyelmeztetése: ellenőrizve M1-ben.
- Oldalak léteznek (/, 2 kollekció, 3 szent, 404, sitemap, robots): OK.
- Kollekció-összegzések (3/3 byzantine, 1/3 cartoon) és hiányzó kártyák Add gombbal: OK, M2/M4-ben ellenőrizve.
- Szent oldalak szekciói, "Prompt used", "More in this collection": OK, `test_pages.py` fedi.
- Kollekció oldalon nincs `<dialog>`, a hivatkozás `#dlg-cartoon`-ra mutat: OK, M2-ben kézzel ellenőrizve.
- Teréz/cartoon Add dialógus tartalma, Batthyány/cartoon prompt-dialógus (nincs 3. lépés, nincs önhivatkozás): OK, M2-ben kézzel ellenőrizve `test_templates.py`+manuális grep-pel.
- Submit link formátuma, 6000 karakteres korlát, hossz-teszt: OK, `test_pages.py`.
- Title/description/canonical/OG/Twitter, JSON-LD, alt/width/height, social képek, sitemap/robots/llms.txt, 9.9 kulcsszavak: OK, M4/M5-ben részletesen ellenőrizve.
- Social képek n=0 és n>4 fixtúrával: OK, `test_socialimage.py` + vizuális ellenőrzés.
- **Nem ellenőrzött, mert nincs hozzá eszköz ebben a környezetben:** böngésző konzol hibák, tényleges Escape/backdrop-kattintás/copy gomb JS-viselkedés valódi böngészőben, 360px nézet vízszintes görgetés, Lighthouse-mérés. Ezeket kódszinten (sablon, `assets/app.js`, CSS média-lekérdezések) ellenőriztem és a specifikációnak megfelelnek, de interaktív böngészős tesztet (Playwright) nem tudtam futtatni.

**Összegyűjtött `TODO(owner)` lista:**
1. `model.api_id` (Nano Banana 3 API azonosítója) — amíg nincs meg, a generátor "no collection has an API model id" üzenettel tisztán leáll.
2. Google Search Console ellenőrző token és sitemap beküldés (opcionális).
3. A `ccsaints` repó név és "CCSaints" megjelenítendő név megerősítése.
4. `source` URL a 3 induló szenthez (nem lett kitalálva, hiányzik mindhárom esetben, ahogy a terv előírja).
5. `assets/social-default.png`: jelenleg a build generálja egy sima krémszínű placeholder kártyát; cserélhető egy tervezett képre.
6. Valódi `GEMINI_API_KEY` és `RUN_LIVE=1` smoke teszt — külön lépés, nem ebben a menetben.
7. `actionlint` nincs telepítve ezen a gépen — a workflow YAML-ok csak kézi/szerkezeti ellenőrzésen estek át.
8. Böngészős (Playwright) és Lighthouse ellenőrzés nem történt meg (nincs telepítve); kódszinten minden megfelel a specifikációnak.

**Állapot: kész · 2026-12-10** (a fenti nyolc pont kivételével, amik explicit módon a tulajdonosnál/jövőbeli menetben maradnak).

## Nyitott kérdések

- A `model.api_id` (Nano Banana 3 API azonosítója) még nem ismert — amíg nincs meg, a
  generátor `null`-lal "csak kézi" módban marad. Ezt a tulajdonos adja meg később.
- A valódi `GEMINI_API_KEY` és a `RUN_LIVE=1` smoke teszt futtatása külön lépés lesz.
- `actionlint` nincs telepítve ezen a gépen, ezért a workflow YAML-ok szintaktikai ellenőrzése
  csak kézi/szerkezeti volt, nem `actionlint`-tel validált.

## Teendők a felhasználónál

- Lighthouse-mérés és Playwright-alapú böngésző-ellenőrzés futtatása, ha ezeket az eszközöket
  telepíteni kell — jelzem a záráskor, ha emiatt egy 17. szakaszbeli pontot csak részlegesen
  tudtam ellenőrizni.
- A `model.api_id`, a Google Search Console token, a `source` URL-ek szenteknél, és a repó
  GitHub-beállításai (16. szakasz) — ezek a 18. szakasz szerint is a tulajdonosnál maradnak.
