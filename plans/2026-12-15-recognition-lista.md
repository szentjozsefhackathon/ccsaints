# A recognition mező listává alakítása és közös fordítási szótár

> Állapot: kész · 2026-12-15

## Cél
A `recognition` ne nyelvenként eltérő szabad szöveg legyen, hanem a `saints.json`-ban
egy rövid angol kifejezésekből álló **lista**. A kifejezések fordítása egy közös
szótárban él (`data/i18n/attributes.<nyelv>.json`), így ugyanaz a kifejezés
(pl. „rosary”) mindenhol egyformán fordul. A végén igaz: mind a 60 meglévő
recognition lista, mindegyik kifejezésnek van magyar fordítása, a fordítási
áttekintő (oldal + `i18n_report.py`) mutatja, hány kifejezés van lefordítva.

## Döntések
- **Adatmodell:** `"recognition": ["sunflower", "white choir mantle", ...]`, 2–5 elem,
  rövid angol főnévi kifejezés. Csak azonosító jegy kerül bele, helyviszony nélkül
  (nem „rosary in her hands”, hanem „rosary”). Opcionális marad: hiánya sehol nem hiba.
- **Szótár:** objektum (`{"attributes": {"rosary": "rózsafüzér"}}`), nem tömb — a keresés az
  angol kifejezés alapján megy, az objektum kulcsai eleve egyediek. Egy fájl nyelvenként.
- **Hiányzó fordítás:** az angol kifejezés dőlten (`<em lang="en">`), mint a név esetén.
  Az „EN” jelvény a recognitionről leesik (kifejezésenként dőlt jelzi a hiányt).
- A `recognition` **kikerül** a `saints.<nyelv>.json` fordítható mezői közül.
- **Felesleges kulcs** a szótárban (egyik szent recognitionjében sincs) → csak figyelmeztetés
  (build, teszt, `i18n_report.py`), sosem hiba. (Eredetileg hiba volt, módosítva kérésre.)
- **Lefedettség:** egyedi kifejezések száma és lefordítottak száma nyelvenként; a hiányzók listája.
- **Egyszerűsítés:** a recognition-t a build továbbra sem követeli meg. Új recognitiont
  most nem írunk, csak a meglévő 60-at alakítjuk át.
- **Fordító űrlap:** a recognition szabadszöveg mező helyett „angol = fordítás” sorok
  (`terms` mező); `add_translation.py` ezekből írja a szótárat.
- **Egyszeri migráció** scratchpad-szkripttel (nem kerül a repóba): 60 szent átírása,
  a magyar szótár létrehozása, `recognition` törlése a `saints.hu.json`-ból.

## Checklist
- [x] Migráció: `saints.json` 60 recognition listává alakítva → a szkript ellenőrizte (2–5 elem, nincs ismétlés), `test_recognition_is_a_short_list_of_distinct_terms` zöld
- [x] `data/i18n/attributes.hu.json` létrejött, 178 kifejezés → `i18n_report`: 178/178
- [x] `saints.hu.json`-ból kikerült a `recognition` → `test_saint_translation_files_no_longer_carry_recognition` zöld
- [x] `i18n.py`: `TRANSLATABLE_SAINT_FIELDS` módosítás, szótár betöltés, validáció, `coverage` kifejezés-számok
- [x] `pages.py`: recognition lokalizált lista (`text`, `fallback`), SAINT_FIELDS leírás frissítve
- [x] `saint.html`: kifejezések felsorolása, hiányzó fordítás dőlttel (új CSS nem kellett)
- [x] `sitedata.validate`: recognition ha van, nem üres szövegek listája
- [x] `add_saint.py`: lista a JSON-ban és az interaktív módban; szigorú hibák
- [x] AI prompt (`suggest.ai_prompt`) és mezőleírások (`field.recognition.*`) en+hu frissítve
- [x] `add_translation.py` + `translate-saint.yml`: `terms` mező
- [x] Fordítási oldal + `i18n_report.py`: kifejezés-lefedettség, hiányzó kifejezések
- [x] Tesztek: i18n (szótár, validáció, lefedettség), sablon (lista, dőlt fallback), add_saint (lista), add_translation (terms)
- [x] README, PROJECT_PLAN 8.10 frissítve
- [x] `run_tests.py` zöld (195 teszt), `run_build.py` 0 figyelmeztetéssel, `i18n_report.py` en 178/178, hu 178/178

## Nyitott kérdések
- Nincs. (A szótár jövőbeni kiterjesztése a `features.attributes` elemeire külön döntés.)

## Teendők a felhasználónál
- A magyar kifejezések fordítását érdemes átolvasni (kb. 180 rövid kifejezés).
