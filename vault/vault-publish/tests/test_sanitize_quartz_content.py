"""Tests for expand_ambiguous_basename_links (2026-12-30 shortest-alias 404).

Quartz "shortest" resolution fails when a note's old-full-path alias has
the same basename as the note itself (two slugs share the basename), so
basename wikilinks fall back to the vault root and 404. The sanitizer
rewrites only those links to full paths in the synced content/.
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sanitize_quartz_content import (  # noqa: E402
    dewikify_broken,
    expand_ambiguous_basename_links,
)


def make_content(base: Path) -> Path:
    c = base / "content"
    (c / "理論・研究" / "都市伝説・偽書" / "01_古史古伝・偽書").mkdir(parents=True)
    (c / "理論・研究" / "都市伝説・偽書" / "01_古史古伝・偽書" / "竹内文書と超古代文明.md").write_text(
        "---\naliases: [竹内文書, 理論・研究/都市伝説・偽書_専門ノート/旧分類/竹内文書と超古代文明]\n---\n# 竹内文書\n",
        encoding="utf-8",
    )
    (c / "理論・研究" / "都市伝説・偽書" / "唯一ノート.md").write_text(
        "---\naliases: [別名]\n---\n# 唯一\n", encoding="utf-8"
    )
    # 同名の実ノートが2件ある真正の曖昧ケース（書き換えない）
    (c / "a").mkdir()
    (c / "b").mkdir()
    (c / "a" / "同名.md").write_text("# a\n", encoding="utf-8")
    (c / "b" / "同名.md").write_text("# b\n", encoding="utf-8")
    (c / "hub.md").write_text(
        "---\naliases: [hub旧パス/hub]\n---\n"
        "[[竹内文書と超古代文明]] と [[竹内文書と超古代文明|表示]] と "
        "[[竹内文書と超古代文明#節]] と [[唯一ノート]] と [[同名]] と "
        "[[理論・研究/都市伝説・偽書/01_古史古伝・偽書/竹内文書と超古代文明]]\n"
        "| [[竹内文書と超古代文明]] | 表内 |\n"
        "| [[竹内文書と超古代文明\\|表内表示]] | 表内 |\n",
        encoding="utf-8",
    )
    return c


def test_expand():
    with tempfile.TemporaryDirectory() as td:
        c = make_content(Path(td))
        hub = c / "hub.md"
        before = hub.read_text(encoding="utf-8")
        files, links = expand_ambiguous_basename_links(c, dry_run=True)
        assert (files, links) == (1, 5), (files, links)
        assert hub.read_text(encoding="utf-8") == before, "dry-run must not write"
        files, links = expand_ambiguous_basename_links(c)
        assert (files, links) == (1, 5), (files, links)
        out = hub.read_text(encoding="utf-8")
        full = "理論・研究/都市伝説・偽書/01_古史古伝・偽書/竹内文書と超古代文明"
        assert f"[[{full}|竹内文書と超古代文明]]" in out
        assert f"[[{full}|表示]]" in out
        assert f"[[{full}#節|竹内文書と超古代文明]]" in out
        assert f"| [[{full}\\|竹内文書と超古代文明]] |" in out
        assert f"| [[{full}\\|表内表示]] |" in out
        # 唯一basename・真正の同名・既存フルパス・frontmatterは不変
        assert "[[唯一ノート]]" in out and "[[同名]]" in out
        assert "aliases: [hub旧パス/hub]" in out
        # 冪等: 再実行で追加の書き換えなし
        assert expand_ambiguous_basename_links(c) == (0, 0)


def test_dewikify_keeps_embeds():
    # 2027-01-01: ![[images/page_0001.jpg]] が dewikify で
    # "!images/page_0001.jpg" という文字列に化け、公開ページで画像が
    # 表示されなかった。埋め込みは対象外とし、通常の壊れたリンクだけ
    # 平文化する。
    with tempfile.TemporaryDirectory() as td:
        c = Path(td) / "content"
        (c / "images").mkdir(parents=True)
        (c / "images" / "page_0001.jpg").write_bytes(b"\xff\xd8\xff")
        (c / "note.md").write_text(
            "![[images/page_0001.jpg]]\n![[missing.png]]\n[[存在しないノート]]\n",
            encoding="utf-8",
        )
        files, links = dewikify_broken(c)
        assert (files, links) == (1, 1), (files, links)
        out = (c / "note.md").read_text(encoding="utf-8")
        assert "![[images/page_0001.jpg]]" in out
        assert "![[missing.png]]" in out
        assert "存在しないノート" in out and "[[" not in out.splitlines()[2]


if __name__ == "__main__":
    test_expand()
    test_dewikify_keeps_embeds()
    print("ok")
