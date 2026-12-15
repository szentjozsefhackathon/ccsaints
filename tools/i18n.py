"""Languages, UI strings and per-language saint and collection texts (plans/2026-12-15-i18n-tobbnyelvuseg.md)."""

import json
import os

I18N_DIR = "i18n"
TRANSLATABLE_SAINT_FIELDS = ["name", "era_and_role", "source"]
TRANSLATABLE_COLLECTION_FIELDS = ["title", "short_title", "description"]
ALLOWED_LANG_SAINT_KEYS = set(TRANSLATABLE_SAINT_FIELDS)
ALLOWED_LANG_COLLECTION_KEYS = set(TRANSLATABLE_COLLECTION_FIELDS)


class I18nError(Exception):
    pass


def _i18n_path(data_dir, name):
    return os.path.join(data_dir, I18N_DIR, name)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_i18n_json(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")


def load_languages(data_dir):
    langs = read_json(_i18n_path(data_dir, "languages.json"))["languages"]
    defaults = [lang for lang in langs if lang.get("default")]
    if len(defaults) != 1:
        raise I18nError("languages.json must mark exactly one language as default")
    return langs


def default_language(langs):
    return next(lang["code"] for lang in langs if lang.get("default"))


def load_ui(data_dir, lang):
    path = _i18n_path(data_dir, f"ui.{lang}.json")
    if not os.path.isfile(path):
        return {}
    return read_json(path)["strings"]


def load_saint_texts(data_dir, lang):
    path = _i18n_path(data_dir, f"saints.{lang}.json")
    if not os.path.isfile(path):
        return {}
    return read_json(path)["saints"]


def load_collection_texts(data_dir, lang):
    path = _i18n_path(data_dir, f"collections.{lang}.json")
    if not os.path.isfile(path):
        return {}
    return read_json(path)["collections"]


def load_attribute_texts(data_dir, lang):
    """The shared term dictionary of one language: {English term: translation}."""
    path = _i18n_path(data_dir, f"attributes.{lang}.json")
    if not os.path.isfile(path):
        return {}
    return read_json(path)["attributes"]


def recognition_terms(saints_doc):
    """Every distinct recognition term used by any saint, sorted."""
    return sorted({term for s in saints_doc["saints"] for term in s.get("recognition", [])}, key=str.lower)


def localize_terms(terms, translations, is_default):
    """[{"text", "fallback"}] for a saint's recognition terms; untranslated ones keep the English text."""
    items = []
    for term in terms:
        translated = translations.get(term)
        if translated and not is_default:
            items.append({"text": translated, "fallback": False})
        else:
            items.append({"text": term, "fallback": not is_default})
    return items


class Translator:
    """UI strings for one language, falling back to English per key."""

    def __init__(self, lang, ui_en, ui_lang):
        self.lang = lang
        self._en = ui_en
        self._ui = ui_lang

    def t(self, key, **params):
        if key in self._ui:
            text = self._ui[key]
        elif key in self._en:
            text = self._en[key]
        else:
            raise KeyError(f"missing UI string {key!r}")
        return text.format(**params) if params else text

    def __call__(self, key, **params):
        return self.t(key, **params)

    def is_fallback(self, key):
        return key not in self._ui


def load_translator(data_dir, lang):
    ui_en = load_ui(data_dir, "en")
    return Translator(lang, ui_en, load_ui(data_dir, lang) if lang != "en" else ui_en)


def localize_fields(source, texts, fields, is_default):
    """Returns (values, fallback_fields) for the translatable fields of one record."""
    values = {}
    fallback = []
    for field in fields:
        translated = texts.get(field)
        if translated:
            values[field] = translated
        else:
            values[field] = source.get(field)
            if not is_default and source.get(field):
                fallback.append(field)
    return values, fallback


def validate_texts(kind, texts, valid_ids, allowed_keys, label):
    errors = []
    for key, entry in texts.items():
        if key not in valid_ids:
            errors.append(f"{label}: unknown {kind} id '{key}'")
            continue
        if not isinstance(entry, dict):
            errors.append(f"{label}: '{key}' is not an object")
            continue
        for field, value in entry.items():
            if field not in allowed_keys:
                errors.append(f"{label}: '{key}' has unsupported field '{field}'")
            elif not isinstance(value, str) or not value.strip():
                errors.append(f"{label}: '{key}' field '{field}' must be a non-empty string")
    return errors


def validate_i18n(data_dir, saints_doc, collections_doc, langs):
    """Returns (errors, warnings). Missing translation files are warnings, malformed ones errors."""
    errors = []
    warnings = []
    default = default_language(langs)
    saint_ids = {s["id"] for s in saints_doc["saints"]}
    collection_keys = set(collections_doc["collections"].keys())
    ui_en_keys = set(load_ui(data_dir, default).keys())
    if not ui_en_keys:
        errors.append(f"i18n: ui.{default}.json is missing or empty")

    for lang in langs:
        code = lang["code"]
        if code == default:
            continue
        ui_path = _i18n_path(data_dir, f"ui.{code}.json")
        if os.path.isfile(ui_path):
            unknown = set(load_ui(data_dir, code).keys()) - ui_en_keys
            for key in sorted(unknown):
                errors.append(f"ui.{code}.json: unknown UI key '{key}' (not in ui.{default}.json)")
        else:
            warnings.append(f"ui.{code}.json is missing: every UI string falls back to {default}")

        saints_path = _i18n_path(data_dir, f"saints.{code}.json")
        if os.path.isfile(saints_path):
            texts = load_saint_texts(data_dir, code)
            errors.extend(validate_texts("saint", texts, saint_ids, ALLOWED_LANG_SAINT_KEYS, f"saints.{code}.json"))
            missing = len(saint_ids - set(texts))
            if missing:
                warnings.append(f"saints.{code}.json: {missing} saint(s) without a translation, English is shown")
        else:
            warnings.append(f"saints.{code}.json is missing: every saint falls back to {default}")

        attributes_path = _i18n_path(data_dir, f"attributes.{code}.json")
        if os.path.isfile(attributes_path):
            known_terms = set(recognition_terms(saints_doc))
            for term, text in load_attribute_texts(data_dir, code).items():
                label = f"attributes.{code}.json"
                if term not in known_terms:
                    # Harmless leftover (e.g. a saint's term was reworded): flag it, never stop the build.
                    warnings.append(f"{label}: '{term}' is translated but no saint uses it")
                elif not isinstance(text, str) or not text.strip():
                    errors.append(f"{label}: '{term}' must be a non-empty string")

        cols_path = _i18n_path(data_dir, f"collections.{code}.json")
        if os.path.isfile(cols_path):
            texts = load_collection_texts(data_dir, code)
            errors.extend(
                validate_texts("collection", texts, collection_keys, ALLOWED_LANG_COLLECTION_KEYS, f"collections.{code}.json")
            )

    return errors, warnings


def coverage(saints_doc, collections_doc, langs, data_dir):
    """One row per language: how many saints and collections have each translatable field."""
    default = default_language(langs)
    saints = saints_doc["saints"]
    terms = recognition_terms(saints_doc)
    rows = []
    for lang in langs:
        code = lang["code"]
        is_default = code == default
        texts = {} if is_default else load_saint_texts(data_dir, code)
        term_texts = {} if is_default else load_attribute_texts(data_dir, code)
        missing_terms = [] if is_default else [t for t in terms if not term_texts.get(t)]
        unused_terms = sorted(set(term_texts) - set(terms), key=str.lower)
        coll_texts = {} if is_default else load_collection_texts(data_dir, code)
        saint_fields = {}
        for field in TRANSLATABLE_SAINT_FIELDS:
            saint_fields[field] = sum(
                1 for s in saints
                if s.get(field) and (is_default or texts.get(s["id"], {}).get(field))
            )
        complete = sum(
            1 for s in saints
            if is_default or all(texts.get(s["id"], {}).get(f) for f in ("name", "era_and_role"))
        )
        collections = collections_doc["collections"]
        collections_translated = sum(
            1 for key in collections if is_default or coll_texts.get(key, {}).get("title")
        )
        rows.append({
            "code": code,
            "name": lang["name"],
            "default": is_default,
            "saints_total": len(saints),
            "saint_fields": saint_fields,
            "saints_complete": complete,
            "collections_total": len(collections),
            "collections_translated": collections_translated,
            "missing_saints": [s["id"] for s in saints if not (is_default or s["id"] in texts)],
            "terms_total": len(terms),
            "terms_translated": len(terms) - len(missing_terms),
            "missing_terms": missing_terms,
            "unused_terms": unused_terms,
        })
    return rows
