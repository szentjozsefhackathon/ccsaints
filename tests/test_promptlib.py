import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

import promptlib  # noqa: E402

SHARED_RULES = {
    "framing": "half-length portrait down to the waist",
    "pose": "frontal upright posture, head turned slightly to the left",
    "background": "Plain solid pale cream background (#F5EEDB), no texture, no border, no frame, no text, nothing behind the figure.",
    "palette": ["ochre", "brick red", "deep blue", "olive green", "warm white", "dark umber"],
    "min_long_side": 1024,
}

BYZANTINE = {
    "opening": "Authentic Eastern Orthodox Byzantine icon, Athonite school, painted in egg tempera",
    "proportions": "traditional Byzantine proportions with a compact head, elongated narrow face, tall torso and narrow sloping shoulders",
    "style_prompt": "Sankir olive-brown underpaint for the face with layered lighter ochre highlights and thin white ozhivki lines on forehead, nose and cheekbones, deep-set large almond eyes, long thin nose, small closed mouth. Hair and beard as fine parallel strands. Drapery in deep saturated colours stepped from dark to light with sharp angular linear highlights. Long slender hands. Thin single-line circular halo. Hand-painted dark brown outlines of varying thickness, matte paint with visible brush texture.",
    "negative": "vector illustration, cartoon, clipart, flat vector, cel shading, smooth gradients, digital art, 3d render, western religious painting, realistic photo, soft airbrushed face, glossy",
}

TERESA = {
    "name": "Saint Teresa of Calcutta",
    "era_and_role": "Albanian-born founder of the Missionaries of Charity in Calcutta, 1910–1997",
    "features": {
        "age_and_build": "elderly small frail woman of about 80 with deep gentle wrinkles drawn as fine lines",
        "hair": "head covered by the sari, no hair visible",
        "facial_hair": "none",
        "expression": "calm compassionate gaze",
        "vestments": "white cotton sari with three blue stripes along the border, covering her head like a veil",
        "attributes": [
            "small wooden crucifix pinned on the left shoulder",
            "plain rosary hanging from the waist",
            "hands held gently together in front of her",
        ],
    },
}

GOLDEN = """Authentic Eastern Orthodox Byzantine icon, Athonite school, painted in egg tempera, traditional Byzantine proportions with a compact head, elongated narrow face, tall torso and narrow sloping shoulders.

Half-length portrait down to the waist of Saint Teresa of Calcutta, Albanian-born founder of the Missionaries of Charity in Calcutta, 1910–1997.

Pose: frontal upright posture, head turned slightly to the left.

Elderly small frail woman of about 80 with deep gentle wrinkles drawn as fine lines; head covered by the sari, no hair visible; calm compassionate gaze. Wearing white cotton sari with three blue stripes along the border, covering her head like a veil. Attributes: small wooden crucifix pinned on the left shoulder; plain rosary hanging from the waist; hands held gently together in front of her.

Sankir olive-brown underpaint for the face with layered lighter ochre highlights and thin white ozhivki lines on forehead, nose and cheekbones, deep-set large almond eyes, long thin nose, small closed mouth. Hair and beard as fine parallel strands. Drapery in deep saturated colours stepped from dark to light with sharp angular linear highlights. Long slender hands. Thin single-line circular halo. Hand-painted dark brown outlines of varying thickness, matte paint with visible brush texture.

Muted earth palette: ochre, brick red, deep blue, olive green, warm white, dark umber.

Plain solid pale cream background (#F5EEDB), no texture, no border, no frame, no text, nothing behind the figure."""


class TestPromptlib(unittest.TestCase):
    def test_golden_example(self):
        prompt = promptlib.build_prompt(TERESA, BYZANTINE, SHARED_RULES)
        self.assertEqual(prompt, GOLDEN)

    def test_negative_prompt(self):
        self.assertEqual(promptlib.build_negative(BYZANTINE, TERESA), BYZANTINE["negative"])

    def test_venerable_gets_no_halo_override(self):
        venerable = dict(TERESA, status="venerable")
        prompt = promptlib.build_prompt(venerable, BYZANTINE, SHARED_RULES)
        self.assertIn(promptlib.NO_HALO_OVERRIDE, prompt)

    def test_venerable_negative_forbids_halo(self):
        venerable = dict(TERESA, status="venerable")
        negative = promptlib.build_negative(BYZANTINE, venerable)
        self.assertIn("halo", negative)
        self.assertTrue(negative.startswith(BYZANTINE["negative"]))

    def test_saint_status_has_no_halo_override(self):
        saint = dict(TERESA, status="saint")
        prompt = promptlib.build_prompt(saint, BYZANTINE, SHARED_RULES)
        self.assertNotIn(promptlib.NO_HALO_OVERRIDE, prompt)

    def test_facial_hair_none_is_skipped(self):
        text = promptlib.build_feature_text(TERESA["features"])
        self.assertNotIn("none", text.lower())

    def test_empty_features_omit_paragraph(self):
        empty = {"age_and_build": "", "hair": "", "facial_hair": "none", "expression": ""}
        self.assertEqual(promptlib.build_feature_text(empty), "")

    def test_no_double_punctuation(self):
        features = {
            "age_and_build": "an old man.",
            "hair": "grey",
            "facial_hair": "none",
            "expression": "calm",
            "vestments": "a simple robe.",
            "attributes": ["a staff."],
        }
        text = promptlib.build_feature_text(features)
        self.assertNotIn("..", text)

    def test_palette_line_overrides_shared_palette(self):
        collection = dict(BYZANTINE, palette_line="Strictly black and white: pure black ink on white paper.")
        prompt = promptlib.build_prompt(TERESA, collection, SHARED_RULES)
        self.assertIn("Strictly black and white: pure black ink on white paper.", prompt)
        self.assertNotIn("Muted earth palette", prompt)

    def test_palette_sentence_defaults_to_shared_palette(self):
        sentence = promptlib.build_palette_sentence(BYZANTINE, SHARED_RULES)
        self.assertEqual(sentence, "Muted earth palette: ochre, brick red, deep blue, olive green, warm white, dark umber.")

    def test_attributes_only(self):
        features = {
            "age_and_build": "",
            "hair": "",
            "facial_hair": "none",
            "expression": "",
            "vestments": "",
            "attributes": ["a lily"],
        }
        text = promptlib.build_feature_text(features)
        self.assertEqual(text, "Attributes: a lily.")


if __name__ == "__main__":
    unittest.main()
