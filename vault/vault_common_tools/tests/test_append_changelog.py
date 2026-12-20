#!/usr/bin/env python3
"""Tests for append_changelog.py.  Run: python3 -m unittest discover -s tests -v"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "append_changelog.py"

BASE = """---
title: "CHANGELOG: ファクトチェック＆監査履歴"
---

# CHANGELOG

intro

### 2026-12-19: 既存エントリ

- 既存本文。
"""


class AppendChangelogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.cl = self.dir / "CHANGELOG_FactCheck.md"
        self.cl.write_text(BASE, encoding="utf-8", newline="\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, *args, stdin=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--changelog", str(self.cl), *args],
            input=stdin, capture_output=True, text=True, encoding="utf-8",
        )

    def test_append_with_title_and_date(self):
        r = self.run_tool("--title", "テスト作業", "--date", "2026-12-20",
                          "--body", "- 実施した。\n- Pushなし。")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = self.cl.read_text(encoding="utf-8")
        self.assertIn("### 2026-12-20: テスト作業\n\n- 実施した。", text)
        self.assertTrue(text.endswith("\n"))
        self.assertFalse(self.cl.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_body_file_and_stdin(self):
        body = self.dir / "body.md"
        body.write_text("- ファイル本文。", encoding="utf-8")
        r = self.run_tool("--title", "ファイル", "--date", "2026-12-20",
                          "--body-file", str(body))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_tool("--title", "標準入力", "--date", "2026-12-20",
                          "--stdin", stdin="- stdin本文。")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = self.cl.read_text(encoding="utf-8")
        self.assertIn("- ファイル本文。", text)
        self.assertIn("- stdin本文。", text)

    def test_duplicate_heading_is_noop(self):
        args = ("--title", "重複", "--date", "2026-12-20", "--body", "- 本文。")
        self.assertEqual(self.run_tool(*args).returncode, 0)
        before = self.cl.read_bytes()
        r = self.run_tool(*args)
        self.assertEqual(r.returncode, 0)
        self.assertIn("duplicate", r.stdout)
        self.assertEqual(self.cl.read_bytes(), before)
        r = self.run_tool(*args, "--fail-on-duplicate")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.cl.read_bytes(), before)

    def test_duplicate_body_with_different_title(self):
        self.run_tool("--title", "一回目", "--date", "2026-12-20", "--body", "- 同じ本文。")
        before = self.cl.read_bytes()
        r = self.run_tool("--title", "二回目", "--date", "2026-12-21", "--body", "- 同じ本文。")
        self.assertEqual(r.returncode, 0)
        self.assertIn("duplicate", r.stdout)
        self.assertEqual(self.cl.read_bytes(), before)

    def test_entry_id_idempotency(self):
        args = ("--title", "作業", "--date", "2026-12-20",
                "--entry-id", "work-2026-12-20-001", "--body", "- 本文A。")
        self.assertEqual(self.run_tool(*args).returncode, 0)
        self.assertIn("<!-- vault-entry-id: work-2026-12-20-001 -->",
                      self.cl.read_text(encoding="utf-8"))
        before = self.cl.read_bytes()
        # Same ID, different title/body: still a duplicate.
        r = self.run_tool("--title", "別題", "--date", "2026-12-21",
                          "--entry-id", "work-2026-12-20-001", "--body", "- 本文B。")
        self.assertEqual(r.returncode, 0)
        self.assertIn("duplicate", r.stdout)
        self.assertEqual(self.cl.read_bytes(), before)

    def test_dry_run_does_not_write(self):
        before = self.cl.read_bytes()
        r = self.run_tool("--title", "dry", "--date", "2026-12-20",
                          "--body", "- 本文。", "--dry-run", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "dry-run")
        self.assertEqual(self.cl.read_bytes(), before)

    def test_crlf_preserved(self):
        self.cl.write_bytes(BASE.replace("\n", "\r\n").encode("utf-8"))
        r = self.run_tool("--title", "CRLF", "--date", "2026-12-20", "--body", "- 本文。")
        self.assertEqual(r.returncode, 0, r.stderr)
        raw = self.cl.read_bytes()
        self.assertIn(b"\r\n", raw)
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))  # no LF-only lines

    def test_bom_stripped(self):
        self.cl.write_bytes(b"\xef\xbb\xbf" + BASE.encode("utf-8"))
        r = self.run_tool("--title", "BOM", "--date", "2026-12-20",
                          "--body", "- 本文。", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)["bom_stripped"])
        self.assertFalse(self.cl.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_top_position(self):
        r = self.run_tool("--title", "先頭", "--date", "2026-12-20",
                          "--body", "- 本文。", "--position", "top")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = self.cl.read_text(encoding="utf-8")
        self.assertLess(text.index("### 2026-12-20: 先頭"),
                        text.index("### 2026-12-19: 既存エントリ"))
        self.assertLess(text.index("intro"), text.index("### 2026-12-20: 先頭"))

    def test_body_with_own_heading(self):
        r = self.run_tool("--body", "### 2026-12-20: 自前見出し\n\n- 本文。")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("### 2026-12-20: 自前見出し", self.cl.read_text(encoding="utf-8"))

    def test_errors_leave_file_unchanged(self):
        before = self.cl.read_bytes()
        for args in [
            ("--title", "x", "--date", "2026-13-40", "--body", "- 本文。"),
            ("--title", "x", "--date", "2026-12-20", "--body", "   "),
            ("--body", "- 見出しなし本文。"),
            ("--title", "x", "--date", "2026-12-20", "--entry-id", "bad id!",
             "--body", "- 本文。"),
        ]:
            r = self.run_tool(*args)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertEqual(self.cl.read_bytes(), before, args)

    def test_missing_changelog(self):
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "--changelog", str(self.dir / "nope.md"),
             "--title", "x", "--body", "- 本文。"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 2)
        self.assertFalse((self.dir / "nope.md").exists())

    def test_vault_option_with_root(self):
        root = self.dir / "awa-vault"
        root.mkdir()
        cl = root / "CHANGELOG_FactCheck.md"
        cl.write_text(BASE, encoding="utf-8")
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "--vault", "awa", "--vault-root", str(root),
             "--title", "vault指定", "--date", "2026-12-20", "--body", "- 本文。"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("vault指定", cl.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
