#!/usr/bin/env python3
"""Tests for sync_managed_skills.py. Run: python3 -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import sync_managed_skills as sync_mod  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class TestSyncManagedSkills(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, "custom-skills")
        self.repo = os.path.join(self.tmp.name, "skills")
        write(os.path.join(self.src, "bulk_edit_safety", "SKILL.md"),
              "# Bulk\n\nRead `~/workspace/custom-skills/anti_hallucination/SKILL.md`.\n")
        write(os.path.join(self.src, "bulk_edit_safety", "skill.yaml"),
              "name: bulk_edit_safety\ntitle: t\ndescription: d\n"
              "category: c\ninclude_in_prompt: false\n"
              "skill_improvement:\n  managed: true\n  rationale: 'internal'\n")
        write(os.path.join(self.src, "bulk_edit_safety", ".write-lock"), "")

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_reports_without_writing(self):
        result = sync_mod.sync_skill("bulk_edit_safety", self.src, self.repo,
                                     apply=False, delete=False)
        self.assertEqual(sorted(result["new"]), ["SKILL.md", "skill.yaml"])
        self.assertFalse(os.path.exists(
            os.path.join(self.repo, "vault", "bulk_edit_safety")))

    def test_apply_sanitizes_and_is_idempotent(self):
        sync_mod.sync_skill("bulk_edit_safety", self.src, self.repo,
                            apply=True, delete=False)
        dst = os.path.join(self.repo, "vault", "bulk_edit_safety")
        skill_md = open(os.path.join(dst, "SKILL.md"), encoding="utf-8").read()
        self.assertTrue(skill_md.startswith("---\nname: bulk_edit_safety\n"))
        self.assertIn("../anti_hallucination/SKILL.md", skill_md)
        yaml_text = open(os.path.join(dst, "skill.yaml"), encoding="utf-8").read()
        self.assertNotIn("rationale", yaml_text)
        self.assertFalse(os.path.exists(os.path.join(dst, ".write-lock")))
        again = sync_mod.sync_skill("bulk_edit_safety", self.src, self.repo,
                                    apply=False, delete=False)
        self.assertEqual((again["new"], again["changed"], again["deleted"]),
                         ([], [], []))
        self.assertEqual(again["identical"], 2)

    def test_overlay_is_added_once(self):
        source = "# Push\n\nbody\n"
        once = sync_mod.add_overlay(source, "vault_push_safety")
        self.assertIn("Do not push", once)
        self.assertEqual(sync_mod.add_overlay(once, "vault_push_safety"), once)
        self.assertEqual(sync_mod.add_overlay(source, "bulk_edit_safety"), source)

    def test_secret_scan_covers_paths_and_addresses(self):
        for text in ("/Users/someone/x", "/home/someone/x", "a.b@corp.co.jp",
                     "ghs_" + "a" * 24):
            self.assertTrue(sync_mod.SECRET_RE.search(text), text)
        for text in ("user@example.com", "~/workspace/skills/x"):
            self.assertFalse(sync_mod.SECRET_RE.search(text), text)


if __name__ == "__main__":
    unittest.main()
