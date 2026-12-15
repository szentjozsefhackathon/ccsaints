# Teljes internacionalizáció (i18n): többnyelvű felület és szent-adatok

> Állapot: folyamatban · 2026-12-15

## Cél

Ma a site minden szövege angol, és a szöveg három különböző helyen él:
template-ekbe írva (`base.html` nav, `home.html` intro, `saint.html`
"Saint-specific details"…), Python-konstansokban (`seo.py` cím/leírás minták,
`pages.py` `SITE_NAME`, `LICENSE_SENTENCE`, `SAINT_FIELDS`, `status_label`), és
adatban (`saints.json`, `collections.json`).

Kész állapot: a site N nyelven épül (induláskor `en` + `hu`), minden oldalnak
van nyelvi változata és működő nyelvváltója; a szentek neve, korszak/szerep
leírása, info-linkje és egy új, **ember számára szóló felismerési leírása**
nyelvenként megadható; a saját nyelvű/korabeli név minden nyelvi változaton
zárójelben megjelenik, ha van; hiányzó fordítás esetén az oldal nem törik,
hanem angolra esik vissza, láthatóan jelölve; a fordítási JSON-ok
automatikusan tesztelve vannak, hogy egy elrontott fájl ne törhesse el a
buildet; és egy generált lefedettségi oldal megmutatja, melyik nyelven mi
hiányzik.

## Döntések

- **Az angol marad a gyökérben, az új nyelvek prefixet kapnak** (`/`,
  `/hu/saints/...`). Alternatíva a szimmetrikus `/en/...` lett volna, de az
  minden meglévő, már indexelt és megosztott URL-t törne (71 szent × 4
  kollekció + sitemap). A "default nyelv prefix nélkül" speciális eset egyetlen
  helyre, a `pages.url()` függvénybe van zárva. **Ez a kanonikus/default nyelv
  véglegesen angol** — nem állítható át, nincs hozzá konfig; ha valaha mégis
  kellene váltani, az külön terv, nem ennek a munkának a része.
- **Nincs nyelv-preferencia mentés** (se cookie, se `localStorage`, se
  `navigator.language`-alapú automatikus átirányítás). A nyelvváltás kizárólag
  linkkattintással történik, a kiválasztott nyelv pedig az URL-ben van kódolva
  — ez az egyetlen "állapot". Ennek köszönhetően nem kell cookie-consent
  bannert sem bevezetni.
- **A `data/saints.json` marad a kánoni forrás**, a fordítások külön fájlban
  élnek: `data/i18n/saints.{lang}.json`. A fordításfájl **dict**, szent-id-re
  kulcsolva (nem lista), mert a hiányzó fordítás így természetes (nincs kulcs),
  nem kell benne sorrendet tartani, és a diff kicsi marad.
- **A fordítás nem duplikálja a prompt-adatot.** A `features` (age_and_build,
  hair, facial_hair, expression, vestments, attributes) **angol marad minden
  nyelven**, mert az a Gemini-prompt nyersanyaga, és a prompt nyelve
  szándékosan egységes. Helyette a szent-oldalon a prompt-doboz kap egy "ez a
  kép-prompt, ezért angol" megjegyzést, az emberi olvasónak pedig az új
  `recognition` mező szól.
- **Új mező a szent törzsadatában: `recognition`** — rövid, vesszős felsorolás,
  amiből egy képen felismerhető ("nagy szakáll, kármelita reverenda, bilincs a
  kezében"). Az angol változata a `data/saints.json`-ba kerül (a
  `SAINT_KEY_ORDER`-be, az `era_and_role` után), a fordítások felülírják. Így a
  fallback egyetlen szabály: *fordítás, ha van, különben a kánoni angol mező* —
  nincs külön "en fordításfájl". **A mező opcionális**: induláskor a meglévő
  `features`-ből generálom AI-val mind a 71 szenthez (átnézésre), de a kód és a
  sablon sosem feltételezi a létezését — egy `recognition` nélküli szentnél a
  teljes szakasz egyszerűen hiányzik a lapról, nincs hibaüzenet, nincs üres
  doboz. Ez azért fontos, mert egy jövőbeli, kézzel felvett szentnél könnyen
  kimaradhat, és ez nem lehet build-hiba.
- **Fordítható szentmezők:** `name`, `era_and_role`, `source`, `recognition`.
  A `source` azért, mert nyelvenként más a jó hivatkozás (magyar szentnél a
  magyar szócikk többet ér, mint az angol).
- **Új, nem fordítható mező: `native_name`** — a szent saját nyelvén/korában
  használt neve (pl. egy olasz szentnél az olasz forma, vagy — mint már most
  is, csak eddig a `name` mezőbe beégetve — a magyar szenteknél a magyaros
  névsorrend: "László Elek" a "Saint László Elek, SJ"-hez). **Egyetlen,
  nyelvfüggetlen mező**, nem fordítás: minden nyelvi oldalon ugyanaz, és ahol a
  név megjelenik (szent-oldal `<h1>`, kártyák a főoldalon/kollekción,
  JSON-LD `Person.alternateName`), ott — ha van — zárójelben követi a
  lokalizált nevet. Ha nincs megadva, egyszerűen nincs zárójel, semmilyen
  nyelven. Migrációként a két már most beégetett eset (`laszlo-elek-sj`,
  `judit-buza`) kikerül a `name` mezőből a sajátjába.
- **A `collections.json`-ból a `title`, `short_title`, `description` fordítható**
  (felületi szöveg), az `opening`, `proportions`, `style_prompt`, `negative`
  **nem** (prompt).
- **Minden oldal minden nyelven létrejön**, akkor is, ha az adott szentnek nincs
  fordítása — a kép ugyanaz, a galéria értéke megmarad, a nyelvváltó és a
  sitemap pedig nem törik. A lefordítatlan mező `lang="en"` attribútumot kap a
  HTML-ben (a11y + Google), és halvány "EN" jelzést a felületen.
- **A nyelvváltó tiszta linklista, JS nélkül**, és mindig az *aktuális oldal*
  megfelelőjére mutat (nem a főoldalra). Ehhez minden oldal kontextusa kap egy
  `alternates` listát, amit a `hreflang` is újrahasznál.
- **A lefedettségi áttekintés a site része** (`/translations/`), nem külön
  GitHub-infra: a build amúgy is végigmegy az adaton, így nulla extra
  költséggel generálható, linkelhető és megosztható. Ráadásként ugyanazt a
  számsort a CI is kiírja a job summary-be, hogy PR-ben is látszódjon.
- **A `recognition` és a fordítások hiánya nem build-hiba, csak figyelmeztetés** —
  különben egyetlen új szent felvétele azonnal piros buildet adna minden
  nyelven.
- **Az `og:image` is nyelvenként készül** mindenhol, ahol szöveget ír rá a
  `socialimage.py` (főoldal, contribute, minden kollekció, minden szent — a
  cím és a második sor lokalizált szövege). A `generate_social_images()`
  cache-kulcsa nyelvet is kap (`f"{key}:{lang}"`), tehát az `og/` alatti
  kimenet nyelvenként külön fájl lesz. Ez **nem** érinti az `images/` alatti
  szent-portrékat: azok a tényleges renderek, azonosak minden nyelven, egyetlen
  példányban maradnak — csak a megosztáskor használt, szöveggel ellátott
  OG-kép duplikálódik nyelvenként.
- **A fordítási JSON-ok (`data/i18n/*.json`) saját tesztet kapnak**, ugyanúgy,
  ahogy a `saints.json`-nak már van kanonikus-formázás tesztje
  (`tests/test_add_saint.py`): érvényes JSON-e, csak ismert szent-id/UI-kulcs
  szerepel-e benne (elgépelés = build-hiba, lásd lejjebb), és a megengedett
  mezőkön kívül nincs más kulcs. Ez explicit checklist-pont minden fázisban,
  nem csak következmény.

## Checklist

### 1. fázis — i18n-infrastruktúra

- [ ] `data/i18n/` könyvtár és a nyelvregiszter: `data/i18n/languages.json`
      (`code`, `name` saját nyelven, `og_locale`, `default: true` az `en`-nél).
      → kész, ha: `python3 -c "...sitedata.load_languages('data')"` visszaadja a
      két nyelvet, és az `en` a default.
- [ ] `tools/i18n.py` (új modul): fordítások betöltése, `Translator` osztály
      `t(key)` felülettel a UI-szövegekhez és `saint_field(saint, field)`
      felülettel az adathoz, fallbackkel és `is_fallback` jelzéssel.
      → kész, ha: hiányzó kulcsra az angolt adja vissza és `is_fallback=True`-t
      jelez, meglévőre a fordítást; `tests/test_i18n.py` zöld.
- [ ] **Teszt: minden `data/i18n/*.json` érvényes és "szép".** Egy tesztfüggvény
      minden ilyen fájlra lefuttatja: (1) érvényes JSON, (2) `saints.*.json`
      esetén minden kulcs létező szent-id a valódi `saints.json`-ban, (3)
      `ui.*.json` esetén minden kulcs szerepel az `ui.en.json`-ban is (nincs
      "árva", elgépelt fordítási kulcs), (4) a fájl a kanonikus író
      (`write_i18n_json`, 2 szóköz indent, egy záró sor) formátumában van —
      ugyanaz a bájt-azonossági minta, mint a `saints.json`-nál.
      → kész, ha: egy szándékosan elrontott (ismeretlen id-s vagy rossz
      formátumú) fixture-fájlra a teszt bukik, a jelenlegi `data/i18n/*`
      tartalomra pedig zöld.
- [ ] `tools/pages.py`: `url()` és `absurl()` nyelvtudatos lesz (`lang=None`
      → default, prefix nélkül; egyébként `/{lang}/` prefix). A `Site` kap egy
      `lang` dimenziót, vagy nyelvenként épül egy-egy nézet.
      → kész, ha: `url("saints/x/", lang="hu") == "/ccsaints/hu/saints/x/"` és
      `url("saints/x/") == "/ccsaints/saints/x/"`; a meglévő
      `tests/test_pages.py` változatlanul zöld.
- [ ] `tools/build.py`: a lap-generáló ciklus nyelvenként fut, a kimenet a
      default nyelven a mai helyre, a többin `_site/{lang}/...` alá kerül.
      A képek és assetek **nem** duplikálódnak (az OG-képek igen, lásd
      4. fázis).
      → kész, ha: `python3 tools/build.py` után létezik `_site/index.html` és
      `_site/hu/index.html`, és az `_site/images/` csak egyszer szerepel.

### 2. fázis — felület-szövegek kiemelése

- [ ] Minden fix angol felületi szöveg kigyűjtve `data/i18n/ui.en.json`-ba
      (kulcs: `nav.contribute`, `home.h1`, `saint.details_heading`, …).
      Érintett fájlok: `templates/base.html`, `home.html`, `collection.html`,
      `saint.html`, `contribute.html`, `404.html`, és a `partials/` 12 fájlja.
      → kész, ha: `grep` a template-ekben nem talál több angol mondatot
      (csak `{{ t(...) }}` hívásokat), és a build kimenete bájtra azonos a
      mostanival a default nyelven.
- [ ] `tools/seo.py` címek/leírások sablonosítva: a `HOME_TITLE`,
      `HOME_DESCRIPTION`, `CONTRIBUTE_*`, `NOT_FOUND_*` és a
      `collection_description()` / `saint_description()` minták az `ui.{lang}.json`-ból
      jönnek, formázó paraméterekkel.
      → kész, ha: `tests/test_seo.py` zöld, és a default nyelvű kimenet
      változatlan.
- [ ] A 60/160 karakteres cím/leírás-korlát **nyelvenként** ellenőrizve a
      buildben (a magyar szöveg hosszabb!).
      → kész, ha: egy szándékosan túl hosszú `hu` cím hibával állítja meg a
      buildet, és a hibaüzenet megmondja a nyelvet is.
- [ ] `pages.SAINT_FIELDS` (label/example/rule) és `status_label()` fordítható.
      → kész, ha: a contribute-oldal magyarul is helyes mezőtáblát mutat, és a
      `tests/test_forms.py` (issue-form ↔ mezőlista egyezés) zöld marad.

### 3. fázis — szent-adatok fordítási rétege

- [ ] `recognition` **opcionális** mező bevezetése: `sitedata.SAINT_KEY_ORDER`
      bővítés (csak ha jelen van — `canonical_saint()` nem ír ki üres
      kulcsot), `add_saint.py` (interaktív + `--from-issue`,
      `propose-saint.yml` issue-formban nem kötelező mező), `check_pr.py`
      validáció nem követeli meg.
      → kész, ha: `tests/test_add_saint.py` zöld, és egy `recognition` NÉLKÜL
      felvett új szent is hibátlanul végigmegy (ez a fő eset, nem a kivétel).
- [x] **Próbakör (2026-12-15):** szándékosan nem mind a 71 szent egyszerre,
      hogy a lefedettségi állapot már most, infrastruktúra nélkül is látható
      legyen a nyers adaton: az első 60 szent (fájlsorrendben) kapott angol
      `recognition`-t, a maradék 11 szándékosan nem; ebből az első 30 kapott
      magyar `name` + `recognition` fordítást is (`data/i18n/saints.hu.json`,
      egyelőre csak ez a két mező, `era_and_role` és `source` még nem — a
      `source` kihagyva, mert nem gyártok ki/találok ki linket ellenőrzés
      nélkül). Így most három réteg van egymás mellett: nincs `recognition`
      (11 szent) / van angol, nincs magyar (30 szent) / van angol és magyar is
      (30 szent).
- [ ] A maradék 11 szenthez is angol `recognition`, és a 31-60. szenthez is
      magyar `name`+`recognition` — amikor a próbakör eredménye jónak
      bizonyult.
      → kész, ha: mind a 71 szentnek van `recognition`-je, és mind az 60
      angol-recognition-es szentnek van magyar fordítása is; a felhasználó
      mindet átnézte.
- [ ] A magyar fordítás kiegészítve `era_and_role`-lal és (ahol van hiteles,
      ellenőrzött link) `source`-szal a 30 (majd 60) szentre.
      → kész, ha: a `data/i18n/saints.hu.json` minden bejegyzésében ott a
      négy fordítható mező, és minden `source` egy valóban létező,
      felhasználó által jóváhagyott URL.
- [ ] `native_name` mező bevezetése: `sitedata.SAINT_KEY_ORDER` bővítés
      (opcionális, a `name` után), `add_saint.py`, `propose-saint.yml`. A két
      meglévő beégetett eset (`laszlo-elek-sj`, `judit-buza`) migrálva: a
      zárójeles rész kikerül a `name`-ből a `native_name`-be.
      → kész, ha: a két érintett szent `name`-je már nem tartalmaz zárójelet,
      és a `native_name` mezőjük a korábbi zárójeles szöveg.
- [ ] `data/i18n/saints.hu.json` sémája és betöltése + validáció: ismeretlen
      szent-id a fordításfájlban **hiba** (elgépelés elleni védelem), hiányzó
      fordítás csak figyelmeztetés.
      → kész, ha: egy kitalált id-vel a build hibát ad, 10 lefordított szenttel
      pedig figyelmeztetéssel lefut.
- [ ] `templates/saint.html`: a `recognition` megjelenik a lap tetején (emberi
      leírás, ha van — ha nincs, a szakasz egyszerűen hiányzik), a `features`
      doboz pedig "a kép-prompt nyersanyaga, ezért angol" megjegyzést kap. A
      `<h1>` és minden kártya a lokalizált `name`-et mutatja, utána — ha van
      `native_name` — zárójelben azt.
      → kész, ha: a magyar szent-oldalon a felismerési leírás magyarul, a
      prompt-doboz angolul jelenik meg; egy `native_name`-es szentnél a
      zárójeles forma minden nyelven ugyanaz; egy `recognition` nélküli
      szentnél nincs üres doboz.
- [ ] A lefordítatlan mezők `lang="en"` attribútumot és "EN" jelzést kapnak.
      → kész, ha: egy csak részben fordított szent magyar oldalán a
      lefordítatlan mezőn ott az attribútum, a lefordítotton nincs.

### 4. fázis — nyelvváltó, hreflang, sitemap

- [ ] Nyelvváltó partial (`partials/_lang_switcher.html`) a headerben, az
      aktuális oldal megfelelőire mutatva.
      → kész, ha: a `/hu/saints/x/` oldalon a váltó a `/saints/x/`-re mutat (nem
      a főoldalra), és fordítva.
- [ ] `page.alternates` + `hreflang` + `x-default` a `_head.html`-ben, és
      dinamikus `<html lang>` és `og:locale`.
      → kész, ha: minden nyelvi változat kölcsönösen hivatkozza a másikat, és
      a `<html lang="hu">` helyes a magyar oldalakon.
- [ ] `sitemap.xml`: minden nyelvi URL szerepel, `xhtml:link` alternate
      bejegyzésekkel.
      → kész, ha: a sitemap `loc` száma = oldalszám × nyelvszám, és egy
      XML-validátor hibátlannak látja.
- [ ] `tools/build.py` `generate_social_images()` / `tools/socialimage.py`:
      a főoldal, a contribute, minden kollekció és minden szent OG-képe
      nyelvenként külön készül (lokalizált cím + második sor), de a forrásul
      szolgáló szent-portrék (`images/`) változatlanul egy példányban
      maradnak — csak a rájuk épülő, szöveggel ellátott OG-kép (`og/`)
      duplikálódik. A cache (`.hashes.json`) kulcsa nyelvet is tartalmaz.
      → kész, ha: `_site/og/hu/home.jpg` és `_site/og/home.jpg` is létrejön,
      különböző felirattal, de `_site/images/` fájlszáma nem nő a nyelvek
      számával.

### 5. fázis — lefedettségi áttekintés

- [ ] `tools/i18n_report.py`: nyelv × szent × mező mátrix, összesítéssel
      (hány %-a kész nyelvenként, melyik mező hiányzik a legtöbbször).
      → kész, ha: `python3 tools/i18n_report.py` futtatható és a számai
      egyeznek az adattal (kézzel ellenőrizve 2-3 szenten).
- [ ] `/translations/` oldal a buildben, nyelvenkénti haladással és a hiányzó
      szentek listájával, közvetlen linkkel a fordítás beküldéséhez.
      → kész, ha: az oldal létrejön, és a hiányok száma egyezik a
      `i18n_report.py` kimenetével.
- [ ] CI: a `tests.yml` (vagy `pages.yml`) kiírja a riport összefoglalóját a
      GitHub job summary-be.
      → kész, ha: egy lefutott Action összefoglalójában látszik a
      nyelvenkénti százalék.

### 6. fázis — magyar tartalom

- [ ] A 71 szent magyar fordítása (`name`, `era_and_role`, `source`,
      `recognition`) — adagolva, nem egy ülésben; a magyar szenteknél magyar
      forráslink.
      → kész, ha: a `/translations/` oldal `hu` sora 100%.
- [ ] A négy kollekció magyar címe/leírása.
      → kész, ha: a magyar kollekció-oldalak címe és leírása magyar.

### 7. fázis — külső fordítás-beküldés (opcionális, későbbre)

- [ ] `.github/ISSUE_TEMPLATE/translate-saint.yml` + `tools/add_translation.py`
      a meglévő `propose-saint.yml` / `add_saint.py` mintájára.
      → kész, ha: egy kitöltött issue-ból a tool hibátlan fordítás-bejegyzést ír.

## Nyitott kérdések

- **Legyen-e `/en/` → `/` átirányítás?** Statikus Pages-en csak meta-refresh
  vagy 404-trükk megy; a canonical + hreflang elvileg elég nélküle is. (A
  nyelv-preferencia mentése eldőlt: nincs — lásd Döntések.)

Lezárt kérdések (a döntés a Döntések közt van rögzítve):
- ~~Mely nyelvek?~~ → `en` + `hu` induláskor, a rendszer marad N-nyelvű.
- ~~A `recognition` szövegét ki írja?~~ → AI generálja a `features`-ből,
  felhasználói átnézéssel.
- ~~Nyelv-preferencia mentése?~~ → nincs, tisztán URL/link-alapú, cookie
  nélkül.

## Teendők a felhasználónál

- A 71 AI-generált `recognition` szöveg átnézése (3. fázis).
- A magyar fordítás tartalmi ellenőrzése (a szentek magyar neve, a
  `native_name` helyessége és a magyar forráslinkek hitelessége egyházi
  szempontból — ezt nem tudom ellenőrizni).
- Döntés a nyitott `/en/` átirányítás kérdésről, amikor odáig érünk.
