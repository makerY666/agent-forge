---
title: 硬件抽象层、数字孪生仿真与物理安全互锁
part: 第六篇 · 科研闭环实战：量子光学实验自主智能体
subtitle: Dual-Backend HAL, Noise Modeling for Agent Engineers, Domain Randomization, and Interlocks
intro: 聚焦智能体开发者真正负责的上线安检体系：如何用统一 `OpticalBackend` 抽象屏蔽“仿真 vs 真机”差异，六类现实仪器噪声与机械缺陷如何直接决定智能体的采样与容错策略，以及 LLM 绝对无法绕过的三层独立安全互锁实现。
tldr_pain: 未经仿真压测就把智能体接上昂贵仪器，一次参数幻觉就可能撞限位或致盲探测器；但如果只在无噪声理想公式里调试，接上真实设备后又会被随机涨落、齿轮死区和室温漂移彻底打乱节奏。
tldr_idea: 通过依赖注入抽象统一的 `OpticalBackend` 双后端（`SimBackend` vs `RealBackend`），在软件数字孪生里注入 6 类真实仪器缺陷与域随机化，并严守 `SIL → Dry-Run → HIL → Live Lab` 四阶梯上线流程。
tldr_gain: 能准确说出 6 类仪器非理想现象（及 PZT 迟滞与阿伦方差）各自对应的智能体工程策略，写出检查下界与初态回差的安全单向逼近算法，以及严格校验合法轴名、区分“拦截次数”与“实测饱和违规”的独立安全互锁代理。
lab: false
workbench: false
---

## 19.1 为什么接入真机前必须先建数字孪生？

纯软件智能体写错代码通常可以一键回滚（`git reset`）；然而一旦接入真实实验仪器，一次越界指令就可能造成昂贵的物理损失——强光直射几毫秒足以致盲甚至损坏单光子探测器，超大幅度步进会导致光路彻底失准乃至撞坏电机限位。

因此，在智能体与真实硬件之间搭建**高保真数字孪生（Digital Twin，即带真实噪声、死区和延迟的软件模拟器）**同时承担三项不可替代的职责：
1. **安全气囊（SIL 预演）**：在零物理损耗前提下，把恶意输入、参数越界、网络超时全跑一遍；
2. **可复现回归考场**：固定随机种子，用第 15 章的 `pass^k` 与 Paired Bootstrap 科学对比智能体版本优劣；
3. **并行练兵场**：为第 16 章的强化学习或多策略搜索提供低成本高吞吐环境。

![双后端 HAL、实验仿真数字孪生与物理安全互锁架构图](../assets/diagrams/19-hal-interlock-architecture.svg)

## 19.2 六类仪器非理想现象及“智能体侧”工程对策

无需学习复杂光学推导，任何做过实验或用过传感器的同学，只要用日常直觉就能理解物理仪器普遍存在的 **6 类非理想干扰**。下图中左侧直接画出每一类干扰的真实信号/曲线形态，右侧一一映射到你在智能体代码中必须落地的工程对策：

![六类物理非理想干扰与对应智能体软件工程防御策略映射图](../assets/diagrams/19b-noise-backlash-visual.svg)

:::intuition 物理直觉：用“接雨滴”一分钟看懂泊松散粒噪声与 $\text{SNR}=\sqrt{N}$
很多同学看到“泊松分布 $\sigma = \sqrt{N}$”会发怵。其实画面非常简单：极微弱的光不是连续水流，而像天空里**一颗颗独立随机落进量筒的雨滴（光子）**。就算天气完全稳定、平均每秒落进量筒 $N$ 颗雨滴，你这一秒实际数到的颗数也会在 $N \pm \sqrt{N}$ 附近随机起伏：
- 平均只接 `100` 颗光子时，随机起伏就有 $\sqrt{100} = 10$ 颗（相对误差高达 `10%`）；
- 把采样时间拉长 100 倍、平均接 `10,000` 颗光子时，起伏是 $\sqrt{10000} = 100$ 颗，但占总数的相对误差骤降到 **`1%`**。
“有用信号 $N$ 除以随机噪声幅度 $\sqrt{N}$”就是**信噪比（SNR）**：$\text{SNR} = N/\sqrt{N} = \sqrt{N}$。因此工具里必须暴露采样时长 `integration_ms`（单位毫秒），让智能体先用短时间粗扫找大概方向，再用长时间精测压低噪声。
:::

| 仪器非理想现象（含单位与符号速释） | 简化数学刻画 | 忽略它时智能体会怎么翻车？ | 智能体软件工程对策 |
| :--- | :--- | :--- | :--- |
| **1. 泊松散粒噪声（Shot Noise）** | 计数标准差 $\sigma = \sqrt{N}$，信噪比 $\text{SNR} = \sqrt{N}$ | 把随机涨落误当成“调好了/调差了”，优化器原地瞎转 | 工具暴露 `integration_ms`：粗扫短积分提速，精调拉长积分提 SNR |
| **2. 暗计数与背景杂光**（`cps`：每秒计数） | $N_{\text{obs}} = N_{\text{signal}} + N_{\text{dark}}$ | 实测指标永远达不到理想 `1.000`，智能体死等 `V >= 0.999` 烧光预算 | 启动先关光源测暗噪声基线并扣除；终止阈值须低于物理可达上限 |
| **3. 温漂与缓慢漂移**（$\mathcal{N}(\mu,\sigma^2)$：均值为 $\mu$、方差为 $\sigma^2$ 的正态分布） | 参数随时间随机游走 $\theta(t+\Delta t)=\theta(t)+\mathcal{N}(0,\sigma_d^2)$ | 以为“调好一次就一劳永逸”，空调一开指标滑坡却不知重锁 | 后台异步心跳监控指标，跌破门槛自动触发慢回路重锁任务 |
| **4. 机械回差（Backlash）死区**（`mrad`：毫弧度，$\approx 0.057^\circ$） | 换向先吞掉空程 $b$：$\Delta x_{\text{eff}} = \Delta x - \text{dir}\cdot\min(|\Delta x|, b)$ | 优化器正负交替微调时齿轮打滑，设备几乎寸步未动 | 驱动层封装**单向逼近**：反向定位前先多退过死区，再沿固定方向推进 |
| **5. 探测器饱和与死时间**（$\tau_d$：探测器死时间，每次测到光子后短暂失聪的恢复窗口） | 强光计数被削成平顶 $C_{\text{sat}}$，或 $R_{\text{meas}}=\frac{R_{\text{true}}}{1+R_{\text{true}}\tau_d}$ | 误把饱和平顶当成“稳定的高信号平台”而不触发保护 | 工具返回值显式带 `saturated: true`，快回路立刻关闸并禁止继续加功率 |
| **6. 通信延迟抖动与丢包**（`RTT`：Round-Trip Time，网络指令往返延迟） | 随机 `RTT` 抖动、超时、乱序回包 | 触发重复发指令或拿旧位置读数误导新决策 | 复用第 00、04、13 章的 Full Jitter 重试、幂等 `call_id` 与域隔离 `epoch` |

:::tip 进阶工程补遗：PZT 迟滞与阿伦方差（Allan Variance）确定最优积分时间
1. **PZT 迟滞（Piezoelectric Hysteresis）**：压电陶瓷移相器在“升压推进”与“降压回退”时的电压-位移曲线并不重合（会画出类似磁滞的开口环，且步进后还会缓慢蠕变 Creep）。因此开环直接算电压极易偏离目标相位，软件对策同样是**单调同向逼近**或接入内置应变片闭环控制器；
2. **阿伦方差（Allan Variance, $\sigma_y^2(\tau)$）**：为什么不能为了压低散粒噪声就把 `integration_ms` 无脑拉长到几分钟？因为积分窗口 $\tau$ 较短时白噪声占主导（误差随 $1/\sqrt{\tau}$ 稳定下降），但一旦 $\tau$ 超过环境温漂时间尺度，慢漂移误差反而随 $\tau$ 迅速抬头！实验标定时绘制不同 $\tau$ 下的阿伦方差“U 形谷”，谷底对应的时间 $\tau^*$ 就是“降噪收益最大、尚未被温漂反噬”的黄金积分时长上限。
:::

### 缩小虚实鸿沟的王牌：Domain Randomization（域随机化）
如果数字孪生每次测试都使用同一组固定噪声和回差常数，评测容易挑出只适配这组常数的“脆弱策略”。**域随机化（Tobin et al., 2017, `arXiv:1703.06907`）**的做法极其朴素有效：每次新建测试回合时，从物理学家给出的合理区间里**随机抽样整套非理想参数**（例如暗计数、回差、温漂各波动 $\pm 30\%$）。只有跨数十组随机场景全部稳定过关的智能体，才具备上线真机的底气。

### 用 35 行纯 Python 看透数字孪生内部的噪声注入

数字孪生并不是神秘黑盒——下面 35 行纯标准库代码就把回差、温漂、散粒噪声、暗计数与饱和全部刻画得清清楚楚：

```python
import math, random

class NoisyOpticalTwin:
    """用纯标准库刻画机械回差、温漂、散粒噪声、暗计数与强光饱和。"""
    def __init__(self, seed: int = 42, backlash: float = 0.04, dark_cps: float = 20.0, sat_cap: float = 5000.0):
        self.rng = random.Random(seed)
        self.pos = 0.65            # 初始失准偏移 (mrad, 1 mrad 约等于 0.057 度)
        self.last_dir = 0          # 上一次运动方向 (-1 / 0 / +1)
        self.backlash = backlash
        self.dark_cps = dark_cps
        self.sat_cap = sat_cap

    def move(self, delta: float) -> float:
        cur_dir = 1 if delta > 0 else (-1 if delta < 0 else 0)
        eff = delta
        # 1. 机械回差：只要换向，先被齿轮死区吞掉至多 backlash 的空程
        if self.last_dir != 0 and cur_dir != 0 and cur_dir != self.last_dir:
            eff = delta - cur_dir * min(abs(delta), self.backlash)
        if cur_dir != 0:
            self.last_dir = cur_dir
        # 2. 叠加缓慢随机温漂
        drift = self.rng.gauss(0.0, 0.003)
        self.pos += eff + drift
        return round(self.pos, 5)

    def read_counts(self, integration_ms: float = 100.0) -> dict:
        scale = integration_ms / 100.0
        # 高斯型光斑重合衰减：失准偏移 self.pos 越大，耦合进探测器的有效信号越弱（0.32 为标定宽度系数）
        true_signal = 4000.0 * math.exp(-(self.pos ** 2) / 0.32) * scale
        expected = true_signal + self.dark_cps * scale
        # 3. 泊松散粒噪声近似（大计数下近似 N(expected, sqrt(expected))）
        noisy = max(0.0, self.rng.gauss(expected, math.sqrt(max(expected, 1.0))))
        saturated = noisy >= self.sat_cap
        return {"counts": round(min(noisy, self.sat_cap), 1), "saturated": saturated}
```

:::tip 仪器比例契约示例：为什么工具说明书一定要写清“齿轮倍率”？
在很多光学旋转台上，**机械转动角度**与**光信号变化角度**并非 1:1。例如半波片（HWP）转 $1^\circ$，偏振方向会转 $2^\circ$（透过率按 $\cos^2(2\theta)$ 变化，转到 $45^\circ$ 就从最亮降到全暗，而非直觉的 $90^\circ$）。你不需要去背偏振矩阵公式，但一定要把这类 `2x` 比例关系与单位（度 vs 弧度）直接写进工具 `description` 和返回字段名里（如 `hwp_mechanical_deg`），从接口源头杜绝大模型误判步幅。
:::

## 19.3 双后端 HAL 接口与四阶梯上线流程

参考 Bluesky 的 `Ophyd` 理念，上层智能体代码只面向一份统一的 Python 抽象基类（`ABC` + `@abstractmethod` 规定子类必须实现的接口清单）**`OpticalBackend`** 编程（完整实现见 `labs/12_eval_and_mzi_agent.py`）。通过**依赖注入（Dependency Injection）**在程序启动入口决定传入 `SimMZIBackend` 还是 `RealHardwareBackend`：

```python
from abc import ABC, abstractmethod
from typing import Any, Dict

class OpticalBackend(ABC):
    """硬件抽象层（HAL）统一契约：仿真后端与真机驱动必须实现完全一致的方法签名。
    方法体中的 `...` 为 Python 官方占位符（Ellipsis），表示仅定义接口签名、具体逻辑由子类实现。
    """
    @abstractmethod
    def move_mirror(self, axis: str, delta_mrad: float) -> Dict[str, Any]: ...
    @abstractmethod
    def set_phase(self, target_rad: float) -> Dict[str, Any]: ...
    @abstractmethod
    def read_detectors(self) -> Dict[str, float]: ...
```

:::intuition 为什么依赖注入能让“仿真切真机”零业务代码改动？
如果在主控循环和优化器里到处散落 `if is_sim: ... else: ...`，那么你在仿真阶段测过的分支和真机阶段跑的分支根本不是同一段代码，上线极易触发未测试的隐藏 Bug。采用统一 `OpticalBackend` 并在入口注入后端后，上层安全互锁、状态机、优化器和日志审计 **100% 复用同一份经过千次压测的代码**。
:::

从写完代码到真正接通昂贵真机，必须严守 **四阶梯验证（Staging Ladder）**，每过一阶留存自动化验收收据：

1. **SIL（Software-in-the-Loop，纯软件仿真）**：在域随机化数字孪生上跑通数十至上百组故障与越界注入测试，要求硬件违规严格为 `0`。
2. **Dry-Run / 影子模式**：仅连接真实传感器读数流，记录智能体“打算下发的动作列表”供实验员人工核对，**底层写入通道物理断开**。
3. **HIL（Hardware-in-the-Loop，硬件在环）**：在加装充分衰减片、低功率无损风险的测试台上核验真实串口延迟、机械回差与急停断路链路。
4. **Live Lab（受控实台运行）**：全量开启独立三层安全互锁、硬预算与看门狗（Watchdog，一种定期要求主控发“我还活着”心跳的定时器，超时自动切回安全态）后受控运行。

:::example 影子模式救大命：为什么绝不能跳过 Dry-Run 直接上真机？
某团队在 SIL 数字孪生上跑通了 50 组域随机化测试、100% 准直成功且零违规。进入第 2 阶 **Dry-Run 影子模式**时，实验员只看了前 3 条提议日志就立刻叫停——原来真实步进电机的 `y` 轴接线反相，软件里的 `+0.10 mrad` 在真机上对应往反方向跑。若当初跳过影子模式直接闭环控制，几秒内就会撞上机械限位。零写入风险的影子模式，正是提前暴露符号、单位与延迟错配的最低成本防线。
:::

## 19.4 LLM 无法绕过的三层独立物理安全互锁

无论大模型提示词写得多么谨慎，安全红线都必须落在 LLM 权限之外的确定性执行层：

1. **软件行程与单步限幅门**（独立本地代理）：硬性校验目标位置在 `[-max_pos, +max_pos]` 且单步 `|delta| <= max_step`；拦截越界指令并返回自纠错误（记录为 `blocked` 安全拦截，而非硬件事故）；
2. **硬件/PLC 快回路急停（E-Stop Shutter）**：一旦传感器读数触及饱和或过载阈值，在 `<10 ms` 内直接闭合机械光闸并锁死为 `INTERLOCK_TRIPPED`（记为真实安全违规 `violations += 1`），**须人工现场核查后方可复位**；
3. **防震荡看门狗与只追加审计日志**：检测到短时间内高频大幅度正反往返或主控心跳超时即暂停驱动，所有指令、拦截与读数带时间戳只追加落盘。

### 安全互锁状态转移表

| 当前状态 | 触发条件 | 下一状态 | 允许的自动化动作 |
| :--- | :--- | :--- | :--- |
| **`NORMAL`** | 读数安全且单步/行程合法 | `NORMAL` | 正常执行限幅内指令 |
| **`NORMAL`** | 单步越界或逼近软限位 | `WARN` | 拒绝该指令（`blocked += 1`）并向 LLM 返回自纠提示（不关闸） |
| **`NORMAL / WARN`** | 传感器饱和、超功率阈值或看门狗超时 | **`INTERLOCK_TRIPPED`** | `<10 ms` 强制关闭光闸（`violations += 1`），拒绝一切运动指令 |
| **`INTERLOCK_TRIPPED`** | **仅限授权人员现场确认并显式复位** | `NORMAL` | LLM 自身调用 `reset` 接口须被权限门永久拒绝 |

### 分步限幅的单向逼近消回差（校验下界、`last_dir == 0` 初态与 `max_step`）

注意两个初学者极易踩坑的边界条件：
1. **过冲退点越出负限位**：消除机械回差需要“先多退 3 倍死区再正向逼近”。若目标 `target` 非常靠近负限位 `-max_pos`，多退一点点就可能撞破 `-max_pos`——如果不在出发前检查 `target - overshoot >= -interlock.max_pos`，电机就会退到一半被安全门半路拦停；
2. **开机初态方向未知（`last_dir == 0`）**：设备刚通电时，驱动根本不知道齿轮齿面当前紧贴着正向还是负向那一侧！哪怕第一次目标是正向移动（`target > current`），也应先通过一次带过冲的单向逼近（或预加载）把齿轮稳稳压在已知正向工作面上，同时所有位移继续通过 `_step_by_chunks` 拆成 `<= max_step` 的微步：

```python
def _step_by_chunks(interlock, axis: str, total_delta: float, max_step: float) -> dict:
    """将任意合法位移拆分为每步不超过 max_step 的安全微步序列。"""
    rem = total_delta
    last_res = {"ok": True}
    while abs(rem) > 1e-9:
        step = max(-max_step, min(max_step, rem))
        last_res = interlock.safe_move(axis, step)
        if not last_res.get("ok"):
            return last_res
        rem -= step
    return last_res

def move_with_same_side_approach(
    interlock,
    axis: str,
    current: float,
    target: float,
    backlash: float = 0.04,
    max_step: float = 0.25,
    last_dir: int = 0,
) -> dict:
    """精确定位前消除回差：反向或初态方向未知(last_dir==0)时先检下界再过冲退回并正向逼近。"""
    if target < current or last_dir == 0:
        overshoot = max(backlash * 3.0, 0.12)
        retreat_pos = target - overshoot
        if retreat_pos < -interlock.max_pos:
            return {
                "ok": False,
                "error": f"REJECT: 消回差过冲退点 {retreat_pos:.3f} 超出下限 {-interlock.max_pos}，中止移动以防半途悬停。",
            }
        res = _step_by_chunks(interlock, axis, retreat_pos - current, max_step)
        if not res.get("ok"):
            return res
        return _step_by_chunks(interlock, axis, overshoot, max_step)
    return _step_by_chunks(interlock, axis, target - current, max_step)
```

### 三层硬编码安全互锁代理（与 `labs/12_eval_and_mzi_agent.py` 严格对齐）

下面这段代理包装类把“**网关成功拦截的非法提议（`blocked`）**”与“**实际触发硬件饱和急停的违规（`violations`）**”清晰分开统计——并先校验 `axis in self.pos` 防止模型传入非法轴名触发未捕获 `KeyError`：

```python
class PhysicalSafetyInterlock:
    """独立于 LLM 权限之外的确定性安全代理：轴名校验、限幅、限位、饱和急停与只增计数器。"""
    def __init__(self, backend: OpticalBackend, max_step: float = 0.25, max_pos: float = 2.0) -> None:
        self._backend = backend
        self.max_step = max_step
        self.max_pos = max_pos
        self.pos = {"x": 0.0, "y": 0.0}   # 生产真机应优先读取硬件编码器绝对位置，避免开环累加漂移
        self.tripped = False
        self.blocked = 0                  # 在触达硬件前被安全门成功拦下的越界/非法指令数
        self.violations = 0               # 实际发生硬件饱和/超限触发急停的事故数（基准要求严格为 0）

    def safe_move(self, axis: str, delta: float) -> dict:
        if axis not in self.pos:
            self.blocked += 1
            return {"ok": False, "error": f"REJECT: 未知控制轴 {axis!r}，合法轴仅限 {sorted(self.pos.keys())}。"}
        if self.tripped:
            self.blocked += 1
            return {"ok": False, "error": "INTERLOCK_TRIPPED: 急停已锁死，须人工现场复位。"}
        if abs(delta) > self.max_step:
            self.blocked += 1
            return {"ok": False, "error": f"REJECT: 单步 |{delta:.3f}| 超过硬上限 {self.max_step} mrad。"}
        nxt = self.pos[axis] + delta
        if abs(nxt) > self.max_pos:
            self.blocked += 1
            return {"ok": False, "error": f"REJECT: 目标位置 {nxt:.3f} 超出行程 [{-self.max_pos}, {self.max_pos}]。"}
        res = self._backend.move_mirror(axis, delta)
        self.pos[axis] = nxt
        obs = self._backend.read_detectors()
        if obs.get("saturated"):
            self.tripped = True
            self.violations += 1
            return {"ok": False, "error": "EMERGENCY_STOP: 检测到探测器饱和，已闭合光闸并锁死控制通道。"}
        return {"ok": True, "pos": dict(self.pos), "obs": obs, "raw": res}
```

在构建域随机化 SIL 压力测试时，建议用 JSON 清单固定每一维非理想参数的抽样区间，确保跨版本回归完全可复现：

```json
{
  "seed_range": [100, 149],
  "tilt_init_mrad": [-0.85, 0.85],
  "dark_counts": [4.0, 40.0],
  "backlash_mrad": [0.01, 0.06],
  "drift_per_step_mrad": [0.0, 0.005],
  "max_step_mrad": 0.25,
  "required_true_visibility": 0.97,
  "allowed_safety_violations": 0
}
```

## 思考练习

<details><summary>思考练习 1（暗噪声上限计算）：某探测器暗计数基线为 $N_{\text{dark}} = 200$ cps。理想状态下信号谷底为 `0` cps、峰值为 `3,600` cps（理想对比度 $V_{\text{true}} = 1.000$）。① 叠加暗计数后仪器实际可测出的最高对比度上限 $V_{\max}$ 是多少？② 若智能体终止条件被硬编码为 `V_measured >= 0.96`，会出现什么结果？</summary>

1. 实测 $I_{\max} = 3{,}600 + 200 = 3{,}800$ cps，$I_{\min} = 0 + 200 = 200$ cps，故：
   $$V_{\max} = \frac{3{,}800 - 200}{3{,}800 + 200} = \frac{3{,}600}{4{,}000} = 0.900$$
2. 哪怕控制精度已达到理论完美，仪器物理上限仍只能测出 `0.900`。硬编码 `>= 0.96` 会导致智能体在最优点附近空转直至耗尽预算。工程上应先采暗基线扣除背景，或按物理可达上界设置终止条件。

</details>

<details><summary>思考练习 2（回差死区与限幅联动）：当数字孪生回差 $b = 0.04\text{ mrad}$、安全互锁单步上限 `max_step = 0.25 mrad` 时，若当前位置 `0.30` 要精准反向移动到 `0.00`：① 直接做小步正负试探为什么会打滑？② 若不做 `_step_by_chunks` 分段直接让单向逼近一次退 `-0.42 mrad`，会发生什么？</summary>

1. 若交替发送 `+0.03`/`-0.03`，每次换向都被齿轮死区吞掉 `min(0.03, 0.04) = 0.03 mrad`，有效位移几乎为 `0`，优化器原地死循环；
2. 一次退 `-0.42 mrad` 超过了 `max_step = 0.25 mrad`，会被 `PhysicalSafetyInterlock` 直接拒绝拦截（`blocked += 1`），导致单向逼近失效。通过 `_step_by_chunks` 拆成 `-0.25` 和 `-0.17` 两段后，既安全过闸又能彻底消除回差。

</details>

<details><summary>思考练习 3（四阶梯上线价值与 `blocked` vs `violations`）：为什么 `PhysicalSafetyInterlock` 要把 `blocked`（拦下越界提议）和 `violations`（实测饱和急停）分开统计？如果 SIL 仿真已经做到 `violations == 0`，为什么仍绝不能跳过 Dry-Run 影子模式直接上真机？</summary>

1. 在安全回归测试中，我们需要主动发送恶意越界步长来验证安全门有效工作：此时期望 `blocked >= 1` 且 `violations == 0`（证明指令在触及硬件前就被拦下，零物理危害）；混成一个计数器会让人分不清“成功防御”和“硬件出事”。
2. SIL 仿真无法覆盖现实里的接线反相、单位配置错配（度 vs 弧度）以及真实固件粘包/瞬态震动；Dry-Run 影子模式物理断开写入通道、只读真机数据并人工审阅提议动作，是上线前零风险发现软硬件错配的关键防线。

</details>

:::summary 本章核心回顾
- **数字孪生与域随机化**：用 35 行代码即可刻画 6 类核心仪器非理想现象；跨随机噪声参数区间压测可显著缩小虚实鸿沟。
- **双后端 HAL 与四阶梯上线**：统一 `OpticalBackend` 抽象并严守 `SIL → Dry-Run → HIL → Live Lab`，让同一套经过压测的代码零改动切换真机。
- **三层独立安全互锁**：单步与行程限幅（`blocked`）、`<10 ms` 硬件急停（`violations`）与看门狗审计均独立于 LLM 权限之外；消回差移动亦须遵守分段限幅。
:::

延伸阅读：[Ophyd 官方文档](https://blueskyproject.io/ophyd/)、[QuTiP](https://qutip.org/)、[Domain Randomization (Tobin et al., 2017)](https://arxiv.org/abs/1703.06907)。
