# "renders" mező eltávolítása a saints.json-ból

> Állapot: kész · 2026-12-10

## Cél
A `data/saints.json`-ban ma minden szenthez egy `renders` dict tartozik
(`{"byzantine": {"file": "id.png", "prompt": null}, ...}`), de a `file` érték
mindig `{id}.png` (ezt a validáció már ma is kikényszeríti), a `prompt`
override pedig minden bejegyzésnél `null` — tehát a mező gyakorlatilag
csak redundáns könyvelés. Kész állapot: a `renders` mező teljesen eltűnik a
JSON-ból; hogy egy szentnek van-e képe egy adott collection-ben, az
`images/<collection>/<id>.png` fájl létezéséből derül ki build/validáció
idején. A per-render prompt-override funkció (sosem használt) is eltűnik.
Új validáció: minden `images/<collection>/*.png` fájl neve egy létező szent
`id`-jéhez (slug) tartozzon, különben hiba (orphan fájl).

## Döntések
- Nincs új "slug" mező: az `id` már most is pontosan ezt a szerepet tölti be
  (a fájlnév-validáció már ma kikényszeríti, hogy `{id}.png` legyen).
- A prompt-override funkciót a felhasználó jóváhagyásával teljes egészében
  eltávolítjuk, nem váltjuk ki másik mezővel.
- `tools/pages.py` `Site.__init__`-je az egyetlen hely, ahol a "renders"
  felépítésének MÓDJA változik (fájlrendszer-ellenőrzés JSON helyett); minden
  más fogyasztó kód (templates, build.py nagy része, pages.py többi metódusa)
  változatlanul az in-memory `saint["renders"]` dict-et használja tovább.
- `tools/check_pr.py`-ban a régi/új renders JSON-diffelés helyett a
  ténylegesen megváltozott `images/**` fájlokat nézzük (git diff útvonalak +
  `git show` a régi tartalom létezésének eldöntésére).
- `tools/generate.py` a sikeres generálás után többé NEM írja vissza a
  `data/saints.json`-t (nincs mit — a renders innentől fájlrendszer-alapú),
  ez egyszerűsíti a `--pr` módot is (csak a PNG-k kerülnek a commit-ba).

## Checklist
- [x] `tools/sitedata.py`: `SAINT_KEY_ORDER`-ből törölve a `"renders"`;
      `RENDER_ALLOWED_KEYS`/`RENDER_KEY_ORDER` törölve; `canonical_saint()`
      `elif key == "renders":` ág törölve.
- [x] `tools/sitedata.py`: `validate()` renders-struktúra-ellenőrzése lecserélve
      fájlrendszer-alapú ellenőrzésre (minden collection mappájában lévő
      `*.png` neve ismert szent-id legyen, különben hiba; a meglévő
      aspect-ratio/min-size figyelmeztetés ugyanerre a fájllistára fut).
      → kész, ha: `python3 -c "import sys; sys.path.insert(0,'tools'); import sitedata"`
      hiba nélkül fut és a validate() szignatúrája változatlan.
- [x] `tools/pages.py`: `Site.__init__` a `saint["renders"]`-t fájlrendszer-
      ellenőrzéssel építi (`images/<folder>/<id>.png` létezik-e); `prompt_for()`
      override-ág nélkül mindig `promptlib.build_prompt`-ot hív.
      → kész, ha: `tests/test_pages.py` (valódi `data/` ellen fut) változatlanul
      zöld. (Ellenőrizve: 12/12 zöld.)
- [x] `tools/generate.py`: `select_pairs` és `load_reference_bytes` fájlrendszer-
      ellenőrzésre vált (`saint.get("renders", {})` helyett); `add_render_entry`
      és a sikeres-generálás utáni `sitedata.write_saints_json(...)` hívás
      törölve; `run_pr_flow` `expected` halmazából törölve `data/saints.json`;
      `SAINTS_PATH`/`SAINTS_PATH_REL` törölve, nincs több hivatkozásuk.
- [x] `tools/check_pr.py`: a renders JSON-diffelés helyett a megváltozott
      `images/**` útvonalakat nézi (létezett-e a `base_ref`-ben → módosítás/
      törlés tiltva; új fájl → névformátum + ismert szent-id + aspect-ratio/
      min-size ellenőrzés). `_check_new_render`/`ALLOWED_RENDER_KEYS` törölve.
- [x] `tools/add_saint.py`: `build_saint()` nem tesz be `"renders": {}`-t az
      új szent objektumba.
- [x] `templates/partials/_card_render.html` ellenőrizve: `saint.renders[...]`
      hivatkozás változatlanul működik (in-memory struktúra nem változik).
- [x] `data/saints.json`: minden szent objektumból törölve a `"renders"` kulcs.
- [ ] Tesztek frissítve az új modellre:
  - [x] `tests/test_build.py`: fixture-ökből törölve a `"renders"`; a már nem
        értelmezhető teszt-esetek (`test_unknown_collection_key_in_renders`,
        `test_missing_image_file`, `test_render_file_wrong_name`,
        `test_render_unknown_key`) törölve; `test_reference_saint_without_render_in_collection`
        a második szenthez egyszerűen nem ír ki képfájlt. Új teszt:
        `test_orphan_image_file_in_collection_folder` — egy `images/<col>/*.png`
        fájl, aminek a neve nem egyezik egyetlen szent id-jével sem, hibát ad.
        (12/12 zöld.)
  - [x] `tests/test_templates.py`: ellenőrizve, nincs benne `"renders"`
        hivatkozás a fixture-ökben (korábbi aspect_ratio-munkánál már
        rendbe lett téve).
  - [x] `tests/test_check_pr.py`: fixture-ök és assertek átírva az új,
        fájl-alapú PR-ellenőrzésre (nincs több `renders` JSON-mező; "existing
        render törlése" most a kép fájl törlésével történik; "rossz névformátum"
        most nem-.png fájllal és ismeretlen szent-id-vel teszteli a két külön
        hibaágat; az "unknown key" teszt törölve, mert a render-dict eltűnésével
        a fogalma megszűnt). Eközben egy valódi hibát is talált és javított:
        `check_pr.py`-ban `git_show` szöveges módban próbálta dekódolni a PNG
        binárist is → új `git_path_exists_at_ref()` (git cat-file -e) a
        bináris-biztos létezés-ellenőrzésre. (20/20 zöld.)
  - [x] `tests/test_generate.py`: `generate.SAINTS_PATH` hivatkozás törölve a
        `GenerateTestCase.setUp`/`tearDown`-ból; `saint_obj()` nem vesz fel
        `renders` paramétert; a két call site, ami render-meglétet szimulált
        JSON-nal, most a már meglévő `existing_renders=` fixture-mechanizmust
        használja (valódi PNG-t ír ki); a sikeres-generálás teszt már csak azt
        nézi, hogy a PNG létrejön és a `saints.json` érintetlen marad;
        `AtomicWriteTest` a fixture saját `saints.json` útvonalát használja.
        (33/33 zöld.)
  - [x] `tests/test_promptlib.py`, `tests/test_add_saint.py`: átnézve, nincs
        bennük `renders`-specifikus asszerció, ami törne.
- [x] `python3 tools/build.py` hibátlanul lefut a valódi `data/`+`images/`
      tartalommal (14 oldal, 11 kép feldolgozva; a 3 figyelmeztetés — hiányzó
      social placeholder + 2 rövid leírás — a refaktortól független, meglévő
      állapot).
- [x] Teljes teszt-szuit lefut és zöld. A pytest bináris nem elérhető ebben a
      sandboxban, ezért `unittest discover`-rel futtatva: 138/138 zöld.
      Eközben két, a refaktortól független hibát is találtam és javítottam:
      (1) `tools/check_pr.py` `git_show()` szöveges módban próbálta dekódolni
      a PNG binárist is → új `git_path_exists_at_ref()`; (2) `tests/test_pages.py`
      két tesztje egy korábbi, rögzített valós-adat pillanatképhez volt kötve
      (`test_more_in_collection_wraps_around`, `test_saints_with_render`), de a
      felhasználó közben új renderekkel bővítette a valós `images/` tartalmat
      (mary-mother-of-god, therese-of-lisieux) — a tesztek várt értékeit a
      jelenlegi valós adathoz frissítettem. Egy új fájlt is találtam és
      frissítettem, amiről a terv írásakor még nem tudtam:
      `tests/test_generate_pr.py` (ugyanaz a `generate.SAINTS_PATH` hivatkozási
      hiba, ugyanúgy javítva). Egy harmadik, teszteken kívüli helyet is találtam
      végső átvizsgáláskor: `tools/build.py` a contribute-oldalon mutatott
      "saint skeleton" minta-JSON-ba is betett egy üres `"renders": {}`-t —
      törölve, mert a valódi `data/saints.json` sémája már nem tartalmazza.

## Nyitott kérdések
Nincs.

## Teendők a felhasználónál
Nincs — ez tisztán kódszintű refaktor, külső fiók/döntés nem kell hozzá.
