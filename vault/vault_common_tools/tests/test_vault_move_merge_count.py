#!/usr/bin/env python3
"""Tests for vault_move.py / vault_merge_links.py / vault_count.py.

All tests run against a temporary mini-vault; real vaults are never touched.
Run: python3 -m unittest discover -s tests -v
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode() + b"\0")
            h.update(p.read_bytes() + b"\0")
    return h.hexdigest()


class MiniVaultTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "vault"
        (self.root / "理論" / "旧フォルダ_詳細").mkdir(parents=True)
        (self.root / "理論" / "旧フォルダ.md").write_text(
            "---\naliases: [旧フォルダ別名]\n---\n\n# 旧フォルダ\n", encoding="utf-8")
        (self.root / "理論" / "旧フォルダ_詳細" / "各論ノート.md").write_text(
            "---\ntitle: 各論\n---\n\n本文。[[旧題名]]へのリンク。\n", encoding="utf-8")
        (self.root / "理論" / "単独_詳細").mkdir()
        (self.root / "理論" / "単独_詳細" / "中身.md").write_text(
            "中身。\n", encoding="utf-8")
        (self.root / "理論" / "旧題名.md").write_text(
            "---\naliases:\n  - 旧別名\n---\n\n旧本文。\n", encoding="utf-8")
        (self.root / "理論" / "統合先.md").write_text(
            "---\naliases: [既存alias]\n---\n\n統合先本文。\n", encoding="utf-8")
        (self.root / "参照.md").write_text(
            "[[旧題名]]と[[旧題名|表示]]と[[旧題名#節]]と"
            "| [[旧題名\\|表内表示]] |、"
            "パス 理論/旧フォルダ_詳細/各論ノート を参照。\n", encoding="utf-8")
        (self.root / "CHANGELOG_FactCheck.md").write_text(
            "旧題名と理論/旧フォルダ_詳細/各論ノートの履歴。\n", encoding="utf-8")
        (self.root / "README.md").write_text(
            "専門ノート 99件、資料 3件。\n", encoding="utf-8")
        self.backup = Path(self.tmp.name) / "backup"

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, script, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / script),
             "--vault-root", str(self.root), *args],
            capture_output=True, text=True, encoding="utf-8")

    # ------------------------------------------------------------- move
    def test_scan_suffix_sibling_rule_and_dry_run_writes_nothing(self):
        before = tree_hash(self.root)
        plan = Path(self.tmp.name) / "plan.json"
        r = self.run_tool("vault_move.py", "--scan-suffix", "_詳細",
                          "--write-plan", str(plan), "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        result = json.loads(r.stdout)
        self.assertEqual(result["status"], "dry-run")
        moves = {m["old"]: m["new"] for m in result["moves"]}
        # sibling hub exists -> fallback suffix; no sibling -> strip
        self.assertEqual(moves["理論/旧フォルダ_詳細"], "理論/旧フォルダ_各論")
        self.assertEqual(moves["理論/単独_詳細"], "理論/単独")
        self.assertTrue(all(m["reason"] for m in result["moves"]))
        self.assertEqual(tree_hash(self.root), before)

    def test_move_apply_alias_refs_backup_changelog_untouched(self):
        plan = Path(self.tmp.name) / "plan.json"
        plan.write_text(json.dumps(
            {"理論/旧フォルダ_詳細": "理論/旧フォルダ_各論"},
            ensure_ascii=False), encoding="utf-8")
        # dry-run first: no change
        before = tree_hash(self.root)
        r = self.run_tool("vault_move.py", "--plan", str(plan), "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(tree_hash(self.root), before)
        # apply
        r = self.run_tool("vault_move.py", "--plan", str(plan), "--apply",
                          "--backup-dir", str(self.backup), "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        result = json.loads(r.stdout)
        self.assertEqual(result["status"], "applied")
        moved = self.root / "理論" / "旧フォルダ_各論" / "各論ノート.md"
        self.assertTrue(moved.is_file())
        self.assertFalse((self.root / "理論" / "旧フォルダ_詳細").exists())
        self.assertIn("理論/旧フォルダ_詳細/各論ノート",
                      moved.read_text(encoding="utf-8"))  # old-path alias
        ref = (self.root / "参照.md").read_text(encoding="utf-8")
        self.assertIn("理論/旧フォルダ_各論/各論ノート", ref)
        changelog = (self.root / "CHANGELOG_FactCheck.md").read_text(encoding="utf-8")
        self.assertIn("理論/旧フォルダ_詳細/各論ノート", changelog)  # history kept
        self.assertTrue((self.backup / "理論" / "旧フォルダ_詳細"
                         / "各論ノート.md").is_file())

    def test_move_collision_and_overlap_rejected(self):
        plan = Path(self.tmp.name) / "plan.json"
        plan.write_text(json.dumps(
            {"理論/旧題名.md": "理論/統合先.md"}, ensure_ascii=False),
            encoding="utf-8")
        before = tree_hash(self.root)
        r = self.run_tool("vault_move.py", "--plan", str(plan),
                          "--apply", "--backup-dir", str(self.backup), "--json")
        self.assertEqual(r.returncode, 2)
        self.assertIn("collision", r.stdout)
        self.assertEqual(tree_hash(self.root), before)

    def test_move_apply_requires_backup(self):
        plan = Path(self.tmp.name) / "plan.json"
        plan.write_text(json.dumps(
            {"理論/旧題名.md": "理論/新題名.md"}, ensure_ascii=False),
            encoding="utf-8")
        r = self.run_tool("vault_move.py", "--plan", str(plan), "--apply")
        self.assertEqual(r.returncode, 2)
        self.assertIn("backup", r.stderr)

    # ------------------------------------------------------------ merge
    def test_merge_links_dry_run_then_apply(self):
        before = tree_hash(self.root)
        r = self.run_tool("vault_merge_links.py", "--target", "理論/統合先.md",
                          "--from-file", str(self.root / "理論" / "旧題名.md"),
                          "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        result = json.loads(r.stdout)
        self.assertEqual(result["status"], "dry-run")
        self.assertIn("旧題名", result["aliases_to_add"])
        self.assertIn("旧別名", result["aliases_to_add"])  # harvested alias
        self.assertEqual(tree_hash(self.root), before)

        r = self.run_tool("vault_merge_links.py", "--target", "理論/統合先.md",
                          "--from-file", str(self.root / "理論" / "旧題名.md"),
                          "--apply", "--backup-dir", str(self.backup), "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        target = (self.root / "理論" / "統合先.md").read_text(encoding="utf-8")
        self.assertIn("既存alias", target)       # existing alias preserved
        self.assertIn("旧題名", target)
        self.assertIn("旧別名", target)
        ref = (self.root / "参照.md").read_text(encoding="utf-8")
        self.assertIn("[[統合先]]", ref)
        self.assertIn("[[統合先|表示]]", ref)     # display preserved
        self.assertIn("[[統合先#節]]", ref)       # anchor preserved
        self.assertIn("[[統合先\\|表内表示]]", ref)  # table escape kept
        self.assertNotIn("[[旧題名", ref)
        # old note left in place, changelog untouched
        self.assertTrue((self.root / "理論" / "旧題名.md").is_file())
        self.assertIn("旧題名", (self.root / "CHANGELOG_FactCheck.md")
                      .read_text(encoding="utf-8"))

    # ------------------------------------------------------------ count
    def test_count_read_only_and_mentions(self):
        before = tree_hash(self.root)
        r = self.run_tool("vault_count.py", "--scope", "理論",
                          "--mention-file", "README.md", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        result = json.loads(r.stdout)
        self.assertTrue(result["read_only"])
        count = result["counts"][0]
        self.assertEqual(count["recursive_md"], 5)
        self.assertEqual(count["direct_md"], 3)
        values = [m["value"] for m in result["count_mentions"]]
        self.assertEqual(values, [99, 3])
        self.assertEqual(tree_hash(self.root), before)


class ReplaceOutsideAliasesTest(unittest.TestCase):
    """Prefiltered replacement must match plain sequential semantics."""

    def setUp(self):
        sys.path.insert(0, str(SCRIPTS))
        import _vault_common
        self.replace = _vault_common.replace_outside_aliases

    def test_many_pairs_alias_lines_and_cascade(self):
        pairs = [(f"[[旧題名{i}]]", f"[[新題名{i}]]") for i in range(500)]
        pairs += [("資料/旧題名1", "資料/新題名1"),
                  ("旧題名2", "中間題名"), ("中間題名", "最終題名")]
        text = ("---\naliases: [\"資料/旧題名1\"]\n---\n"
                "[[旧題名1]] と 資料/旧題名1 と [[旧題名499]] と 旧題名2\n")
        new, count = self.replace(text, pairs)
        self.assertIn('aliases: ["資料/旧題名1"]', new)  # alias untouched
        self.assertIn("[[新題名1]] と 資料/新題名1 と [[新題名499]] と 最終題名", new)
        self.assertEqual(count, 5)

    def test_no_match_is_identity(self):
        pairs = [(f"[[旧題名{i}]]", f"[[新題名{i}]]") for i in range(100)]
        text = "関係ない本文\n"
        self.assertEqual(self.replace(text, pairs), (text, 0))


if __name__ == "__main__":
    unittest.main()
