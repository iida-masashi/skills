import json, subprocess, sys, tempfile
from pathlib import Path
SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
def run(name,vault,*extra):
    r=subprocess.run([sys.executable,str(SCRIPTS/name),str(vault),"--format","json",*extra],capture_output=True,text=True)
    assert r.returncode==0,r.stderr
    return json.loads(r.stdout)
def make_vault(base):
    v=Path(base)/"vault"; (v/"資料").mkdir(parents=True); (v/"_work").mkdir(); (v/".github"/"workflows").mkdir(parents=True)
    (v/"README.md").write_text("# Index\n[[NoteA]]\n",encoding="utf-8")
    (v/"NoteA.md").write_text("---\naliases: [Alpha]\n---\n# A\n[[資料/Evidence]] [[Missing]] [[NoteA.md]] [[Sub]]\n## 改訂履歴\n2026-12-20に再確認した結果\n",encoding="utf-8")
    (v/"notes"/"images").mkdir(parents=True)
    (v/"notes"/"images"/"page.jpg").write_bytes(b"\xff\xd8\xff")
    # 相対添付・相対ノートは解決済み、実在しない相対パスだけ未解決になる
    (v/"notes"/"Sub.md").write_text("# S\n![[images/page.jpg]] [[../NoteB]] [[images/missing.jpg]]\n",encoding="utf-8")
    (v/"NoteB.md").write_text("# B\n[[Alpha]]\n",encoding="utf-8")
    # 旧フルパスalias（basenameが現行と同じ）はQuartz shortest解決を壊す
    (v/"notes"/"Moved.md").write_text("---\naliases: [old/Moved]\n---\n# M\n",encoding="utf-8")
    (v/"Hub.md").write_text("# H\n[[Moved]]\n",encoding="utf-8")
    (v/"資料"/"Evidence.md").write_text("# E\n原文 https://example.com/x convMD 取得日 2026-12-20\n",encoding="utf-8")
    (v/"資料"/"Orphan.md").write_text("# unrelated\nno provenance\n",encoding="utf-8")
    (v/"CHANGELOG_FactCheck.md").write_text("# Changelog\n[[OldDeletedNote]]\n",encoding="utf-8")
    (v/"_work"/"_sync_to_quartz.py").write_text('MIRROR=[("資料","資料"),("CHANGELOG_FactCheck.md","CHANGELOG_FactCheck.md")]\n',encoding="utf-8")
    (v/".github"/"workflows"/"sync.yml").write_text('paths:\n  - "資料/**"\n  - "!CHANGELOG_FactCheck.md"\n',encoding="utf-8")
    return v
def test_all():
    with tempfile.TemporaryDirectory() as td:
        v=make_vault(td); before={p:p.read_bytes() for p in v.rglob("*") if p.is_file()}
        links=run("audit_links.py",v,"--source-dir","資料")
        assert links["counts"]["unresolved"]==2 and links["counts"]["md_suffix"]==1
        assert links["resolved_relative"]==2
        assert links["ignored_changelog_unresolved"]==1
        assert links["quartz_shortest_risk"]["links"]==1 and links["quartz_shortest_risk"]["targets"]==1
        assert links["unlinked_source_candidates"]==1
        hist=run("audit_history_evidence.py",v,"--source-dir","資料")
        assert hist["counts"]["history_heading"]==1
        assert hist["counts"]["evidence_no_url"]==1
        pub=run("audit_publication.py",v)
        row=[r for r in pub["top_level"] if r["entry"]=="CHANGELOG_FactCheck.md"][0]
        assert row["in_sync_script"] and row["workflow_negated"]
        assert pub["notes_not_mentioned_count"]>=1
        after={p:p.read_bytes() for p in v.rglob("*") if p.is_file()}
        assert before==after, "audit tools must not modify the vault"
if __name__=="__main__":
    test_all(); print("ok")
