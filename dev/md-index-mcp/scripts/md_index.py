#!/usr/bin/env python3
"""任意の Markdown フォルダから SQLite 索引（ノート・見出しチャンク FTS5・解決済みリンク）を作る。標準ライブラリのみ。

使い方:
    python md_index.py --root <MDフォルダ> [--full] [--db PATH] [--exclude DIR ...] [--source-prefix PFX ...]
    python md_index.py --root <MDフォルダ> --stats          # 索引の件数だけ表示

- 既定は差分更新（mtime+size が変わったノートだけ再索引）。--full で全件再構築。
- DB は既定で <root>/.md_index/index.db。フォルダ内に .gitignore（中身は *）を自動で置くので Git には載らない。
- 環境変数: MD_INDEX_ROOT / MD_INDEX_DB / MD_INDEX_EXCLUDE（カンマ区切り）/ MD_INDEX_SOURCE_PREFIXES（カンマ区切り）
- LLM・外部 API は使わない。
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import unquote

SCHEMA_VERSION = "1"
DEFAULT_EXCLUDE = (".git", ".md_index", ".obsidian", ".venv", "venv", "node_modules", "__pycache__", "_work", "templates")
MAX_BYTES = int(os.environ.get("MD_INDEX_MAX_BYTES", 3_000_000))  # これを超える .md は索引しない（巨大ログ等）

ATTACH_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".pdf", ".xlsx", ".xls", ".pptx", ".docx", ".csv", ".mp4", ".mp3")
FENCE = re.compile(r"^```.*?^```", re.S | re.M)
INLINE_CODE = re.compile(r"(`+).+?\1", re.S)
WIKILINK = re.compile(r"\[\[([^\]\|#\n]+)(?:#[^\]\|\n]*)?(?:\|[^\]\n]*)?\]\]")
MDLINK = re.compile(r"(?<!!)\[[^\]\n]*\]\(([^)\s]+?)(?:\s+\"[^\"]*\")?\)")
HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")
_RUN = re.compile(r"\w{2,}")


def nfc(x: str) -> str:
    return unicodedata.normalize("NFC", x)


def _split_env(name: str) -> list[str]:
    return [x.strip() for x in os.environ.get(name, "").split(",") if x.strip()]


class Config:
    """root / db / 除外 / 一次資料プレフィックスの組。CLI と MCP サーバで同じ解決規則を使う。"""

    def __init__(self, root: str | Path | None = None, db: str | Path | None = None,
                 exclude: list[str] | None = None, source_prefixes: list[str] | None = None):
        r = root or os.environ.get("MD_INDEX_ROOT")
        if not r:
            raise SystemExit("--root（または環境変数 MD_INDEX_ROOT）で Markdown フォルダを指定してください")
        self.root = Path(r).expanduser().resolve()
        if not self.root.is_dir():
            raise SystemExit(f"フォルダがありません: {self.root}")
        d = db or os.environ.get("MD_INDEX_DB")
        self.db = Path(d).expanduser().resolve() if d else self.root / ".md_index" / "index.db"
        self.exclude = set(DEFAULT_EXCLUDE) | set(exclude or []) | set(_split_env("MD_INDEX_EXCLUDE"))
        self.source_prefixes = tuple(source_prefixes or _split_env("MD_INDEX_SOURCE_PREFIXES"))
        self.lock = self.db.with_name(self.db.stem + ".lock")

    def tier(self, path: str) -> str:
        return "sources" if self.source_prefixes and path.startswith(self.source_prefixes) else "core"


def list_md_files(cfg: Config) -> list[str]:
    out: list[str] = []
    for dp, dns, fns in os.walk(cfg.root):
        dns[:] = [d for d in dns if d not in cfg.exclude and not d.startswith(".")]
        rel = Path(dp).relative_to(cfg.root).as_posix()
        for fn in fns:
            if fn.lower().endswith(".md") and not fn.startswith("."):
                out.append(fn if rel == "." else f"{rel}/{fn}")
    return sorted(out)


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """最小限の frontmatter 解釈（title / aliases / tags）。PyYAML 非依存。"""
    t = text.lstrip("﻿")
    if not t.startswith("---"):
        return {}, text
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n?", t, re.S)
    if not m:
        return {}, text
    fm: dict = {}
    cur = None
    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if km:
            cur = km.group(1)
            v = km.group(2).strip()
            if v.startswith("[") and v.endswith("]"):
                fm[cur] = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
            elif v:
                fm[cur] = v.strip("'\"")
            else:
                fm[cur] = []
        elif cur and re.match(r"^\s*-\s+", line) and isinstance(fm.get(cur), list):
            fm[cur].append(re.sub(r"^\s*-\s+", "", line).strip().strip("'\""))
    return fm, t[m.end():]


def split_sections(body: str) -> list[tuple[str, str]]:
    """見出し（# 〜 ####）単位に分割。mermaid フェンスは除き、他のフェンス内の # 行は見出しにしない。"""
    sections: list[tuple[str, list[str]]] = [("", [])]
    fence: str | None = None
    for line in body.splitlines():
        st = line.lstrip()
        if st.startswith("```"):
            if fence is None:
                fence = "mermaid" if st[3:].strip().lower().startswith("mermaid") else "other"
            else:
                fence = None
            continue
        if fence == "mermaid":
            continue
        if fence == "other":
            sections[-1][1].append(line)
            continue
        m = HEADING.match(line)
        if m:
            sections.append((m.group(2), []))
        else:
            sections[-1][1].append(line)
    return [(h, "\n".join(ls).strip()) for h, ls in sections if h or "".join(ls).strip()]


def make_summary(body: str) -> str:
    for para in re.split(r"\n\s*\n", FENCE.sub("", body)):
        p = para.strip()
        if not p or p.startswith((">", "#", "|", "---", "<", "!", "![")):
            continue
        p = re.sub(r"\[\[([^\]\|]+)\|([^\]]+)\]\]", r"\2", p)
        p = re.sub(r"\[\[([^\]]+)\]\]", r"\1", p)
        p = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", p)
        p = re.sub(r"[*_`]", "", p)
        return re.sub(r"\s+", " ", p)[:160]
    return ""


def init_db(con: sqlite3.Connection) -> None:
    try:
        con.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE IF NOT EXISTS notes(
              path TEXT PRIMARY KEY, base TEXT, title TEXT, tier TEXT, folder TEXT,
              mtime REAL, size INTEGER, summary TEXT, tags TEXT, aliases TEXT, headings TEXT,
              chunk_lo INTEGER, chunk_hi INTEGER);  -- chunks の rowid 範囲（FTS 表は path で引けないため）
            CREATE INDEX IF NOT EXISTS ix_notes_base ON notes(base);
            CREATE TABLE IF NOT EXISTS links(src TEXT, raw TEXT, dst TEXT);
            CREATE INDEX IF NOT EXISTS ix_links_src ON links(src);
            CREATE INDEX IF NOT EXISTS ix_links_dst ON links(dst);
            -- trigram: 3文字以上の語（日本語・英語とも部分一致）
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(
              path UNINDEXED, tier UNINDEXED, heading, body, tokenize='trigram');
            -- 2文字語用: trigram は3文字未満を引けないので、重なる2文字トークンの索引を別に持つ
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_bi USING fts5(
              t, content='', contentless_delete=1, tokenize='unicode61 remove_diacritics 0');
            """
        )
    except sqlite3.OperationalError as e:
        raise SystemExit(f"SQLite {sqlite3.sqlite_version} は FTS5 trigram / contentless_delete に未対応です（3.43 以上が必要）: {e}")


def bigrams(text: str) -> str:
    out: list[str] = []
    for run in _RUN.findall(text):
        out.extend(run[i:i + 2] for i in range(len(run) - 1))
    return " ".join(out)


def add_chunk(con: sqlite3.Connection, path: str, tier: str, heading: str, body: str) -> int:
    cur = con.execute("INSERT INTO chunks(path,tier,heading,body) VALUES(?,?,?,?)", (path, tier, heading, body))
    con.execute("INSERT INTO chunks_bi(rowid,t) VALUES(?,?)", (cur.lastrowid, bigrams(heading + " " + body)))
    return cur.lastrowid


def extract_links(body: str) -> list[str]:
    """wikilink と、相対パスの Markdown リンク（.md 宛て）を返す。http/mailto・画像・コード内は除く。"""
    clean = INLINE_CODE.sub("", FENCE.sub("", body))
    raws = [m.group(1).strip().rstrip("\\").strip() for m in WIKILINK.finditer(clean)]
    raws = [r for r in raws if not r.lower().endswith(ATTACH_EXT)]  # ![[x.png]] など添付の埋め込みはリンクに数えない
    for m in MDLINK.finditer(clean):
        target = unquote(m.group(1).split("#")[0]).strip("<>")
        if target and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) and target.lower().endswith(".md"):
            raws.append("./" + target if not target.startswith(("./", "../", "/")) else target)
    return [r for r in raws if r]


def build(cfg: Config, full: bool, quiet: bool = False) -> dict:
    t0 = time.time()
    db = cfg.db
    db.parent.mkdir(parents=True, exist_ok=True)
    gi = db.parent / ".gitignore"
    if db.parent.name == ".md_index" and not gi.exists():
        gi.write_text("*\n", encoding="utf8")
    if full and db.exists():
        for ext in ("", "-wal", "-shm"):
            Path(str(db) + ext).unlink(missing_ok=True)
    con = sqlite3.connect(db, timeout=60)
    init_db(con)
    ver = (con.execute("SELECT v FROM meta WHERE k='schema'").fetchone() or [None])[0]
    if ver not in (None, SCHEMA_VERSION):  # スキーマ変更時は作り直す
        con.close()
        return build(cfg, True, quiet)

    files = list_md_files(cfg)
    known = {r[0]: (r[1], r[2]) for r in con.execute("SELECT path, mtime, size FROM notes")}
    gone = set(known) - set(files)
    changed: list[str] = []
    for p in files:
        try:
            st = (cfg.root / p).stat()
        except FileNotFoundError:
            continue
        if st.st_size > MAX_BYTES:
            continue
        if p not in known or known[p] != (st.st_mtime, st.st_size):
            changed.append(p)

    for p in list(gone) + changed:
        con.execute("DELETE FROM notes WHERE path=?", (p,))
        con.execute("DELETE FROM links WHERE src=?", (p,))
        con.execute("DELETE FROM chunks_bi WHERE rowid IN (SELECT rowid FROM chunks WHERE path=?)", (p,))
        con.execute("DELETE FROM chunks WHERE path=?", (p,))

    raw_links: dict[str, list[str]] = {}
    for p in changed:
        fp = cfg.root / p
        try:
            text = fp.read_bytes().decode("utf-8", "replace")
            st = fp.stat()
        except FileNotFoundError:
            continue
        fm, body = parse_frontmatter(text)
        secs = split_sections(body)
        h1 = next((h for h, _ in secs if h), "")
        title = (fm.get("title") if isinstance(fm.get("title"), str) else "") or h1 or Path(p).stem
        tier = cfg.tier(p)
        tags = fm.get("tags", [])
        aliases = fm.get("aliases", [])
        heads = [h for h, _ in secs if h]
        con.execute(
            "INSERT INTO notes(path,base,title,tier,folder,mtime,size,summary,tags,aliases,headings) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (p, Path(p).stem, title, tier, p.split("/")[0] if "/" in p else "", st.st_mtime, st.st_size,
             make_summary(body), ",".join(tags) if isinstance(tags, list) else str(tags),
             "|".join(aliases) if isinstance(aliases, list) else str(aliases), "\n".join(heads)),
        )
        # frontmatter の別名・タグ・ファイル名は本文に現れないことが多いので、専用チャンクとして索引に入れる
        meta_body = " ".join(x for x in (
            " / ".join(aliases) if isinstance(aliases, list) else str(aliases),
            " ".join(tags) if isinstance(tags, list) else str(tags), Path(p).stem) if x)
        lo = hi = add_chunk(con, p, tier, title, meta_body)
        for h, b in secs:
            hi = add_chunk(con, p, tier, h, b)
        con.execute("UPDATE notes SET chunk_lo=?, chunk_hi=? WHERE path=?", (lo, hi, p))
        raw_links[p] = extract_links(body)

    # リンク解決: basename / alias / パス（.md 省略可）/ 相対パス → path
    by_base: dict[str, list[str]] = {}
    for path, base, aliases in con.execute("SELECT path, base, aliases FROM notes"):
        by_base.setdefault(nfc(base), []).append(path)
        for a in filter(None, (aliases or "").split("|")):
            by_base.setdefault(nfc(a), []).append(path)
    paths_nfc = {nfc(p): p for p in files}

    def resolve(src: str, raw: str) -> str | None:
        r = nfc(raw[:-3] if raw.lower().endswith(".md") else raw)
        if raw.startswith(("./", "../", "/")):  # 相対・ルート相対パス
            base_dir = "" if raw.startswith("/") else str(Path(src).parent.as_posix())
            joined = os.path.normpath(os.path.join(base_dir, r.lstrip("/"))).replace("\\", "/")
            return paths_nfc.get(nfc(joined) + ".md")
        if r + ".md" in paths_nfc:
            return paths_nfc[r + ".md"]
        cands = by_base.get(r.split("/")[-1], [])
        if not cands:
            return None
        same = [c for c in cands if c.split("/")[:-1] == src.split("/")[:-1]]
        return (same or cands)[0]

    for src, raws in raw_links.items():
        con.executemany("INSERT INTO links VALUES(?,?,?)", [(src, r, resolve(src, r)) for r in dict.fromkeys(raws)])
    if changed or gone:  # 追加・削除したノートに向く既存リンクの再解決
        paths = set(files)
        for src, raw in con.execute("SELECT src, raw FROM links WHERE dst IS NULL").fetchall():
            d = resolve(src, raw)
            if d:
                con.execute("UPDATE links SET dst=? WHERE src=? AND raw=?", (d, src, raw))
        for src, raw, dst in con.execute("SELECT src, raw, dst FROM links WHERE dst IS NOT NULL").fetchall():
            if dst not in paths:
                con.execute("UPDATE links SET dst=? WHERE src=? AND raw=?", (resolve(src, raw), src, raw))

    con.execute("INSERT OR REPLACE INTO meta VALUES('schema',?)", (SCHEMA_VERSION,))
    con.commit()
    n, c, l, unr = (con.execute(q).fetchone()[0] for q in (
        "SELECT COUNT(*) FROM notes", "SELECT COUNT(*) FROM chunks",
        "SELECT COUNT(*) FROM links", "SELECT COUNT(*) FROM links WHERE dst IS NULL"))
    con.close()
    stats = {"notes": n, "chunks": c, "links": l, "unresolved": unr, "changed": changed, "gone": sorted(gone),
             "seconds": time.time() - t0}
    if not quiet:
        print(f"index: notes={n} chunks={c} links={l} unresolved={unr} "
              f"(changed={len(changed)} removed={len(gone)}) {stats['seconds']:.1f}s db={db.stat().st_size/1e6:.1f}MB")
    return stats


def schema_ok(db: Path) -> bool:
    if not db.exists():
        return False
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        v = (con.execute("SELECT v FROM meta WHERE k='schema'").fetchone() or [None])[0]
        con.close()
        return v == SCHEMA_VERSION
    except sqlite3.Error:
        return False


# ---- 更新の一本化（ロック・スロットル） ----
LOCK_STALE_SEC = 300
THROTTLE_SEC = float(os.environ.get("MD_INDEX_REFRESH_THROTTLE", "5"))
_last_check = 0.0


def _acquire(lock: Path) -> bool:
    lock.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > LOCK_STALE_SEC:  # 異常終了の残骸
                    lock.unlink()
                    continue
            except OSError:
                pass
            return False
    return False


def refresh(cfg: Config, full: bool = False) -> dict | None:
    """索引を更新して統計を返す。別プロセスが更新中なら None（その結果を読めばよい）。"""
    cfg.db.parent.mkdir(parents=True, exist_ok=True)
    if not _acquire(cfg.lock):
        return None
    try:
        return build(cfg, full, quiet=True)
    finally:
        cfg.lock.unlink(missing_ok=True)


def ensure_fresh(cfg: Config) -> None:
    """MCP の各ツール呼び出しの前に呼ぶ。数秒おきに差分だけを更新する（変更なしなら約 0.2 秒）。"""
    global _last_check
    now = time.monotonic()
    if now - _last_check < THROTTLE_SEC:
        return
    _last_check = now
    if not schema_ok(cfg.db):
        return
    try:
        refresh(cfg, False)
    except Exception:  # 更新に失敗しても既存の索引で検索は続ける
        pass


def summary(stats: dict | None) -> str:
    if stats is None:
        return "別のプロセスが更新中です。少し待ってから再実行してください。"
    return (f"更新: ノート {stats['notes']} 件（変更 {len(stats['changed'])}・削除 {len(stats['gone'])}）、"
            f"未解決リンク {stats['unresolved']} 件、{stats['seconds']:.1f} 秒")


def add_cli_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--root", help="Markdown フォルダ（既定: 環境変数 MD_INDEX_ROOT）")
    ap.add_argument("--db", help="索引 DB のパス（既定: <root>/.md_index/index.db）")
    ap.add_argument("--exclude", nargs="*", default=[], help="除外するフォルダ名（既定の除外に追加）")
    ap.add_argument("--source-prefix", nargs="*", default=[], dest="source_prefix",
                    help="一次資料として扱うパスの先頭（例: sources/ 資料/）。scope='sources' で絞れる")


def config_from_args(a: argparse.Namespace) -> Config:
    return Config(a.root, a.db, a.exclude, a.source_prefix)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_cli_args(ap)
    ap.add_argument("--full", action="store_true", help="全件再構築")
    ap.add_argument("--stats", action="store_true", help="更新せず、索引の件数だけ表示")
    a = ap.parse_args()
    cfg = config_from_args(a)
    if a.stats:
        if not schema_ok(cfg.db):
            sys.exit(f"索引がありません（または古い）: {cfg.db}")
        c = sqlite3.connect(f"file:{cfg.db}?mode=ro", uri=True)
        print("notes=%d chunks=%d links=%d unresolved=%d db=%.1fMB" % (
            *(c.execute(q).fetchone()[0] for q in (
                "SELECT COUNT(*) FROM notes", "SELECT COUNT(*) FROM chunks",
                "SELECT COUNT(*) FROM links", "SELECT COUNT(*) FROM links WHERE dst IS NULL")),
            cfg.db.stat().st_size / 1e6))
    else:
        if not _acquire(cfg.lock):
            sys.exit("別のプロセスが更新中です（ロック: %s）" % cfg.lock)
        try:
            build(cfg, a.full or not schema_ok(cfg.db))
        finally:
            cfg.lock.unlink(missing_ok=True)
