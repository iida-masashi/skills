#!/usr/bin/env python3
"""Tests for audit_skill_references.py. Run: python3 -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import audit_skill_references as audit_mod  # noqa: E402


def make_repo(root, skills, readme_links, extra_readme=""):
    for cat, name, body in skills:
        d = os.path.join(root, cat, name)
        os.makedirs(d)
        with open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8") as fh:
            fh.write(f"---\nname: {name}\ndescription: test\n---\n{body}\n")
    links = "\n".join(f"| [`{n}`](./{c}/{n}/) |" for c, n in readme_links)
    with open(os.path.join(root, "README.md"), "w", encoding="utf-8") as fh:
        fh.write(links + "\n" + extra_readme)


class TestAuditSkillReferences(unittest.TestCase):
    def test_clean_repo_has_no_issues(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root,
                      [("vault", "alpha_skill", "`beta-skill` スキルと併用する。"),
                       ("vault", "beta-skill", "本文。")],
                      [("vault", "alpha_skill"), ("vault", "beta-skill")])
            result = audit_mod.audit(root, audit_mod.DEFAULT_ALLOW)
            self.assertEqual(result["skills"], 2)
            self.assertEqual(result["issues"], [])

    def test_missing_referenced_skill_is_reported(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root,
                      [("vault", "alpha_skill",
                        "調査の前に `missing_skill` を読んで適用する。")],
                      [("vault", "alpha_skill")])
            result = audit_mod.audit(root, audit_mod.DEFAULT_ALLOW)
            kinds = {(i["kind"], i["skill"]) for i in result["issues"]}
            self.assertIn(("referenced_skill_missing", "missing_skill"), kinds)

    def test_unlinked_skill_and_bad_readme_link_are_reported(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root,
                      [("vault", "alpha_skill", "本文。")],
                      [("vault", "ghost-skill")])
            result = audit_mod.audit(root, audit_mod.DEFAULT_ALLOW)
            kinds = {(i["kind"], i["skill"]) for i in result["issues"]}
            self.assertIn(("not_linked_from_readme", "alpha_skill"), kinds)
            self.assertIn(("readme_link_unresolved", "ghost-skill"), kinds)

    def test_every_referencing_file_is_listed(self):
        with tempfile.TemporaryDirectory() as root:
            make_repo(root,
                      [("vault", "alpha_skill",
                        "| 場面 | 読むスキル |\n|---|---|\n| 一括編集の長い説明の行 | `gone_skill` |"),
                       ("vault", "beta-skill", "本文。")],
                      [("vault", "alpha_skill"), ("vault", "beta-skill")])
            with open(os.path.join(root, "vault", "beta-skill", "skill.yaml"),
                      "w", encoding="utf-8") as fh:
                fh.write("description: gone_skill\n")
            result = audit_mod.audit(root, audit_mod.DEFAULT_ALLOW)
            [issue] = [i for i in result["issues"]
                       if i["kind"] == "referenced_skill_missing"]
            self.assertEqual(issue["skill"], "gone_skill")
            self.assertEqual(len(issue["referenced_from"]), 2)


if __name__ == "__main__":
    unittest.main()
