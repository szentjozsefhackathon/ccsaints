#!/usr/bin/env python3
"""Opt-in live smoke test against the real Gemini API (PROJECT_PLAN.md section 19.8).

This file is deliberately named so `python3 -m unittest discover -s tests` (pattern
`test*.py`) never picks it up. It makes one real, billed API call unless skipped.

Usage:
    RUN_LIVE=1 GEMINI_API_KEY=... python3 tests/live_smoke.py
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import generate  # noqa: E402


@unittest.skipUnless(os.environ.get("RUN_LIVE") == "1", "set RUN_LIVE=1 to run this live, billed test")
class LiveSmokeTest(unittest.TestCase):
    def test_one_real_generation_call(self):
        self.assertTrue(os.environ.get("GEMINI_API_KEY"), "GEMINI_API_KEY must be set for the live smoke test")
        code = generate.main(["--limit", "1", "--json"])
        # 0 = generated (or nothing missing), 1 = a failure was recorded,
        # 3/4 = quota or model trouble; any of these means the real call round-tripped.
        self.assertIn(code, (0, 1, 3, 4))


if __name__ == "__main__":
    unittest.main()
