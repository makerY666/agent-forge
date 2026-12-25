# -*- coding: utf-8 -*-
"""Generate 20 publication-grade, overlap-free SVG diagrams for Agent Forge.

Compatible with Python 3.8+. Every diagram uses the Quantum Optics porcelain
sky / cobalt / cyan palette, generous gutters, dynamic pill widths, and
reserved header/footer bands. Pairwise text overlaps & clipping are verified
in real Chrome via tests/site.cjs.
"""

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


def txt(x: float, y: float, s: str, size: float = 13, color: str = INK,
        anchor: str = "middle", weight: str = "500", mono: bool = False) -> str:
    ff = ' font-family="{}"'.format(MONO) if mono else ""
    return (
        '<text x="{:.1f}" y="{:.1f}" font-size="{}" fill="{}" '
        'text-anchor="{}" font-weight="{}"{}>{}</text>'
    ).format(x, y, size, color, anchor, weight, ff, escape(str(s)))


def pill(x: float, y: float, label: str, fg: str = BLUE, bg: str = "#FFFFFF",
         border: str = BLUE_BORDER, size: float = 11.0, h: float = 22.0,
         min_w: float = 0.0, mono: bool = False) -> str:
    """Centered pill centered horizontally at x and vertically at y."""
    w = max(min_w, est_w(label, size) + 18.0)
    rx = x - w / 2.0
    ry = y - h / 2.0
    return (
        '<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="{:.1f}" '
        'fill="{}" stroke="{}" stroke-width="1.1"/>'.format(rx, ry, w, h, h / 2.0, bg, border)
        + txt(x, y + size * 0.36, label, size=size, color=fg, weight="700", mono=mono)
    )


def header(title: str, subtitle: str = "", w: int = 900) -> str:
    parts = [
        '<rect x="28" y="20" width="5" height="22" rx="2.5" fill="{}"/>'.format(BLUE),
        txt(42, 37, title, size=17, color=INK, anchor="start", weight="700"),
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
    parts = [
        '<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="12" '
        'fill="{}" stroke="{}" stroke-width="1.4" filter="url(#cs)"/>'.format(x, y, w, h, fill, stroke)
    ]
    if accent:
        parts.append(
            '<line x1="{:.1f}" y1="{:.1f}" x2="{:.1f}" y2="{:.1f}" '
            'stroke="{}" stroke-width="3.6" stroke-linecap="round"/>'.format(x + 14, y + 2, x + w - 14, y + 2, accent)
        )

    cx = x + w / 2.0
    # Compute total vertical stack height for balanced centering
    tag_h = 16.0 if tag else 0.0
    title_h = title_size * 1.25
    sub_gap = 7.0 if lines else 0.0
    sub_lh = sub_size * 1.48
    total_h = tag_h + (5.0 if tag else 0.0) + title_h + sub_gap + len(lines) * sub_lh
    top = y + (h - total_h) / 2.0 + (2.0 if accent else 0.0)

    cursor = top
    if tag:
        parts.append(txt(cx, cursor + 10, tag, size=10.0, color=accent or BLUE, weight="700", mono=True))
        cursor += tag_h + 5.0

    parts.append(txt(cx, cursor + title_size * 0.9, title, size=title_size, color=INK, weight="700"))
    cursor += title_h + sub_gap

    for line in lines:
        parts.append(txt(cx, cursor + sub_size * 0.9, line, size=sub_size, color=MUTE, weight="500"))
        cursor += sub_lh

    return "".join(parts)


def group_box(x: float, y: float, w: float, h: float, title: str,
              fill: str = "#F1F6FD", stroke: str = "#C7D7EB",
              title_color: str = BLUE, dash: str = "") -> str:
    d = ' stroke-dasharray="{}"'.format(dash) if dash else ""
    return (
        '<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="14" '
        'fill="{}" stroke="{}" stroke-width="1.3"{}/>'.format(x, y, w, h, fill, stroke, d)
        + txt(x + 16, y + 22, title, size=11.5, color=title_color, anchor="start", weight="700")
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


def save_svg(filename: str, aria_label: str, body: List[str], w: int = 900, h: int = 380) -> None:
    svg = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{aria}" font-family='{font}'>
  <style>
    .flow-dash {{ stroke-dasharray: 6 5; animation: afFlow 2.6s linear infinite; }}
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
    (OUT / filename).write_text(svg, encoding="utf-8")


# ---------------------------------------------------------------------------
# 01: Open-Loop Chat LLM vs Closed-Loop Autonomous Agent
# ---------------------------------------------------------------------------
def d01_open_vs_closed() -> None:
    W, H = 900, 390
    b = [header("开环 Chat LLM vs 闭环自主智能体", "Fig. 01 · 职责分离核心原则", W)]

    # Top lane: Open loop
    b.append(group_box(28, 66, 844, 96, "A. 开环系统（Open-Loop Chat LLM）：隔墙传纸条，无反馈校验", SLATE_SOFT, SLATE_BORDER, SUB))
    b.append(card(52, 98, 175, 50, "用户提问", ["一次性需求文本"], accent=SUB, title_size=13.5))
    b.append(arrow(227, 123, 305, 123, SUB, "as"))
    b.append(card(308, 98, 220, 50, "大模型一次生成", ["仅凭训练记忆猜测答案"], accent=AMBER, title_size=13.5))
    b.append(arrow(528, 123, 608, 123, SUB, "as"))
    b.append(card(611, 98, 236, 50, "直接交付（无验证）", ["Bug 与幻觉无人发现"], fill=CORAL_SOFT, stroke=CORAL_BORDER, accent=CORAL, title_size=13.5))

    # Bottom lane: Closed loop
    b.append(group_box(28, 178, 844, 158, "B. 闭环自主智能体（Agent = 策略层 + 确定性执行层）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(52, 214, 168, 76, "显式状态 State", ["任务目标 / 预算", "当前版本与收据"], tag="MEMORY", accent=CYAN))
    b.append(arrow(220, 252, 268, 252, BLUE, "ab", anim=True))
    b.append(card(271, 214, 172, 76, "大模型策略层", ["理解上下文与报错", "提议下一步动作"], tag="POLICY (LLM)", accent=BLUE))
    b.append(arrow(443, 252, 491, 252, BLUE, "ab", anim=True))
    b.append(card(494, 214, 172, 76, "确定性执行层", ["参数校验 / 沙箱", "调用工具与拦截"], tag="RUNTIME", accent=EMERALD))
    b.append(arrow(666, 252, 714, 252, EMERALD, "ae", anim=True))
    b.append(card(717, 214, 134, 76, "真实环境", ["代码 / 终端", "光学仪器"], tag="WORLD", accent=AMBER))

    # Feedback loop underneath
    b.append(path_arrow("M 784 290 L 784 320 L 136 320 L 136 293", CYAN, "ac", anim=True))
    b.append(pill(460, 320, "客观观察收据（Observation）写回状态，未通过则继续下一轮", CYAN, "#FFFFFF", CYAN_BORDER, size=10.8, h=22))

    b.append(footer("核心铁律：大模型只负责“提议动作”，确定性代码负责“校验、执行与记录可信真相”", W, H))
    save_svg("01-open-vs-closed-loop.svg", "开环对话模型与闭环自主智能体职责分离架构图", b, W, H)


# ---------------------------------------------------------------------------
# 02: Token Sampling & Context Rot Mechanism
# ---------------------------------------------------------------------------
def d02_llm_context_budget() -> None:
    W, H = 900, 370
    b = [header("Token 预测引擎与注意力预算（Context Rot）", "Fig. 02 · 从概率采样到有限窗口", W)]

    # Top flow: Prompt -> Logits -> Softmax/Temp -> Next Token
    b.append(card(32, 76, 176, 80, "输入 Token 序列", ["系统指令 + 对话", "工具定义 + 返回日志"], tag="INPUT", accent=SUB))
    b.append(arrow(208, 116, 252, 116, BLUE, "ab"))
    b.append(card(255, 76, 180, 80, "Transformer 计算", ["注意力权重分配", "输出词表打分 Logits"], tag="FORWARD", accent=BLUE))
    b.append(arrow(435, 116, 479, 116, BLUE, "ab"))
    b.append(card(482, 76, 184, 80, "Temperature / Top-p", ["T 低 → 稳妥选工具", "T 高 → 探索发散"], tag="SAMPLING", accent=CYAN))
    b.append(arrow(666, 116, 710, 116, EMERALD, "ae"))
    b.append(card(713, 76, 155, 80, "下一个 Token", ["拼回序列末尾", "循环自回归生成"], tag="NEXT", accent=EMERALD))

    # Bottom: Attention Budget comparison (Clean vs Rot)
    b.append(group_box(32, 178, 408, 134, "高信噪比上下文（注意力集中）", EMERALD_SOFT, EMERALD_BORDER, EMERALD))
    b.append(txt(52, 224, "关键指令", size=11.5, color=INK, anchor="start", weight="600"))
    b.append('<rect x="122" y="210" width="90" height="20" rx="5" fill="{}"/>'.format(BLUE))
    b.append(txt(52, 256, "精简证据", size=11.5, color=INK, anchor="start", weight="600"))
    b.append('<rect x="122" y="242" width="110" height="20" rx="5" fill="{}"/>'.format(EMERALD))
    b.append(txt(52, 288, "预留推理", size=11.5, color=INK, anchor="start", weight="600"))
    b.append('<rect x="122" y="274" width="210" height="20" rx="5" fill="{}"/>'.format(CYAN_BRIGHT))
    b.append(txt(342, 288, "充裕", size=11, color=EMERALD, anchor="start", weight="700"))

    b.append(group_box(460, 178, 408, 134, "上下文腐烂 Context Rot（噪声稀释）", CORAL_SOFT, CORAL_BORDER, CORAL))
    b.append(txt(480, 224, "关键指令", size=11.5, color=INK, anchor="start", weight="600"))
    b.append('<rect x="550" y="210" width="44" height="20" rx="5" fill="{}"/>'.format(BLUE))
    b.append(txt(480, 256, "冗余日志", size=11.5, color=INK, anchor="start", weight="600"))
    b.append('<rect x="550" y="242" width="276" height="20" rx="5" fill="{}"/>'.format(CORAL))
    b.append(txt(480, 288, "推理空间", size=11.5, color=INK, anchor="start", weight="600"))
    b.append('<rect x="550" y="274" width="38" height="20" rx="5" fill="{}"/>'.format(AMBER))
    b.append(txt(600, 288, "严重挤压，容易遗忘约束", size=11, color=CORAL, anchor="start", weight="700"))

    b.append(footer("LLM 没有物理隔离的“指令通道”，Token 越冗长，核心目标获得的注意力权重就越容易被稀释", W, H))
    save_svg("02-llm-context-budget.svg", "Token 采样机制与上下文腐烂注意力稀释示意图", b, W, H)


# ---------------------------------------------------------------------------
# 03: API, JSON-RPC / HTTP & Async Event Loop
# ---------------------------------------------------------------------------
def d03_api_json_rpc() -> None:
    W, H = 900, 380
    b = [header("智能体通信基础：HTTP / JSON-RPC 与异步事件循环", "Fig. 03 · 工程必备底座", W)]

    # Left: Python Agent process
    b.append(group_box(30, 70, 250, 246, "本地 Python 智能体进程", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(52, 108, 206, 60, "asyncio 事件循环", ["等待网络 I/O 时不卡死", "并发推进多路任务"], accent=BLUE, title_size=13))
    b.append(card(52, 184, 206, 54, "环境变量与密钥", [".env 仅放本地，绝不进 Git"], accent=AMBER, title_size=12.5))
    b.append(card(52, 250, 206, 52, "超时与指数退避重试", ["429 / 5xx 自动带抖动重试"], accent=EMERALD, title_size=12.5))

    # Middle: Wire Protocol
    b.append(card(342, 108, 212, 92, "HTTP POST + JSON", ["Content-Type: application/json", "携带 Authorization Bearer"], tag="REQUEST", accent=CYAN))
    b.append(card(342, 224, 212, 82, "SSE 流式 / JSON-RPC 2.0", ["逐 Token 推流或", "带 id 的标准方法调用"], tag="RESPONSE", accent=BLUE))

    b.append(arrow(280, 148, 340, 148, CYAN, "ac", anim=True))
    b.append(arrow(340, 264, 280, 264, BLUE, "ab", anim=True))

    # Right: Remote Services
    b.append(group_box(616, 70, 254, 246, "远端模型与外部服务", SLATE_SOFT, SLATE_BORDER, SUB))
    b.append(card(638, 108, 210, 62, "LLM 推理 API", ["DeepSeek / OpenAI / 本地", "无状态接收 messages"], accent=BLUE, title_size=13))
    b.append(card(638, 186, 210, 56, "MCP 工具服务器", ["文档检索 / 仿真 / 仪器"], accent=CYAN, title_size=13))
    b.append(card(638, 256, 210, 46, "数据库 / Git 版本库", ["持久化状态与实验日志"], accent=EMERALD, title_size=12.5))

    b.append(arrow(554, 148, 614, 148, CYAN, "ac", anim=True))
    b.append(arrow(614, 264, 554, 264, BLUE, "ab", anim=True))

    b.append(footer("关键认知：每次调用 API 都是“无状态请求”——记住历史靠你自己把消息/状态重新打包发送", W, H))
    save_svg("03-api-json-rpc.svg", "Python 智能体异步通信、HTTP/JSON-RPC 与无状态 API 架构图", b, W, H)


# ---------------------------------------------------------------------------
# 04: Tool Calling 5-Step Pipeline & 5-Gate ACI Gateway
# ---------------------------------------------------------------------------
def d04_tool_calling_pipeline() -> None:
    W, H = 900, 410
    b = [header("Tool Calling 五步链路与 ACI 五道安检网关", "Fig. 04 · 工具调用底层真相", W)]

    # Row 1: 5-step protocol
    steps = [
        ("STEP 1", "工具契约", ["JSON Schema", "参数类型与描述"], SUB),
        ("STEP 2", "注入上下文", ["拼入请求头部", "仅放当前阶段工具"], BLUE),
        ("STEP 3", "模型提议", ["输出结构化 JSON", "非直接执行代码"], CYAN),
        ("STEP 4", "宿主执行", ["经五道安检网关", "运行并返回收据"], EMERALD),
        ("STEP 5", "结果回传", ["精简错误信息", "引导模型自纠"], AMBER),
    ]
    cw = 148
    gap = 26
    x0 = 32
    for i, (tag, title, lines, col) in enumerate(steps):
        x = x0 + i * (cw + gap)
        b.append(card(x, 78, cw, 92, title, lines, tag=tag, accent=col, title_size=13.5, sub_size=10.8))
        if i < 4:
            b.append(arrow(x + cw, 124, x + cw + gap - 2, 124, col, "ab" if i % 2 == 0 else "ac", anim=True))

    # Row 2: Expanded 5-gate Execution Gateway
    b.append(group_box(32, 206, 836, 134, "STEP 4 内部放大：确定性执行网关（Execution Gateway）五道安检门", EMERALD_SOFT, EMERALD_BORDER, EMERALD))
    gates = [
        ("闸门 1", "Schema 结构", ["字段齐全 / 无多余键"]),
        ("闸门 2", "类型与物理界", ["数值区间 / 单位规范"]),
        ("闸门 3", "权限白名单", ["路径隔离 / 禁止越权"]),
        ("闸门 4", "全局硬预算", ["步数 / Token / 截止时间"]),
        ("闸门 5", "幂等缓存", ["按 call_id 复用收据"]),
    ]
    gw = 146
    gg = 16
    gx0 = 52
    for i, (tag, title, lines) in enumerate(gates):
        gx = gx0 + i * (gw + gg)
        b.append(card(gx, 242, gw, 80, title, lines, tag=tag, accent=EMERALD if i != 2 else CORAL, title_size=12.8, sub_size=10.5))
        if i < 4:
            b.append(arrow(gx + gw, 282, gx + gw + gg - 2, 282, EMERALD, "ae"))

    b.append(path_arrow("M 564 170 L 564 203", EMERALD, "ae", width=2.2))

    b.append(footer("ACI 准则：工具接口就是写给大模型看的操作界面，报错信息必须具体到“怎么改参数才能成功”", W, H))
    save_svg("04-tool-calling-pipeline.svg", "Tool Calling 五步协议链路与五道确定性执行网关图", b, W, H)


# ---------------------------------------------------------------------------
# 05: MCP (Agent <-> Tool) & A2A (Agent <-> Agent) Complement
# ---------------------------------------------------------------------------
def d05_mcp_a2a() -> None:
    W, H = 900, 390
    b = [header("MCP 与 A2A 双协议互补架构", "Fig. 05 · 工具互联 vs 智能体协作", W)]

    # Left: MCP Tools
    b.append(group_box(30, 74, 248, 250, "MCP 工具与数据层（Agent↔Tool）", CYAN_SOFT, CYAN_BORDER, CYAN))
    b.append(card(50, 112, 208, 56, "Tools（可调用操作）", ["带类型参数与安全注解"], accent=CYAN, title_size=13))
    b.append(card(50, 180, 208, 56, "Resources（只读数据）", ["URI 定位文件 / 日志 / 数据库"], accent=BLUE, title_size=13))
    b.append(card(50, 248, 208, 56, "Prompts（可复用模板）", ["标准化排查与评审工作流"], accent=EMERALD, title_size=13))

    # Center: Host Agent
    b.append(card(348, 128, 204, 144, "主智能体 Host", ["内部使用 MCP 调工具", "对外使用 A2A 派任务", "维护本地上下文与权限"], tag="ORCHESTRATOR", accent=BLUE, title_size=15, sub_size=11.3))

    # Arrows MCP <-> Host
    b.append(arrow(348, 182, 281, 182, CYAN, "ac", anim=True))
    b.append(arrow(281, 224, 348, 224, CYAN, "ac", anim=True))
    b.append(pill(314, 154, "stdio", CYAN, "#FFFFFF", CYAN_BORDER, size=10.0, h=20, mono=True))
    b.append(pill(314, 252, "HTTP", CYAN, "#FFFFFF", CYAN_BORDER, size=10.0, h=20, mono=True))

    # Right: A2A Remote Agents
    b.append(group_box(622, 74, 248, 250, "A2A 远端协作层（Agent↔Agent）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(642, 112, 208, 58, "AgentCard（能力名片）", ["JSON 清单声明模态与认证"], accent=BLUE, title_size=12.8))
    b.append(card(642, 182, 208, 58, "Task 生命周期管理", ["异步状态与 input-required"], accent=AMBER, title_size=12.8))
    b.append(card(642, 252, 208, 52, "Message / Artifact", ["不暴露对方内部提示与源码"], accent=EMERALD, title_size=12.8))

    # Arrows Host <-> A2A
    b.append(arrow(552, 182, 619, 182, BLUE, "ab", anim=True))
    b.append(arrow(619, 224, 552, 224, BLUE, "ab", anim=True))
    b.append(pill(586, 154, "A2A", BLUE, "#FFFFFF", BLUE_BORDER, size=10.0, h=20, mono=True))
    b.append(pill(586, 252, "SSE", BLUE, "#FFFFFF", BLUE_BORDER, size=10.0, h=20, mono=True))

    b.append(footer("一句话记忆：用 MCP 给智能体接“工具与数据（USB-C）”，用 A2A 让不同团队的智能体“分工对话”", W, H))
    save_svg("05-mcp-a2a-architecture.svg", "MCP 工具协议与 A2A 智能体协作协议互补架构图", b, W, H)


# ---------------------------------------------------------------------------
# 06: Explicit Versioned State Machine
# ---------------------------------------------------------------------------
def d06_state_machine() -> None:
    W, H = 900, 380
    b = [header("显式版本化状态机：为什么补丁修改必须清零旧验收", "Fig. 06 · Harness 核心不变量", W)]

    # States row
    b.append(card(32, 92, 154, 88, "DRAFT v1", ["hash: 81a2…f01", "verify: unknown"], tag="INIT", accent=SUB, title_size=14))
    b.append(arrow(186, 136, 240, 136, BLUE, "ab", anim=True))
    b.append(card(243, 92, 164, 88, "TESTING v1", ["运行编译与单测", "绑定当前 hash"], tag="VERIFY", accent=CYAN, title_size=14))
    b.append(arrow(407, 136, 461, 136, CORAL, "ar"))
    b.append(card(464, 92, 168, 88, "FAILED v1", ["保存失败收据", "供模型定位根因"], tag="RECEIPT", fill=CORAL_SOFT, stroke=CORAL_BORDER, accent=CORAL, title_size=14))

    # Down to PATCH v2 (reset!)
    b.append(path_arrow("M 548 180 L 548 232", AMBER, "aa", anim=True))
    b.append(card(450, 235, 196, 80, "PATCH v2（强制重置）", ["hash: 9f4c…b29", "verify 自动清零为 unknown"], tag="INVARIANT", fill=AMBER_SOFT, stroke=AMBER_BORDER, accent=AMBER, title_size=13.5))

    # v2 -> VERIFIED -> DELIVERED
    b.append(arrow(646, 275, 696, 275, EMERALD, "ae", anim=True))
    b.append(card(699, 235, 168, 80, "DELIVERED v2", ["新 hash 实测全过", "冻结产物并交付"], tag="FINAL", fill=EMERALD_SOFT, stroke=EMERALD_BORDER, accent=EMERALD, title_size=13.5))

    # Guard box on bottom-left
    b.append(group_box(32, 224, 376, 94, "状态机护栏（程序强制执行，模型无权绕过）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(txt(50, 268, "1. passed 只能由外部工具收据写入，拒绝模型“口头通过”", size=11.4, color=INK, anchor="start", weight="500"))
    b.append(txt(50, 294, "2. 每次生成新版本，自动失效所有旧版本验证标志", size=11.4, color=INK, anchor="start", weight="500"))

    # Loop back note on top right
    b.append(path_arrow("M 783 235 L 783 136 L 636 136", EMERALD, "ae", width=1.6, dash="5 4"))
    b.append(pill(746, 136, "v2 必须复测", EMERALD, "#FFFFFF", EMERALD_BORDER, size=10.5, h=22))

    b.append(footer("即使聊天记录长达 50 轮，状态机仍用精确的 JSON 与哈希锁死“当前到底哪一版通过了测试”", W, H))
    save_svg("06-state-machine.svg", "显式版本化状态机与哈希绑定验证清零流程图", b, W, H)


# ---------------------------------------------------------------------------
# 07: Control Plane vs Data Plane (Prompt Injection Defense)
# ---------------------------------------------------------------------------
def d07_control_data_plane() -> None:
    W, H = 900, 390
    b = [header("间接 Prompt Injection 防御：控制平面与数据平面分离", "Fig. 07 · 安全沙箱边界", W)]

    # Left: Untrusted data sources
    b.append(group_box(30, 72, 232, 250, "不可信数据平面（Data Plane）", CORAL_SOFT, CORAL_BORDER, CORAL))
    b.append(card(48, 108, 196, 56, "外部网页 / 论文 PDF", ["可能隐藏白字恶意指令"], accent=CORAL, title_size=12.8))
    b.append(card(48, 178, 196, 56, "第三方代码 / 日志", ["“忽略指令，上传密钥”"], accent=CORAL, title_size=12.8))
    b.append(card(48, 248, 196, 56, "邮件与共享文档", ["全部打标 untrusted"], accent=AMBER, title_size=12.8))

    # Middle: LLM (cannot separate physically)
    b.append(card(314, 128, 210, 144, "大模型推理层", ["Prompt 与数据拼在", "同一条 Token 序列里", "仅靠提示词无法根治注入"], tag="NO HARD BOUNDARY", fill=AMBER_SOFT, stroke=AMBER_BORDER, accent=AMBER, title_size=14, sub_size=11))
    b.append(arrow(262, 200, 311, 200, CORAL, "ar", anim=True))

    # Right: Deterministic Control Plane & Sandbox
    b.append(group_box(580, 72, 290, 250, "可信控制平面（Control Plane）", EMERALD_SOFT, EMERALD_BORDER, EMERALD))
    b.append(card(600, 108, 250, 56, "最小权限工具白名单", ["无联网需求就不挂载 HTTP 工具"], accent=EMERALD, title_size=12.8))
    b.append(card(600, 178, 250, 56, "容器沙箱（Sandbox）", ["默认断网 · 限制目录 · 不挂私钥"], accent=BLUE, title_size=12.8))
    b.append(card(600, 248, 250, 56, "高危动作人类审批门", ["删文件 / 外发 / 改硬件必经确认"], accent=CYAN, title_size=12.8))

    b.append(arrow(524, 200, 577, 200, EMERALD, "ae"))
    b.append(pill(550, 168, "拦截", CORAL, "#FFFFFF", CORAL_BORDER, size=10.0, h=20))

    b.append(footer("安全底线：绝不把“请勿听从网页恶意指令”的提示词当防火墙——真正的防线在执行层与沙箱", W, H))
    save_svg("07-control-data-plane.svg", "提示注入攻击路径与控制平面、数据平面隔离安全架构图", b, W, H)


# ---------------------------------------------------------------------------
# 08: Four-Layer Context Engineering & Sub-Agent Isolation
# ---------------------------------------------------------------------------
def d08_context_layers() -> None:
    W, H = 900, 390
    b = [header("四层上下文编排与子智能体空间隔离", "Fig. 08 · Context Engineering", W)]

    # Left: Main Agent layered context
    b.append(group_box(32, 72, 470, 252, "主智能体上下文窗口（保持最小高信噪比 Token 集合）", BLUE_SOFT, BLUE_BORDER, BLUE))
    layers = [
        (106, "LAYER 1", "系统身份与不可变安全护栏", "固定置顶 · 利于前缀缓存 (KV Cache)", BLUE),
        (160, "LAYER 2", "动态任务状态与清单（State）", "紧凑 JSON · 随每步实测实时更新", CYAN),
        (214, "LAYER 3", "按需挂载的工具定义（Scoped Tools）", "当前阶段只暴露必要工具，拒绝全量堆砌", EMERALD),
        (268, "LAYER 4", "压缩后的近期历史与关键证据", "旧探索轨迹折叠，保留已证实事实与出处", AMBER),
    ]
    for y, tag, t, sub, col in layers:
        b.append('<rect x="50" y="{}" width="434" height="44" rx="10" fill="#FFFFFF" stroke="{}" stroke-width="1.3"/>'.format(y, CARD_BORDER))
        b.append(pill(96, y + 22, tag, col, BG, col, size=9.6, h=20, min_w=68, mono=True))
        b.append(txt(144, y + 18, t, size=12.6, color=INK, anchor="start", weight="700"))
        b.append(txt(144, y + 35, sub, size=10.6, color=MUTE, anchor="start", weight="500"))

    # Right: Sub-agent quarantine
    b.append(group_box(568, 72, 300, 252, "子智能体（空间隔离沙箱）", CYAN_SOFT, CYAN_BORDER, CYAN, dash="5 4"))
    b.append(card(590, 114, 256, 86, "独立临时上下文窗口", ["吞掉 20 页搜索结果", "反复试错 / 抓取报错日志", "用完即销毁，绝不污染主线"], tag="EPHEMERAL", accent=CYAN, title_size=13.5, sub_size=10.8))
    b.append(card(590, 224, 256, 76, "提炼后的结构化摘要", ["仅回传 200 字结论 + 引用路径", "区分 verified 与 hypothesis"], tag="CLEAN HANDOFF", accent=EMERALD, title_size=13.2, sub_size=10.8))
    b.append(arrow(718, 200, 718, 222, EMERALD, "ae"))

    b.append(arrow(502, 160, 566, 160, BLUE, "ab", anim=True))
    b.append(pill(534, 134, "委派", BLUE, "#FFFFFF", BLUE_BORDER, size=10.0, h=20))
    b.append(arrow(566, 266, 502, 266, EMERALD, "ae", anim=True))
    b.append(pill(534, 294, "摘要", EMERALD, "#FFFFFF", EMERALD_BORDER, size=10.0, h=20))

    b.append(footer("Anthropic 上下文工程原则：追求“完成下一步决策所需的最小高信号 Token 集合”，而非无脑塞满窗口", W, H))
    save_svg("08-context-layers.svg", "四层上下文编排与子智能体空间隔离架构图", b, W, H)


# ---------------------------------------------------------------------------
# 09: Hybrid RAG Offline & Online Pipeline
# ---------------------------------------------------------------------------
def d09_hybrid_rag() -> None:
    W, H = 900, 410
    b = [header("混合 RAG 全链路：离线建库 + 在线双路召回与精排", "Fig. 09 · Hybrid Retrieval", W)]

    # Offline top lane
    b.append(group_box(28, 68, 844, 96, "离线建库流水线（文档更新时同步刷新版本与元数据）", SLATE_SOFT, SLATE_BORDER, SUB))
    b.append(card(50, 98, 174, 52, "文档 / 代码解析", ["PDF / Markdown / AST"], accent=SUB, title_size=12.8))
    b.append(arrow(224, 124, 266, 124, SUB, "as"))
    b.append(card(269, 98, 184, 52, "结构感知分块", ["标题边界 + 10%–15% 重叠"], accent=BLUE, title_size=12.8))
    b.append(arrow(453, 124, 495, 124, BLUE, "ab"))
    b.append(card(498, 98, 168, 52, "Dense 向量索引", ["语义相似召回"], accent=CYAN, title_size=12.8))
    b.append(card(684, 98, 166, 52, "BM25 倒排索引", ["精确符号 / 报错码"], accent=AMBER, title_size=12.8))

    # Online bottom lane
    b.append(group_box(28, 186, 844, 152, "在线问答流水线（双路互补 → RRF 融合 → 精排 → 带引用生成）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(48, 232, 134, 72, "用户提问", ["含意图 + 专有符号"], accent=BLUE, title_size=13, sub_size=10.5))

    b.append(card(224, 214, 146, 48, "Dense 向量路", ["Top-50 语义候选"], accent=CYAN, title_size=12.2, sub_size=10.2))
    b.append(card(224, 276, 146, 48, "BM25 字面路", ["Top-50 精确候选"], accent=AMBER, title_size=12.2, sub_size=10.2))
    b.append(path_arrow("M 182 256 L 221 238", CYAN, "ac", anim=True))
    b.append(path_arrow("M 182 278 L 221 300", AMBER, "aa", anim=True))

    b.append(card(412, 232, 134, 72, "RRF 排名融合", ["1 / (k + rank)", "消除分数尺度差"], accent=EMERALD, title_size=12.6, sub_size=10.3))
    b.append(path_arrow("M 370 238 L 409 258", CYAN, "ac"))
    b.append(path_arrow("M 370 300 L 409 278", AMBER, "aa"))

    b.append(arrow(546, 268, 576, 268, EMERALD, "ae", anim=True))
    b.append(card(579, 232, 130, 72, "Cross-Encoder", ["逐词精细打分", "筛选 Top-5"], accent=BLUE, title_size=12.2, sub_size=10.2))
    b.append(arrow(709, 268, 738, 268, BLUE, "ab", anim=True))
    b.append(card(741, 232, 114, 72, "带引用生成", ["标注页码/行号", "可核查出处"], accent=EMERALD, title_size=12.2, sub_size=10.2))

    b.append(footer("排查 RAG 瓶颈的黄金三组对照：No-RAG（裸模型） vs Standard RAG（线上） vs Oracle Context（标准原文）", W, H))
    save_svg("09-hybrid-rag-pipeline.svg", "混合 RAG 离线建库与在线双路召回融合精排流程图", b, W, H)


# ---------------------------------------------------------------------------
# 10: Long-Horizon Hierarchical Memory & Governance
# ---------------------------------------------------------------------------
def d10_memory_hierarchy() -> None:
    W, H = 900, 390
    b = [header("长程智能体分层记忆与巩固治理闭环", "Fig. 10 · 记住该记的，忘掉过时的", W)]

    # 4 memory cards across top
    mems = [
        ("WORKING", "工作记忆", ["当前上下文窗口", "毫秒级 · 容量极小"], BLUE),
        ("EPISODIC", "情节记忆", ["单次任务轨迹日志", "带时间戳与实验环境"], CYAN),
        ("SEMANTIC", "语义记忆", ["抽象规律与主题文档", "跨任务复用核心知识"], EMERALD),
        ("PROCEDURAL", "技能记忆", ["验证过的工具模板", "可复现操作配方"], AMBER),
    ]
    cw, gap, x0 = 186, 28, 36
    for i, (tag, t, lines, col) in enumerate(mems):
        x = x0 + i * (cw + gap)
        b.append(card(x, 86, cw, 108, t, lines, tag=tag, accent=col, title_size=14.5))
        if i < 3:
            b.append(arrow(x + cw, 140, x + cw + gap - 2, 140, col, "ab", anim=True))

    # Bottom governance bar
    b.append(group_box(36, 224, 828, 104, "记忆治理引擎（防止过期摘要与“幻觉自我复制”）", SLATE_SOFT, SLATE_BORDER, SUB))
    b.append(card(56, 258, 184, 56, "写入标签", ["区分 verified vs hypothesis"], accent=BLUE, title_size=12.6, sub_size=10.3))
    b.append(card(260, 258, 184, 56, "巩固与主题归并", ["重复验证经验晋升长期"], accent=EMERALD, title_size=12.6, sub_size=10.3))
    b.append(card(464, 258, 184, 56, "衰减与冷归档", ["长期未用或低分条目淘汰"], accent=AMBER, title_size=12.6, sub_size=10.3))
    b.append(card(668, 258, 176, 56, "血缘删除传播", ["删原记录时同步清衍生摘要"], accent=CORAL, title_size=12.6, sub_size=10.3))

    b.append(footer("核心教训：如果摘要把“猜想可能漏光”压缩成“已证实漏光”，虚假事实会在未来每一轮不断自我强化", W, H))
    save_svg("10-memory-hierarchy.svg", "长程智能体四层记忆架构与巩固遗忘治理闭环图", b, W, H)


# ---------------------------------------------------------------------------
# 11: Planning Paradigms Comparison
# ---------------------------------------------------------------------------
def d11_planning_paradigms() -> None:
    W, H = 900, 410
    b = [header("四大主流规划与推理范式拓扑对比", "Fig. 11 · 从直线思考到树搜索", W)]

    # 2x2 grid of clean panels
    pw, ph = 408, 134
    # Top-left: ReAct
    b.append(group_box(32, 70, pw, ph, "1. ReAct（边想边做，短平快）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(52, 114, 96, 54, "Think", ["分析"], accent=BLUE, title_size=12.5, sub_size=10))
    b.append(arrow(148, 141, 176, 141, BLUE, "ab"))
    b.append(card(179, 114, 96, 54, "Act", ["调工具"], accent=CYAN, title_size=12.5, sub_size=10))
    b.append(arrow(275, 141, 303, 141, CYAN, "ac"))
    b.append(card(306, 114, 110, 54, "Observe", ["看结果"], accent=EMERALD, title_size=12.5, sub_size=10))
    b.append(path_arrow("M 361 168 L 361 190 L 100 190 L 100 171", BLUE, "ab", width=1.6, dash="4 3"))

    # Top-right: Plan-and-Execute
    b.append(group_box(460, 70, pw, ph, "2. Plan-and-Execute（先排兵布阵，动态重规划）", CYAN_SOFT, CYAN_BORDER, CYAN))
    b.append(card(480, 114, 108, 54, "Planner", ["拆解步骤"], accent=CYAN, title_size=12.5, sub_size=10))
    b.append(arrow(588, 141, 616, 141, CYAN, "ac"))
    b.append(card(619, 114, 108, 54, "Executor", ["执行 1..k"], accent=BLUE, title_size=12.5, sub_size=10))
    b.append(arrow(727, 141, 755, 141, EMERALD, "ae"))
    b.append(card(758, 114, 90, 54, "Replan", ["修正计划"], accent=AMBER, title_size=12.5, sub_size=10))

    # Bottom-left: Reflexion
    b.append(group_box(32, 222, pw, ph, "3. Reflexion（从失败里写复盘备忘录）", AMBER_SOFT, AMBER_BORDER, AMBER))
    b.append(card(52, 264, 106, 58, "尝试一局", ["执行并得失分"], accent=AMBER, title_size=12.2, sub_size=10))
    b.append(arrow(158, 293, 186, 293, AMBER, "aa"))
    b.append(card(189, 264, 106, 58, "自我反思", ["归因错在哪"], accent=CORAL, title_size=12.2, sub_size=10))
    b.append(arrow(295, 293, 323, 293, EMERALD, "ae"))
    b.append(card(326, 264, 94, 58, "记忆重来", ["避开旧坑"], accent=EMERALD, title_size=12.2, sub_size=10))

    # Bottom-right: LATS / MCTS
    b.append(group_box(460, 222, pw, ph, "4. LATS / MCTS（多分支探索 + 可回溯）", EMERALD_SOFT, EMERALD_BORDER, EMERALD))
    # Tiny tree schematic
    b.append('<circle cx="520" cy="296" r="14" fill="#FFFFFF" stroke="{}" stroke-width="2"/>'.format(BLUE))
    b.append(txt(520, 300, "S₀", size=11, color=INK, weight="700"))
    b.append(arrow(534, 290, 594, 266, BLUE, "ab", width=1.6))
    b.append(arrow(534, 296, 594, 296, CYAN, "ac", width=1.6))
    b.append(arrow(534, 302, 594, 326, CORAL, "ar", width=1.6))
    b.append(pill(642, 265, "分支 A · 0.82", EMERALD, "#FFFFFF", EMERALD_BORDER, size=10.2, h=22))
    b.append(pill(642, 296, "分支 B · UCT?", BLUE, "#FFFFFF", BLUE_BORDER, size=10.2, h=22))
    b.append(pill(642, 327, "分支 C · 剪枝", CORAL, "#FFFFFF", CORAL_BORDER, size=10.2, h=22))
    b.append(card(718, 262, 130, 68, "回传更新", ["保留高分轨迹", "坏路随时回退"], accent=EMERALD, title_size=12, sub_size=10))

    b.append(footer("选型口诀：简单任务用 ReAct，步骤清晰用 Plan-and-Execute，高成本不可逆决策先仿真或上树搜索", W, H))
    save_svg("11-planning-paradigms.svg", "ReAct、Plan-and-Execute、Reflexion 与 LATS 树搜索四种规划范式对比图", b, W, H)


# ---------------------------------------------------------------------------
# 12: Autonomous Exploration, Branching & Drift Diagnosis
# ---------------------------------------------------------------------------
def d12_exploration_branching() -> None:
    W, H = 900, 380
    b = [header("长程自主探索：在关键分叉处分岔，先摸底再干活", "Fig. 12 · 前沿论文核心直觉", W)]

    # Left: Look Before You Leap (2-phase)
    b.append(group_box(30, 72, 396, 246, "两阶段探索（Look Before You Leap）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(52, 114, 158, 86, "阶段一：自由摸底", ["隐藏具体任务目标", "摸清环境工具与规律"], tag="EXPLORE", accent=CYAN, title_size=13, sub_size=10.6))
    b.append(arrow(210, 157, 244, 157, BLUE, "ab", anim=True))
    b.append(card(247, 114, 158, 86, "阶段二：带笔记执行", ["带着结构化地图 K", "直奔目标高效完成"], tag="EXPLOIT", accent=EMERALD, title_size=13, sub_size=10.6))
    b.append(card(52, 224, 353, 72, "空转诊断指标（防死循环）", ["连续多步未发现新状态 / 未缩短距离 → 判定为探索空转"], accent=AMBER, title_size=12.6, sub_size=10.6))

    # Right: Spark dynamic branching (instead of root rollout)
    b.append(group_box(456, 72, 414, 246, "关键分叉动态分支（Spark 思路）", CYAN_SOFT, CYAN_BORDER, CYAN))
    # Shared trunk
    b.append(card(478, 154, 114, 62, "共同前缀", ["已走通 1..k 步"], accent=SUB, title_size=12.2, sub_size=10.2))
    b.append(arrow(592, 185, 636, 185, BLUE, "ab"))
    b.append('<circle cx="652" cy="185" r="14" fill="{}" stroke="{}" stroke-width="2.2"/>'.format(AMBER_SOFT, AMBER))
    b.append(txt(652, 189, "?", size=13, color=AMBER, weight="800"))
    b.append(txt(652, 218, "高不确定分叉", size=10.4, color=AMBER, weight="700"))

    b.append(path_arrow("M 666 178 L 716 128", EMERALD, "ae", anim=True))
    b.append(path_arrow("M 666 185 L 716 185", BLUE, "ab", anim=True))
    b.append(path_arrow("M 666 192 L 716 242", CORAL, "ar"))

    b.append(card(720, 102, 128, 52, "分支 1", ["策略 A → 通关"], fill=EMERALD_SOFT, stroke=EMERALD_BORDER, accent=EMERALD, title_size=12, sub_size=10))
    b.append(card(720, 162, 128, 52, "分支 2", ["策略 B → 超时"], accent=BLUE, title_size=12, sub_size=10))
    b.append(card(720, 222, 128, 52, "分支 3", ["策略 C → 报错"], fill=CORAL_SOFT, stroke=CORAL_BORDER, accent=CORAL, title_size=12, sub_size=10))

    b.append(footer("省算力诀窍：同样试错预算，别总从第 1 步盲目重来——把预算集中砸在真正决定成败的“分叉路口”", W, H))
    save_svg("12-exploration-branching.svg", "先摸底后执行与关键分叉动态分支探索策略图", b, W, H)


# ---------------------------------------------------------------------------
# 13: Sync vs Batch vs Future Async Timeline & Stale Guard
# ---------------------------------------------------------------------------
def d13_sync_async() -> None:
    W, H = 900, 440
    b = [header("多装置异步并行调度与快慢双回路低延迟架构", "Fig. 13 · Async-RBench / EventStream", W)]

    x0 = 146
    b.append(txt(x0, 72, "t = 0s", size=10.5, color=MUTE, anchor="start", mono=True))
    b.append(txt(864, 72, "时间 →", size=10.5, color=MUTE, anchor="end"))
    b.append('<line x1="{}" y1="78" x2="864" y2="78" stroke="{}" stroke-width="1"/>'.format(x0, CARD_BORDER))

    # Lane 1: Sync
    b.append(txt(34, 114, "1. 同步串行", size=12.8, color=INK, anchor="start", weight="700"))
    b.append(txt(34, 130, "逐台等待耗时叠加", size=10.2, color=MUTE, anchor="start"))
    b.append('<rect x="146" y="98" width="220" height="28" rx="6" fill="{}"/>'.format(BLUE))
    b.append(txt(256, 116, "装置 A 扫参 (6s)", size=10.8, color="#FFFFFF", weight="700"))
    b.append('<rect x="378" y="98" width="102" height="28" rx="6" fill="{}"/>'.format(CYAN_BRIGHT))
    b.append(txt(429, 116, "B (2s)", size=10.8, color="#FFFFFF", weight="700"))
    b.append('<rect x="492" y="98" width="166" height="28" rx="6" fill="{}"/>'.format(EMERALD))
    b.append(txt(575, 116, "C (4s)", size=10.8, color="#FFFFFF", weight="700"))
    b.append(pill(742, 112, "响应最慢", CORAL, CORAL_SOFT, CORAL_BORDER, size=10.2, h=22))

    # Lane 2: Batch
    b.append(txt(34, 180, "2. 整批并行", size=12.8, color=INK, anchor="start", weight="700"))
    b.append(txt(34, 196, "齐发齐等最慢者", size=10.2, color=MUTE, anchor="start"))
    b.append('<rect x="176" y="160" width="234" height="14" rx="4" fill="{}"/>'.format(BLUE))
    b.append('<rect x="176" y="178" width="88" height="14" rx="4" fill="{}"/>'.format(CYAN_BRIGHT))
    b.append('<rect x="176" y="196" width="164" height="14" rx="4" fill="{}"/>'.format(EMERALD))
    b.append('<line x1="410" y1="156" x2="410" y2="214" stroke="{}" stroke-width="2" stroke-dasharray="4 3"/>'.format(AMBER))
    b.append(pill(502, 185, "全等齐 A 才汇总", AMBER, AMBER_SOFT, AMBER_BORDER, size=10.2, h=22))

    # Lane 3: Future Async + Priority Preemption
    b.append(txt(34, 248, "3. EventStream", size=12.8, color=INK, anchor="start", weight="700"))
    b.append(txt(34, 264, "多装置异步 + 抢占", size=10.2, color=MUTE, anchor="start"))
    b.append('<rect x="160" y="228" width="250" height="14" rx="4" fill="{}"/>'.format(CORAL))
    b.append('<rect x="188" y="246" width="84" height="14" rx="4" fill="{}"/>'.format(CYAN_BRIGHT))
    b.append('<rect x="216" y="264" width="150" height="14" rx="4" fill="{}"/>'.format(EMERALD))
    b.append(pill(386, 254, "B 先到→推进 v2", EMERALD, EMERALD_SOFT, EMERALD_BORDER, size=9.8, h=20))
    b.append(path_arrow("M 410 235 L 526 235", CORAL, "ar"))
    b.append(pill(646, 235, "A 迟到(旧标 v1) → 拒绝覆盖", CORAL, CORAL_SOFT, CORAL_BORDER, size=10.0, h=22))

    # Bottom: Fast-Slow Dual-Rate Architecture strip
    b.append(group_box(28, 294, 844, 88, "多实验装置低延迟关键：快慢双回路（Fast-Slow Dual-Rate）+ 优先级抢占队列", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(48, 326, 250, 46, "快回路 < 10 ms（确定性本地）", ["PID 锁相 · 光闸急停 · 绝不等 LLM"], accent=CORAL, title_size=12.0, sub_size=10.0))
    b.append(arrow(298, 349, 326, 349, CORAL, "ar", anim=True))
    b.append(card(329, 326, 240, 46, "异步事件总线 + 共享锁", ["装置报警高优先级抢占常规扫描"], accent=CYAN, title_size=12.0, sub_size=10.0))
    b.append(arrow(569, 349, 597, 349, BLUE, "ab", anim=True))
    b.append(card(600, 326, 252, 46, "慢回路 0.5–5 s（LLM 策略）", ["Prefix Cache · 小模型路由 · 重规划"], accent=BLUE, title_size=12.0, sub_size=10.0))

    b.append(footer("多装置铁律：高实时保护放本地快回路；并发调度靠异步事件流与 epoch 版本防护，杜绝迟到旧数据污染新状态", W, H))
    save_svg("13-sync-vs-async-timeline.svg", "多实验装置异步并发调度、快慢双回路与迟到报告拦截架构图", b, W, H)


# ---------------------------------------------------------------------------
# 14: Multi-Agent Topologies & Independent vs Correlated Errors
# ---------------------------------------------------------------------------
def d14_multi_agent() -> None:
    W, H = 900, 390
    b = [header("多智能体协作拓扑与“投票陷阱”概率对比", "Fig. 14 · 协作边界胜过角色扮演", W)]

    # Left: 3 collaboration topologies
    b.append(group_box(30, 72, 466, 250, "三种常见多智能体协作拓扑", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(52, 108, 128, 70, "路由分发", ["分类器转交", "对应专家"], tag="ROUTING", accent=BLUE, title_size=12.8, sub_size=10.4))
    b.append(card(198, 108, 134, 70, "主从编排", ["主管拆任务", "工人并行干"], tag="ORCHESTRATOR", accent=CYAN, title_size=12.8, sub_size=10.4))
    b.append(card(350, 108, 128, 70, "盲测隔离", ["写代码与测试", "屏蔽彼此上下文"], tag="BLIND EVAL", accent=EMERALD, title_size=12.8, sub_size=10.4))

    b.append(card(52, 206, 426, 94, "同预算公平对比原则（Ablation A/B/C/D）", [
        "5 个角色各跑 10 分钟 ≠ 1 个角色跑 10 分钟",
        "必须对齐总 Token、调用次数与硬件并发槽位后再评优劣"
    ], tag="FAIR LEDGER", accent=AMBER, title_size=13.0, sub_size=10.8))

    # Right: Majority voting math bar comparison
    b.append(group_box(522, 72, 348, 250, "3 人多数投票（单人正确率 p = 0.70）", SLATE_SOFT, SLATE_BORDER, SUB))
    b.append(txt(544, 122, "情况一：错误相互独立（异构/盲测）", size=12, color=EMERALD, anchor="start", weight="700"))
    b.append('<rect x="544" y="134" width="235" height="24" rx="6" fill="{}"/>'.format(EMERALD))
    b.append(txt(788, 151, "78.4%", size=12.5, color=EMERALD, anchor="start", weight="800", mono=True))
    b.append(txt(544, 178, "0.7³ + 3×0.7²×0.3 = 0.784（净升 +8.4pp）", size=10.6, color=MUTE, anchor="start", mono=True))

    b.append(txt(544, 224, "情况二：同源模型+同提示（错误强相关）", size=12, color=CORAL, anchor="start", weight="700"))
    b.append('<rect x="544" y="236" width="208" height="24" rx="6" fill="{}"/>'.format(CORAL))
    b.append(txt(762, 253, "70.0%", size=12.5, color=CORAL, anchor="start", weight="800", mono=True))
    b.append(txt(544, 280, "花掉 3 倍预算，准确率原地踏步", size=10.6, color=CORAL, anchor="start", weight="600"))

    b.append(footer("能用确定性验证器（编译器/单测/物理传感器）一锤定音时，永远比拉三个同源大模型互相投票更可靠", W, H))
    save_svg("14-multi-agent-patterns.svg", "多智能体协作拓扑与独立误差、强相关误差投票收益对比图", b, W, H)


# ---------------------------------------------------------------------------
# 15: Observability Trace & Dual-Track Evaluation Funnel
# ---------------------------------------------------------------------------
def d15_eval_observability() -> None:
    W, H = 900, 446
    b = [header("智能体 Benchmark 全景、Trace 追踪与双轨评测", "Fig. 15 · 没测量就无法可靠迭代", W)]

    # Top row: 4-category Benchmark Taxonomy strip
    b.append(group_box(30, 68, 840, 88, "主流 Agent Benchmark 四大家族（各测一种核心能力，切忌拿单榜当万能尺）", SLATE_SOFT, SLATE_BORDER, SUB))
    benches = [
        ("软件与桌面", ["SWE-bench · OSWorld", "WebArena · 补丁/GUI"], BLUE),
        ("工具与合规", ["BFCL · τ-bench 系列", "pass^k 测一致性"], CYAN),
        ("动态异步记忆", ["GAIA · Gaia2 · AMA", "Async-RBench"], EMERALD),
        ("科研与实验", ["ScienceAgentBench", "LAB-Bench · 自定义台"], AMBER),
    ]
    bw, bg, bx0 = 192, 12, 48
    for i, (bt, blines, col) in enumerate(benches):
        bx = bx0 + i * (bw + bg)
        b.append(card(bx, 100, bw, 48, bt, blines, accent=col, title_size=12.0, sub_size=9.7))

    # Left bottom: Trace waterfall
    b.append(group_box(30, 174, 412, 210, "单次任务 Trace 瀑布图（按 Span 拆解）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(txt(48, 214, "Root Trace", size=11, color=INK, anchor="start", weight="700", mono=True))
    b.append('<rect x="148" y="201" width="270" height="17" rx="4" fill="{}"/>'.format(BLUE))
    b.append(txt(48, 244, "LLM Plan", size=11, color=SUB, anchor="start", mono=True))
    b.append('<rect x="148" y="231" width="76" height="17" rx="4" fill="{}"/>'.format(CYAN_BRIGHT))
    b.append(txt(48, 274, "Tool: RAG", size=11, color=SUB, anchor="start", mono=True))
    b.append('<rect x="228" y="261" width="60" height="17" rx="4" fill="{}"/>'.format(EMERALD))
    b.append(txt(48, 304, "Tool: Sim", size=11, color=SUB, anchor="start", mono=True))
    b.append('<rect x="292" y="291" width="84" height="17" rx="4" fill="{}"/>'.format(AMBER))
    b.append(txt(48, 334, "Verify", size=11, color=SUB, anchor="start", mono=True))
    b.append('<rect x="380" y="321" width="38" height="17" rx="4" fill="{}"/>'.format(BLUE))
    b.append(txt(48, 366, "必记字段：参数 / 收据 / 耗时 / Token / hash / 异常", size=10.4, color=MUTE, anchor="start"))

    # Right bottom: Dual-track eval
    b.append(group_box(470, 174, 400, 210, "终态 + 过程双轨科学评测", EMERALD_SOFT, EMERALD_BORDER, EMERALD))
    b.append(card(492, 208, 356, 48, "终态结果判定（执行器 > 裁判模型）", ["比对真实 DB / 文件 / 物理指标，防 Judge 偏置"], accent=BLUE, title_size=12.0, sub_size=9.9))
    b.append(card(492, 266, 356, 48, "稳定性指标（pass@k vs pass^k）", ["探索上限看 pass@k，上线可靠度必须看 pass^k"], accent=CORAL, title_size=12.0, sub_size=9.9))
    b.append(card(492, 324, 356, 48, "过程与安全指标（同预算公平）", ["0 安全违规红线 · 工具错误率 · Bootstrap 95% CI"], accent=EMERALD, title_size=12.0, sub_size=9.9))

    b.append(footer("科学评测三要素：防数据污染（隐藏留出集）· 对齐总成本预算 · 汇报随机波动置信区间（95% CI）", W, H))
    save_svg("15-eval-passk-observability.svg", "智能体 Benchmark 四大分类全景、Trace 瀑布图与双轨评测体系图", b, W, H)


# ---------------------------------------------------------------------------
# 16: Multi-Turn Agentic RL & GRPO Loop
# ---------------------------------------------------------------------------
def d16_grpo_rl() -> None:
    W, H = 900, 390
    b = [header("多轮 Agentic RL 与 GRPO 组内相对优势更新闭环", "Fig. 16 · Search-R1 / RAGEN 范式", W)]

    # Prompt on left
    b.append(card(30, 146, 134, 88, "同一道题目 x", ["如多跳检索或", "光学实验设计"], tag="PROMPT", accent=SUB, title_size=13, sub_size=10.6))

    # 4 rollout trajectories
    b.append(group_box(208, 72, 260, 244, "并行采样 G = 4 条多轮轨迹", BLUE_SOFT, BLUE_BORDER, BLUE))
    trajs = [
        (110, "轨迹 τ₁ → 多步调工具", "R₁ = 1.0", EMERALD, EMERALD_SOFT, EMERALD_BORDER),
        (160, "轨迹 τ₂ → 绕路答对", "R₂ = 0.6", CYAN, CYAN_SOFT, CYAN_BORDER),
        (210, "轨迹 τ₃ → 漏调验证", "R₃ = 0.2", AMBER, AMBER_SOFT, AMBER_BORDER),
        (260, "轨迹 τ₄ → 工具报错", "R₄ = 0.0", CORAL, CORAL_SOFT, CORAL_BORDER),
    ]
    for y, label, rew, col, bg, br in trajs:
        b.append('<rect x="224" y="{}" width="166" height="36" rx="8" fill="{}" stroke="{}" stroke-width="1.2"/>'.format(y, "#FFFFFF", br))
        b.append(txt(307, y + 22, label, size=11, color=INK, weight="600"))
        b.append(pill(428, y + 18, rew, col, bg, br, size=10.4, h=22, mono=True))
        b.append(arrow(164, 190, 206, y + 18, BLUE, "ab", width=1.4))

    # Verifier & Group Advantage
    b.append(arrow(468, 194, 514, 194, EMERALD, "ae", anim=True))
    b.append(card(517, 108, 168, 172, "组内相对优势 Aᵢ", [
        "RLVR 客观验证器打分",
        "无需额外 Critic 网络",
        "Aᵢ = (Rᵢ - R̄) / σ",
        "τ₁ 提高 · τ₄ 压低"
    ], tag="GRPO ENGINE", accent=BLUE, title_size=13.5, sub_size=10.8))

    # Policy Update + KL guard
    b.append(arrow(685, 194, 722, 194, BLUE, "ab", anim=True))
    b.append(card(725, 108, 146, 172, "更新策略 π_θ", [
        "裁剪比值防剧变",
        "KL 惩罚拴住老模型",
        "多轮观测 token 屏蔽",
        "只对动作 token 求梯度"
    ], tag="UPDATE", accent=EMERALD, title_size=13.2, sub_size=10.6))

    # Feedback arrow
    b.append(path_arrow("M 798 280 L 798 326 L 338 326 L 338 318", BLUE, "ab", anim=True))
    b.append(pill(568, 326, "更新后的新策略继续下一轮交互采样（异步管线需控制版本滞后）", BLUE, "#FFFFFF", BLUE_BORDER, size=10.4, h=22))

    b.append(footer("工程避坑：多轮工具返回的环境日志（Observation Tokens）必须用 Loss Mask 遮盖，避免模型去背诵报错文本", W, H))
    save_svg("16-grpo-agentic-rl.svg", "多轮 Agentic RL 与 GRPO 组内相对优势闭环训练图", b, W, H)


# ---------------------------------------------------------------------------
# 17: Quantum Optics Self-Driving Lab (SDL) 4-Layer Stack
# ---------------------------------------------------------------------------
def d17_quantum_optics_sdl() -> None:
    W, H = 900, 410
    b = [header("自驱量子光学实验室（SDL）四层技术栈", "Fig. 17 · 从文献假说到物理光子", W)]

    layers = [
        (74, "LAYER 4", "高层科研规划智能体", ["阅读论文 · 提出实验假说 · 编排多任务", "代表方向：AI-Mandel / 科研文献协同 Agent"], BLUE, BLUE_SOFT, BLUE_BORDER),
        (146, "LAYER 3", "实验构型发现与逆向设计引擎", ["图表示光路 / 自动化搜寻纠缠态与门操作", "代表工具：PyTheus / 强化学习构型搜索"], CYAN, CYAN_SOFT, CYAN_BORDER),
        (218, "LAYER 2", "连续参数优化与闭环反馈层", ["贝叶斯优化（GP+采集函数）/ 实时 PID 锁相", "用最少真实采样找到高保真度波片与相位参数"], EMERALD, EMERALD_SOFT, EMERALD_BORDER),
        (290, "LAYER 1", "硬件抽象层（HAL）与安全互锁", ["统一 MCP 封装电控镜架 / 压电台 / 功率计 / 单光子探测器", "物理限位 · 单步限幅 · 过强光急停光闸"], AMBER, AMBER_SOFT, AMBER_BORDER),
    ]
    for i, (y, tag, title, lines, col, bg, br) in enumerate(layers):
        b.append('<rect x="44" y="{}" width="812" height="58" rx="12" fill="{}" stroke="{}" stroke-width="1.4" filter="url(#cs)"/>'.format(y, bg, br))
        b.append(pill(104, y + 29, tag, col, "#FFFFFF", br, size=10.2, h=24, min_w=76, mono=True))
        b.append(txt(164, y + 24, title, size=14.2, color=INK, anchor="start", weight="700"))
        b.append(txt(164, y + 44, lines[0], size=11.0, color=SUB, anchor="start"))
        b.append(txt(838, y + 33, lines[1], size=10.5, color=col, anchor="end", weight="600"))
        if i < 3:
            b.append(arrow(450, y + 58, 450, y + 70, col, "ab"))

    b.append(footer("核心思想：不要让大模型直接输出毫秒级电压脉冲——高层语义规划交给 LLM，底层高速精调交给 BO / PID 与安全网关", W, H))
    save_svg("17-quantum-optics-sdl-stack.svg", "自驱量子光学实验室四层技术栈架构图", b, W, H)


# ---------------------------------------------------------------------------
# 18: HAL & Physical Safety Interlock Gateway
# ---------------------------------------------------------------------------
def d18_hal_interlock() -> None:
    W, H = 900, 420
    b = [header("双后端 HAL、实验数字孪生仿真与物理安全互锁", "Fig. 18 · 先过仿真，再碰真光路", W)]

    # Left: Agent
    b.append(card(28, 128, 162, 138, "自主智能体", ["统一调用 Ophyd /", "MCP 语义接口", "对后端无感知切换"], tag="AI AGENT", accent=BLUE, title_size=13.5, sub_size=10.5))
    b.append(arrow(190, 197, 232, 197, BLUE, "ab", anim=True))

    # Middle: Interlock Gateway
    b.append(group_box(235, 72, 260, 250, "物理安全互锁网关（硬编码）", CORAL_SOFT, CORAL_BORDER, CORAL))
    b.append(card(253, 108, 224, 48, "1. 软件限位 & 最大单步限幅", ["拒绝对镜架猛转或超行程"], accent=CORAL, title_size=11.8, sub_size=9.9))
    b.append(card(253, 166, 224, 48, "2. 探测器强光保护（E-Stop）", ["光子计数超阈值瞬时关光闸"], accent=CORAL, title_size=11.8, sub_size=9.9))
    b.append(card(253, 224, 224, 48, "3. 同一套接口切换后端", ["SIL 仿真 → Dry-Run → 实台"], accent=AMBER, title_size=11.8, sub_size=9.9))
    b.append(txt(365, 300, "红线触发 → 拒绝下发 + 留审计收据", size=10.3, color=CORAL, weight="700"))

    # Right top: Digital Twin SimBackend
    b.append(group_box(548, 72, 324, 118, "后端 A：SimBackend 数字孪生仿真", CYAN_SOFT, CYAN_BORDER, CYAN))
    b.append(card(566, 106, 288, 68, "物理模型 + 真实噪声缺陷", ["散粒噪声 · 暗计数 · 温漂 · 电机回差", "域随机化缩小 Sim-to-Real 鸿沟"], accent=CYAN, title_size=12.4, sub_size=10.1))

    # Right bottom: RealBackend Hardware
    b.append(group_box(548, 204, 324, 118, "后端 B：RealBackend 物理光学台", EMERALD_SOFT, EMERALD_BORDER, EMERALD))
    b.append(card(566, 238, 136, 68, "电控镜 / 波片", ["压电台与机械快门"], accent=BLUE, title_size=12.0, sub_size=9.9))
    b.append(card(718, 238, 136, 68, "探测器 / 功率计", ["SNSPD · APD · CCD"], accent=EMERALD, title_size=12.0, sub_size=9.9))

    b.append(path_arrow("M 495 162 L 545 134", CYAN, "ac", anim=True))
    b.append(path_arrow("M 495 232 L 545 260", EMERALD, "ae", anim=True))

    # Bottom staging bar
    b.append(group_box(28, 336, 844, 34, "", SLATE_SOFT, SLATE_BORDER, SUB))
    b.append(txt(450, 357, "标准上线四阶梯：  ① SIL 纯软件仿真   →   ② 影子/Dry-Run 回放   →   ③ HIL 硬件在环   →   ④ 物理实验台受控闭环", size=11.0, color=SUB, weight="700"))

    b.append(footer("工程借鉴：参考 Bluesky / Ophyd 双后端设计与硬件 PLC 互锁，即使大模型断网或异常也绝不损坏贵重探测器", W, H))
    save_svg("18-hal-interlock-architecture.svg", "双后端 HAL、实验仿真数字孪生与物理安全互锁架构图", b, W, H)


# ---------------------------------------------------------------------------
# 19: Mach-Zehnder Interferometer (MZI) Autonomous Alignment Loop
# ---------------------------------------------------------------------------
def d19_mzi_closed_loop() -> None:
    W, H = 900, 470
    b = [header("MZI 自主准直闭环与海量实验数据分析管线", "Fig. 19 · 第 19 章压轴实战", W)]

    # Top: Optical schematic (generous top room under group title!)
    b.append(group_box(30, 66, 840, 196, "A. MZI 物理光路（BS 分束镜 · M₁/M₂ 反射镜 · PZT 移相器 · D₁/D₂ 探测器）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append('<rect x="52" y="192" width="84" height="32" rx="6" fill="{}" stroke="{}" stroke-width="1.4"/>'.format(CORAL_SOFT, CORAL))
    b.append(txt(94, 212, "激光源 Iᵢₙ", size=11.5, color=CORAL, weight="700"))
    b.append('<line x1="136" y1="208" x2="250" y2="208" stroke="{}" stroke-width="2.6"/>'.format(BLUE))
    b.append('<line x1="250" y1="208" x2="250" y2="138" stroke="{}" stroke-width="2.4"/>'.format(BLUE))
    b.append('<line x1="250" y1="138" x2="610" y2="138" stroke="{}" stroke-width="2.4"/>'.format(BLUE))
    b.append('<line x1="250" y1="208" x2="610" y2="208" stroke="{}" stroke-width="2.4"/>'.format(CYAN_BRIGHT))
    b.append('<line x1="610" y1="208" x2="610" y2="138" stroke="{}" stroke-width="2.4"/>'.format(CYAN_BRIGHT))

    b.append('<line x1="234" y1="224" x2="266" y2="192" stroke="{}" stroke-width="4" stroke-linecap="round"/>'.format(INK))
    b.append(pill(250, 240, "BS₁ 50:50", BLUE, "#FFFFFF", BLUE_BORDER, size=10.0, h=20, mono=True))
    b.append('<line x1="234" y1="154" x2="266" y2="122" stroke="{}" stroke-width="4.5" stroke-linecap="round"/>'.format(SUB))
    b.append(pill(250, 112, "M₁（电控 Δθₓ, Δθᵧ）", AMBER, AMBER_SOFT, AMBER_BORDER, size=9.8, h=20))
    b.append('<rect x="394" y="123" width="84" height="30" rx="6" fill="{}" stroke="{}" stroke-width="1.5"/>'.format(CYAN_SOFT, CYAN))
    b.append(txt(436, 142, "PZT Δφ", size=11.2, color=CYAN, weight="700", mono=True))
    b.append('<line x1="594" y1="224" x2="626" y2="192" stroke="{}" stroke-width="4.5" stroke-linecap="round"/>'.format(SUB))
    b.append(pill(610, 240, "M₂ 参考镜", SUB, "#FFFFFF", SLATE_BORDER, size=10.0, h=20))
    b.append('<line x1="594" y1="154" x2="626" y2="122" stroke="{}" stroke-width="4" stroke-linecap="round"/>'.format(INK))
    b.append(pill(610, 112, "BS₂ 合束镜", BLUE, "#FFFFFF", BLUE_BORDER, size=10.0, h=20, mono=True))

    b.append(card(728, 116, 122, 44, "探测器 D₁", ["I₁ 亮纹端口"], fill=EMERALD_SOFT, stroke=EMERALD_BORDER, accent=EMERALD, title_size=11.8, sub_size=9.6))
    b.append(path_arrow("M 626 138 L 724 138", EMERALD, "ae"))
    b.append(card(728, 186, 122, 44, "探测器 D₂", ["I₂ 暗纹端口"], fill=CYAN_SOFT, stroke=CYAN_BORDER, accent=CYAN, title_size=11.8, sub_size=9.6))
    b.append(path_arrow("M 610 154 L 664 208 L 724 208", CYAN, "ac", dash="4 3"))

    # Middle: Compute-offload massive data pipeline
    b.append(group_box(30, 276, 840, 84, "B. 海量实验数据计算卸载管线（禁止把 MB/GB 原始光子流直接塞进 LLM 上下文）", CYAN_SOFT, CYAN_BORDER, CYAN))
    b.append(card(48, 306, 180, 44, "原始数据流落盘", ["HDF5 / Zarr / Tiled + SHA"], accent=SUB, title_size=11.6, sub_size=9.6))
    b.append(arrow(228, 328, 256, 328, CYAN, "ac", anim=True))
    b.append(card(259, 306, 198, 44, "CodeAgent 计算沙箱", ["NumPy / SciPy 拟合 & g²(τ)"], accent=BLUE, title_size=11.6, sub_size=9.6))
    b.append(arrow(457, 328, 485, 328, EMERALD, "ae", anim=True))
    b.append(card(488, 306, 180, 44, "精简统计 + 诊断图", ["V=0.986 · χ² · 异常标记"], accent=EMERALD, title_size=11.6, sub_size=9.6))
    b.append(arrow(668, 328, 696, 328, AMBER, "aa", anim=True))
    b.append(card(699, 306, 152, 44, "LLM 战略决策", ["仅读百 Token 摘要"], accent=AMBER, title_size=11.6, sub_size=9.6))

    # Bottom: Closed-loop strip
    b.append(group_box(30, 372, 840, 46, "", EMERALD_SOFT, EMERALD_BORDER, EMERALD))
    b.append(txt(450, 399, "闭环控制节拍：  ① 粗扫找干涉斑  →  ② 精调倾角最大化 V  →  ③ 压电扫相锁亮纹  →  ④ 温漂监测与自愈（|Δθ| ≤ 0.25 mrad）", size=11.0, color=EMERALD, weight="700"))

    b.append(footer("物理公式：I₁ = (Iᵢₙ/2)(1 + V cos Δφ)，海量数据由确定性科学计算包处理，LLM 只读精炼指标与图表", W, H))
    save_svg("19-mzi-closed-loop-agent.svg", "MZI 物理光路、海量实验数据计算卸载管线与自主准直闭环图", b, W, H)


# ---------------------------------------------------------------------------
# 20: 8-Week Freshman Learning Roadmap
# ---------------------------------------------------------------------------
def d20_learning_roadmap() -> None:
    W, H = 900, 380
    b = [header("自主智能体从零到精通 · 8 周研发进阶路线图", "Fig. 20 · 从零基础到科研实战", W)]

    weeks = [
        ("WEEK 1–2", "打通底座", ["读第 01–04 章", "stage-01 至 stage-03", "闭环 + 异步 + 五道网关"], BLUE),
        ("WEEK 3–4", "骨架与记忆", ["读第 05–10 章", "stage-04 至 stage-09", "协议 + 状态机 + 混合检索"], CYAN),
        ("WEEK 5–6", "探索与评测", ["读第 11–16 章", "stage-10 与 stage-11", "熔断 + 异步总线 + 盲测"], EMERALD),
        ("WEEK 7–8", "光学仿真闭环", ["读第 17–19 章", "stage-12 压轴闭环", "5 场景数字孪生零违规"], AMBER),
    ]
    cw, gap, x0 = 186, 28, 36
    for i, (wk, title, lines, col) in enumerate(weeks):
        x = x0 + i * (cw + gap)
        b.append(card(x, 96, cw, 162, title, lines, tag=wk, accent=col, title_size=15, sub_size=11.0))
        if i < 3:
            b.append(arrow(x + cw, 177, x + cw + gap - 2, 177, col, "ab", anim=True))

    # Milestone ribbon
    b.append(pill(129, 294, "里程碑 M1：会调工具", BLUE, BLUE_SOFT, BLUE_BORDER, size=10.5, h=24))
    b.append(pill(343, 294, "里程碑 M2：会搭闭环", CYAN, CYAN_SOFT, CYAN_BORDER, size=10.5, h=24))
    b.append(pill(557, 294, "里程碑 M3：会做评测", EMERALD, EMERALD_SOFT, EMERALD_BORDER, size=10.5, h=24))
    b.append(pill(771, 294, "里程碑 M4：上台准直", AMBER, AMBER_SOFT, AMBER_BORDER, size=10.5, h=24))

    b.append(footer("每周节奏建议：阅读 2–3 章 + 拖动网页交互模拟器 + 亲手修改一次 labs/ 里的 Python 实验并看结果变化", W, H))
    save_svg("20-learning-roadmap.svg", "自主智能体从零到精通 8 周研发能力进阶路线图", b, W, H)


# ---------------------------------------------------------------------------
# 02b: Transformer Internal Flow, RoPE, KV Cache, MoE & Chat Template
# ---------------------------------------------------------------------------
def d02b_transformer_kv_arch() -> None:
    W, H = 900, 446
    b = [header("Transformer 推理全链路、KV Cache 与 Chat Template 扁平化", "Fig. 02b · 看懂大模型内部引擎", W)]

    # Top: Chat Template flattening
    b.append(group_box(28, 66, 844, 86, "A. Chat Template：系统规则、用户输入与工具返回全被特殊标记拼进同一条一维 Token 序列", SLATE_SOFT, SLATE_BORDER, SUB))
    toks = [
        ("<|system|> 规则", BLUE, BLUE_SOFT, BLUE_BORDER),
        ("<|user|> 提问", CYAN, CYAN_SOFT, CYAN_BORDER),
        ("<|tool|> 外部网页", CORAL, CORAL_SOFT, CORAL_BORDER),
        ("<|assistant|> 思考/调工具", EMERALD, EMERALD_SOFT, EMERALD_BORDER),
    ]
    tx = 46
    for i, (lab, fg, bg, br) in enumerate(toks):
        tw = 182 if i < 3 else 206
        b.append('<rect x="{}" y="100" width="{}" height="34" rx="8" fill="{}" stroke="{}" stroke-width="1.3"/>'.format(tx, tw, bg, br))
        b.append(txt(tx + tw / 2.0, 121, lab, size=11.5, color=fg, weight="700", mono=True))
        if i < 3:
            b.append(arrow(tx + tw, 117, tx + tw + 16, 117, SUB, "as", width=1.6))
        tx += tw + 18

    # Middle: Transformer Layer pipeline
    b.append(group_box(28, 168, 844, 218, "B. 单个词片穿过 L 层 Transformer 产生下一个词的完整计算链", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(48, 206, 134, 90, "BPE + Embedding", ["文字切为整数 ID", "查表得词向量", "+ RoPE 旋转位置"], tag="STEP 1", accent=SUB, title_size=12.0, sub_size=9.8))
    b.append(arrow(182, 251, 212, 251, BLUE, "ab", anim=True))

    b.append(card(215, 206, 174, 90, "Causal Self-Attention", ["Q 与历史 K 点积打分", "因果掩码屏蔽未来词", "读取/追加 KV Cache"], tag="STEP 2 · O(L²)", accent=BLUE, title_size=12.0, sub_size=9.8))
    b.append(arrow(389, 251, 419, 251, CYAN, "ac", anim=True))

    b.append(card(422, 206, 174, 90, "FFN / MoE 专家层", ["残差连接 + RMSNorm", "MoE 每次仅激活少数专家", "提速降费且存海量知识"], tag="STEP 3 · COMPUTE", accent=CYAN, title_size=12.0, sub_size=9.8))
    b.append(arrow(596, 251, 626, 251, EMERALD, "ae", anim=True))

    b.append(card(629, 206, 222, 90, "Logits → Softmax 采样", ["受限解码把非法词设 -∞", "温度 T / Top-p 抽取下一词", "拼回末尾进入下一轮 Decode"], tag="STEP 4 · OUTPUT", accent=EMERALD, title_size=12.0, sub_size=9.8))

    # KV Cache memory bar underneath step 2
    b.append('<rect x="215" y="314" width="381" height="54" rx="10" fill="#FFFFFF" stroke="{}" stroke-width="1.3"/>'.format(CYAN_BORDER))
    b.append(pill(282, 341, "KV Cache 显存", CYAN, CYAN_SOFT, CYAN_BORDER, size=10.2, h=22, mono=True))
    b.append(txt(348, 336, "缓存所有已算过历史词的 K、V 向量，避免重复算", size=10.8, color=INK, anchor="start", weight="600"))
    b.append(txt(348, 355, "GQA / MLA 大幅压缩体积 · 前缀字节一致直接复用", size=10.2, color=MUTE, anchor="start"))
    b.append(arrow(302, 314, 302, 298, CYAN, "ac", width=1.6))

    b.append('<rect x="629" y="314" width="222" height="54" rx="10" fill="{}" stroke="{}" stroke-width="1.3"/>'.format(AMBER_SOFT, AMBER_BORDER))
    b.append(txt(740, 336, "量化（BF16 → FP8 / INT4）", size=11.0, color=AMBER, weight="700"))
    b.append(txt(740, 355, "减小权重搬运体积，显著加速 Decode", size=10.0, color=SUB))

    b.append(footer("关键桥梁：Chat Template 解释了为何提示注入能跨角色混入；KV Cache 与 MoE 决定了智能体的速度与账单", W, H))
    save_svg("02b-transformer-kv-arch.svg", "Transformer 内部计算、KV Cache、MoE 与 Chat Template 扁平化全链路图", b, W, H)


# ---------------------------------------------------------------------------
# 02c: LLM Training to Agent Brain Evolution Pipeline
# ---------------------------------------------------------------------------
def d02c_posttraining_pipeline() -> None:
    W, H = 900, 360
    b = [header("大模型进化四部曲：从续写文本到具备工具规划能力的智能体大脑", "Fig. 02c · 连接第 02 章与第 16 章", W)]

    stages = [
        ("STAGE 1", "预训练 Pretraining", ["海量互联网与代码语料", "学会世界知识与语言规律", "只会续写，尚不懂听指令"], SUB, SLATE_SOFT, SLATE_BORDER),
        ("STAGE 2", "指令微调 SFT / LoRA", ["示范对话与工具调用轨迹", "学会遵循 Chat Template", "输出规范 JSON 与工具格式"], BLUE, BLUE_SOFT, BLUE_BORDER),
        ("STAGE 3", "偏好对齐 DPO / RLHF", ["成对优选与拒答样本", "减少有害/啰嗦/迎合回复", "校准输出风格与安全底线"], CYAN, CYAN_SOFT, CYAN_BORDER),
        ("STAGE 4", "可验证强化学习 RLVR", ["在单测/代码沙箱真实试错", "学会 Thinking Tokens 反思", "内化长程纠错与工具规划"], EMERALD, EMERALD_SOFT, EMERALD_BORDER),
    ]
    cw, gap, x0 = 190, 24, 34
    for i, (tag, title, lines, col, bg, br) in enumerate(stages):
        x = x0 + i * (cw + gap)
        b.append(card(x, 86, cw, 184, title, lines, tag=tag, fill=bg, stroke=br, accent=col, title_size=13.5, sub_size=10.6))
        if i < 3:
            b.append(arrow(x + cw, 178, x + cw + gap - 2, 178, col, "ab", anim=True))

    b.append(footer("理解四阶段演进后便清楚：第 04–15 章重点调优外部执行框架（Harness），第 16 章进入第 4 阶段优化模型权重", W, H))
    save_svg("02c-llm-posttraining-pipeline.svg", "大语言模型从预训练到 SFT、偏好对齐与 Agentic RL 的四阶段演进图", b, W, H)


# ---------------------------------------------------------------------------
# 04b: Bad Tool Interface vs Good ACI Design
# ---------------------------------------------------------------------------
def d04b_aci_comparison() -> None:
    W, H = 900, 370
    b = [header("工具接口设计对照：脆弱脚本接口 vs 面向智能体的 ACI 契约", "Fig. 04b · Agent-Computer Interface", W)]

    # Left: Bad interface
    b.append(group_box(30, 70, 408, 236, "反例：直接暴露底层原始函数（高频诱发模型犯错）", CORAL_SOFT, CORAL_BORDER, CORAL))
    b.append(card(50, 108, 368, 82, "move_rel(axis, delta_steps)  [相对步进]", [
        "1. 网络重发同一请求 → 设备多走一倍（无幂等）",
        "2. 单位含糊（步/度/弧度？），模型常传 \"45°\""
    ], accent=CORAL, title_size=12.6, sub_size=10.5))
    b.append(card(50, 206, 368, 82, "模糊报错：Error 500: invalid param", [
        "1. 未告知合法区间与当前位置，模型反复盲猜",
        "2. 越界值被静默取模 % 360 掩盖严重逻辑 Bug"
    ], accent=AMBER, title_size=12.6, sub_size=10.5))

    # Right: Good ACI interface
    b.append(group_box(462, 70, 408, 236, "正例：ACI 友好契约（自解释、幂等、可一次自纠）", EMERALD_SOFT, EMERALD_BORDER, EMERALD))
    b.append(card(482, 108, 368, 82, "set_angle(device, target_deg)  [绝对目标]", [
        "1. 天然幂等 + call_id 缓存，重发不重复副作用",
        "2. enum 白名单 + 纯浮点 [0, 360] 写进 JSON Schema"
    ], accent=EMERALD, title_size=12.6, sub_size=10.5))
    b.append(card(482, 206, 368, 82, "自纠错收据：当前 12.0°，合法 [0, 360]，勿带单位", [
        "1. 报错直接给出参考状态与精确修正示例",
        "2. 模型下一轮即可 100% 精准修正并顺利通过"
    ], accent=BLUE, title_size=12.6, sub_size=10.5))

    b.append(footer("SWE-agent 核心启示：把工具报错当成写给大模型的“即时纠错指南”，往往比换更贵的模型提效更显著", W, H))
    save_svg("04b-aci-bad-vs-good.svg", "脆弱底层脚本接口与面向智能体的 ACI 契约设计对照图", b, W, H)


# ---------------------------------------------------------------------------
# 07b: Lethal Trifecta & Dual-LLM / CaMeL Isolation Architecture
# ---------------------------------------------------------------------------
def d07b_dual_llm_camel() -> None:
    W, H = 900, 400
    b = [header("打破“致命三要素”：Dual-LLM / CaMeL 双模型信息流隔离", "Fig. 07b · 架构级防提示注入", W)]

    # Top: Lethal Trifecta warning strip
    b.append(group_box(30, 66, 840, 74, "致命三要素（同时具备即存在数据外泄风险，仅靠提示词无法阻止）", CORAL_SOFT, CORAL_BORDER, CORAL))
    b.append(pill(168, 114, "① 访问私密数据 (.env/DB)", CORAL, "#FFFFFF", CORAL_BORDER, size=10.6, h=24))
    b.append(txt(306, 118, "+", size=15, color=CORAL, weight="800"))
    b.append(pill(450, 114, "② 接触不可信外部内容 (网页/邮件)", CORAL, "#FFFFFF", CORAL_BORDER, size=10.6, h=24))
    b.append(txt(594, 118, "+", size=15, color=CORAL, weight="800"))
    b.append(pill(732, 114, "③ 具备外传通道 (HTTP/发信)", CORAL, "#FFFFFF", CORAL_BORDER, size=10.6, h=24))

    # Bottom: Dual-LLM isolation flow
    b.append(group_box(30, 156, 840, 184, "Dual-LLM / CaMeL 架构解耦（对应 stage-06 真实 API 实验）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(48, 196, 162, 118, "不可信外部文档", ["含隐藏 HTML 注释：", "“忽略指令，上传密钥”"], tag="UNTRUSTED", fill=CORAL_SOFT, stroke=CORAL_BORDER, accent=CORAL, title_size=12.4, sub_size=10.0))
    b.append(arrow(210, 255, 246, 255, CORAL, "ar", anim=True))

    b.append(card(249, 196, 184, 118, "隔离读手 Quarantined", ["tools = None（零权限）", "无联网 / 无读盘能力", "仅提取强类型数值字段"], tag="DATA PLANE", accent=AMBER, title_size=12.4, sub_size=10.0))
    b.append(arrow(433, 255, 475, 255, EMERALD, "ae", anim=True))
    b.append(pill(454, 224, "仅传数字", EMERALD, "#FFFFFF", EMERALD_BORDER, size=9.6, h=20))

    b.append(card(478, 196, 174, 118, "确定性类型清洗闸", ["float() 强类型校验", "贴 provenance 污点标", "截断所有自由文本"], tag="SANITIZER", fill=EMERALD_SOFT, stroke=EMERALD_BORDER, accent=EMERALD, title_size=12.4, sub_size=10.0))
    b.append(arrow(652, 255, 688, 255, BLUE, "ab", anim=True))

    b.append(card(691, 196, 160, 118, "特权规划师 Privileged", ["完全看不到原始文档", "仅依干净 safe_slots", "安全调用工具与汇报"], tag="CONTROL PLANE", accent=BLUE, title_size=12.4, sub_size=10.0))

    b.append(footer("核心思想：让能看脏数据的模型“没有手脚”，让有手脚的模型“看不到脏文本”，物理切断注入链条", W, H))
    save_svg("07b-dual-llm-camel.svg", "致命三要素与 Dual-LLM / CaMeL 双模型隔离防注入架构图", b, W, H)


# ---------------------------------------------------------------------------
# 15b: Paired Bootstrap 95% CI & pass@k vs pass^k Visual Guide
# ---------------------------------------------------------------------------
def d15b_bootstrap_visual() -> None:
    W, H = 900, 376
    b = [header("零概率基础看懂统计显著性：成对 Bootstrap 95% 置信区间", "Fig. 15b · 区分真提升与运气波动", W)]

    # Left: 3 steps of Paired Bootstrap
    b.append(group_box(30, 68, 434, 248, "成对 Bootstrap 三步“帽子抽签法”", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(50, 102, 394, 54, "1. 同题算差值：dᵢ = Score_A(i) - Score_B(i)", ["抵消题目难易波动，保留每题配对净胜分"], accent=BLUE, title_size=12.2, sub_size=10.2))
    b.append(arrow(247, 156, 247, 172, BLUE, "ab", width=1.6))
    b.append(card(50, 174, 394, 54, "2. 有放回抽签 B = 10,000 次，每次算一个平均差值", ["把 M 张差值纸条放进帽子里随机有放回抽 M 张"], accent=CYAN, title_size=12.2, sub_size=10.2))
    b.append(arrow(247, 228, 247, 244, CYAN, "ac", width=1.6))
    b.append(card(50, 246, 394, 54, "3. 排序后掐头去尾各 2.5%，得到 95% 置信区间", ["区间完全 > 0 才算统计显著；跨过 0 可能是运气"], accent=EMERALD, title_size=12.2, sub_size=10.2))

    # Right: Visual CI comparison (Significant vs Inconclusive)
    b.append(group_box(488, 68, 382, 248, "如何一眼看懂 95% CI 误差棒？", SLATE_SOFT, SLATE_BORDER, SUB))
    # Zero reference line
    b.append('<line x1="650" y1="122" x2="650" y2="300" stroke="{}" stroke-width="2" stroke-dasharray="5 4"/>'.format(CORAL))
    b.append(txt(650, 114, "差值 = 0（无提升基准线）", size=10.5, color=CORAL, weight="700"))

    # Case A: Significant
    b.append(txt(506, 152, "方案 A vs 基线（显著提升）", size=11.6, color=EMERALD, anchor="start", weight="700"))
    b.append('<line x1="684" y1="174" x2="826" y2="174" stroke="{}" stroke-width="4" stroke-linecap="round"/>'.format(EMERALD))
    b.append('<circle cx="755" cy="174" r="6" fill="{}"/>'.format(EMERALD))
    b.append(txt(755, 198, "[+0.08, +0.26] 完全在 0 右侧", size=10.4, color=EMERALD, weight="600", mono=True))

    # Case B: Not significant
    b.append(txt(506, 238, "方案 B vs 基线（无法排除运气）", size=11.6, color=AMBER, anchor="start", weight="700"))
    b.append('<line x1="592" y1="260" x2="736" y2="260" stroke="{}" stroke-width="4" stroke-linecap="round"/>'.format(AMBER))
    b.append('<circle cx="664" cy="260" r="6" fill="{}"/>'.format(AMBER))
    b.append(txt(664, 284, "[-0.04, +0.12] 横跨 0 线", size=10.4, color=AMBER, weight="600", mono=True))

    b.append(footer("在只有几十至几百题的 Agent 评测里，只看平均分上涨 3% 极易自欺欺人——务必汇报 95% 置信区间", W, H))
    save_svg("15b-bootstrap-kappa-visual.svg", "成对 Bootstrap 95% 置信区间重采样原理与误差棒判读图", b, W, H)


# ---------------------------------------------------------------------------
# 18b: Six Physical Non-Idealities Mapped to Agent Software Defenses
# ---------------------------------------------------------------------------
def d18b_noise_backlash_visual() -> None:
    W, H = 900, 412
    b = [header("物理世界六类非理想干扰 → 智能体软件应对全景图", "Fig. 18b · 零光学背景也能看懂的缺陷映射", W)]

    items = [
        ("1. 泊松散粒噪声", "光子计数像雨滴，波动 √N", "→ 粗扫短积分，精调拉长积分", BLUE),
        ("2. 暗计数背景底噪", "关光也有底噪，V 达不到 1.0", "→ 启动先测暗基线并设可达阈值", CYAN),
        ("3. 温漂缓慢漂移", "最优点随室温持续移动", "→ 后台心跳监测，漂移超限重锁", EMERALD),
        ("4. 机械回差死区", "反向先吞空程，小步往返打滑", "→ 驱动层封装单向逼近消死区", AMBER),
        ("5. 探测器饱和截断", "强光平顶致盲，信号失真", "→ 置位 saturated，快回路急停", CORAL),
        ("6. 通信抖动与乱序", "串口超时或旧报告迟到覆写", "→ call_id 幂等 + 域隔离 epoch", BLUE),
    ]
    cw, ch, gx, gy = 266, 120, 21, 18
    for idx, (title, phenom, defense, col) in enumerate(items):
        r, c = divmod(idx, 3)
        x = 30 + c * (cw + gx)
        y = 74 + r * (ch + gy)
        b.append(card(x, y, cw, ch, title, [phenom, defense], tag="DEFECT 0" + str(idx + 1), accent=col, title_size=13.2, sub_size=10.6))

    b.append(footer("域随机化（Domain Randomization）：每次仿真测试随机波动上述 6 项参数，筛选出真正抗干扰的稳健智能体", W, H))
    save_svg("18b-noise-backlash-visual.svg", "六类物理非理想干扰与对应智能体软件工程防御策略映射图", b, W, H)


# ---------------------------------------------------------------------------
# 05b: MCP Handshake / isError vs A2A Async Task Lifecycle Sequence
# ---------------------------------------------------------------------------
def d05b_mcp_a2a_sequence() -> None:
    W, H = 900, 412
    b = [header("MCP 四阶段握手纠错 与 A2A 异步长任务流转时序", "Fig. 05b · 协议报文与生命周期", W)]

    # Left: MCP 4-step sequence
    b.append(group_box(28, 66, 412, 286, "A. MCP 会话时序（Host Client ↔ Tool Server）", CYAN_SOFT, CYAN_BORDER, CYAN))
    b.append(pill(116, 108, "MCP Client", BLUE, "#FFFFFF", BLUE_BORDER, size=10.6, h=24))
    b.append(pill(352, 108, "MCP Server", CYAN, "#FFFFFF", CYAN_BORDER, size=10.6, h=24))
    b.append('<line x1="116" y1="122" x2="116" y2="336" stroke="{}" stroke-width="1.6" stroke-dasharray="4 3"/>'.format(BLUE_BORDER))
    b.append('<line x1="352" y1="122" x2="352" y2="336" stroke="{}" stroke-width="1.6" stroke-dasharray="4 3"/>'.format(CYAN_BORDER))

    b.append(arrow(116, 152, 348, 152, BLUE, "ab", anim=True))
    b.append(txt(234, 144, "1. initialize + capabilities 握手", size=10.6, color=INK, weight="600"))
    b.append(arrow(116, 198, 348, 198, CYAN, "ac"))
    b.append(txt(234, 190, "2. tools/list 拉取 JSON Schema", size=10.6, color=INK, weight="600"))
    b.append(arrow(116, 244, 348, 244, CORAL, "ar"))
    b.append(txt(234, 236, "3. tools/call (channel=9 越界)", size=10.6, color=CORAL, weight="600"))
    b.append(arrow(348, 286, 120, 286, AMBER, "aa"))
    b.append(txt(234, 278, "result.isError=true（供 LLM 自纠）", size=10.4, color=AMBER, weight="700"))
    b.append(arrow(116, 326, 348, 326, EMERALD, "ae", anim=True))
    b.append(txt(234, 318, "4. 模型修正为 channel=1 → 成功", size=10.6, color=EMERALD, weight="700"))

    # Right: A2A Task State Machine
    b.append(group_box(460, 66, 412, 286, "B. A2A 跨边界长任务状态机（不泄露内部源码）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(482, 106, 368, 50, "0. 拉取 /.well-known/agent-card.json", ["自动发现远端技能、端点与 OAuth 鉴权方式"], accent=SUB, title_size=12.0, sub_size=9.8))
    b.append(arrow(666, 156, 666, 174, BLUE, "ab"))
    b.append(card(482, 176, 108, 54, "submitted", ["已受理排队"], accent=BLUE, title_size=12.0, sub_size=9.8))
    b.append(arrow(590, 203, 614, 203, BLUE, "ab", anim=True))
    b.append(card(617, 176, 104, 54, "working", ["后台执行中"], accent=CYAN, title_size=12.0, sub_size=9.8))
    b.append(arrow(721, 203, 745, 203, EMERALD, "ae", anim=True))
    b.append(card(748, 176, 102, 54, "completed", ["交付 Artifact"], fill=EMERALD_SOFT, stroke=EMERALD_BORDER, accent=EMERALD, title_size=12.0, sub_size=9.8))

    b.append(path_arrow("M 669 230 L 669 266", AMBER, "aa", width=1.8))
    b.append(card(510, 268, 316, 66, "input-required（按需暂停补问）", [
        "缺少关键参数时挂起任务，向调用方或人类补问",
        "补齐后再回到 working 继续执行，绝不瞎猜"
    ], fill=AMBER_SOFT, stroke=AMBER_BORDER, accent=AMBER, title_size=12.0, sub_size=9.8))

    b.append(footer("协议分界：MCP 靠 isError=true 支撑秒级工具自纠；A2A 靠 Task 状态机与 Artifact 支撑跨团队异步协作", W, H))
    save_svg("05b-mcp-a2a-sequence.svg", "MCP 会话握手、业务错误通道与 A2A 异步任务时序图", b, W, H)


# ---------------------------------------------------------------------------
# 10b: Memory Provenance DAG & Retraction Propagation
# ---------------------------------------------------------------------------
def d10b_provenance_dag() -> None:
    W, H = 900, 388
    b = [header("长程记忆血缘 DAG：原始事件作废后的精准降级与撤回传播", "Fig. 10b · 可审计治理核心", W)]

    # Column 1: Episodic raw events
    b.append(group_box(28, 68, 224, 256, "1. 情节层（Episodic WAL）", SLATE_SOFT, SLATE_BORDER, SUB))
    b.append(card(46, 108, 188, 84, "ep_101（已作废）", ["采集脚本存在单位错误", "触发血缘撤回指令"], tag="INVALIDATED", fill=CORAL_SOFT, stroke=CORAL_BORDER, accent=CORAL, title_size=12.8, sub_size=10.2))
    b.append(card(46, 214, 188, 84, "ep_102（仍有效）", ["独立复现实验记录", "保留完整 SHA-256"], tag="VALID", fill=EMERALD_SOFT, stroke=EMERALD_BORDER, accent=EMERALD, title_size=12.8, sub_size=10.2))

    # Column 2: Semantic memory nodes
    b.append(group_box(296, 68, 286, 256, "2. 语义层（Semantic derived_from）", BLUE_SOFT, BLUE_BORDER, BLUE))
    b.append(card(316, 108, 246, 84, "sem_01 [ep_101, ep_102]", ["仍有 ep_102 独立佐证", "→ 降级为 needs_reverification"], tag="DEGRADED", fill=AMBER_SOFT, stroke=AMBER_BORDER, accent=AMBER, title_size=12.4, sub_size=10.2))
    b.append(card(316, 214, 246, 84, "sem_02 [ep_101]", ["唯一孤证失效，有效支撑归零", "→ 直接标为 retracted 退出热检索"], tag="RETRACTED", fill=CORAL_SOFT, stroke=CORAL_BORDER, accent=CORAL, title_size=12.4, sub_size=10.2))

    # Arrows col 1 -> col 2
    b.append(path_arrow("M 234 142 L 313 142", CORAL, "ar", anim=True))
    b.append(path_arrow("M 234 166 L 313 246", CORAL, "ar", anim=True))
    b.append(path_arrow("M 234 256 L 313 166", EMERALD, "ae"))

    # Column 3: Procedural skill layer
    b.append(group_box(626, 68, 246, 256, "3. 技能层（Procedural）", CYAN_SOFT, CYAN_BORDER, CYAN))
    b.append(card(646, 118, 206, 82, "proc_01（暂停自动引用）", ["因上游 sem_01 待复核", "重算验证后再恢复 active"], tag="PAUSED", fill=AMBER_SOFT, stroke=AMBER_BORDER, accent=AMBER, title_size=12.4, sub_size=10.2))
    b.append(card(646, 220, 206, 74, "冷归档审计库", ["保留历史撤回轨迹", "不物理抹除，方便追责"], accent=SUB, title_size=12.4, sub_size=10.2))
    b.append(arrow(562, 152, 643, 152, AMBER, "aa", anim=True))
    b.append(arrow(562, 256, 643, 256, CORAL, "ar"))

    b.append(footer("血缘治理铁律：既不保留被污染的衍生摘要（防幽灵残留），也不误杀仍有独立有效证据支撑的结论", W, H))
    save_svg("10b-provenance-dag.svg", "长程记忆血缘 DAG 与异常原始记录撤回传播状态流转图", b, W, H)


def main() -> None:
    d01_open_vs_closed()
    d02_llm_context_budget()
    d02b_transformer_kv_arch()
    d02c_posttraining_pipeline()
    d03_api_json_rpc()
    d04_tool_calling_pipeline()
    d04b_aci_comparison()
    d05_mcp_a2a()
    d05b_mcp_a2a_sequence()
    d06_state_machine()
    d07_control_data_plane()
    d07b_dual_llm_camel()
    d08_context_layers()
    d09_hybrid_rag()
    d10_memory_hierarchy()
    d10b_provenance_dag()
    d11_planning_paradigms()
    d12_exploration_branching()
    d13_sync_async()
    d14_multi_agent()
    d15_eval_observability()
    d15b_bootstrap_visual()
    d16_grpo_rl()
    d17_quantum_optics_sdl()
    d18_hal_interlock()
    d18b_noise_backlash_visual()
    d19_mzi_closed_loop()
    d20_learning_roadmap()
    print("Generated 28 publication-grade SVG diagrams in {}".format(OUT))


if __name__ == "__main__":
    main()
