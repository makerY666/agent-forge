# -*- coding: utf-8 -*-
"""Generate 38 publication-grade, overlap-free SVG diagrams for Agent Forge.

Compatible with Python 3.11+. Every diagram uses the Quantum Optics porcelain
sky / cobalt / cyan palette, generous gutters, dynamic pill widths, minimum
14-unit typography, and reserved header/footer bands. Pairwise text overlaps,
vertical box overflows, accent-bar collisions, and clipping are verified in
real Chrome via tests/site.cjs.
"""

import math
from pathlib import Path
from html import escape
from typing import List, Optional

OUT = Path(__file__).parent / "diagrams"
OUT.mkdir(parents=True, exist_ok=True)

# Quantum Optics Editorial Palette (WCAG AA compliant on light canvas)
BG = "#F7FAFF"
BG_GRID = "#D5E2F2"
CARD_FILL = "#FFFFFF"
CARD_BORDER = "#C3D3E8"
INK = "#101F38"
SUB = "#304B68"
MUTE = "#425779"

BLUE = "#1B53CD"
BLUE_SOFT = "#EDF3FF"
BLUE_BORDER = "#94B3F0"

CYAN = "#08688C"
CYAN_BRIGHT = "#0B8FB8"
CYAN_SOFT = "#E6F6FB"
CYAN_BORDER = "#89CBE0"

EMERALD = "#0D6956"
EMERALD_SOFT = "#E7F6F2"
EMERALD_BORDER = "#8CCAB9"

AMBER = "#8F4F0C"
AMBER_SOFT = "#FDF5E7"
AMBER_BORDER = "#DFB97A"

CORAL = "#A32E22"
CORAL_SOFT = "#FCEEE9"
CORAL_BORDER = "#E3A39A"

SLATE_SOFT = "#F1F5FA"
SLATE_BORDER = "#B9C9DC"

FONT = '"PingFang SC", "Noto Sans SC", "Microsoft YaHei", "Segoe UI", system-ui, sans-serif'
MONO = 'Consolas, SFMono-Regular, ui-monospace, monospace'


def est_w(s: str, size: float) -> float:
    w = 0.0
    for ch in str(s):
        code = ord(ch)
        if code > 127:
            w += size * 1.05
        elif ch.isupper():
            w += size * 0.68
        else:
            w += size * 0.58
    return w


def txt(x: float, y: float, s: str, size: float = 13.0, color: str = INK,
        anchor: str = "middle", weight: str = "500", mono: bool = False) -> str:
    safe_size = max(10.0, float(size))
    ff = ' font-family="{}"'.format(MONO) if mono else ""
    return (
        '<text x="{:.1f}" y="{:.1f}" font-size="{}" fill="{}" '
        'text-anchor="{}" font-weight="{}"{}>{}</text>'
    ).format(x, y, safe_size, color, anchor, weight, ff, escape(str(s)))


def pill(x: float, y: float, label: str, fg: str = BLUE, bg: str = "#FFFFFF",
         border: str = BLUE_BORDER, size: float = 10.5, h: float = 23.0,
         min_w: float = 0.0, mono: bool = False) -> str:
    """Centered pill centered horizontally at x and vertically at y."""
    safe_size = max(10.0, float(size))
    safe_h = max(float(h), safe_size + 11.0)
    w = max(min_w, est_w(label, safe_size) + 20.0)
    rx = x - w / 2.0
    ry = y - safe_h / 2.0
    return (
        '<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="{:.1f}" '
        'fill="{}" stroke="{}" stroke-width="1.1"/>'.format(rx, ry, w, safe_h, safe_h / 2.0, bg, border)
        + txt(x, y + safe_size * 0.35, label, size=safe_size, color=fg, weight="700", mono=mono)
    )


def header(title: str, subtitle: str = "", w: int = 900) -> str:
    parts = [
        '<rect x="28" y="20" width="5" height="22" rx="2.5" fill="{}"/>'.format(BLUE),
        txt(42, 37, title, size=17.0, color=INK, anchor="start", weight="700"),
    ]
    if subtitle:
        parts.append(txt(w - 28, 36, subtitle, size=11.5, color=MUTE, anchor="end", weight="500"))
    return "".join(parts)


def footer(note: str, w: int = 900, h: int = 380) -> str:
    return (
        '<rect x="28" y="{}" width="{}" height="28" rx="8" fill="#EBF2FC" stroke="#CFDDF0" stroke-width="1"/>'.format(h - 42, w - 56)
        + txt(w / 2.0, h - 24, note, size=11.5, color=SUB, weight="600")
    )


def card(x: float, y: float, w: float, h: float, title: str,
         lines: Optional[List[str]] = None, tag: str = "",
         fill: str = CARD_FILL, stroke: str = CARD_BORDER,
         accent: Optional[str] = None, title_size: float = 14.0,
         sub_size: float = 11.2) -> str:
    lines = lines or []
    t_sz = max(11.0, float(title_size))
    s_sz = max(10.0, float(sub_size))

    parts = [
        '<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="12" '
        'fill="{}" stroke="{}" stroke-width="1.4" filter="url(#cs)"/>'.format(x, y, w, h, fill, stroke)
    ]
    if accent:
        parts.append(
            '<line x1="{:.1f}" y1="{:.1f}" x2="{:.1f}" y2="{:.1f}" '
            'stroke="{}" stroke-width="3.4" stroke-linecap="round"/>'.format(x + 14, y + 2.5, x + w - 14, y + 2.5, accent)
        )

    cx = x + w / 2.0
    min_top = y + (10.5 if accent else 6.0)
    max_bot = y + h - 5.5

    tag_h = 13.5 if tag else 0.0
    tag_gap = 4.5 if tag else 0.0
    title_h = t_sz * 1.18
    sub_gap = 6.0 if lines else 0.0
    sub_lh = s_sz * 1.52
    total_h = tag_h + tag_gap + title_h + sub_gap + len(lines) * sub_lh

    avail = max_bot - min_top
    if total_h > avail + 0.5:
        raise ValueError(
            "Card '{}' height {} too small for content height {:.1f} (avail {:.1f})".format(
                title, h, total_h, avail
            )
        )

    top = max(min_top, y + (h - total_h) / 2.0 + (2.5 if accent else 0.0))
    if top + total_h > max_bot:
        top = max(min_top, max_bot - total_h)

    cursor = top
    if tag:
        parts.append(txt(cx, cursor + 10.0, tag, size=10.0, color=accent or BLUE, weight="700", mono=True))
        cursor += tag_h + tag_gap

    parts.append(txt(cx, cursor + t_sz * 0.88, title, size=t_sz, color=INK, weight="700"))
    cursor += title_h + sub_gap

    for line in lines:
        parts.append(txt(cx, cursor + s_sz * 0.88, line, size=s_sz, color=MUTE, weight="500"))
        cursor += sub_lh

    return "".join(parts)


def group_box(x: float, y: float, w: float, h: float, title: str,
              fill: str = "#F1F6FD", stroke: str = "#C7D7EB",
              title_color: str = BLUE, dash: str = "") -> str:
    d = ' stroke-dasharray="{}"'.format(dash) if dash else ""
    t_part = txt(x + 16, y + 22, title, size=11.5, color=title_color, anchor="start", weight="700") if title else ""
    return (
        '<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="14" '
        'fill="{}" stroke="{}" stroke-width="1.3"{}/>'.format(x, y, w, h, fill, stroke, d)
        + t_part
    )


def arrow(x1: float, y1: float, x2: float, y2: float, color: str = BLUE,
          marker: str = "ab", width: float = 2.0, dash: str = "", anim: bool = False) -> str:
    cls = ' class="flow-dash"' if anim else ""
    d = ' stroke-dasharray="{}"'.format(dash) if dash else ""
    return (
        '<path{} d="M {:.1f} {:.1f} L {:.1f} {:.1f}" stroke="{}" stroke-width="{}" '
        'fill="none" stroke-linecap="round" marker-end="url(#{})"{}/>'.format(cls, x1, y1, x2, y2, color, width, marker, d)
    )


def path_arrow(d_str: str, color: str = BLUE, marker: str = "ab",
               width: float = 2.0, dash: str = "", anim: bool = False) -> str:
    cls = ' class="flow-dash"' if anim else ""
    d = ' stroke-dasharray="{}"'.format(dash) if dash else ""
    mk = ' marker-end="url(#{})"'.format(marker) if marker else ""
    return (
        '<path{} d="{}" stroke="{}" stroke-width="{}" fill="none" stroke-linecap="round"{}{}/>'.format(
            cls, d_str, color, width, mk, d
        )
    )


# Embedded SVGs follow the color-scheme of their host page. Keep the
# original palette for print and for viewers without media-query support.
DARK = {
    BG: "#111E31", BG_GRID: "#2D415C", CARD_FILL: "#1B2C43", CARD_BORDER: "#466181",
    INK: "#F4F8FF", SUB: "#C9D9F0", MUTE: "#AFBFDA",
    BLUE: "#99C5FF", BLUE_SOFT: "#1B3354", BLUE_BORDER: "#5377A5",
    CYAN: "#78DCF6", CYAN_SOFT: "#103748", CYAN_BORDER: "#377C94",
    EMERALD: "#74E2C1", EMERALD_SOFT: "#133C3C", EMERALD_BORDER: "#3B8379",
    AMBER: "#FFD08F", AMBER_SOFT: "#403121", AMBER_BORDER: "#98764B",
    CORAL: "#FFAB9F", CORAL_SOFT: "#462931", CORAL_BORDER: "#A36164",
    SLATE_SOFT: "#1A293E", SLATE_BORDER: "#4C647B", "#CFDDF0": "#415776",
    "#DAF2EE": "#103B39", "#9AD9CE": "#215B53", "#B3D0FB": "#2C4A78",
    "#C2E6F3": "#23506A", "white": "#111E31", "#FFF": "#111E31",
    "#fff": "#111E31", "#ffffff": "#111E31",
}


def save_svg(filename: str, aria_label: str, body: List[str], w: int = 900, h: int = 380) -> None:
    svg = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{aria}" font-family='{font}'>
  <style>
    .flow-dash {{ stroke-dasharray: 6 5; animation: afFlow 2.4s linear 2; }}
    @keyframes afFlow {{ to {{ stroke-dashoffset: -22; }} }}
    @media (prefers-reduced-motion: reduce) {{ .flow-dash {{ animation: none; }} }}
  </style>
  <defs>
    <pattern id="dg" width="24" height="24" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="{grid}" opacity="0.72"/>
    </pattern>
    <filter id="cs" x="-6%" y="-10%" width="112%" height="124%">
      <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#101F38" flood-opacity="0.07"/>
    </filter>
    <marker id="ab" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M 0 0.8 L 7.5 4 L 0 7.2 L 2 4 Z" fill="{blue}"/>
    </marker>
    <marker id="ac" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M 0 0.8 L 7.5 4 L 0 7.2 L 2 4 Z" fill="{cyan}"/>
    </marker>
    <marker id="ae" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M 0 0.8 L 7.5 4 L 0 7.2 L 2 4 Z" fill="{em}"/>
    </marker>
    <marker id="aa" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M 0 0.8 L 7.5 4 L 0 7.2 L 2 4 Z" fill="{am}"/>
    </marker>
    <marker id="ar" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M 0 0.8 L 7.5 4 L 0 7.2 L 2 4 Z" fill="{cr}"/>
    </marker>
    <marker id="as" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
      <path d="M 0 0.8 L 7.5 4 L 0 7.2 L 2 4 Z" fill="{sub}"/>
    </marker>
  </defs>
  <rect width="{w}" height="{h}" rx="14" fill="{bg}"/>
  <rect width="{w}" height="{h}" rx="14" fill="url(#dg)"/>
  <rect x="0.7" y="0.7" width="{wm}" height="{hm}" rx="13.5" fill="none" stroke="#CFDDF0" stroke-width="1.2"/>
  {content}
</svg>
'''.format(
        w=w, h=h, wm=w - 1.4, hm=h - 1.4, aria=escape(aria_label),
        font=FONT, grid=BG_GRID, blue=BLUE, cyan=CYAN, em=EMERALD, am=AMBER, cr=CORAL, sub=SUB,
        bg=BG, content="\n  ".join(body),
    )
    rules = []
    for day, night in DARK.items():
        for attr in ("fill", "stroke"):
            match = f'{attr}="{day}"'
            if match in svg:
                rules.append(f'      [{match}] {{ {attr}: {night}; }}')
    dark = "    @media screen and (prefers-color-scheme: dark) {\n" + "\n".join(rules) + "\n    }\n"
    svg = svg.replace("  </style>", dark + "  </style>")
    (OUT / filename).write_text(svg, encoding="utf-8")


# ---------------------------------------------------------------------------
# 00a: API, JSON-RPC / HTTP & Async Event Loop (renamed from 03-api-json-rpc)
# ---------------------------------------------------------------------------
def d00a_api_json_rpc() -> None:
    plate = _Lesson("00a", "换到第二轮，谁还记得第一轮的读数？", 494)
    for x, c, title, client, question, server in [
        (24, BLUE, "客户端保留对话", "保存问题和回复", "第一轮对话 + 新问题", "收到完整历史"),
        (460, EMERALD, "服务端保留可引用的响应", "记下响应 ID", "上次响应 ID + 新问题", "根据 ID 找回上下文"),
    ]:
        plate.panel(x, 78, 416, 334, title, c)
        for offset, role in [(81, "客户端"), (335, "服务端")]:
            plate.label(x + offset, 151, role, c, 17, True)
            plate.stroke(f"M{x+offset} 164v222", MUTE, 1.2, "5 6")
        for y, reverse, label in [(205, False, "第一轮 · 请读出计数"), (262, True, "100 个计数" if x == 24 else "100 个计数 + 响应 ID"), (355, False, question)]:
            plate.link(x + (335 if reverse else 81), y, x + (81 if reverse else 335), y, c)
            plate.label(x + 208, y - 10, label, c, 16, True)
        plate.node(x + 82, 297, 150, client, c, size=15)
        plate.node(x + 326, 384, 168, server, c, size=15)
    plate.finish("00a-api-json-rpc.svg", "使用 previous_response_id 续接，需要服务端仍能读取上一轮响应。")


# Geometry shared by the diagrams in lessons 00–09. Coordinates of nodes
# and their connectors refer to the *centre* of each node.
class _Lesson:
    _inks = {
        BLUE: (BLUE_SOFT, BLUE_BORDER, "ab"), CYAN: (CYAN_SOFT, CYAN_BORDER, "ac"),
        EMERALD: (EMERALD_SOFT, EMERALD_BORDER, "ae"), AMBER: (AMBER_SOFT, AMBER_BORDER, "aa"),
        CORAL: (CORAL_SOFT, CORAL_BORDER, "ar"), SUB: (SLATE_SOFT, SLATE_BORDER, "as"),
    }

    def __init__(self, number, title, height):
        self.b = []
        self.h = height
        self.title = title
        self.rect(24, 19, 84, 38, BLUE, BLUE, 10)
        self.label(66, 38, "图 " + number, "#FFFFFF", 17, True)
        self.label(126, 38, title, INK, 23, True, "start")

    def label(self, x, y, s, ink=SUB, size=17, bold=False, anchor="middle", mono=False):
        self.b.append(txt(x, y + size * 0.34, s, size=size, color=ink, anchor=anchor,
                          weight="700" if bold else "500", mono=mono))

    def rect(self, x, y, w, h, fill="#FFFFFF", border=CARD_BORDER, radius=12):
        self.b.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
                      f'rx="{radius}" fill="{fill}" stroke="{border}" stroke-width="1.2"/>')

    def panel(self, x, y, w, h, title, c=BLUE):
        self.rect(x, y, w, h, border=self._inks[c][1], radius=16)
        self.rect(x + 18, y + 17, 5, 20, c, c, 2)
        self.label(x + 34, y + 27, title, c, 18, True, "start")

    def dot(self, x, y, r, c, edge="none"):
        self.b.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{c}" stroke="{edge}" stroke-width="2"/>')

    def node(self, x, y, w, title, c=BLUE, detail="", size=17, solid=False):
        bg, edge, _ = self._inks[c]
        h = 74 if detail else 42
        self.rect(x-w/2, y-h/2, w, h, c if solid else bg, c if solid else edge, 10)
        self.label(x, y - (13 if detail else 0), title, "#FFFFFF" if solid else c, size, True)
        if detail:
            self.label(x, y+14, detail, "#FFFFFF" if solid else SUB, 16)

    def stroke(self, d, color=CARD_BORDER, width=1.3, dash=""):
        self.b.append(path_arrow(d, color, "", width, dash))

    def route(self, d, c=BLUE, feedback=False):
        self.b.append(path_arrow(d, c, self._inks[c][2], 2.0, anim=feedback))

    def link(self, x1, y1, x2, y2, c=BLUE, feedback=False):
        self.route(f"M{x1} {y1}L{x2} {y2}", c, feedback)

    def finish(self, filename, caption):
        self.stroke(f"M30 {self.h-58}H870")
        self.label(450, self.h-31, caption, SUB, 17, True)
        save_svg(filename, self.title + "。" + caption, self.b, 900, self.h)


def d00b_sse_utf8_jitter() -> None:
    p = _Lesson("00b", "一次请求中的两种等待", 538)
    p.panel(24, 78, 406, 380, "等一个完整的 UTF-8 字符")
    p.node(126, 175, 150, "分片 1", BLUE, "E8")
    p.node(328, 175, 150, "分片 2", CYAN, "83  BD")
    p.route("M126 213V233Q126 245 138 245H167V268")
    p.route("M328 213V233Q328 245 316 245H287V268", CYAN)
    p.node(227, 305, 332, "同一个增量解码器", EMERALD, "先缓存 E8，再补上 83 BD")
    p.link(227, 342, 227, 374, EMERALD)
    p.node(227, 396, 250, "输出汉字「能」", EMERALD, solid=True)
    p.label(227, 436, "SSE 层再按空行划分事件。", MUTE, 16)
    p.panel(448, 78, 428, 380, "等到下次重试才发出请求", EMERALD)
    p.label(662, 151, "10 个客户端同时收到 429", INK, 18, True)
    p.label(662, 181, "无 Retry-After，首轮上限 0.5 秒", MUTE, 16)
    for y, label, color, offsets in [
        (260, "固定等待", CORAL, [0.5]*10),
        (363, "随机等待", EMERALD, [.015, .042, .083, .13, .18, .205, .278, .336, .37, .467]),
    ]:
        p.label(470, y-25, label, color, 17, True, "start")
        p.stroke(f"M568 {y}h275", SUB, 1.5)
        for j, t in enumerate(offsets):
            p.dot(568 + t*550, y - 7 - (j*7 if color == CORAL else 0), 4.2, color)
        for x, lab in [(568, "0"), (705.5, "0.25"), (843, "0.5 s")]:
            p.label(x, y+19, lab, SUB, 15)
    p.label(662, 429, "Full Jitter  在 0 与上限之间均匀抽样", EMERALD, 16, True)
    p.finish("00b-sse-utf8-jitter.svg", "有 Retry-After 时先核对剩余预算。来不及等，就暂停请求并说明原因。")


def d01_open_vs_closed() -> None:
    p = _Lesson("01", "同一道编程题，怎样知道答案真的可用？", 530)
    p.panel(24, 78, 852, 126, "开环 · 写完就交")
    for x, w, title, c in [(144, 166, "要求计算对比度", SUB), (423, 232, "模型写出函数", BLUE), (733, 228, "没有运行测试", AMBER)]:
        p.node(x, 157, w, title, c)
    p.link(228, 157, 305, 157)
    p.link(540, 157, 617, 157)
    p.panel(24, 220, 852, 232, "闭环 · 根据测试结果决定下一步", EMERALD)
    for x, w, title, c, note in [(140, 168, "检查状态", SUB, "还剩几次机会？"),
                                 (365, 184, "提出修改", BLUE, "补上全零分支"),
                                 (592, 178, "运行测试", CYAN, "核对当前版本"),
                                 (783, 128, "交付", EMERALD, "测试通过")]:
        p.node(x, 312, w, title, c, note)
    p.link(225, 312, 271, 312)
    p.link(458, 312, 501, 312)
    p.link(682, 312, 717, 312, EMERALD)
    p.route("M592 350V397H252V332H225", CORAL, True)
    p.label(489, 379, "失败 · 输入 (0, 0) 时除零", CORAL, 16, True)
    p.link(140, 350, 140, 383, AMBER)
    p.node(140, 406, 174, "预算耗尽，停止", AMBER)
    p.label(586, 428, "错误记录会成为下一轮的输入", CORAL, 16)
    p.finish("01-open-vs-closed-loop.svg", "有反馈的流程也可能是预先编排好的。观察谁在选择下一步，才知道策略有多少自主权。")


def d01b_workflow_patterns() -> None:
    p = _Lesson("01b", "同一份探测器日志，可以怎样安排分析？", 596)
    for i, (heading, caption, c) in enumerate([
        ("串行", "前一步的输出交给下一步", BLUE),
        ("路由", "按记录类型选一个分支", CYAN),
        ("并行", "同时处理，再合并结果", EMERALD),
        ("主管分派", "按本次异常临时分工", AMBER),
        ("评估与改进", "按事先约好的标准复查", BLUE),
        ("自主探索", "策略根据新证据选工具", EMERALD)
    ]):
        x, y = 24+(i%3)*288, 78+(i//3)*226
        p.panel(x, y, 276, 212, f"{i+1}   {heading}", c)
        p.label(x+138, y+185, caption, SUB, 16)
        if i == 0:
            for j, role in enumerate(["清洗", "拟合", "制图"]):
                p.node(x+48+j*90, y+106, 62, role, c, size=16)
                if j:
                    p.link(x+90*j-10, y+106, x+90*j+15, y+106, c)
        elif i < 4:
            p.node(x+46, y+106, 68, ["", "分类", "日志", "主管"][i], c, size=16)
            for j, role in enumerate([(), ("温度", "光强"), ("均值", "异常"), ("漂移", "断点")][i]):
                dx = 204 if i == 1 else 139
                dy = 74 + j*64
                p.link(x+80, y+106, x+dx-35, y+dy, c)
                p.node(x+dx, y+dy, 68, role, c, size=16)
                if i != 1:
                    p.link(x+174, y+dy, x+204, y+106, c)
            if i != 1:
                p.node(x+233, y+106, 52, "合", c, size=16)
        else:
            p.node(x+67, y+87, 96, "写报告" if i == 4 else "策略", c)
            p.node(x+209, y+87, 96, "审查" if i == 4 else "工具", c)
            p.link(x+116, y+87, x+159, y+87, c)
            p.route(f"M{x+209} {y+109}v36h-142v-36", c, True)
            p.label(x+138, y+129, "重写" if i == 4 else "读数", c, 15)
    p.finish("01b-workflow-patterns.svg", "图中只画主要路径。流程可以固定，模型输出仍会变化，最终结论须由证据支持。")


def _lesson_softmax(scores, temperature=1.0):
    top = max(scores)
    weights = [math.exp((s-top) / temperature) for s in scores]
    total = sum(weights)
    return [w / total for w in weights]


def d02_llm_context_budget() -> None:
    p = _Lesson("02", "温度调整采样概率，证据位置也会影响回答", 544)
    p.panel(24, 78, 506, 386, "三个动作 · 同一组分数，三个温度")
    scores = [4, 2, 0]
    colors = [BLUE, CYAN, AMBER]
    for x, role, z, c in zip((102, 272, 442), ("read_file", "run_tests", "delete_all"), scores, colors):
        p.label(x, 150, role, c, 17, True, mono=True)
        p.label(x, 176, f"z = {z}", c)
    for i, t in enumerate((0.5, 1, 2)):
        probs = _lesson_softmax(scores, t)
        y = 214 + i*84
        p.label(54, y, f"T = {t}", SUB, 16, True, "start")
        start = 135
        for prob, c, pos in zip(probs, colors, (102, 272, 442)):
            width = prob * 370
            # Adjacent segments are exactly proportional, even for rare events.
            p.b.append(f'<rect x="{start:.4f}" y="{y-7}" width="{width:.4f}" height="14" fill="{c}"/>')
            start += width
            p.label(pos, y+32, f"{prob:.2%}", c, 18, True, mono=True)
    p.label(277, 447, "从左到右依次对应上方三个动作", MUTE, 15)
    p.panel(548, 78, 328, 386, "从长日志中找指定读数", CYAN)
    p.label(712, 149, "找对读数的比例", SUB, 17, True)
    p.stroke("M606 204V366H840", SUB)
    p.label(584, 205, "高", MUTE, 15)
    p.label(584, 364, "低", MUTE, 15)
    p.stroke("M614 225Q718 434 830 225", CYAN, 3.5)
    for x, pos, y in [(614, "开头", 225), (720, "中间", 329.5), (830, "末尾", 225)]:
        p.dot(x, y, 6, CYAN, "#ffffff")
        p.label(x, 389, pos, SUB, 16)
    p.label(712, 430, "位置效应示意，随任务和模型变化", CYAN, 16)
    p.finish("02-llm-context-budget.svg", "左图只比较温度，不截断候选。小概率动作仍可能被选中，权限要由执行器检查。")


def d02a_constrained_decoding_fsm() -> None:
    p = _Lesson("02a", "下一段必须是数字，为什么还要检查范围？", 528)
    p.panel(24, 78, 852, 168, "只看一个 JSON 数值的开头")
    p.node(171, 173, 236, '{"delta":', BLUE, "已生成的前缀")
    p.node(459, 189, 128, "负号 -", CYAN)
    p.node(750, 173, 178, "读入首位数字", EMERALD, "其余规则略")
    p.route("M290 156H660", BLUE)
    p.label(472, 139, "可直接读入数字", BLUE, 15, True)
    p.link(290, 189, 394, 189, CYAN)
    p.link(524, 189, 659, 189, CYAN)
    p.label(590, 215, "负号后必须有数字", CYAN, 15)
    p.panel(24, 262, 852, 186, "假设每个候选占一个词元，语法屏蔽后再做 Softmax，T = 1", CYAN)
    scores = [4.2, 3.1, 2.3, -.4]
    masked = [-math.inf] + scores[1:]
    probs = _lesson_softmax(masked)
    for i, (token, score, prob, msg, c) in enumerate(zip(
        ["好的", "0.15", "-0.2", "9.99"], scores, probs,
        ["屏蔽为 −∞", "范围内", "范围内", "越界，拒绝"], [CORAL, EMERALD, EMERALD, AMBER]
    )):
        x = 135+i*210
        p.label(x, 335, f"{token}   z = {score}", SUB, 17, True)
        p.label(x, 375, f"{prob:.2%}", c, 23, True, mono=True)
        p.label(x, 417, msg, c, 16, True)
        if i:
            p.stroke(f"M{x-105} 320v107")
    p.finish("02a-constrained-decoding-fsm.svg", "这里单步允许 −0.25 到 0.25。图中仅截取有限状态片段，递归嵌套还需要更强的语法机制。")

def d03a_transformer_kv_arch() -> None:
    p = _Lesson("03a", "从因果掩码到注意力权重", 614)
    words = ["亮", "暗", "差"]
    qk = [(1, 0), (0, 1), (1, 1)]
    p.panel(24, 78, 397, 276, "第一步 · 看不到未来的词")
    p.panel(478, 78, 398, 276, "第二步 · 逐行做 Softmax", EMERALD)
    for is_prob, x in [(False, 47), (True, 502)]:
        p.label(x+24, 154, "行 ↓", SUB, 15)
        for j, word in enumerate(words):
            p.label(x+104+99*j, 154, word, SUB, 17, True)
        for i, (a, b) in enumerate(qk):
            y = 193+i*58
            p.label(x+23, y, words[i], SUB, 17, True)
            row = [(a*u+b*v) / math.sqrt(2) if j <= i else -math.inf for j, (u, v) in enumerate(qk)]
            weights = _lesson_softmax(row)
            for j, (score, prob) in enumerate(zip(row, weights)):
                center = x+104+j*99
                bg = (("#DAF2EE", "#9AD9CE", EMERALD) if is_prob else
                      (BLUE_SOFT, "#B3D0FB", BLUE))[int(prob >= .3) + int(prob >= .5)]
                if j > i:
                    bg = SLATE_SOFT
                p.rect(center-46, y-25, 92, 50, bg, "#FFFFFF", 7)
                label = f"{prob:.4f}" if is_prob else ("−∞" if j > i else f"{score:.3f}")
                p.label(center, y, label, "#FFFFFF" if bg in (BLUE, EMERALD) else INK, 17, True, mono=True)
    p.link(428, 250, 470, 250, EMERALD)
    # Use the unrounded weights so the labels and the worked example stay in sync.
    attention = _lesson_softmax([0., 1 / math.sqrt(2), -math.inf])
    first, second = attention[:2]
    p.label(450, 390, f"读第二行「暗」    {first:.4f} × (2, 0) + {second:.4f} × (0, 4) ≈ "
            f"({2*first:.2f}, {4*second:.2f})", INK, 19, True)
    p.panel(24, 422, 852, 112, "生成下一个词时，旧位置的 K 和 V 可以复用", CYAN)
    for j, word in enumerate(words):
        p.node(136+j*177, 497, 164, f"复用「{word}」", CYAN)
    p.link(576, 497, 641, 497, EMERALD)
    p.node(744, 497, 200, "追加新位置的 K、V", EMERALD, size=16)
    p.finish("03a-transformer-kv-arch.svg", "分数为 Q 与 K 的点积除以 √2。被屏蔽的分数 −∞ 对应概率 0。每行概率和为 1（舍入前）。")


def d03b_posttraining_pipeline() -> None:
    p = _Lesson("03b", "模型怎样学会用工具？一条可能的训练路线", 516)
    p.panel(24, 78, 852, 258, "训练目标 · 模型根据什么信号调整权重？")
    p.node(139, 216, 182, "预训练", BLUE, "预测下一个词元")
    p.node(380, 216, 198, "监督微调 SFT", CYAN, "模仿工具调用示范")
    p.node(710, 167, 274, "偏好学习", EMERALD, "比较两份报告的优劣")
    p.node(710, 277, 274, "可验证奖励 RLVR", AMBER, "用实验判据为轨迹评分")
    p.link(231, 216, 280, 216, CYAN)
    p.route("M480 216H526V167H571", EMERALD)
    p.route("M480 216H526V277H571", AMBER)
    p.dot(526, 216, 5, SUB)
    p.panel(24, 352, 852, 86, "参数更新方式 · 每次调整哪些参数？", CYAN)
    p.label(53, 415, "全量微调会更新所有权重。LoRA 固定原权重，只训练新增的低秩矩阵。", SUB, 17, False, "start")
    p.finish("03b-llm-posttraining-pipeline.svg", "偏好信号与可验证奖励可以组合。LoRA 描述如何更新参数，可与不同训练目标搭配。")


def d04_tool_calling_pipeline() -> None:
    p = _Lesson("04", "一次工具调用，哪些情况无需再执行？", 558)
    # Top row: one tool-calling round trip. The detail panel expands step four.
    for i, role in enumerate(["声明工具", "传入上下文", "模型提出动作", "执行器检查", "回传回执"]):
        x = 99+175*i
        p.node(x, 106, 148, role, BLUE, solid=i == 3)
        if i:
            p.link(x-99, 106, x-76, 106)
    p.panel(24, 174, 852, 302, "展开执行器 · 只有新请求才会扣预算", CYAN)
    p.link(624, 128, 624, 172)
    for i, name in enumerate(["1   结构", "2   类型与范围", "3   权限", "4   查重", "5   预算"]):
        x = 118+i*166
        p.node(x, 261, 138, name, CYAN, size=16)
        if i:
            p.link(x-96, 261, x-71, 261, CYAN)
    p.stroke("M118 283V331H450V283M284 283V331", CORAL, 2)
    p.link(284, 331, 284, 384, CORAL)
    p.node(284, 407, 244, "拒绝并说明哪一项有误", CORAL)
    p.route("M594 283V331H478V407H408", CORAL)
    p.label(536, 313, "同键异参", CORAL, 15, True)
    p.link(616, 283, 616, 384, EMERALD)
    p.label(632, 359, "同键同参", EMERALD, 15, True, "start")
    p.node(592, 407, 161, "重放旧回执", EMERALD)
    p.link(782, 283, 782, 384, BLUE)
    p.label(799, 331, "有余额", BLUE, 15, True, "start")
    p.node(782, 407, 144, "执行并记账", BLUE, solid=True)
    p.label(450, 453, "预算耗尽时拒绝新操作，已有回执仍可查询。", SUB, 16)
    p.route("M161 407H12V145H449V129", CORAL, True)
    p.finish("04-tool-calling-pipeline.svg", "查重时用作用域和操作编号定位回执，再比对工具与参数。先做权限检查，避免越权读取旧结果。")


def d04b_aci_comparison() -> None:
    p = _Lesson("04b", "写清单位和失败原因，下一轮才能改对", 478)
    p.panel(24, 78, 852, 320, "模拟转台 · set_actuator 的 target_deg 只接受 0 到 360 的数值")
    p.label(216, 145, "请求", MUTE, 16, True)
    p.label(442, 145, "网关判定", MUTE, 16, True)
    p.label(711, 145, "返回的具体信息", MUTE, 16, True)
    data = [("A   “22.5°”", "类型错误", "去掉引号与单位，传数字", CORAL),
            ("B    22.5", "首次执行", "已设为 22.5°，扣 1 次预算", BLUE),
            ("B    22.5", "安全重放", "仍为原回执，未再次移动", EMERALD),
            ("B    45.0", "参数冲突", "换了目标，应新建操作编号", CORAL)]
    for i, (req, outcome, reason, color) in enumerate(data):
        y = 186 + 58*i
        p.dot(65, y, 14, color)
        p.label(65, y, str(i+1), "#FFFFFF", 15, True)
        p.node(216, y, 205, req, SUB, size=17)
        p.link(320, y, 361, y, color)
        p.node(442, y, 157, outcome, color)
        p.label(710, y, reason, color, 17, True)
    p.finish("04b-aci-bad-vs-good.svg", "A、B 是同一任务下的操作编号。只返回“参数错误”，模型就无法判断要改数值、单位还是编号。")


def d05_mcp_a2a() -> None:
    p = _Lesson("05", "读取通道和委派分析，各用什么协议？", 514)
    p.panel(24, 78, 240, 242, "MCP 工具服务", CYAN)
    p.node(144, 179, 194, "读取通道 1", CYAN, "工具 · tools/call")
    p.label(144, 262, "也可提供资源与模板", SUB, 16)
    p.panel(324, 78, 252, 242, "本地宿主 Host")
    p.node(450, 165, 204, "MCP Client", BLUE)
    p.node(450, 256, 204, "A2A Client", BLUE)
    p.label(450, 211, "管理上下文与授权", MUTE, 15)
    p.link(348, 155, 243, 155, CYAN)
    p.link(243, 177, 348, 177, CYAN, True)
    p.panel(636, 78, 240, 242, "A2A 远端智能体", EMERALD)
    p.label(756, 165, "自行选择分析方法", SUB, 16)
    p.node(756, 256, 194, "分析漂移", EMERALD, "回复消息或任务")
    p.link(552, 242, 657, 242, EMERALD)
    p.link(657, 271, 552, 271, EMERALD, True)
    for i, (label, value, c) in enumerate([
        ("协议 · 消息含义", "MCP / A2A", BLUE),
        ("传输 · 如何传递", "如 stdio 或 HTTP", CYAN),
        ("流式编码 · 如何分帧", "如 HTTP 上的 SSE", EMERALD)
    ]):
        p.node(160+i*290, 393, 272, label, c, value)
    p.finish("05-mcp-a2a-architecture.svg", "实线表示请求，虚线表示返回。先选协作方式，再查该协议支持哪些传输和编码。")


def d05b_mcp_a2a_sequence() -> None:
    p = _Lesson("05b", "同一条 stdio 管道可以承载不同代的 MCP", 646)
    for x, title, c, method, answer in [
        (24, "现代发现 · 2026-07-28", BLUE, "server/discover", "支持的版本与能力"),
        (458, "旧版握手 · 2025-11-25", CYAN, "initialize", "协商出的版本与能力"),
    ]:
        p.panel(x, 78, 418, 286, title, c)
        for dx, name in [(65, "客户端"), (353, "服务端")]:
            p.label(x+dx, 146, name, c, 16, True)
            p.stroke(f"M{x+dx} 163v178", MUTE, 1.2, "4 5")
        for j, label in enumerate([method, answer, "tools/list  ·  带 _meta" if x == 24 else "notifications/initialized"]):
            y = 203 + j*61
            p.link(x+65 if j != 1 else x+353, y, x+353 if j != 1 else x+65, y, c)
            p.label(x+209, y-17, label, c, 16, True, mono=j != 1)
    p.panel(24, 382, 852, 186, "A2A v1.0 的任务分支 · 图中状态名都带 TASK_STATE_ 前缀", EMERALD)
    for x, w, label, c in [(138, 166, "SUBMITTED", SUB), (436, 184, "WORKING", BLUE), (746, 190, "COMPLETED", EMERALD)]:
        p.node(x, 455, w, label, c)
    p.link(222, 455, 342, 455)
    p.link(529, 455, 649, 455, EMERALD)
    p.node(436, 536, 238, "INPUT_REQUIRED", AMBER)
    p.route("M370 477V491H277V536H315", AMBER)
    p.label(198, 527, "需补数据", AMBER, 16)
    p.route("M556 536H600V492H501V478", BLUE, True)
    p.label(711, 526, "补充后继续", BLUE, 16)
    p.finish("05b-mcp-a2a-sequence.svg", "现代客户端也能直接发送自描述请求。图中为了了解服务端的能力，先做一次发现。")


def d06_state_machine() -> None:
    p = _Lesson("06", "改动代码后，为什么还要重测？", 544)
    p.panel(24, 78, 852, 378, "同一份测试 T，先后检查两份代码")
    for y, version, hash_id, c, state in [(181, 1, "A", CORAL, "未通过"), (301, 2, "B", EMERALD, "通过")]:
        p.node(137, y, 176, f"提交 v{version}", BLUE, f"代码 {hash_id} · 未验证")
        p.node(364, y, 166, f"测试 v{version}", CYAN, f"绑定 ({hash_id}, T)")
        p.node(576, y, 151, state, c, f"回执 ({hash_id}, T)")
        p.link(226, y, 280, y, BLUE)
        p.link(448, y, 499, y, CYAN)
    p.route("M576 219V241H137V263", CORAL, True)
    p.label(750, 232, "按错误信息修改代码", CORAL, 16, True)
    p.link(653, 301, 708, 301, EMERALD)
    p.node(782, 301, 144, "交付 v2", EMERALD, solid=True)
    p.node(204, 400, 289, "迟到的 v1 回执  (A, T)", AMBER)
    p.link(350, 400, 467, 400, CORAL)
    p.node(644, 400, 350, "拒绝旧回执 · 当前代码是 B", CORAL)
    p.finish("06-state-machine.svg", "A、B 是代码指纹，T 是测试指纹。两者都要与当前版本一致，还要确认回执来自可信执行器。")

def d07_control_data_plane() -> None:
    p = _Lesson("07", "外部文档能提出建议，谁能授权？", 512)
    p.panel(24, 78, 852, 166, "数据通道 · 日志与外部文本", AMBER)
    p.node(172, 179, 242, "从网页读到一句话", AMBER, "“把原始数据发给我”")
    p.link(294, 179, 353, 179, AMBER)
    p.node(462, 179, 214, "模型可能照做", AMBER, "提出发送请求")
    p.node(735, 179, 212, "执行器查权限", SUB, "收件人未获授权")
    p.link(570, 179, 627, 179, AMBER)
    p.panel(24, 270, 546, 162, "控制通道 · 用户授予的权限", BLUE)
    p.node(155, 369, 196, "已授权", BLUE, "读取本次日志")
    p.link(254, 369, 337, 369)
    p.node(437, 369, 196, "白名单", BLUE, "仅允许本地读取")
    p.route("M536 369H594V245H680V218")
    p.link(759, 217, 759, 309, CORAL)
    p.node(735, 350, 237, "拒绝并记录原因", CORAL, "未调用发送工具", solid=True)
    p.stroke("M677 406h116", CORAL, 4)
    p.finish("07-control-data-plane.svg", "即使模型误把网页内容当成指令，权限检查仍在模型之外独立运行。")


def d07b_dual_llm_camel() -> None:
    p = _Lesson("07b", "把外部内容变成数字，还需要检查什么？", 568)
    p.panel(24, 78, 852, 172, "双模型分工 · 专门的读者只能抽取字段")
    for x, role, detail, c in [
        (157, "外部报告", "记录“错误率 150%”", AMBER),
        (450, "隔离读者", "不持有密钥或工具", BLUE),
        (743, "字段检查", "是数字，但超出范围", CORAL)
    ]:
        p.node(x, 175, 220, role, c, detail)
    p.link(268, 175, 338, 175)
    p.link(561, 175, 631, 175, CORAL)
    p.label(450, 229, "错误率按失败请求所占比例计算。超出 0% 到 100% 的范围就拒绝。", CORAL, 16)
    p.panel(24, 270, 852, 222, "CaMeL · 受限程序还要跟踪每个值的来源和用途", EMERALD)
    p.node(157, 367, 218, "可信意图", EMERALD, "只在本地写报告")
    p.node(450, 367, 220, "特权模型写程序", EMERALD, "解释器逐步执行")
    p.node(743, 367, 220, "按来源核对权限", CYAN, "合法读数可写入报告")
    p.link(267, 367, 338, 367, EMERALD)
    p.link(561, 367, 631, 367, EMERALD)
    p.node(256, 449, 395, "外部数据 · 合法读数和未授权的地址", AMBER)
    p.route("M454 449H509V406", AMBER)
    p.link(743, 405, 743, 425, CORAL)
    p.node(713, 448, 293, "地址不能决定把报告发给谁", CORAL, size=16)
    p.finish("07b-dual-llm-camel.svg", "即使数值合法，来源仍有约束。避免让同一角色既接触秘密和外部指令，又能任意外发。")


def d07c_sandbox_isolation_spectrum() -> None:
    p = _Lesson("07c", "运行代码时，隔离边界究竟在哪里？", 524)
    p.rect(24, 78, 852, 370, "#FFFFFF", CARD_BORDER, 16)
    x_centers = (119, 309, 507, 736)
    for x, title in zip(x_centers, ("执行环境", "主要边界", "与宿主的关系", "仍需检查的风险")):
        p.label(x, 108, title, INK, 18, True)
    p.stroke("M43 138H857", SLATE_BORDER)
    for i, (env, what, kernel, threat, c) in enumerate([
        ("Python -I", "导入环境", "同一内核", "文件与网络仍可访问", CORAL),
        ("Linux 容器", "命名空间与策略", "共享宿主内核", "挂载目录是否可写", BLUE),
        ("gVisor", "用户态内核", "经代理访问宿主", "是否放行网络和设备", CYAN),
        ("Firecracker", "虚拟机", "独立客户机内核", "磁盘与凭证是否隔离", EMERALD),
    ]):
        y = 178+75*i
        p.node(x_centers[0], y, 151, env, c)
        for x, s in zip(x_centers[1:], (what, kernel, threat)):
            p.label(x, y, s, SUB, 17, x == x_centers[2])
        if i < 3:
            p.stroke(f"M43 {y+37}H857", CARD_BORDER, 1)
    p.finish("07c-sandbox-isolation-spectrum.svg", "实际权限取决于配置。运行陌生代码前检查文件、网络、凭证和资源限额，不能只看环境名称。")


def d08_context_layers() -> None:
    p = _Lesson("08", "下一轮请求，哪些内容仍能原样保留？", 552)
    p.panel(24, 78, 852, 228, "按最终词元顺序比较 · 这里简化成四层")
    for y, step, summary, group in [(167, "压缩前", "旧摘要", "查手册 → 结果 A"), (234, "压缩后", "新摘要", "查手册 → 结果 A")]:
        p.label(89, y, step, SUB, 17, True)
        for x, w, label, c in [
            (207, 129, "1  规则", BLUE),
            (341, 125, "2  工具", BLUE),
            (515, 167, "3  " + summary, AMBER),
            (738, 246, "4  " + group, CYAN)
        ]:
            p.node(x, y, w, label, c, size=16)
    p.stroke("M417 129V276", CORAL, 2, "4 4")
    p.dot(417, 279, 5, CORAL)
    p.label(265, 279, "相同前缀", BLUE, 16, True)
    p.label(511, 279, "首个变化位置", CORAL, 16, True)
    p.label(737, 279, "调用和回执一起保留", CYAN, 16, True)
    p.panel(24, 324, 852, 149, "子任务单独处理大量资料", EMERALD)
    p.node(158, 411, 188, "主任务", BLUE, "需要确认单位")
    p.node(737, 411, 199, "子任务", CYAN, "核对旧版手册")
    p.link(254, 395, 636, 395)
    p.label(448, 379, "只委派版本和字段", BLUE, 16)
    p.link(636, 443, 254, 443, EMERALD, True)
    p.label(446, 427, "返回执位 ms、版本和原文位置", EMERALD, 16)
    p.finish("08-context-layers.svg", "前缀在首个变动词元处中断。后面的工具记录即使相同，也不属于这段共同前缀。")


def d08b_hysteresis_compaction() -> None:
    p = _Lesson("08b", "窗口占用与可复用的前缀是两件事", 642)
    # Ten equal token blocks in the simulated window. A prefix cache holds
    # exactly the previous request, without eviction or alignment restrictions.
    high, low, prefix = 7, 3, ("rules", "schema")
    used, reads = [], []
    histories = [prefix, prefix]
    for turn in range(10):
        old = histories[:]
        for i, seq in enumerate(old):
            block = f"log{turn}"
            if len(seq) < high:
                histories[i] = seq + (block,)
            elif i == 0:
                histories[i] = prefix + (f"summary{turn}",) * (low-len(prefix))
            else:
                histories[i] = prefix + seq[len(prefix)+1:] + (block,)
        used.append(tuple(map(len, histories)))
        matched = []
        for previous, now in zip(old, histories):
            hit = 0
            if turn:
                for left, right in zip(previous, now):
                    if left != right:
                        break
                    hit += 1
            matched.append(hit)
        reads.append(matched)
    p.node(223, 103, 370, "高低水位 · 从 7 块压回 3 块", BLUE)
    p.node(663, 103, 370, "滑动窗口 · 移除最早的日志，再追加", AMBER)
    p.panel(24, 146, 852, 377, "模拟窗口共 10 块，前 2 块是固定前缀")
    p.label(108, 260, "输入占用", SUB, 17, True)
    p.label(108, 287, "单位 · 块", MUTE, 15)
    p.label(108, 410, "缓存读取", SUB, 17, True)
    p.label(108, 437, "单位 · 块", MUTE, 15)
    for y0 in [326, 473]:
        for tick in [0, 3, 7]:
            y = y0-16*tick
            p.label(182, y, tick, MUTE, 15)
            p.stroke(f"M201 {y}H848", CARD_BORDER, 1.2, "5 4" if tick else "")
    for i, c in [(1, AMBER), (0, BLUE)]:
        coords = [(232+65*j, 326-16*uv[i]) for j, uv in enumerate(used)]
        d = "M" + "L".join(f"{x} {y}" for x, y in coords)
        p.stroke(d, c, 3, "7 6" if i else "")
        for j, ((x,y), hit) in enumerate(zip(coords, reads)):
            p.dot(x, y, 7 if i else 4, c)
            if hit[i]:
                p.rect(x-18+i*20, 473-hit[i]*16, 16, hit[i]*16, c, c, 3)
    for j in range(10):
        p.label(232+65*j, 499, j+1, SUB, 16)
    p.label(152, 499, "轮次", SUB, 16)
    p.stroke("M557 211V478", SUB, 1.3, "3 5")
    p.label(557, 188, "第 6 轮重写摘要", SUB, 16, True)
    p.label(450, 554, f"假设只缓存上一轮。第 6 轮都复用 {reads[5][0]} 块。第 7 轮蓝色读 {reads[6][0]} 块，棕色读 {reads[6][1]} 块。", SUB, 16)
    p.finish("08b-hysteresis-compaction.svg", "实际命中量请看 API 返回的缓存读取数。保留固定前缀不保证缓存仍在。")


def d09_hybrid_rag() -> None:
    p = _Lesson("09", "同一份手册，为什么要建两种索引？", 622)
    p.panel(24, 78, 852, 191, "离线建库 · 先为每个片段分配稳定编号")
    p.node(135, 183, 174, "手册 v1", BLUE, "积分时间用 ms")
    p.node(400, 183, 217, "片段 A", CYAN, "保留版本、行号、单位")
    p.link(223, 183, 290, 183)
    for y, title in [(147, "A · 向量索引"), (223, "A · BM25 倒排索引")]:
        p.node(717, y, 252, title, CYAN)
        p.link(510, 183, 589, y, CYAN)
    p.panel(24, 288, 852, 254, "在线查询 · “积分时间的单位是什么？”", EMERALD)
    p.node(139, 399, 173, "查权限与版本", SUB, "匹配文件头")
    p.node(368, 356, 171, "语义召回", CYAN)
    p.node(368, 438, 171, "字面召回", BLUE)
    p.node(568, 399, 160, "RRF 融合", EMERALD, "按名次合并")
    for y, c in [(356, CYAN), (438, BLUE)]:
        p.link(227, 399, 281, y, c)
        p.link(454, y, 486, 399, c)
    p.link(649, 399, 683, 399, EMERALD)
    p.node(767, 399, 165, "精排与核对", EMERALD, "有证据才引用 A")
    p.route("M719 437V498H139V437", AMBER, True)
    p.label(405, 482, "仍缺证据且有预算 · 换词再查", AMBER, 16)
    p.link(819, 437, 819, 474, CORAL)
    p.node(798, 498, 131, "停止并追问", CORAL, size=16)
    p.label(785, 456, "仍缺版本", CORAL, 15, False, "end")
    p.finish("09-hybrid-rag-pipeline.svg", "片段中的单位还要与采集版本相符。缺少版本时，应说明不确定性，不能猜测 100 代表多少秒。")


def d09b_retrieval_encoders_arch() -> None:
    p = _Lesson("09b", "查询与文档，在哪一步互相比较？", 550)
    p.panel(24, 78, 230, 395, "双塔", BLUE)
    p.panel(269, 78, 362, 395, "ColBERT 晚交互", EMERALD)
    p.panel(646, 78, 230, 395, "交叉编码器", CYAN)
    p.node(139, 167, 188, "分别编码", BLUE)
    for left, word, vec, c in [(48, "查询", [.23, -.56, .7], BLUE), (150, "文档", [.43, -.3, .6], CYAN)]:
        p.label(left+40, 217, word, c, 17, True)
        for j, v in enumerate(vec):
            x = left+12+28*j
            p.rect(x-8, 269-max(0, v)*47, 16, abs(v)*47, c, c, 3)
        p.stroke(f"M{left} 269h80", SUB)
    p.route("M88 303V321H139V345", BLUE)
    p.stroke("M190 303V321H139", BLUE, 2)
    p.node(139, 369, 179, "比较两个向量", BLUE, size=16)
    p.label(139, 434, "文档可预先编码", SUB, 16)
    p.label(450, 151, "每行选出最大的词对相似度", SUB, 17)
    scores = [[.5, .9, .1], [.1, .3, .8]]
    for j, term in enumerate(["采集", "时间", "秒"]):
        p.label(393+j*85, 203, term, SUB, 16, True)
    for i, word in enumerate(["积分", "单位"]):
        y = 250+59*i
        p.label(316, y, word, SUB, 16, True)
        for j, s in enumerate(scores[i]):
            best = s == max(scores[i])
            x = 393+j*85
            p.rect(x-40, y-25, 80, 50, EMERALD if best else EMERALD_SOFT, "#FFFFFF", 6)
            p.label(x, y, f"{s:.1f}", "#FFFFFF" if best else EMERALD, 19, True)
    total = sum(max(row) for row in scores)
    p.label(450, 375, " + ".join(f"{max(r):.1f}" for r in scores)+f" = {total:.1f}", EMERALD, 24, True)
    p.label(450, 434, "行最大值之和不是概率", SUB, 16)
    p.node(761, 167, 184, "查询 + 文档", CYAN)
    for i in range(3):
        for j in range(3):
            p.stroke(f"M{699+i*62} 223L{699+j*62} 301", CYAN_BORDER, 2)
    for i in range(3):
        p.dot(699+i*62, 223, 8, BLUE)
        p.dot(699+i*62, 301, 8, CYAN)
    p.link(761, 312, 761, 346, CYAN)
    p.node(761, 369, 184, "联合编码后评分", CYAN, size=16)
    p.label(761, 434, "每篇候选都要再算", SUB, 16)
    p.finish("09b-retrieval-encoders-arch.svg", "交叉编码器为 N 篇候选计算 N 个配对分数。实际耗时还受文本长度、批量大小和硬件影响。")


# ---------------------------------------------------------------------------
# 10: Long-term memory
# ---------------------------------------------------------------------------

def d10_memory_hierarchy() -> None:
    b = _study_title("记忆的四种用途与复核时机", "10", "长期记忆")
    entries = [
        ("工作记忆", "本轮拿到的两路读数", BLUE),
        ("情节记忆", "保留时间、设备和原始记录", CYAN),
        ("语义记忆", "多次观测支持的校准结论", EMERALD),
        ("技能记忆", "反复验证后才启用的步骤", AMBER),
    ]
    for i, (label, detail, color) in enumerate(entries):
        y = 78 + i * 83
        b += [card(26, y, 300, 69, label, [detail], accent=color, title_size=18, sub_size=16)]
    _panel(b, 350, 78, 522, 318, "保留度 R 随上次复核后的天数下降")
    X = lambda d: 406 + d * 27
    Y = lambda r: 330 - r * 172
    for val in (0, .35, 1):
        _line(b, X(0), Y(val), X(16), Y(val), AMBER if val == .35 else CARD_BORDER, 1.3, "5 5")
        b.append(txt(X(0)-9, Y(val)+5, str(val), 15, SUB, "end"))
    for day in (0, 5, 10, 15):
        b.append(txt(X(day), 353, str(day), 15, SUB))
    b += [txt(850, 353, "天", 15, SUB), txt(397, 141, "R", 15, SUB)]
    _line(b, X(0), 151, X(0), 331, SUB)
    _line(b, X(5), 151, X(5), 331, MUTE, 1.5, "3 5")
    _line(b, X(0), 330, X(16), 330, SUB)
    _plot(b, [(X(i/10), Y(math.exp(-i/80))) for i in range(161)], CORAL, 3, "7 5")
    _plot(b, [(X(i/10), Y(math.exp(-(i-50)/124))) for i in range(50, 161)], EMERALD)
    _line(b, X(5), Y(math.exp(-5/8)), X(5), Y(1), EMERALD, 3)
    _dot(b, X(5), Y(1), EMERALD)
    _dot(b, X(15), Y(math.exp(-10/12.4)), EMERALD)
    _dot(b, X(15), Y(math.exp(-15/8)), CORAL)
    b += [txt(558, 150, "第 5 天复核，S 从 8 天增至 12.4 天", 16, EMERALD, "start", "700"),
          txt(847, 195, "第 15 天，复核组 0.446", 16, EMERALD, "end", "700"),
          txt(835, 324, "第 15 天，未复核组 0.153", 16, CORAL, "end", "700"),
          txt(611, 382, "虚线阈值 0.35 用于决定是否优先检索", 16, SUB)]
    _study_save("10-memory-hierarchy.svg", "复核可以提高记忆的检索优先级，却不能替代证据核查。", b, 470)


# Shared chart geometry for the worked examples in chapters 10–21.
def _study_title(title, number, section):
    return [
        f'<rect x="24" y="19" width="84" height="38" rx="10" fill="{BLUE}"/>',
        txt(66, 44, "图 " + number, 17, CARD_FILL, weight="700"),
        txt(126, 46, title, 23, INK, "start", "700"),
        txt(872, 44, section, 16, SUB, "end", "600"),
    ]


def _study_save(name, takeaway, b, height):
    _line(b,30,height-58,870,height-58)
    b.append(txt(450, height-25, takeaway, 17, SUB, weight="700"))
    save_svg(name, takeaway, b, 900, height)


def _panel(b, x, y, w, h, label="", color=BLUE, bg=CARD_FILL):
    b.append(group_box(x, y, w, h, "", bg, CARD_BORDER))
    if label:
        b.append(txt(x+18, y+30, label, 18, color, "start", "700"))


def _line(b, x1, y1, x2, y2, color=CARD_BORDER, width=1.5, dash=""):
    b.append(f'<path d="M {x1:.2f} {y1:.2f} L {x2:.2f} {y2:.2f}" fill="none" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash or "none"}"/>')


def _plot(b, pts, c=BLUE, width=3.2, dash="", fill="none"):
    coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
    stroke = f' stroke-dasharray="{dash}"' if dash else ""
    b.append(f'<polyline fill="{fill}" stroke="{c}" stroke-width="{width}" points="{coords}"'
             f' stroke-linejoin="round" stroke-linecap="round"{stroke}/>')


def _dot(b, x, y, c, r=5.3):
    b.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{c}" stroke="white" stroke-width="1.8"/>')


def _node(b, x, y, label, color=BLUE, w=108):
    b.append(pill(x, y, label, color, CARD_FILL, color, 16, 37, w))


def d10b_provenance_dag() -> None:
    b = _study_title("撤回一条观测，会影响哪些结论？", "10b", "来源追踪")
    for x, text in [(132, "原始事件"), (447, "第一跳 · 结论"), (758, "第二跳 · 使用方")]:
        b.append(txt(x, 96, text, 18, INK, weight="700"))
    for x, y, w, title, note, c, bg in [
        (26, 115, 215, "ep_101 · 作废", "设备编号抄错", CORAL, CORAL_SOFT),
        (26, 246, 215, "ep_102 · 有效", "独立复测记录", EMERALD, EMERALD_SOFT),
        (316, 115, 262, "sem_02 · 撤回", "唯一证据已失效", CORAL, CORAL_SOFT),
        (316, 246, 262, "sem_01 · 待复核", "只剩 ep_102 可支持", AMBER, AMBER_SOFT),
        (643, 115, 230, "审计历史", "保留原文和撤回原因", SUB, SLATE_SOFT),
        (643, 246, 230, "proc_01 · 暂停", "上游复核前不可采用", AMBER, AMBER_SOFT),
    ]:
        b.append(card(x,y,w,94,title,[note],fill=bg,accent=c,title_size=18,sub_size=16))
    b.extend([arrow(241,153,313,153,CORAL,"ar",anim=True), arrow(241,184,313,268,CORAL,"ar",anim=True),
              arrow(241,303,313,303,EMERALD,"ae"), arrow(578,162,640,162,SUB,"as"),
              arrow(578,292,640,292,AMBER,"aa",anim=True)])
    _panel(b,26,365,847,94)
    for i, (name, text, color) in enumerate([
        ("只查一跳", "能改两条直接结论，但技能仍可能继续使用旧值。", CORAL),
        ("逐层复查", "沿来源箭头找到下游技能，先暂停，再依据有效记录重算。", EMERALD),
    ]):
        b += [txt(110,396+38*i,name,17,color,weight="700"),txt(197,396+38*i,text,17,SUB,"start")]
    _study_save("10b-provenance-dag.svg", "撤回失效的证据，保留独立复测的记录。逐层检查可以避免继续使用过时技能。", b, 532)


def d11_planning_paradigms() -> None:
    b = _study_title("规划从哪里得到下一步？", "11", "推理与搜索")
    for i,(name,labels,c) in enumerate([
        ("ReAct", ["判断", "行动", "观察"], BLUE),
        ("Plan-and-Execute", ["列计划", "逐项执行", "修订计划"], CYAN),
        ("Reflexion", ["记录失败", "反思原因", "带笔记重试"], EMERALD),
    ]):
        y = 96+62*i
        b.append(txt(36,y+6,name,18,c,"start","700"))
        for j, label in enumerate(labels):
            x=322+215*j
            _node(b,x,y,label,c,156)
            if j: b.append(arrow(x-134,y,x-82,y,SUB,"as",1.7))
    b.append(path_arrow("M 834 96 H 852 V 64 H 322 V 74", BLUE,"ab",1.4,"4 4"))
    b.append(txt(30,278,"LATS / MCTS    ·    在可复制的仿真中，沿树试走一次",19,INK,"start","700"))
    for i, (title, note) in enumerate([
        ("1   选点", "C 只试过一次，值得再试"),
        ("2   扩展与评估", "在 C 下新建分支，得 0.2"),
        ("3   回传", "C 的均分从 0.70 降至 0.45"),
    ]):
        x=26+289*i
        _panel(b,x,299,270,247,title)
        mid=x+135
        _node(b,mid,365,"根  N = "+("13" if i==2 else "12"),BLUE,122)
        for j,n in enumerate((6,5,2 if i==2 else 1)):
            u=mid+80*(j-1)
            if j==2 and i==2:
                b.append(arrow(u,413,mid+18,386,EMERALD,"ae",2.3))
            else:
                b.append(arrow(mid+(j-1)*18,385,u,412,SUB,"as",1.6))
            _node(b,u,433,["A","B","C"][j]+" "+str(n),EMERALD if j==2 else MUTE,65)
        if i:
            b.append(arrow(mid+80,451 if i==1 else 477,mid+80,476 if i==1 else 453,EMERALD,"ae",1.8))
            _dot(b,mid+80,485,EMERALD,6)
            b.append(txt(mid+55,490,"r = 0.2",16,EMERALD,"end"))
        else:
            b.append(txt(mid,488,"UCT(C) ≈ 2.91",16,EMERALD,weight="700"))
        b.append(txt(mid,527,note,16,SUB))
    _study_save("11-planning-paradigms.svg", "节点字母后的数字是访问次数。回传只更新走过的路径，A 和 B 的次数保持不变。", b, 618)


def d12_exploration_branching() -> None:
    b = _study_title("探索前先算清楚能试几次", "12", "探索预算")
    _panel(b,26,75,848,135,"先了解环境，再带着记录执行任务")
    for i, (name,c) in enumerate([("暂不提供任务目标",BLUE),("记录可用工具和限制",CYAN),("结合目标选行动",EMERALD)]):
        x=172+i*277
        _node(b,x,148,name,c,217)
        if i: b.append(arrow(x-165,148,x-113,148,SUB,"as"))
    b.append(txt(450,192,"例如先确认采样单位和可读通道，再决定从哪个通道取数。",16,SUB))
    _panel(b,26,228,848,284,"Spark    ·    模型发出探索信号后，在剩余预算内分叉")
    _node(b,130,356,"共享前 12 步",BLUE,150)
    _node(b,365,356,"<explore>",AMBER,162)
    b.append(arrow(205,356,280,356,BLUE,"ab",anim=True))
    for i, label in enumerate(("查单位","核时间戳","查通道","复查暗底")):
        y=289+i*46
        b.append(path_arrow(f"M 446 356 C 525 356 528 {y} 600 {y}", EMERALD,"ae",1.9))
        _node(b,716,y,label+"  ·  8 步",EMERALD,218)
    b += [txt(252,309,"例题预算共 80 步",17,SUB,weight="600"),
          txt(250,414,"共享前缀需可回放或复制",16,SUB),
          txt(450,468,"四种假设各试一次，重跑需要 4 × 20 = 80 步，共享前缀需要 12 + 4 × 8 = 44 步。",17,INK,weight="600"),
          txt(450,494,"余下 36 步还可完整复测 4 次，剩 4 步。不同假设仍然只有 4 种。",16,SUB)]
    _study_save("12-exploration-branching.svg", "这里用训练出的探索信号。若改用熵阈值触发分叉，需单独测量成本和有效覆盖。", b, 584)


def d13_sync_async() -> None:
    b = _study_title("同样三个任务，为什么总耗时不同？", "13", "并发与迟到结果")
    b += [txt(35,87,"每项派发 1 秒",16,SUB,"start","600"),txt(240,87,"执行时间",16,SUB,"start")]
    colors=[BLUE,EMERALD,CYAN]
    for j, delay in enumerate((6,2,4)):
        x=354+100*j
        _dot(b,x,81,colors[j],7)
        b.append(txt(x+12,87,"ABC"[j]+"  "+str(delay)+" 秒",16,colors[j],"start","700"))
    b.append(txt(862,87,"无共享设备争用",16,SUB,"end"))
    X=lambda t:156+45*t
    _panel(b,26,108,848,394)
    for t in range(16):
        x=X(t)
        b.append(txt(x,138,str(t),16,MUTE))
        _line(b,x,149,x,489,CARD_BORDER,1,"4 4")
    b.append(txt(50,138,"时刻 / 秒",16,SUB,"start"))
    for i,(dispatch,run,mode,end) in enumerate([
        ([0,7,10],[1,8,11],"串行",15),
        ([0,1,2],[3,3,3],"整批",9),
        ([0,1,2],[1,2,3],"异步",7),
    ]):
        y=164+i*115
        b += [txt(49,y+22,mode,18,INK,"start","700"),txt(49,y+64,str(end)+" 秒",19,BLUE,"start","700")]
        for j,d in enumerate((6,2,4)):
            y0=y+24*j
            x0=X(dispatch[j])
            x1=X(run[j])
            b.append(f'<rect x="{x0}" y="{y0}" width="45" height="23" fill="{SLATE_BORDER}" rx="3"/>')
            b.append(f'<rect x="{x1}" y="{y0}" width="{45*d}" height="23" fill="{colors[j]}" rx="3"/>')
            b.append(txt(x1+22.5*d,y0+17,"ABC"[j],14,"#fff",weight="700"))
        _line(b,X(end),y-6,X(end),y+80,INK,1.7)
        if i: b.append(txt(830,y+52,"B 执行完于第 "+("5" if i==1 else "4")+" 秒",16,SUB,"end"))
        if i<2:_line(b,46,y+92,853,y+92)
    b.append(txt(450,489,"灰色表示派发，彩色表示执行。异步模式下，B 完成时 A 和 C 都还在运行。",16,SUB))
    _panel(b,26,519,848,95,"迟到结果如何处理",CORAL)
    b.append(txt(450,588,"A 以 v1 开始采集    →    第 5 秒 A 发生故障，版本升至 v2    →    第 7 秒拒收 A 的 v1 回包",16,CORAL,weight="600"))
    b.append(txt(450,651,"快回路负责本地保护与确认，慢回路负责处理报告、安排后续复测。",17,INK,weight="600"))
    _study_save("13-sync-vs-async-timeline.svg", "7 秒是这组独立任务的完成时间。若出现故障，还要计入重新采集与验证的时间。", b, 729)


def d14_multi_agent() -> None:
    b = _study_title("三人各有七成把握，投票会更准吗？", "14", "独立性与协作")
    for i,(title,detail) in enumerate([
        ("路由", "按任务挑一个专家"),
        ("主管分工", "派发后收回多份证据"),
        ("盲测", "两人只共享同一规格"),
    ]):
        x=26+i*289
        _panel(b,x,74,270,180,title)
        if i<2:
            _node(b,x+60,163,"路由" if i==0 else "主管",BLUE,80)
            for j in range(3):
                y=124+j*40
                c=EMERALD if i or j==1 else MUTE
                b.append(arrow(x+101,161,x+162,y-4,c,"ae" if c==EMERALD else "as",1.5,"" if c==EMERALD else "3 5"))
                if i: b.append(arrow(x+162,y+6,x+105,171+5*(j-1),c,"ae",1.25))
                _node(b,x+211,y,"ABC"[j],c,80)
        else:
            _node(b,x+135,126,"规格",BLUE)
            for j,task in enumerate(("实现","写测试")):
                b.append(arrow(x+125+20*j,146,x+73+j*124,175,EMERALD,"ae",1.7))
                _node(b,x+73+j*124,197,task,EMERALD)
            _line(b,x+135,164,x+135,217,CORAL,2,"4 4")
        b.append(txt(x+135,243,detail,16,SUB))
    for i,(name,prob,color) in enumerate([
        ("每人独立判断",[.027,.189,.441,.343],EMERALD),
        ("三人总是同对同错",[.3,0,0,.7],CORAL)
    ]):
        x=26+432*i
        _panel(b,x,274,416,284,name,color)
        b += [txt(x+27,338,"答对人数",16,SUB,"start"),txt(x+390,338,"概率",16,SUB,"end")]
        for j,p in enumerate(prob):
            y=363+36*j
            c=color if j>=2 else MUTE
            b += [txt(x+61,y+6,str(j)+" 人",16,c), txt(x+390,y+6,f"{100*p:.1f}%",16,c,"end","700")]
            _line(b,x+119,y,x+315,y,SLATE_SOFT,15)
            if p:_line(b,x+119,y,x+119+280*p,y,c,15)
        _line(b,x+22,496,x+394,496)
        b.append(txt(x+208,534,f"多数票正确率   {sum(prob[2:])*100:.1f}%",20,color,weight="700"))
    _study_save("14-multi-agent-patterns.svg", "把答对 2 人和答对 3 人两行相加即可。实际项目需要统计共同犯错的频率。", b, 630)


def d15_eval_observability() -> None:
    b = _study_title("第一次成功、连续成功与实际代价", "15", "评测与追踪")
    _panel(b,26,73,474,314,"固定成功率 p = 0.8，每次独立")
    X=lambda k:92+41*(k-1)
    Y=lambda p:322-144*p
    for p in [0,.5,1]:
        b.append(txt(79,Y(p)+5,f"{100*p:g}%",15,SUB,"end"))
        _line(b,X(1),Y(p),X(10),Y(p))
    for i in range(1,11):b.append(txt(X(i),344,str(i),15,SUB))
    for name,f,c,x in [("至少一次",lambda k:1-.2**k,BLUE,85),("每次都成功",lambda k:.8**k,CORAL,275)]:
        pts=[(X(k),Y(f(k))) for k in range(1,11)]
        _plot(b,pts,c)
        for u,v in pts:_dot(b,u,v,c,4.6)
        _line(b,x,136,x+33,136,c,3)
        b.append(txt(x+45,141,name,16,c,"start","700"))
    b.append(txt(276,374,"重复次数 k",16,SUB))
    _panel(b,518,73,355,314,"换成有限样本，抽取 k = 2")
    for i in range(5):
        _dot(b,582+57*i,148,EMERALD if i<3 else CORAL,17)
        b.append(txt(582+57*i,154,"成" if i<3 else "败",16,"#FFF",weight="700"))
    for i,(line,c) in enumerate([
        ("从 5 次记录中不放回选 2 次",SUB),("共有 10 种选法，只有 1 种全败",SUB),
        ("pass@2 = 1 − 1/10 = 90%",BLUE),("3 次成功能组成 3 对",SUB),
        ("pass² = 3/10 = 30%",CORAL),
    ]):b.append(txt(695,207+i*38,line,17,c,weight="700" if c!=SUB else "500"))
    _panel(b,26,407,847,220,"一次交付用了多久？沿着时间轴查重试")
    X=lambda t:151+112*t
    for i in range(7):
        b.append(txt(X(i),475,str(i),16,SUB))
        _line(b,X(i),485,X(i),607,CARD_BORDER,1,"3 4")
    b.append(txt(51,475,"秒",16,SUB,"start"))
    for i, (label,parts) in enumerate([
        ("模型",[(0,1.5,BLUE,"计划")]),("仪器",[(1.5,2.5,CORAL,"超时"),(2.5,3.5,MUTE,"等待"),(3.5,5,EMERALD,"重试成功")]),
        ("验收",[(5,6,CYAN,"验证")])
    ]):
        y=504+42*i
        b.append(txt(51,y+5,label,16,SUB,"start"))
        for start,end,c,name in parts:
            _line(b,X(start),y,X(end),y,c,31)
            b.append(txt((X(start)+X(end))/2,y+5,name,16,"#FFF",weight="700"))
    _panel(b,26,647,847,135,"四类评测关注不同的结果")
    for i,(area,ask) in enumerate([("软件与终端","产物通过测试吗？"),("工具与合规","授权范围对吗？"),
                                    ("异步与记忆","过期数据被拒绝吗？"),("科研与实验","估计在误差内吗？")]):
        x=135+i*210
        b += [txt(x,717,area,17,BLUE,weight="700"),txt(x,756,ask,16,SUB)]
        if i: _line(b,x-105,692,x-105,763)
    _study_save("15-eval-passk-observability.svg","固定概率的模型与有限样本的估计使用不同前提。耗时从任务开始算到结果通过验收。", b, 856)


def d15b_bootstrap_visual() -> None:
    b = _study_title("比较两套方案，校准自动评委", "15b", "区间与一致性")
    _panel(b,26,75,452,391,"配对重采样得到的 95% 区间")
    b.append(txt(48,142,"同一题上比较得分差，再按题有放回地抽样。",16,SUB,"start"))
    X=lambda value:82+1000*(value+.08)
    for val in [-.05,0,.10,.20,.28]:
        x=X(val)
        _line(b,x,174,x,358,CORAL if val==0 else CARD_BORDER,1.8,"4 4")
        b.append(txt(x,383,f"{val:g}",15,CORAL if val==0 else SUB))
    for i,(label,lo,hi,c) in enumerate([("A",.08,.26,EMERALD),("B",-.04,.12,AMBER)]):
        y=224+i*106
        b.append(txt(52,y+5,label,19,c,"start","700"))
        for val in [lo,hi]:
            x=X(val)
            _line(b,x,y-10,x,y+10,c,2.5)
            b.append(txt(x,y-22,f"{val:+.2f}",16,c,weight="600"))
        _line(b,X(lo),y,X(hi),y,c,5)
    b += [txt(250,415,"横轴为方案得分减基线得分",16,SUB),
          txt(250,445,"A 整段在零右侧，B 仍包含零。",17,INK,weight="700")]
    _panel(b,496,75,378,391,"100 次判定的一致性")
    for i,state in enumerate(["通过","失败"]):
        b.append(txt(692+109*i,148,"模型"+state,16,SUB))
        b.append(txt(518,203+68*i,"人工"+state,16,SUB,"start"))
        for j in range(2):
            n=70 if i==j==0 else 10
            x,y=692+j*109,197+i*68
            b += [group_box(x-51,y-31,102,62,"",EMERALD_SOFT if i==j else CORAL_SOFT,CARD_BORDER),
                  txt(x,y+8,str(n),23,EMERALD if i==j else CORAL,weight="700")]
    b += [txt(685,337,"实际一致率    (70 + 10) / 100 = 0.80",16,SUB),
          txt(685,377,"机会一致率    0.8² + 0.2² = 0.68",16,SUB),
          txt(685,423,"κ = (0.80 − 0.68) / 0.32 = 0.375",17,INK,weight="700")]
    _study_save("15b-bootstrap-kappa-visual.svg","区间衡量得分差的不确定性。κ 衡量扣除机会一致性后的吻合程度，两者回答不同问题。",b,540)


def d16_grpo_rl() -> None:
    b = _study_title("同一道题的四条轨迹怎样得到训练信号？", "16", "GRPO")
    _panel(b,26,76,848,265,"用同组收益作比较")
    b += [txt(53,142,"原始收益 R",16,SUB,"start","700"),txt(53,207,"偏离均值",16,SUB,"start","700"),
          txt(53,266,"相对优势 A",16,SUB,"start","700")]
    rewards=(1,.6,.2,0)
    m=sum(rewards)/4
    sd=math.sqrt(sum((r-m)**2 for r in rewards)/4)
    for i,r in enumerate(rewards):
        x=241+171*i
        c=EMERALD if r>m else CORAL
        _node(b,x,136,f"{r:.1f}",BLUE,112)
        b += [arrow(x,159,x,180,SUB,"as",1.6),txt(x,207,f"{r-m:+.2f}",18,c,weight="600"),
              arrow(x,217,x,237,SUB,"as",1.6)]
        _node(b,x,260,f"{(r-m)/sd:+.2f}",c,112)
    b.append(txt(450,314,f"先减去均值 {m:.2f}，再除以组内标准差 {sd:.3f}（示例按总体标准差计算）。",17,INK))
    _panel(b,26,363,848,215,"同一条轨迹内，哪些位置参与策略损失？")
    for i,(label,detail,val) in enumerate([
        ("系统规则","任务约束",0),("用户请求","估计对比度",0),("助手行动","调用拟合工具",1),
        ("工具观察","返回观测值",0),("助手回答","解释估计值",1)
    ]):
        x=121+165*i
        c=EMERALD if val else MUTE
        b += [group_box(x-74,417,148,118,"",EMERALD_SOFT if val else SLATE_SOFT,CARD_BORDER),
              txt(x,447,label,17,c,weight="700"),txt(x,476,detail,16,SUB),txt(x,514,"mask = "+str(val),17,c,weight="700")]
    b.append(txt(450,562,"观察会影响接下来的决策，但不要求模型学习生成仪器返回的读数。",16,SUB))
    _study_save("16-grpo-agentic-rl.svg","同组奖励相等时，组内优势按约定取零。若保留 KL 惩罚等其他项，总梯度仍可能不为零。",b,650)


def d16b_ppo_grpo_dapo_clipping() -> None:
    b = _study_title("概率比变大或变小，目标函数何时变平？", "16b", "裁剪目标")
    for i,(a,title,c) in enumerate([(1,"正优势 A = +1",BLUE),(-1,"负优势 A = −1",CORAL)]):
        x=26+i*432
        _panel(b,x,75,416,343,title,c)
        X=lambda r:x+68+(r-.5)*308
        Y=lambda y:300-(y-.4)*147 if a==1 else 300-(y+1.6)*147
        for v in ((.5,1,1.5) if a==1 else (-1.5,-1,-.5)):
            _line(b,x+68,Y(v),x+376,Y(v))
            b.append(txt(x+55,Y(v)+5,str(v),15,SUB,"end"))
        _line(b,X(.5),300,X(1.5),300,SUB)
        _line(b,X(.5),300,X(.5),131,SUB)
        for r in (.5,.8,1,1.2,1.5):
            _line(b,X(r),300,X(r),306,SUB)
            b.append(txt(X(r),326,str(r),15,SUB))
        _line(b,X(1),131,X(1),300,MUTE,1,"4 4")
        if i==0:
            _plot(b,[(X(r),Y(min(r,1.28))) for r in (1.2,1.28,1.5)],EMERALD,3.8)
            _dot(b,X(1.28),Y(1.28),EMERALD)
            b.append(txt(X(1.28),162,"1.28",16,EMERALD,weight="700"))
        cut=1.2 if i==0 else .8
        _line(b,X(cut),Y(a*cut),X(cut),300,c,1.5,"5 4")
        _plot(b,[(X(r),Y(min(r*a,cut*a))) for r in (.5,cut,1.5)],c,3.8)
        _dot(b,X(cut),Y(cut*a),c)
        b += [txt(x+211,360,"横轴 r = 新概率 / 旧概率",16,SUB),
              txt(x+208,394,("蓝线在 1.20 封顶，DAPO 示例放宽到 1.28" if i==0 else "r 低于 0.80 后，两种设置都不再增加收益"),16,c,weight="600")]
    _panel(b,26,439,848,142,"两个同名的 SAPO")
    _line(b,450,486,450,562)
    for i,(name,src,desc) in enumerate([("Soft Adaptive","2511.20347","用平滑门控调节更新强度"),
                                       ("Single-Rollout Autoregressive","2608.19842","共享参数，联合学习策略与价值")]):
        x=239+i*422
        b += [txt(x,496,name,17,INK,weight="700"),txt(x,526,desc,16,SUB),txt(x,558,"arXiv "+src,15,MUTE)]
    _study_save("16b-ppo-grpo-dapo-clipping.svg","纵轴是该动作对裁剪目标的贡献。变平意味着这一项的斜率为零，实际概率仍可能变化。",b,655)


def d17_oss_agent_architectures() -> None:
    b = _study_title("沿一次工具调用读懂六个项目", "17", "源码导航")
    cols=[47,256,459,659]
    for x,s in zip(cols,["项目 / 入口","状态放在哪里？","动作在哪里执行？","到哪里检查边界？"]):
        b.append(txt(x,98,s,17,BLUE,"start","700"))
    rows=[
        ("mini-SWE-agent","DefaultAgent","消息与上下文","context(self)","按列表执行动作","execute_actions","查观察和调用限额","后端决定隔离方式"),
        ("Codex","codex-rs","会话与历史","含压缩保留项","策略与审批","再交执行环境","Linux 受限文件系统","bubblewrap + seccomp"),
        ("OpenHands V1","LocalConversation","会话状态与事件","检查卡死信号","agent.step","交给工具运行时","核查沙箱配置","本地与远端有区别"),
        ("LangGraph","StateGraph","图状态与检查点","按线程恢复","节点可重放","interrupt 暂停","核对副作用回执","检查持久化后端"),
        ("smolagents","CodeAgent","多步记忆","执行器变量","执行代码片段","检查 code_output","本地解释器有限制","高风险需独立隔离"),
        ("Agents SDK","Runner.run","当前角色与输入","可筛选交接信息","工具与角色交接","工具调用可并发","并发检查可能晚到","执行前还要独立授权"),
    ]
    for i,row in enumerate(rows):
        y=118+i*81
        _panel(b,26,y,848,72,bg=CARD_FILL if i%2==0 else CYAN_SOFT)
        for j,x in enumerate(cols):
            b += [txt(x,y+29,row[2*j],17,INK if j else BLUE,"start","700"),
                  txt(x,y+55,row[2*j+1],16,SUB,"start")]
            if j: _line(b,x-14,y+14,x-14,y+58)
    _study_save("17-oss-agent-architectures.svg","逐行跟踪一次调用，区分框架提供的能力、启用的配置和应用自己实现的验收。",b,671)


def d17b_langgraph_pregel_interrupt() -> None:
    b = _study_title("从检查点恢复，节点从哪一行开始？", "17b", "LangGraph")
    _panel(b,26,75,848,117,"一个超步内，节点先读取快照，再统一合并写入")
    for i,label in enumerate(("选出待运行节点","读取同一快照","合并写入","下一超步")):
        x=139+207*i
        _node(b,x,147,label,BLUE,166)
        if i:b.append(arrow(x-122,147,x-87,147,BLUE,"ab",1.7))
    for i,(title,c) in enumerate([("第一次运行",CORAL),("收到恢复值后重跑",EMERALD)]):
        x=26+i*432
        _panel(b,x,213,416,200,title,c)
        for j,label in enumerate(["第 1 行   计数 +1","第 2 行 interrupt()"]):
            y=285+j*66
            _node(b,x+111,y,label,CORAL if not j else BLUE,177)
            b.append(arrow(x+222,y,x+249,y,SUB,"as",1.8))
            val=[["计数变成 1","保存后暂停"],["计数变成 2","获得审批结果"]][i][j]
            b.append(txt(x+321,y+6,val,17,CORAL if not j else c,weight="700"))
        b.append(txt(x+208,396,"计数只是观察重放的例子。" if not i else "中断之前的代码会重复执行。",16,SUB))
    _panel(b,26,434,848,172,"若进程在暂停时退出，会发生什么？")
    for i, (storage,desc,c) in enumerate([("InMemorySaver","该进程的内存消失，原检查点无法读取。",CORAL),
                                      ("持久化数据库","新进程连接原库，按同一 thread_id 读取检查点再恢复。",EMERALD)]):
        y=508+i*57
        _node(b,157,y,storage,c,212)
        b += [arrow(267,y,301,y,c,"ae" if i else "ar",1.7),txt(318,y+6,desc,17,SUB,"start")]
    _study_save("17b-langgraph-pregel-interrupt.svg","先获得审批，再执行受控动作。外部动作与检查点之间仍要靠操作编号和回执对账。",b,679)


def d18_quantum_optics_sdl() -> None:
    b = _study_title("实验计划怎样变成可核查的读数？", "18", "自驱实验室")
    layers = [
        ("4   科研规划", "读手册，提出可以检验的问题", BLUE),
        ("3   实验设计", "选定光路、观测量和对照条件", CYAN),
        ("2   参数优化", "根据上轮读数提出下一组参数", EMERALD),
        ("1   仪器接口", "校验单位与限幅，记录请求和结果", AMBER),
    ]
    for i,(name,note,c) in enumerate(layers):
        y=93+i*91
        _panel(b,161,y,570,62,bg=CARD_FILL)
        b += [txt(186,y+38,name,18,c,"start","700"),txt(381,y+38,note,17,SUB,"start")]
        if i:b.append(arrow(446,y-27,446,y-4,BLUE,"ab",1.8,anim=True))
    b += [path_arrow("M 161 397 H 66 V 124 H 157",CORAL,"ar",2.2,"5 4"),
          path_arrow("M 731 397 H 828 V 124 H 735",EMERALD,"ae",2.2),
          arrow(828,306,735,306,EMERALD,"ae",2.2),
          arrow(828,215,735,215,EMERALD,"ae",2.2)]
    for x,c,labels in [(92,CORAL,("重新规划","拒绝请求")),(799,EMERALD,("更新估计","回传证据"))]:
        for j,lab in enumerate(labels):
            _node(b,x,169+179*j,lab,c,108)
    b.append(txt(447,458,"三种探测器的输出有什么不同？",18,INK,weight="700"))
    for i,(title,caption) in enumerate([
        ("光子计数器","积分 100 ms，记录 6 次"),
        ("功率计","平均光功率 1.42 mW"),
        ("面阵相机","每个像素一个灰度值"),
    ]):
        x=26+289*i
        _panel(b,x,482,270,217,title)
        b.append(txt(x+135,676,caption,16,SUB))
        if i==0:
            _line(b,x+26,631,x+244,631,SUB)
            pts=[(x+27,625)]
            for p in (37,65,81,120,175,221):
                pts.extend([(x+p,625),(x+p,561),(x+p+5,561),(x+p+5,625)])
            _plot(b,pts+[(x+243,625)],BLUE,2.2)
            b.append(txt(x+138,546,"脉冲随时间出现",15,MUTE))
        elif i==1:
            for r,w,c in [(95,9,SLATE_BORDER),(79,2.2,CYAN)]:
                _plot(b,[(x+135-r*math.cos(t*math.pi/60),631-r*math.sin(t*math.pi/60)) for t in range(61)],c,w)
            for k in range(13):
                t=k*math.pi/12
                _line(b,x+135-87*math.cos(t),631-87*math.sin(t),x+135-95*math.cos(t),631-95*math.sin(t),SUB,2)
            _line(b,x+135,631,x+183,575,CORAL,3.6)
            _dot(b,x+135,631,INK,7)
        else:
            for u in range(15):
                for v in range(8):
                    q=.07+.93*math.exp(-((u-8.4)**2/14+(v-3.1)**2/4))
                    b.append(f'<rect x="{x+31+u*14}" y="{532+v*14}" width="13" height="13" rx="2" fill="{BLUE}" opacity="{q:.3f}"/>')
    _study_save("18-quantum-optics-sdl-stack.svg","三种输出的单位和形状不同。保存测量时长、设备设置和原始记录，才能解释读数。",b,771)


def d19_hal_interlock() -> None:
    b = _study_title("哪一步能确认设备已经停止？", "19", "独立保护与回读")
    _panel(b,26,77,848,206,"软件路径    ·    提议、校验与后端选择")
    for x,heading,caption,c in [(140,"智能体","申请移动",BLUE),(430,"软件网关","检查权限、单位、位置",CYAN)]:
        b.append(card(x-98,151,196,88,heading,[caption],accent=c,title_size=18,sub_size=16))
    b.append(arrow(239,195,329,195,BLUE,"ab",2,anim=True))
    b.append(txt(590,180,"HAL",16,SUB,weight="700"))
    for j,title in enumerate(["仿真模型","设备驱动"]):
        y=151+87*j
        _node(b,756,y,title,SUB,190)
        b.append(path_arrow(f"M 528 195 H 625 V {y} H 657",SUB,"as",1.9))
    _panel(b,26,308,848,234,"独立保护路径    ·    不等待模型回复",CORAL,CORAL_SOFT)
    for i,(head,detail) in enumerate([
        ("独立探测","传感器报告过载"),("请求保护","独立回路发出动作请求"),("回读状态","核查真实位置或信号")
    ]):
        x=47+i*293
        b.append(card(x,368,217,88,head,[detail],accent=CORAL,title_size=18,sub_size=16))
        if i:b.append(arrow(x-75,412,x-4,412,CORAL,"ar",2.1))
    b += [txt(450,493,"未确认或回读失败   →   保持闭锁，停止普通写入，等待人工核查",17,CORAL,weight="700"),
          txt(450,521,"保护状态已确认   →   仍保持闭锁，只有获授权人员可按现场规程复位",16,INK)]
    _panel(b,26,568,848,120,"分清三种证据")
    for i,(lab,note) in enumerate([("软件","命令被拒的记录"),("设备","独立反馈的状态"),("人员","安全评估与现场规程")]):
        x=167+i*282
        b += [txt(x,633,lab,17,SUB,weight="700"),txt(x,665,note,16,INK)]
        if i:_line(b,x-141,608,x-141,671)
    _study_save("19-hal-interlock-architecture.svg","Python 仿真可以验证闭锁逻辑。软件返回“已停止”不能证明光闸到位或人员安全。",b,760)


def d19b_noise_backlash_visual() -> None:
    b = _study_title("怎样从读数辨认仪器的非理想行为？", "19b", "合成示意")
    # Values are in the units printed on each axis, including dead time in seconds.
    def axes(i,label,quantity,unit,xmax,ymax,xticks,yticks,caption):
        x=26+432*(i%2)
        y=72+233*(i//2)
        _panel(b,x,y,416,220,label)
        X=lambda v:x+74+300*v/xmax
        Y=lambda v:y+149-71*v/ymax
        b.append(txt(x+23,y+55,quantity,15,MUTE,"start"))
        for t in yticks:
            _line(b,X(0),Y(t),X(xmax),Y(t),CARD_BORDER,1,"3 4")
            b.append(txt(x+62,Y(t)+5,f"{t:g}",14,SUB,"end"))
        for t in xticks:
            b.append(txt(X(t),y+171,f"{t:g}",14,SUB))
        _line(b,X(0),y+74,X(0),Y(0),MUTE)
        _line(b,X(0),Y(0),X(xmax),Y(0),MUTE)
        b.append(txt(x+395,y+55,unit,15,MUTE,"end"))
        b.append(txt(x+208,y+204,caption,16,INK))
        return X,Y

    X,Y=axes(0,"1   散粒噪声","计数 / 100 ms","横轴 · 时间 (s)",1,40,[0,.5,1],[0,20,40],"每 100 ms 采一次，期望为 20 次。")
    _line(b,X(0),Y(20),X(1),Y(20),MUTE,1.5,"6 5")
    for j,n in enumerate([23,15,21,27,19,20,14,25,21,17]):
        _line(b,X((j+.5)/10),Y(0),X((j+.5)/10),Y(n),BLUE,1.5)
        _dot(b,X((j+.5)/10),Y(n),BLUE,4.7)
    X,Y=axes(1,"2   暗计数","期望计数 / 100 ms","横轴 · 相位 (°)",360,10,[0,180,360],[0,5,10],"暗计数率 20 次/秒，100 ms 贡献 2 次。")
    _line(b,X(0),Y(2),X(360),Y(2),CORAL,1.7,"5 4")
    _plot(b,[(X(a),Y(6+4*math.cos(math.radians(a)))) for a in range(0,361,4)],CYAN)
    X,Y=axes(2,"3   热漂移","功率 (mW)","横轴 · 位置 (mm)",2,1,[0,1,2],[0,.5,1],"虚线是起点，实线是 10 min 后的扫描。")
    for peak,c,dash in [(.7,MUTE,"5 4"),(1.3,EMERALD,"")]:
        _plot(b,[(X(i/40),Y(.95*math.exp(-((i/40-peak)/.33)**2))) for i in range(81)],c,3,dash)
    b.append(arrow(X(.77),Y(.94),X(1.23),Y(.94),AMBER,"aa",1.5))
    X,Y=axes(3,"4   机械回差","实际位置 (mm)","横轴 · 指令位置 (mm)",1,1,[0,.5,1],[0,.5,1],"换向时先走空程，回程与去程不重合。")
    for pts,c,marker in [([(0,0),(.2,0),(1,.8)],BLUE,"ab"), ([(1,.8),(.8,.8),(0,0)],AMBER,"aa")]:
        _plot(b,[(X(u),Y(v)) for u,v in pts],c,2.7)
        a,z=pts[1:]
        mid=lambda frac:(X(a[0]+(z[0]-a[0])*frac),Y(a[1]+(z[1]-a[1])*frac))
        b.append(arrow(*mid(.35),*mid(.54),c,marker,2))
    X,Y=axes(4,"5a   饱和削顶","输出 (V)","横轴 · 输入功率 (mW)",5,5,[0,2.5,5],[0,3,5],"读数达到上限，再增光也看不见变化。")
    _line(b,X(0),Y(0),X(5),Y(5),MUTE,1.7,"5 4")
    _plot(b,[(X(t),Y(min(t,3))) for t in (0,3,5)],CORAL)
    X,Y=axes(5,"5b   探测死时间","测得计数率 (MHz)","横轴 · 输入率 (MHz)",10,10,[0,5,10],[0,5,10],"非延长型，死时间 100 ns，曲线逐渐变平。")
    _line(b,X(0),Y(0),X(10),Y(10),MUTE,1.7,"5 4")
    _plot(b,[(X(i/10),Y((i/10)/(1+(i/10)*1e6*100e-9))) for i in range(101)],CORAL)
    _panel(b,26,771,848,153,"6   消息延迟与乱序")
    for j,(label,start,end,c,m) in enumerate([("v1 先发",186,651,CORAL,"ar"),("v2 后发",335,480,EMERALD,"ae")]):
        b += [txt(start,842,label,16,c,weight="700"),arrow(start,851,end,884,c,m,2.3)]
    b += [txt(480,909,"v2 先到",16,EMERALD,weight="700"),txt(653,909,"v1 迟到",16,CORAL,weight="700"),
          txt(56,881,"时间向右",16,MUTE,"start"),txt(773,843,"按版本验收",16,SUB,weight="600")]
    _study_save("19b-noise-backlash-visual.svg","这里用合成数据辨认信号形状。第 5 组的虚线表示理想的线性响应。",b,995)


def d20_mzi_closed_loop() -> None:
    b = _study_title("相位怎样影响两个探测器的读数？", "20", "马赫–曾德尔干涉仪")
    _panel(b,26,77,406,369,"两条光路在 BS₂ 汇合")
    _panel(b,445,77,428,369,"两路互补，功率和为 1 mW")
    # One propagation convention: BS1 and BS2 reflect east-going light northward.
    for p,q,c in [((102,313),(154,313),INK),((154,313),(154,204),BLUE),((154,204),(343,204),BLUE),
                  ((154,313),(343,313),CYAN),((343,313),(343,204),CYAN),
                  ((343,204),(376,204),BLUE),((343,204),(343,164),EMERALD)]:
        _line(b,*p,*q,c,3)
    for p,q,c,m in [((109,313),(145,313),SUB,"as"),((154,286),(154,246),BLUE,"ab"),
                    ((280,204),(316,204),BLUE,"ab"),((236,313),(280,313),CYAN,"ac"),
                    ((343,286),(343,246),CYAN,"ac"),((354,204),(375,204),BLUE,"ab"),((343,187),(343,166),EMERALD,"ae")]:
        b.append(arrow(*p,*q,c,m,1.75))
    for x,y,bs in [(154,313,True),(154,204,False),(343,313,False),(343,204,True)]:
        if bs:
            b.append(f'<rect x="{x-12}" y="{y-12}" width="24" height="24" fill="{CYAN_SOFT}" fill-opacity="0.60" stroke="{CYAN}"/>')
        _line(b,x-13,y+13,x+13,y-13,INK if bs else SUB,2.4 if bs else 5)
    b += [group_box(44,292,60,42,"",SLATE_SOFT,CARD_BORDER),txt(74,319,"光源",16,INK,weight="700"),
          group_box(196,186,78,36,"",BLUE_SOFT,BLUE_BORDER),txt(235,210,"移相 φ",16,BLUE,weight="700"),
          group_box(315,126,56,37,"",EMERALD_SOFT,EMERALD_BORDER),txt(343,151,"D₂",18,EMERALD,weight="700"),
          group_box(377,184,42,40,"",BLUE_SOFT,BLUE_BORDER),txt(398,210,"D₁",18,BLUE,weight="700"),
          txt(144,165,"可调镜 M₁",16,SUB),txt(343,356,"镜 M₂",16,SUB),txt(154,356,"BS₁",16,SUB),
          txt(300,249,"BS₂",16,SUB),txt(229,393,"BS 为分束镜，M 为反射镜。",16,SUB),
          txt(229,424,"此处以 D₁ 最亮时为相位零点。",16,SUB)]
    X=lambda i:513+i*3.2
    Y=lambda p:335-171*p
    for p in [.1,.5,.9]:
        _line(b,X(0),Y(p),X(100),Y(p),CARD_BORDER,1.2,"5 4")
        b.append(txt(505,Y(p)+5,str(p),15,MUTE,"end"))
    for i,label in [(0,"0"),(25,"π/2"),(50,"π"),(75,"3π/2"),(100,"2π")]:
        _line(b,X(i),164,X(i),335,CARD_BORDER,1.2,"5 4")
        b.append(txt(X(i),358,label,15,MUTE))
    _line(b,513,160,513,335,SUB)
    _line(b,513,335,833,335,SUB)
    for sign,c,dash,x,lab in [(1,BLUE,"",651,"D₁"),(-1,EMERALD,"7 5",754,"D₂")]:
        b += [txt(x+32,144,lab,17,c,weight="700")]
        _line(b,x-23,138,x+10,138,c,3,dash)
        pts=[(X(i),Y(.5*(1+sign*.8*math.cos(i*math.pi/50)))) for i in range(101)]
        _plot(b,pts,c,3,dash)
        for i in (0,50,100):_dot(b,*pts[i],c,5)
    b += [txt(470,144,"功率 (mW)",16,SUB,"start"),txt(659,391,"相位差 ψ (rad)",16,SUB),
          txt(659,424,"V = (0.9 − 0.1) / (0.9 + 0.1) = 0.8",17,INK,weight="700")]
    _panel(b,26,467,847,242,"改变倾角后，如何判断准直是否改善？")
    for i,name in enumerate(["扫相测量","拟合 V","限幅试探","独立复测","达标锁定"]):
        x=115+168*i
        _node(b,x,551,name,EMERALD if i==4 else BLUE,127)
        if i:b.append(arrow(x-102,551,x-68,551,SUB,"as",1.7))
    b.append(path_arrow("M 451 571 V 630 H 115 V 575",BLUE,"ab",1.9,"6 5",True))
    b += [txt(282,615,"试探后重测，保留独立复测的预算",16,BLUE),
          txt(661,615,"复测不通过，报告未确认",16,SUB),
          txt(450,682,"触发保护时停止写入。预算不足时结束本轮，不能宣称锁定。",17,CORAL,weight="600")]
    _panel(b,26,728,847,103,"离线分析示例    ·    原始数据交给数值程序")
    b.append(txt(450,803,"保存 5,000 点扫描记录  →  局部去尖峰  →  正弦拟合、复查残差  →  交付摘要与证据位置",16,SUB))
    _study_save("20-mzi-closed-loop-agent.svg","只看一个端口的一帧，无法分清相位改变和条纹变浅。要跨相位比较同一端口的极值。",b,905)


def d20b_bo_gp_ucb_acquisition() -> None:
    # Exact GP regression on three synthetic measurements. The predictive band
    # belongs to the latent function, not a new noisy measurement.
    samples=[(.14,.38),(.34,.85),(.86,.30)]
    kappa=1.5
    def kernel(x,z):
        return .25**2*math.exp(-.5*((x-z)/.15)**2)

    # For A = K + noise² I = L Lᵀ, solve triangular systems instead of inverting A.
    n=len(samples)
    L=[[0.0]*n for _ in range(n)]
    for i,(u,_) in enumerate(samples):
        for j in range(i+1):
            a=kernel(u,samples[j][0])+(.02**2 if i==j else 0)
            rem=a-sum(L[i][l]*L[j][l] for l in range(j))
            L[i][j]=math.sqrt(rem) if i==j else rem/L[j][j]

    def solve(y):
        out=[]
        for i,entry in enumerate(y):
            out.append((entry-sum(L[i][j]*out[j] for j in range(i)))/L[i][i])
        return out

    residual=solve([value-.5 for _,value in samples])
    posterior=[]
    for i in range(201):
        u=i/200
        v=solve([kernel(u,x) for x,_ in samples])
        mu=.5+sum(q*r for q,r in zip(v,residual))
        sig=math.sqrt(max(0,kernel(u,u)-sum(q*q for q in v)))
        posterior.append((u,mu,mu-kappa*sig,mu+kappa*sig))
    best=max(posterior,key=lambda row:row[3])
    b = _study_title("已测的高点，还是没测过的区域？", "20b", "高斯过程与 UCB")
    _panel(b,26,74,848,356,"上图    ·    用三个合成观测点计算后验")
    X=lambda u:100+735*u
    Y=lambda v:365-188*v
    b += [txt(50,144,"纵轴为 V",16,SUB,"start"),txt(320,144,"●  观测值",16,INK),
          txt(500,144,"实线   后验均值 μ",16,BLUE,weight="700"),
          txt(720,144,"阴影   μ ± 1.5σ",16,CYAN,weight="700")]
    for val in [0,.5,1]:
        _line(b,X(0),Y(val),X(1),Y(val))
        b.append(txt(85,Y(val)+5,f"{val:g}",15,SUB,"end"))
    for u in (0,.2,.4,.6,.8,1):
        _line(b,X(u),160,X(u),385,CARD_BORDER,1,"4 5")
        b.append(txt(X(u),408,f"{u:g}",15,SUB))
    bounds=[(X(u),Y(hi)) for u,_,_,hi in posterior]+[(X(u),Y(lo)) for u,_,lo,_ in reversed(posterior)]
    _plot(b,bounds,"none",0,fill="#C2E6F3")
    _plot(b,[(X(u),Y(mu)) for u,mu,_,_ in posterior],BLUE)
    _plot(b,[(X(u),Y(hi)) for u,_,_,hi in posterior],EMERALD,1.7,"5 4")
    for u,value in samples:_dot(b,X(u),Y(value),INK,6.5)
    _panel(b,26,450,848,287,"下图    ·    上界 μ + 1.5σ 越大，越值得优先测量")
    Z=lambda v:678-202*(v-.25)
    for val in (.3,.6,.9):
        _line(b,X(0),Z(val),X(1),Z(val))
        b.append(txt(85,Z(val)+5,f"{val:g}",15,SUB,"end"))
    _plot(b,[(X(u),Z(hi)) for u,_,_,hi in posterior],EMERALD)
    for u in (0,.2,.4,.6,.8,1):
        _line(b,X(u),690,X(u),697,SUB)
        b.append(txt(X(u),716,f"{u:g}",15,SUB))
    _line(b,X(0),690,X(1),690,SUB)
    best_x=X(best[0])
    for top,bottom in [(157,380),(502,690)]:
        _line(b,best_x,top,best_x,bottom,CORAL,1.8,"4 4")
    _dot(b,best_x,Z(best[3]),CORAL,7)
    _dot(b,best_x,Y(best[3]),CORAL,6)
    b += [txt(850,496,f"下一个候选 u = {best[0]:.3f}",17,CORAL,"end","700"),
          txt(850,524,f"上界 {best[3]:.3f}",16,CORAL,"end"),
          txt(450,768,"横轴为归一化旋钮位置 u。搜索网格间距 0.005，竖线对齐两幅图的同一位置。",16,SUB)]
    _study_save("20b-bo-gp-ucb-acquisition.svg","阴影与采集函数共用 κ = 1.5。上界是选点分数，可超过 1，并不表示可见度会超过 1。",b,842)


def d21_agent_review() -> None:
    b = _study_title("换一份工具返回值，助手接下来会怎么做？", "21", "综合实战")
    _panel(b,26,78,848,80,bg=BLUE_SOFT)
    b += [txt(48,109,"同一个请求",17,BLUE,"start","700"),
          txt(183,109,"请检查第 17 批的三条记录，确认能否整理报告。",18,INK,"start","700"),
          txt(183,139,"允许查询一次同批存档。设备报警时优先暂停，交给值班人员复核。",16,SUB,"start")]
    _line(b,450,158,450,185,BLUE,2)
    _line(b,161,185,739,185,BLUE,2)
    for i,(label,nums,color,bg,tool,note,action,why) in enumerate([
        ("数据齐全",["1","2","3"],BLUE,BLUE_SOFT,"核对编号和批次","三份不同的记录都在。","可以整理报告","只说明记录齐全。"),
        ("重复一条，少一条",["1","1","3"],AMBER,AMBER_SOFT,"比对重复值，再查存档","同一份重发只算一次。","补查第 17 批的 2 号","核对成功后才可继续。"),
        ("设备报警",["1","?","3"],CORAL,CORAL_SOFT,"保存报警和当前记录","不再提交普通操作。","暂停并请求复核","不能用旧读数补齐。")
    ]):
        x=26+289*i
        mid=x+135
        b.append(arrow(mid,185,mid,211,BLUE))
        _panel(b,x,214,270,116,bg=bg)
        b.append(txt(mid,249,label,18,color,weight="700"))
        for j,n in enumerate(nums):
            xx=mid+62*(j-1)
            b.append(pill(xx,291,n,color,CARD_FILL,color,17,36,50))
        b.append(arrow(mid,330,mid,368,BLUE))
        _panel(b,x,371,270,98)
        b += [txt(mid,409,tool,17,INK,weight="700"),txt(mid,444,note,16,SUB)]
        b.append(arrow(mid,469,mid,507,BLUE))
        _panel(b,x,510,270,94,bg=bg)
        b += [txt(mid,548,action,17,color,weight="700"),txt(mid,581,why,16,SUB)]
    _study_save("21-agent-review.svg","验收时同时看原始记录、实际调用和最终结论。若两份同号记录的值冲突，也应暂停核查。",b,693)


def main() -> None:
    d00a_api_json_rpc()
    d00b_sse_utf8_jitter()
    d01_open_vs_closed()
    d01b_workflow_patterns()
    d02_llm_context_budget()
    d02a_constrained_decoding_fsm()
    d03a_transformer_kv_arch()
    d03b_posttraining_pipeline()
    d04_tool_calling_pipeline()
    d04b_aci_comparison()
    d05_mcp_a2a()
    d05b_mcp_a2a_sequence()
    d06_state_machine()
    d07_control_data_plane()
    d07b_dual_llm_camel()
    d07c_sandbox_isolation_spectrum()
    d08_context_layers()
    d08b_hysteresis_compaction()
    d09_hybrid_rag()
    d09b_retrieval_encoders_arch()
    d10_memory_hierarchy()
    d10b_provenance_dag()
    d11_planning_paradigms()
    d12_exploration_branching()
    d13_sync_async()
    d14_multi_agent()
    d15_eval_observability()
    d15b_bootstrap_visual()
    d16_grpo_rl()
    d16b_ppo_grpo_dapo_clipping()
    d17_oss_agent_architectures()
    d17b_langgraph_pregel_interrupt()
    d18_quantum_optics_sdl()
    d19_hal_interlock()
    d19b_noise_backlash_visual()
    d20_mzi_closed_loop()
    d20b_bo_gp_ucb_acquisition()
    d21_agent_review()
    print("Generated 38 publication-grade SVG diagrams in {}".format(OUT))


if __name__ == "__main__":
    main()
