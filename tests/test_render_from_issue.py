import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
sys.path.insert(0, os.path.dirname(__file__))
import render_from_issue as rfi  # noqa: E402
import pngutil  # noqa: E402

COLLECTIONS = {
    "shared_rules": {"min_long_side": 100, "aspect_ratio": "3:4"},
    "collections": {"byzantine": {"folder": "images/byzantine/"}},
}
SAINTS = {"saints": [{"id": "stephen-i-of-hungary", "name": "Saint Stephen I of Hungary"}]}
URL = "https://github.com/user-attachments/assets/1234-abcd"


def issue_body(saint="Saint Stephen I of Hungary", collection="byzantine", image=f"![x]({URL})"):
    return (
        f"### Saint\n\n{saint}\n\n### Collection\n\n{collection}\n\n"
        f"### Details (only needed for a new saint)\n\n_No response_\n\n"
        f"### Prompt\n\nsome prompt\n\n### Image\n\n{image}\n\n### Confirmations\n\n- [x] ok\n"
    )


def png_bytes(width, height):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "x.png")
        pngutil.write_png(path, width, height)
        with open(path, "rb") as f:
            return f.read()


class TestUrls(unittest.TestCase):
    def test_extracts_markdown_image(self):
        self.assertEqual(rfi.extract_image_url(f"![shot]({URL})"), URL)

    def test_extracts_html_image(self):
        self.assertEqual(rfi.extract_image_url(f'<img width="3" src="{URL}" />'), URL)

    def test_extracts_bare_url(self):
        self.assertEqual(rfi.extract_image_url(f"see {URL} please"), URL)

    def test_missing_image_is_an_error(self):
        with self.assertRaises(rfi.RenderIssueError):
            rfi.extract_image_url("_No response_")

    def test_private_user_upload_link_is_accepted(self):
        url = (
            "https://private-user-images.githubusercontent.com/145334/738713624-33b46535.jpeg"
            "?jwt=abc.def.ghi"
        )
        self.assertTrue(rfi.is_allowed_url(url))
        self.assertEqual(rfi.extract_image_url(f"![x]({url})"), url)

    def test_only_github_hosts_over_https(self):
        self.assertTrue(rfi.is_allowed_url(URL))
        self.assertTrue(rfi.is_allowed_url("https://objects.githubusercontent.com/a.png"))
        self.assertFalse(rfi.is_allowed_url("http://github.com/a.png"))
        self.assertFalse(rfi.is_allowed_url("https://evil.example.org/a.png"))
        self.assertFalse(rfi.is_allowed_url("https://github.com.evil.org/a.png"))


class TestResolveSaint(unittest.TestCase):
    def test_exact_name_and_slug(self):
        found = rfi.resolve_saint("saint stephen i of hungary", SAINTS["saints"])
        self.assertEqual(found["id"], "stephen-i-of-hungary")
        found = rfi.resolve_saint("St. Stephen I of Hungary", SAINTS["saints"])
        self.assertEqual(found["id"], "stephen-i-of-hungary")

    def test_unknown_saint(self):
        self.assertIsNone(rfi.resolve_saint("Saint Nobody", SAINTS["saints"]))


class TestProcessIssue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.makedirs(os.path.join(self.tmp.name, "data"))
        with open(os.path.join(self.tmp.name, "data", "collections.json"), "w") as f:
            json.dump(COLLECTIONS, f)
        with open(os.path.join(self.tmp.name, "data", "saints.json"), "w") as f:
            json.dump(SAINTS, f)
        self.target = os.path.join(self.tmp.name, "images", "byzantine", "stephen-i-of-hungary.png")

    def run_issue(self, body, data):
        return rfi.process_issue(body, self.tmp.name, fetch=lambda url: data)

    def test_adds_new_image(self):
        path, saint, collection, replaced = self.run_issue(issue_body(), png_bytes(300, 400))
        self.assertEqual(path, self.target)
        self.assertFalse(replaced)
        self.assertEqual(collection, "byzantine")
        self.assertTrue(os.path.exists(self.target))

    def test_overwrites_existing_image(self):
        os.makedirs(os.path.dirname(self.target))
        with open(self.target, "wb") as f:
            f.write(b"old")
        _, _, _, replaced = self.run_issue(issue_body(), png_bytes(300, 400))
        self.assertTrue(replaced)
        with open(self.target, "rb") as f:
            self.assertNotEqual(f.read(), b"old")

    def test_converts_jpeg_to_png(self):
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (300, 400), (245, 238, 219)).save(buffer, format="JPEG")
        self.run_issue(issue_body(), buffer.getvalue())
        with open(self.target, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")

    def test_wrong_aspect_ratio_is_rejected_and_nothing_is_left(self):
        with self.assertRaises(rfi.RenderIssueError) as ctx:
            self.run_issue(issue_body(), png_bytes(400, 400))
        self.assertIn("aspect ratio", str(ctx.exception))
        self.assertFalse(os.path.exists(self.target))

    def test_too_small_is_rejected(self):
        with self.assertRaises(rfi.RenderIssueError):
            self.run_issue(issue_body(), png_bytes(30, 40))

    def test_unknown_saint_is_reported(self):
        with self.assertRaises(rfi.RenderIssueError) as ctx:
            self.run_issue(issue_body(saint="Saint Nobody"), png_bytes(300, 400))
        self.assertIn("Saint Nobody", str(ctx.exception))

    def test_not_an_image_is_rejected(self):
        with self.assertRaises(rfi.RenderIssueError):
            self.run_issue(issue_body(), b"not an image")

    def test_missing_image_field(self):
        with self.assertRaises(rfi.RenderIssueError):
            self.run_issue(issue_body(image="_No response_"), png_bytes(300, 400))

    def test_pr_body_closes_issue(self):
        saint = SAINTS["saints"][0]
        text = rfi.pr_body(6, saint, "byzantine", True, "images/byzantine/x.png")
        self.assertIn("Closes #6", text)
        self.assertIn("Replaces", text)


if __name__ == "__main__":
    unittest.main()
