"""Prompt assembly. Single source of truth for build.py and generate.py (PROJECT_PLAN.md section 6)."""


def _strip(value):
    return value.strip() if isinstance(value, str) else value


def _ensure_period(text):
    text = _strip(text)
    if not text:
        return text
    if text[-1] in ".!?":
        return text
    return text + "."


def _capitalize_first(text):
    if not text:
        return text
    return text[0].upper() + text[1:]


def build_feature_text(features):
    """Section 6: feature paragraph, or "" if every field is empty."""
    core_fields = [
        _strip(features.get("age_and_build", "")),
        _strip(features.get("hair", "")),
        _strip(features.get("facial_hair", "")),
        _strip(features.get("expression", "")),
    ]
    core_parts = [f for f in core_fields if f and f.lower() != "none"]
    vestments = _strip(features.get("vestments", ""))
    attributes = [a for a in (features.get("attributes") or []) if _strip(a)]

    if not core_parts and not vestments and not attributes:
        return ""

    sentences = []
    if core_parts:
        sentences.append(_ensure_period("; ".join(core_parts)))
    if vestments:
        sentences.append(_ensure_period("Wearing " + vestments))
    if attributes:
        sentences.append(_ensure_period("Attributes: " + "; ".join(a.strip() for a in attributes)))

    return _capitalize_first(" ".join(sentences))


def build_palette_sentence(collection, shared_rules):
    """Section 6 step 6: a collection's own `palette_line`, or the shared earth palette."""
    palette_line = _strip(collection.get("palette_line"))
    if palette_line:
        return _ensure_period(palette_line)
    palette = ", ".join(_strip(p) for p in shared_rules["palette"])
    return _ensure_period(f"Muted earth palette: {palette}")


def build_prompt(saint, collection, shared_rules):
    """Assemble the full prompt for one saint in one collection (section 6)."""
    opening = _strip(collection["opening"])
    proportions = _strip(collection["proportions"])
    framing = _capitalize_first(_strip(shared_rules["framing"]))
    pose = _strip(shared_rules["pose"])
    style_prompt = _strip(collection["style_prompt"])
    background = _strip(shared_rules["background"])

    paragraphs = [
        _ensure_period(f"{opening}, {proportions}"),
        _ensure_period(f"{framing} of {saint['name']}, {saint['era_and_role']}"),
        _ensure_period(f"Pose: {pose}"),
        build_feature_text(saint.get("features", {})),
        _ensure_period(style_prompt),
        build_palette_sentence(collection, shared_rules),
        _ensure_period(background),
    ]

    return "\n\n".join(p for p in paragraphs if p)


def build_negative(collection):
    return _strip(collection["negative"])
