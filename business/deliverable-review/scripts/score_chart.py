"""5指標スコア（各20点・計100点）のレーダーチャートを SVG で描く。

外部ライブラリを使わない（Docker イメージに描画ライブラリを足さないため）。

CLI（Claude Code が書いた採点 JSON から SVG を作る）:
    py scripts/score_chart.py <scores.json> <out.svg>
scores.json は {"scores": {"logic": {"score": 14, "reason": "..."}, ...}} か
{"logic": 14, ...} のどちらでもよい。
"""
from __future__ import annotations

import json
import math
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from llm_review import SCORE_AXES, SCORE_MAX, parse_scores

_WIDTH = 560   # 左右のラベル（2行に折った後の各行）が収まる幅
_SIZE = 380    # 描画領域の高さ
_CX = _WIDTH / 2
_CENTER = _SIZE / 2
_RADIUS = 125
_INK = "#1f2933"
_GRID = "#c9d1d9"
_FILL = "#2563eb"


def _point(i: int, n: int, r: float) -> tuple[float, float]:
    angle = -math.pi / 2 + 2 * math.pi * i / n
    return _CX + r * math.cos(angle), _CENTER + r * math.sin(angle)


def _label_lines(label: str) -> list[str]:
    """「文章の具体性（非SLOP）」のような長いラベルを括弧の前で2行に折る。"""
    head, sep, tail = label.partition("（")
    return [head, sep + tail] if sep and head else [label]


def _poly(points: list[tuple[float, float]]) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def render_radar_svg(scores: dict[str, tuple[int, str]]) -> str:
    """scores: axis -> (点, 理由)。欠けた指標は 0 点として描く。"""
    axes = [(k, label) for k, label, _ in SCORE_AXES]
    n = len(axes)
    total = sum(scores.get(k, (0, ""))[0] for k, _ in axes)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_WIDTH} {_SIZE + 30}" '
        f'width="100%" style="max-width:{_WIDTH}px" font-family="sans-serif" role="img" '
        f'aria-label="5指標スコア 合計{total}点">',
    ]
    for step in (5, 10, 15, 20):
        ring = [_point(i, n, _RADIUS * step / SCORE_MAX) for i in range(n)]
        parts.append(f'<polygon points="{_poly(ring)}" fill="none" stroke="{_GRID}" stroke-width="1"/>')
    for i in range(n):
        x, y = _point(i, n, _RADIUS)
        parts.append(f'<line x1="{_CX}" y1="{_CENTER}" x2="{x:.1f}" y2="{y:.1f}" '
                     f'stroke="{_GRID}" stroke-width="1"/>')
    data = [_point(i, n, _RADIUS * scores.get(k, (0, ""))[0] / SCORE_MAX)
            for i, (k, _) in enumerate(axes)]
    parts.append(f'<polygon points="{_poly(data)}" fill="{_FILL}" fill-opacity="0.25" '
                 f'stroke="{_FILL}" stroke-width="2"/>')
    for x, y in data:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{_FILL}"/>')
    for i, (k, label) in enumerate(axes):
        x, y = _point(i, n, _RADIUS + 26)
        anchor = "middle" if abs(x - _CX) < 5 else ("start" if x > _CX else "end")
        score = scores.get(k, (0, ""))[0]
        lines = _label_lines(label)
        if y < _CENTER - _RADIUS:  # 真上のラベルはチャートに重ならないよう上へ伸ばす
            y -= 15 * len(lines)
        for j, line in enumerate(lines):
            parts.append(f'<text x="{x:.1f}" y="{y + 15 * j:.1f}" text-anchor="{anchor}" '
                         f'font-size="12" fill="{_INK}">{escape(line)}</text>')
        parts.append(f'<text x="{x:.1f}" y="{y + 15 * len(lines):.1f}" text-anchor="{anchor}" '
                     f'font-size="12" font-weight="bold" fill="{_INK}">{score}/{SCORE_MAX}</text>')
    parts.append(f'<text x="{_CX}" y="{_SIZE + 20}" text-anchor="middle" font-size="15" '
                 f'font-weight="bold" fill="{_INK}">合計 {total} / {SCORE_MAX * n}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def score_table_md(scores: dict[str, tuple[int, str]]) -> list[str]:
    """Markdown の採点表（行のリスト）。"""
    lines = ["| 指標 | 点 | 理由 |", "|---|---:|---|"]
    for k, label, _ in SCORE_AXES:
        score, reason = scores.get(k, (0, "（採点なし）"))
        lines.append(f"| {label} | {score}/{SCORE_MAX} | {reason.replace('|', '/')} |")
    total = sum(scores.get(k, (0, ""))[0] for k, _, _ in SCORE_AXES)
    lines.append(f"| **合計** | **{total}/{SCORE_MAX * len(SCORE_AXES)}** | |")
    return lines


def main() -> None:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    scores = parse_scores(data.get("scores", data))
    if len(scores) != len(SCORE_AXES):
        missing = [k for k, _, _ in SCORE_AXES if k not in scores]
        print(f"ERROR: 採点が欠けています: {missing}", file=sys.stderr)
        sys.exit(2)
    Path(sys.argv[2]).write_text(render_radar_svg(scores), encoding="utf-8")
    print("\n".join(score_table_md(scores)))
    print(sys.argv[2])


if __name__ == "__main__":
    main()
