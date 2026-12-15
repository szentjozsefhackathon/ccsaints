import glob
import json
import os
import re
import sys
import tempfile
import unittest
import warnings

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import i18n  # noqa: E402
import sitedata  # noqa: E402

REPO = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(REPO, "data")
I18N_DIR = os.path.join(DATA, "i18n")
TEMPLATE_KEY_RE = re.compile(r"""\bt\(\s*['"]([a-zA-Z_.]+)['"]""")


def load_real():
    saints_doc = sitedata.load_json(os.path.join(DATA, "saints.json"))
    collections_doc = sitedata.load_json(os.path.join(DATA, "collections.json"))
    langs = i18n.load_languages(DATA)
    return saints_doc, collections_doc, langs


class TestI18nFilesAreValid(unittest.TestCase):
    def test_every_i18n_json_parses(self):
        for path in glob.glob(os.path.join(I18N_DIR, "*.json")):
            with self.subTest(file=os.path.basename(path)):
                with open(path, encoding="utf-8") as f:
                    json.load(f)

    def test_exactly_one_default_language(self):
        langs = i18n.load_languages(DATA)
        self.assertEqual(sum(1 for lang in langs if lang.get("default")), 1)

    def test_i18n_files_use_canonical_formatting(self):
        """Files are written by i18n.write_i18n_json; hand edits that change the layout fail here."""
        for path in glob.glob(os.path.join(I18N_DIR, "*.json")):
            with self.subTest(file=os.path.basename(path)):
                with open(path, encoding="utf-8") as f:
                    raw = f.read()
                doc = json.loads(raw)
                fd, tmp = tempfile.mkstemp(suffix=".json")
                os.close(fd)
                try:
                    i18n.write_i18n_json(tmp, doc)
                    with open(tmp, encoding="utf-8") as f:
                        self.assertEqual(f.read(), raw)
                finally:
                    os.remove(tmp)


class TestI18nContent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saints_doc, cls.collections_doc, cls.langs = load_real()

    def test_real_data_has_no_validation_errors(self):
        errors, _warnings = i18n.validate_i18n(DATA, self.saints_doc, self.collections_doc, self.langs)
        self.assertEqual(errors, [])

    def test_every_template_ui_key_exists_in_english(self):
        """Every t("key") used in templates or the build must exist in ui.en.json."""
        en_keys = set(i18n.load_ui(DATA, "en").keys())
        used = set()
        for root in (os.path.join(REPO, "templates"), os.path.join(REPO, "tools")):
            for dirpath, _dirs, files in os.walk(root):
                for name in files:
                    if name.endswith((".html", ".py", ".xml", ".txt")):
                        with open(os.path.join(dirpath, name), encoding="utf-8") as f:
                            used.update(TEMPLATE_KEY_RE.findall(f.read()))
        # Field labels are built dynamically as field.<id>.label / .rule from SAINT_FIELDS.
        missing = sorted(k for k in used if k not in en_keys and not k.startswith("status."))
        self.assertEqual(missing, [])
        for status in ("saint", "blessed", "venerable"):
            self.assertIn(f"status.{status}", en_keys)

    def test_every_saint_field_label_exists(self):
        import pages
        en_keys = set(i18n.load_ui(DATA, "en").keys())
        for field in pages.SAINT_FIELDS:
            self.assertIn(f"field.{field['id']}.label", en_keys)
            self.assertIn(f"field.{field['id']}.rule", en_keys)

    def test_hungarian_ui_keys_are_a_subset_of_english(self):
        en_keys = set(i18n.load_ui(DATA, "en").keys())
        for lang in self.langs:
            if lang.get("default"):
                continue
            unknown = set(i18n.load_ui(DATA, lang["code"]).keys()) - en_keys
            self.assertEqual(sorted(unknown), [], f"{lang['code']} has keys not in English")

    def test_translated_saint_ids_exist(self):
        saint_ids = {s["id"] for s in self.saints_doc["saints"]}
        for lang in self.langs:
            if lang.get("default"):
                continue
            texts = i18n.load_saint_texts(DATA, lang["code"])
            self.assertEqual(sorted(set(texts) - saint_ids), [], f"{lang['code']} has unknown saint ids")

    def test_recognition_is_a_short_list_of_distinct_terms(self):
        for saint in self.saints_doc["saints"]:
            terms = saint.get("recognition")
            if terms is None:
                continue
            with self.subTest(saint=saint["id"]):
                self.assertIsInstance(terms, list)
                self.assertTrue(2 <= len(terms) <= 5, terms)
                self.assertEqual(len(set(terms)), len(terms))
                self.assertTrue(all(isinstance(t, str) and t.strip() == t and t for t in terms))

    def test_saint_translation_files_no_longer_carry_recognition(self):
        for lang in self.langs:
            if lang.get("default"):
                continue
            for saint_id, entry in i18n.load_saint_texts(DATA, lang["code"]).items():
                self.assertNotIn("recognition", entry, saint_id)

    def test_unused_attribute_translations_are_reported_but_never_fail(self):
        """A translated term that no saint uses is dead weight (or a typo): shown as a warning only."""
        used = set(i18n.recognition_terms(self.saints_doc))
        for lang in self.langs:
            if lang.get("default"):
                continue
            unused = sorted(set(i18n.load_attribute_texts(DATA, lang["code"])) - used)
            if unused:
                warnings.warn(
                    f"attributes.{lang['code']}.json has {len(unused)} translation(s) nobody uses: {', '.join(unused)}"
                )

    def test_hungarian_has_every_recognition_term(self):
        row = next(r for r in i18n.coverage(self.saints_doc, self.collections_doc, self.langs, DATA) if r["code"] == "hu")
        self.assertEqual(row["missing_terms"], [])
        self.assertEqual(row["terms_translated"], row["terms_total"])
        self.assertGreater(row["terms_total"], 100)


class TestRecognitionTerms(unittest.TestCase):
    SAINTS = {"saints": [
        {"id": "a", "recognition": ["rosary", "sunflower"]},
        {"id": "b", "recognition": ["rosary", "crown"]},
        {"id": "c"},
    ]}
    LANGS = [
        {"code": "en", "name": "English", "default": True},
        {"code": "xx", "name": "Test"},
    ]

    def test_terms_are_distinct_and_sorted(self):
        self.assertEqual(i18n.recognition_terms(self.SAINTS), ["crown", "rosary", "sunflower"])

    def test_localize_terms_marks_missing_translations(self):
        items = i18n.localize_terms(["rosary", "crown"], {"rosary": "rózsafüzér"}, False)
        self.assertEqual(items, [
            {"text": "rózsafüzér", "fallback": False},
            {"text": "crown", "fallback": True},
        ])

    def test_default_language_is_never_a_fallback(self):
        items = i18n.localize_terms(["rosary"], {"rosary": "ignored"}, True)
        self.assertEqual(items, [{"text": "rosary", "fallback": False}])

    def write_fixture(self, tmp, attributes):
        os.makedirs(os.path.join(tmp, "i18n"))
        i18n.write_i18n_json(os.path.join(tmp, "i18n", "ui.en.json"), {"strings": {"k": "v"}})
        i18n.write_i18n_json(os.path.join(tmp, "i18n", "attributes.xx.json"), {"attributes": attributes})

    def test_coverage_counts_terms(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_fixture(tmp, {"rosary": "R"})
            rows = {r["code"]: r for r in i18n.coverage(self.SAINTS, {"collections": {}}, self.LANGS, tmp)}
        self.assertEqual((rows["xx"]["terms_translated"], rows["xx"]["terms_total"]), (1, 3))
        self.assertEqual(rows["xx"]["missing_terms"], ["crown", "sunflower"])
        self.assertEqual(rows["en"]["terms_translated"], 3)

    def test_unused_term_translation_is_only_a_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_fixture(tmp, {"rosary": "R", "ghost": "X"})
            errors, warnings_ = i18n.validate_i18n(tmp, self.SAINTS, {"collections": {}}, self.LANGS)
            rows = {r["code"]: r for r in i18n.coverage(self.SAINTS, {"collections": {}}, self.LANGS, tmp)}
        self.assertEqual(errors, [])
        self.assertTrue(any("'ghost' is translated but no saint uses it" in w for w in warnings_))
        self.assertEqual(rows["xx"]["unused_terms"], ["ghost"])

    def test_empty_term_translation_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_fixture(tmp, {"rosary": " "})
            errors, _warnings = i18n.validate_i18n(tmp, self.SAINTS, {"collections": {}}, self.LANGS)
        self.assertTrue(any("'rosary' must be a non-empty string" in e for e in errors))


class TestValidationCatchesBadFixtures(unittest.TestCase):
    def setUp(self):
        self.saints_doc = {"saints": [{"id": "a-saint", "name": "A", "status": "saint", "era_and_role": "x"}]}
        self.collections_doc = {"collections": {"byzantine": {}}}
        self.langs = [
            {"code": "en", "name": "English", "default": True},
            {"code": "xx", "name": "Test", "default": False},
        ]

    def test_unknown_saint_id_is_an_error(self):
        errors = i18n.validate_texts("saint", {"ghost": {"name": "B"}}, {"a-saint"}, i18n.ALLOWED_LANG_SAINT_KEYS, "fixture")
        self.assertTrue(any("unknown saint id 'ghost'" in e for e in errors))

    def test_unsupported_field_is_an_error(self):
        errors = i18n.validate_texts("saint", {"a-saint": {"status": "blessed"}}, {"a-saint"},
                                     i18n.ALLOWED_LANG_SAINT_KEYS, "fixture")
        self.assertTrue(any("unsupported field 'status'" in e for e in errors))

    def test_missing_translation_file_is_only_a_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "i18n"))
            i18n.write_i18n_json(os.path.join(tmp, "i18n", "ui.en.json"), {"strings": {"k": "v"}})
            i18n.write_i18n_json(os.path.join(tmp, "i18n", "languages.json"), {"languages": self.langs})
            errors, warnings = i18n.validate_i18n(tmp, self.saints_doc, self.collections_doc, self.langs)
            self.assertEqual(errors, [])
            self.assertTrue(warnings)

    def test_two_defaults_fail_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "i18n"))
            bad = [{"code": "en", "name": "E", "default": True}, {"code": "hu", "name": "H", "default": True}]
            i18n.write_i18n_json(os.path.join(tmp, "i18n", "languages.json"), {"languages": bad})
            with self.assertRaises(i18n.I18nError):
                i18n.load_languages(tmp)


class TestAddTranslation(unittest.TestCase):
    ISSUE = """### Language code

hu

### Saint id

teresa-of-calcutta

### Translated name with the status word

Kalkuttai Szent Teréz

### Origin, role and years (translated)

albániai születésű misszionárius, 1910–1997

### Recognition terms (translated), one 'English term = translation' per line, optional

_No response_
"""
    TERMS_ISSUE = ISSUE.replace(
        "_No response_",
        "- sunflower = napraforgó\nrosary=rózsafüzér\n\n",
    )

    def test_parses_issue_and_writes_translation(self):
        import add_translation  # noqa: E402
        lang, saint_id, entry, terms = add_translation.translation_from_issue_body(self.ISSUE)
        self.assertEqual((lang, saint_id), ("hu", "teresa-of-calcutta"))
        self.assertNotIn("recognition", entry)
        self.assertEqual(terms, {})  # "_No response_" means no value
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "i18n"))
            i18n.write_i18n_json(os.path.join(tmp, "i18n", "languages.json"), {"languages": [
                {"code": "en", "name": "English", "default": True},
                {"code": "hu", "name": "Magyar"},
            ]})
            sitedata.write_saints_json(os.path.join(tmp, "saints.json"), [
                {"id": "teresa-of-calcutta", "name": "Saint Teresa of Calcutta", "status": "saint",
                 "source": "https://example.org", "era_and_role": "x",
                 "features": {"age_and_build": "", "hair": "", "facial_hair": "", "expression": "",
                              "vestments": "", "attributes": []}},
            ])
            path = add_translation.apply_translation(tmp, lang, saint_id, entry)
            self.assertEqual(i18n.read_json(path)["saints"]["teresa-of-calcutta"]["name"], "Kalkuttai Szent Teréz")
            with self.assertRaises(add_translation.TranslationError):
                add_translation.apply_translation(tmp, "en", saint_id, entry)
            with self.assertRaises(add_translation.TranslationError):
                add_translation.apply_translation(tmp, "hu", "ghost", entry)

    def test_terms_are_parsed_and_merged_sorted(self):
        import add_translation  # noqa: E402
        *_, terms = add_translation.translation_from_issue_body(self.TERMS_ISSUE)
        self.assertEqual(terms, {"sunflower": "napraforgó", "rosary": "rózsafüzér"})
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "i18n"))
            sitedata.write_saints_json(os.path.join(tmp, "saints.json"), [
                {"id": "t", "name": "Saint T", "status": "saint", "source": "https://example.org",
                 "era_and_role": "x", "recognition": ["rosary", "sunflower", "crown"],
                 "features": {"age_and_build": "", "hair": "", "facial_hair": "", "expression": "",
                              "vestments": "", "attributes": []}},
            ])
            i18n.write_i18n_json(os.path.join(tmp, "i18n", "attributes.hu.json"), {"attributes": {"crown": "korona"}})
            path = add_translation.apply_terms(tmp, "hu", terms)
            self.assertEqual(list(i18n.read_json(path)["attributes"]), ["crown", "rosary", "sunflower"])
            with self.assertRaises(add_translation.TranslationError):
                add_translation.apply_terms(tmp, "hu", {"ghost": "szellem"})

    def test_bad_terms_line_is_an_error(self):
        import add_translation  # noqa: E402
        bad = self.ISSUE.replace("_No response_", "just a line without equals")
        with self.assertRaises(add_translation.TranslationError):
            add_translation.translation_from_issue_body(bad)


if __name__ == "__main__":
    unittest.main()
