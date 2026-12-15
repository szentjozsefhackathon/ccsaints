# Teljes internacionalizáció (i18n): többnyelvű felület és szent-adatok

> Állapot: folyamatban · 2026-12-15 (utolsó frissítés: commit `052ef60` után, social-default és dőlt névfallback-kel kiegészítve)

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
- **Hiányzó névfordítás dőlttel** (2026-12-15): ha a szent `name`-je nincs
  lefordítva, a neve dőlt (`<em lang="en">`) minden helyen, ahol név jelenik
  meg (szent-oldal `<h1>`, kártyák, kép alt). Egy közös makró
  (`partials/_name.html`) adja, így a jelölés egy helyen él.
- **Generikus OG-kép** (`assets/social-default.png`): a forrás-assetek között,
  nem a buildben generálva, mert a build csak placeholdert tudna készíteni, és
  a kész kép verziókövethető.

## Checklist

### 1. fázis — i18n-infrastruktúra

- [x] `data/i18n/` könyvtár és a nyelvregiszter: `data/i18n/languages.json`
      (`code`, `name` saját nyelven, `og_locale`, `default: true` az `en`-nél).
      → kész: `i18n.load_languages()` a két nyelvet adja, `en` a default.
- [~] `tools/i18n.py` (új modul): fordítások betöltése, `Translator` osztály
      `t(key)` felülettel, fallbackkel és `is_fallback` jelzéssel.
      — Kihagyva: a külön `saint_field(saint, field)` felület; helyette
      `localize_fields()` kezeli a szent-mezőket. A fallback és `t()` működik,
      `tests/test_i18n.py` zöld.
- [x] **Teszt: minden `data/i18n/*.json` érvényes és "szép".** (`tests/test_i18n.py`:
      érvényes JSON, ismeretlen szent-id / UI-kulcs hiba, kanonikus bájt-formátum,
      rossz fixture-ök bukása; a jelenlegi adatra zöld.)
- [x] `tools/pages.py`: `url()` és `absurl()` nyelvtudatos (default prefix nélkül,
      egyébként `/{lang}/`).
- [x] `tools/build.py`: a lap-generáló ciklus nyelvenként fut; `_site/index.html`
      és `_site/hu/index.html` létrejön, `images/` egyszer másolódik.

### 2. fázis — felület-szövegek kiemelése

- [~] Minden fix angol felületi szöveg kigyűjtve `data/i18n/ui.en.json`-ba.
      — A 172 kulcs kész, a sablonok `t(...)`-t használnak. Kihagyva: a
      "grep nem talál angol mondatot" és a "default kimenet bájtra azonos"
      ellenőrzés nem futott le, mert az eredeti kimenetet nem mentettem el.
- [x] `tools/seo.py` címek/leírások sablonosítva, `ui.{lang}.json`-ból, formázó
      paraméterekkel. `tests/test_seo.py` zöld.
- [x] A 60/160 karakteres cím/leírás-korlát nyelvenként ellenőrizve a buildben
      (a hibaüzenet tartalmazza a nyelvet; a build ezt már ki is fogta, és
      rövidítésre került sor).
- [x] `pages.SAINT_FIELDS` label/rule fordítható (`field.<id>.label`,
      `field.<id>.rule`); a `tests/test_forms.py` zöld.

### 3. fázis — szent-adatok fordítási rétege

- [x] `recognition` **opcionális** mező bevezetése: `SAINT_KEY_ORDER`, `add_saint.py`
      (interaktív + `--from-issue`), `propose-saint.yml`. Recognition nélküli
      felvétel hibátlanul végigmegy (`test_optional_fields_are_omitted_when_empty`).
- [x] **Próbakör (2026-12-15):** az első 60 szent kapott angol `recognition`-t,
      a maradék 11 nem; az első 30 magyar szent `name` + `recognition` +
      `era_and_role` fordítást kapott (`data/i18n/saints.hu.json`, `source` nélkül).
- [~] A maradék 11 szenthez is angol `recognition`, és a 31-60. szenthez is
      magyar `name`+`recognition`. — A 11 angol `recognition` szándékosan
      kimaradt: a felhasználó kérte, hogy ne töltsük ki a hiányzókat (a mező
      opcionális). A magyar 31–71. nincs lefordítva: a felhasználó a 30-as
      próbakört kérte, hogy lássuk a hibákat.
- [~] A magyar fordítás kiegészítve `era_and_role`-lal és `source`-szal.
      — `era_and_role` kész a 30 szentre. A `source` kihagyva: nem találtam ki
      linket ellenőrzés nélkül, és a felhasználó sem adott jóváhagyott URL-t.
- [~] `native_name` mező bevezetése. — A mező támogatott (`pages.display_name`,
      `add_saint.py`, `propose-saint.yml`). Migráció nem volt szükséges:
      `laszlo-elek-sj` és `judit-buza` nincs az adatban, és jelenleg egyik
      szentnél sincs `native_name`.
- [x] `data/i18n/saints.hu.json` sémája, betöltése és validációja: ismeretlen
      szent-id hiba, hiányzó fordítás figyelmeztetés.
- [x] `templates/saint.html`: a `recognition` a lap tetején; prompt-doboz angol
      megjegyzéssel; a név lokalizált, zárójeles `native_name` nélkül nincs üres doboz.
- [x] A lefordítatlan mezők `lang="en"` attribútumot és "EN" jelzést kapnak
      (`test_untranslated_saint_falls_back_to_english`).

### 4. fázis — nyelvváltó, hreflang, sitemap

- [x] Nyelvváltó (`partials/_lang_switcher.html`) a headerben, az aktuális oldal
      megfelelőire mutatva.
- [x] `page.alternates` + `hreflang` + `x-default` a `_head.html`-ben, dinamikus
      `<html lang>` és `og:locale`.
- [~] `sitemap.xml`: minden nyelvi URL és `xhtml:link` alternate bejegyzés.
      — Kihagyva: az XML-validátor futtatása nem történt meg.
- [x] OG-képek nyelvenként (`og/` vs `og/{lang}/`), a cache kulcsa nyelvet tartalmaz;
      az `images/` egyszer marad. (A build lefut; a fájlok létrejöttét nem
      ellenőriztem külön.)

### 5. fázis — lefedettségi áttekintés

- [x] `tools/i18n_report.py`: nyelvenkénti mátrix (UI, szent-mezők, gyűjtemények).
      Helyben lefuttatva: en 71/71, hu 30/71 teljesen lefordított szent.
- [x] `/translations/` oldal a buildben, nyelvenkénti haladással és a hiányzó
      szentek listájával, a fordítás-beküldő űrlap linkjével.
- [x] CI: a `tests.yml` a `tools/i18n_report.py` kimenetét a job summary-be írja.
      — Helyben ellenőrizve; a GitHub Actions-ben még nem futott.

### 6. fázis — magyar tartalom

- [x] A 71 szent magyar fordítása (`name`, `era_and_role`, `recognition`) — kész:
      71/71 név és származás; a `recognition` ott van, ahol az angolban is (60/71).
      A `source` továbbra sincs lefordítva (nincs ellenőrzött magyar link). Nem
      nyelvész ellenőrizte.
- [x] A négy kollekció magyar címe és leírása (`data/i18n/collections.hu.json`).

### 7. fázis — külső fordítás-beküldés

- [x] `.github/ISSUE_TEMPLATE/translate-saint.yml` + `tools/add_translation.py`
      a `propose-saint.yml` / `add_saint.py` mintájára. Teszt: `TestAddTranslation`.
      — Valódi GitHub issue-ból még nem próbáltuk ki.

### Kiegészítések (2026-12-15)

- [x] Generikus OG-kép: `assets/social-default.png` (1200×630), a placeholder-figyelmeztetés megszűnt.
- [x] Hiányzó névfordítás dőlttel: `templates/partials/_name.html` makró, a
      szent-oldal `<h1>`-je és a kártyák ezt használják; teszt:
      `test_untranslated_name_is_marked_and_translated_name_is_not`.

- [x] Magyar zárójeles nevek kivétele az angol `name` mezőből (21 szent, pl.
      „Blessed Maurice Csák” a korábbi „(Boldog Csák Móric)” helyett). A magyar
      nevek a `saints.hu.json`-ban vannak. Döntés: **nincs `native_name`
      mező**, a magyar név a fordítás dolga. Ugyanitt a három venerable
      (Áron Márton, István Kaszap, Sándor Bálint) nevéből hiányzott a státuszszó,
      ezt is pótoltuk.

## Nyitott kérdések

- **Legyen-e `/en/` → `/` átirányítás?** Statikus Pages-en csak meta-refresh
  vagy 404-trükk megy; a canonical + hreflang elvileg elég nélküle is. (A
  nyelv-preferencia mentése eldőlt: nincs — lásd Döntések.)
- **A `data/2027_szentek_draft.json`** a 2027-es igenaptárba kerülő szentek
  tervezete; egyszer összekötjük őket a `saints.json`-nal. Addig nem nyúlunk hozzá.

Lezárt kérdések (a döntés a Döntések közt van rögzítve):
- ~~Mely nyelvek?~~ → `en` + `hu` induláskor, a rendszer marad N-nyelvű.
- ~~A `recognition` szövegét ki írja?~~ → AI generálja a `features`-ből,
  felhasználói átnézéssel.
- ~~Nyelv-preferencia mentése?~~ → nincs, tisztán URL/link-alapú, cookie
  nélkül.
- ~~Hiányzó `social-default.png`?~~ → legyártva, a forrás-assetek között.

## Teendők a felhasználónál

- A 71 AI-generált `recognition` szöveg és a magyar fordítás átnézése (a
  fordítás megvan, de nyelvész nem ellenőrizte).
- A magyar fordítás tartalmi ellenőrzése (a szentek magyar neve, a
  `native_name` helyessége és a magyar forráslinkek hitelessége egyházi
  szempontból — ezt nem tudom ellenőrizni).
- Döntés a nyitott `/en/` átirányítás kérdésről, amikor odáig érünk.
