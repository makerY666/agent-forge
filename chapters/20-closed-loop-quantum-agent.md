---
title: 量子光学闭环实战：计算卸载、优化器封装与 MZI 自主准直
part: 第六篇 · 科研闭环实战：量子光学实验自主智能体
subtitle: Compute-Offload Pipelines, Bayesian Optimization Tools, and End-to-End MZI Agent
intro: 全书架构集大成收官。不堆砌复杂物理推导，直接从“3 输入 / 2 输出”的黑盒信号模型理解马赫-曾德尔干涉仪（MZI）控制任务，掌握将连续优化器（贝叶斯优化 GP+UCB / 边界搜索）封装为智能体工具、5,000 点带噪实验数据计算卸载管线（约 1,200× 数据压缩），并在交互模拟器与 `stage-12` 双轨实验台完成端到端闭环实战。
tldr_pain: 实验仪器持续产出成千上万个原始采样点，直接塞进大模型上下文必然爆窗且算术出错；多维连续微调如果让大模型靠自然语言一轮轮猜浮点数，不仅慢而且极易被噪声带偏。
tldr_idea: **数据流**走“只读落盘 + SHA-256 → 沙箱向量化计算卸载 → 百字节 JSON 摘要与残差图双回传”；**控制流**由 LLM 编排封装好的连续优化工具与独立安全互锁，各司其职。
tldr_gain: 理解 MZI 互补端口差分消噪原理，掌握局域残差 MAD 去尖峰与完整可运行的闭式正弦拟合（实测压缩比约 1,200×），并在浏览器模拟器与 `stage-12`（含 `pytest` + OpenTelemetry 主流生态对照）完成 5 场景零违规闭环。
lab: true
workbench: true
---

## 20.1 零光学基础看懂 MZI 控制问题（3 输入 / 2 输出信号模型）

完全不必担心没学过波动光学。站在智能体工程师视角，**马赫-曾德尔干涉仪（MZI，Mach-Zehnder Interferometer）** 就是一个极其干净的 **3 输入、2 输出** 连续控制黑盒：

- **输入（3 个受控浮点参数）**：两个反射镜倾角 $(\Delta\theta_x, \Delta\theta_y)$（决定两束光重合得有多准，重合越好，信号对比度 $V$ 越高）以及一个移相器相位 $\Delta\phi'$（决定能量在两个出口之间如何分配）。
- **输出（2 个互补带噪传感器读数）**：端口 1 光强 $I_1$ 与端口 2 光强 $I_2$，两者总和近似守恒 $I_1 + I_2 \approx I_{\text{in}}$。
- **核心任务目标**：在严守安全互锁限幅的前提下，通过最少步数把**对比度（Visibility）** $V = \frac{I_{\max} - I_{\min}}{I_{\max} + I_{\min}}$ 推升并稳定到目标阈值（如 `>= 0.97`）。

:::intuition 一分钟生活直觉：用“两条水波汇合”看懂 MZI 与对比度 $V$
1. 一束光进入入口分束镜 `BS1` 后，被等分成上、下两路完全相同的水波，各自走完一段路后再在出口 `BS2` 汇合；
2. 移相器 `PZT` 用来微调其中一路的波峰位置（相对相位 $\Delta\phi'$）：当波峰撞波峰时，能量全部汇入亮出口 $D_1$（$I_1$ 最高、$I_2$ 最低）；当波峰撞波谷互相抵消时，能量就全部转去出口 $D_2$；
3. 如果反射镜 `M1` 歪了（$\Delta\theta_x, \Delta\theta_y \neq 0$），两束光在出口“擦肩而过”、重叠不完全，波峰波谷抵消不干净，对比度 $V$ 就会迅速下跌；只要把 $(\Delta\theta_x, \Delta\theta_y)$ 调回 `(0, 0)`，两条光完美重合，对比度 $V$ 就会回升逼近 `1.0`。
:::

在软件标定约定下（令 $\Delta\phi' = 0$ 对应端口 $D_1$ 最亮），输入与输出的数学关系极其简洁：

$$I_1(\Delta\phi') = \frac{I_{\text{in}}}{2}\bigl(1 + V\cos\Delta\phi'\bigr), \qquad I_2(\Delta\phi') = \frac{I_{\text{in}}}{2}\bigl(1 - V\cos\Delta\phi'\bigr)$$

$$V(\Delta\theta_x, \Delta\theta_y) = V_0 \exp\!\left(-\frac{\Delta\theta_x^2 + \Delta\theta_y^2}{2\sigma_\theta^2}\right)$$

> **工程小贴士（平衡差分消噪）**：因为 $I_1$ 和 $I_2$ 共享同一个激光源 $I_{\text{in}}(t)$，如果激光器功率本身在抖动，单看 $I_1$ 会把光源抖动误认成光路失准；而只要计算归一化差分 $S = \frac{I_1 - I_2}{I_1 + I_2} = V\cos\Delta\phi'$，分子分母里的共模功率项 $I_{\text{in}}(t)$ 便立刻消掉（详见思考练习 1）。

![MZI 物理光路、海量实验数据计算卸载管线与自主准直闭环图](../assets/diagrams/20-mzi-closed-loop-agent.svg)

## 20.2 把连续优化器封装为工具（贝叶斯优化 GP+UCB）

假设一套实验台有 $d = 6$ 个连续调节旋钮。每个维度即便只粗略扫 10 个点，网格穷举也需要测量 $10^6 = 1{,}000{,}000$ 次——按每次 0.5 秒算要整整 5.8 天。更关键的是，**不要让大模型通过对话一轮轮盲猜浮点数**（延迟高、样本效率低、噪声下极易反复横跳）。

正确分工是：**把高效的连续优化算法封装为受安全互锁保护的工具，由 LLM 负责判断何时启动、设定搜索边界与探索权重、读懂拟合诊断摘要并在卡住时切换策略。** 工业界最常用的黑盒连续优化器之一就是 **贝叶斯优化（Bayesian Optimization, BO）**（生产中常用 `BoTorch` 或 `Optuna` 实现）。

:::intuition 直观理解高斯过程（GP）：会自己画“把握阴影带”的智能拟合曲线
普通曲线拟合只画一条细线，不告诉你哪里靠谱、哪里纯属瞎猜。**高斯过程（Gaussian Process, GP）** 就像一根被已知实测钉子按住的弹性橡皮筋：
- 在**已经测过**的参数点附近，橡皮筋被钉子牢牢按住，不仅给出均值预测 $\mu(x)$，上下波动的不确定度阴影带 **$\sigma(x)$ 也极窄**；
- 在**从未测过**的大片空白区域，橡皮筋可以上下鼓包，阴影带 **$\sigma(x)$ 明显变宽**，诚实地提醒算法：“这里我心里没底，可能藏着更高的山峰”。
:::

贝叶斯优化正是靠“代理模型 + 采集函数”两步循环实现极少次采样找峰：
1. **代理模型（高斯过程 GP）**：根据历史观测点，同时估计任意候选点 $x$ 的期望收益 $\mu(x)$ 与不确定度 $\sigma(x)$；
2. **采集函数（UCB，Upper Confidence Bound）**——与第 11 章树搜索 UCT 同源：
   $$\alpha_{\text{UCB}}(x) = \mu(x) + \kappa\,\sigma(x)$$
   每一步在虚拟代理上选出 $\alpha_{\text{UCB}}(x)$ 最大的下一个测试点，过安全互锁在仪器/数字孪生上实测一次，再更新 GP。

![贝叶斯优化高斯过程（GP）均值置信带与 UCB 采集函数寻峰原理图](../assets/diagrams/20b-bo-gp-ucb-acquisition.svg)

:::example 手算体会 $\kappa$ 如何实现“开局先探路，后期再锁峰”
假设当前代理模型对两个候选调节位置给出如下预测：
- **位置 A（已测高分点附近）**：$\mu(A) = 0.86$，$\sigma(A) = 0.02$；
- **位置 B（大片未测空白区）**：$\mu(B) = 0.72$，$\sigma(B) = 0.15$。

对比开局粗扫（设高探索权重 `kappa = 2.5`）与后期精调（收紧至 `kappa = 0.5`）：
- **开局粗扫（`kappa = 2.5`）**：$\alpha(A) = 0.86 + 0.05 = 0.91$，而 $\alpha(B) = 0.72 + 0.375 = \mathbf{1.095}$ → 优先去未知区 B 探路，避免死守局部小土坡；
- **后期精调（`kappa = 0.5`）**：$\alpha(A) = 0.86 + 0.01 = \mathbf{0.87}$，而 $\alpha(B) = 0.72 + 0.075 = 0.795$ → 收拢步幅在高峰 A 附近精细打磨。

这就是为何工具 Schema 把 `kappa` 暴露给 LLM：大模型不必手猜具体角度，只需在开局设高 `kappa`、中期看收敛摘要后再调低 `kappa` 精修。
:::

```json
{
  "name": "run_bo_alignment",
  "description": "在当前安全行程内执行有预算的连续参数优化（生产接入 BoTorch/Optuna GP+UCB），返回收敛摘要。",
  "parameters": {
    "type": "object",
    "additionalProperties": false,
    "required": ["max_evals", "kappa", "target_visibility"],
    "properties": {
      "max_evals": {"type": "integer", "minimum": 5, "maximum": 80},
      "kappa": {"type": "number", "minimum": 0.2, "maximum": 4.0},
      "target_visibility": {"type": "number", "minimum": 0.85, "maximum": 0.99}
    }
  }
}
```

> **实现与复杂度边界说明**：配套零依赖实验脚本 `labs/12_eval_and_mzi_agent.py` 为了保证在无第三方包的任意 Python 环境秒级运行，内部采用纯标准库**受限步长坐标搜索 + 相位扫描**实现同类“优化器即工具”接口；在真实生产实验台上切换 `BoTorch` / `Optuna` 的 GP+UCB 时，还须记住两条算力边界：① 精确高斯过程每次拟合需对 $N \times N$ 核矩阵求逆，计算复杂度达 **$O(N^3)$**（内存 $O(N^2)$），通常适合 $N \le 1{,}000$ 次高代价实验采样；② 传统各向同性 GP-BO 在维度超过 **$d \approx 10\text{–}20$** 后会遭遇维度灾难，高维实验装置需改用信任域 BO（如 TuRBO）或子空间降维。

## 20.3 海量科研数据计算卸载管线（四步标准蓝图）

当高速传感器、时间标签仪或相机持续产生数千点乃至 GB 级原始数据时，严禁把原始数组直接贴进 LLM 对话框，而应走标准四步计算卸载流水线：

### 阶段一：只读落盘与不可变溯源
- 表格与时间序列优先用 **Parquet**（列式压缩，配合 DuckDB / Polars 毫秒级聚合）；
- 多维扫描矩阵与图像堆用 **HDF5 / Zarr**（分块压缩，配合第 18 章的 **Bluesky Tiled** 远程切片读取）；
- 原始文件一律只读保存并计算 `raw_sha256`，禁止分析脚本原地修改原始记录。

### 阶段二：沙箱确定性计算卸载（局部 MAD 去尖峰 + 闭式正弦拟合）
1. **局部邻域残差 MAD 稳健去尖峰**：对周期波动曲线不能用全局均值/标准差过滤异常点（尖峰自身会把标准差撑大而把自己藏起来，且波峰波谷本身波动大）。改算每个点与其左右邻居的局部残差 $r_i = y_i - \text{median}(y_{i-2}, y_{i-1}, y_{i+1}, y_{i+2})$，再取绝对偏差中位数 $\text{MAD} = \text{median}(|r|)$。设 $\Phi(\cdot)$ 为标准正态分布累积分布函数，其 75% 分位数 $\Phi^{-1}(0.75) \approx 0.6745$ 意味着有一半正态样本落在 $[-0.6745\sigma, +0.6745\sigma]$ 内，因此标准差与 MAD 的严格换算常数是 $1 / \Phi^{-1}(0.75) \approx 1.4826$，故稳健噪声尺度 $\hat{\sigma} \approx 1.4826 \cdot \text{MAD}$——凡是 $|r_i| > 4.5\,\hat{\sigma}$ 的瞬态尖峰一抓一个准。
2. **闭式线性化最小二乘拟合（2 步偏导直接出唯一全局解）**：利用三角和角公式展开：
   $$I(\phi) = a + A\cos(\phi + \phi_0) = a + b\cos\phi + c\sin\phi$$
   其中 $b = A\cos\phi_0$、$c = -A\sin\phi_0$。把拟合误差平方和写为 $L(a,b,c) = \sum_{i=1}^N (a + b\cos\phi_i + c\sin\phi_i - y_i)^2$，分别令三条偏导数 $\frac{\partial L}{\partial a} = 0,\; \frac{\partial L}{\partial b} = 0,\; \frac{\partial L}{\partial c} = 0$，立即得到关于未知数 $(a, b, c)$ 的 $3\times 3$ 线性正规方程组：
   $$\begin{bmatrix} N & \sum\cos\phi_i & \sum\sin\phi_i \\ \sum\cos\phi_i & \sum\cos^2\phi_i & \sum\cos\phi_i\sin\phi_i \\ \sum\sin\phi_i & \sum\cos\phi_i\sin\phi_i & \sum\sin^2\phi_i \end{bmatrix}\begin{bmatrix} a \\ b \\ c \end{bmatrix} = \begin{bmatrix} \sum y_i \\ \sum y_i\cos\phi_i \\ \sum y_i\sin\phi_i \end{bmatrix}$$
   解出 $(\hat{a}, \hat{b}, \hat{c})$ 后即可反解真实光学对比度与初相（**务必先从直流偏置 $\hat{a}$ 中扣除第 19 章测得的暗计数基线 $N_{\text{dark}}$**，否则暗底噪会虚增分母 $\hat{a}$、系统性低估真实对比度）：
   $$\hat{V} = \frac{\sqrt{\hat{b}^2 + \hat{c}^2}}{\hat{a} - N_{\text{dark}}}, \qquad \hat{\phi}_0 = \operatorname{atan2}(-\hat{c}, \hat{b})$$
   之所以必须用二元函数 `atan2(-c, b)` 而不是普通的 `atan(-c / b)`，是因为 $b = A\cos\phi_0,\; -c = A\sin\phi_0$：普通 `atan` 在 $b = 0$ 时会触发除零报错且无法区分第 II/IV 或 I/III 象限（值域仅 $(-\pi/2, \pi/2)$），而 `atan2(-c, b)` 能结合两者正负号无歧义覆盖完整四象限 $(-\pi, \pi]$。

下面这段完整可独立运行的纯 Python 代码自带 `solve_3x3` 高斯消元，零依赖即可直接复现闭式正弦拟合：

```python
import math
from typing import List

def solve_3x3(A: List[List[float]], rhs: List[float]) -> List[float]:
    """带主元选取的 3x3 线性方程组高斯消元求解器。"""
    m = [row[:] + [rhs[i]] for i, row in enumerate(A)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        div = m[col][col]
        if abs(div) < 1e-12:
            raise ValueError("矩阵奇异：采样相位点过于集中，无法唯一拟合正弦曲线。")
        m[col] = [x / div for x in m[col]]
        for r in range(3):
            if r != col:
                f = m[r][col]
                m[r] = [m[r][c] - f * m[col][c] for c in range(4)]
    return [m[i][3] for i in range(3)]

def linear_sine_fit(phis: List[float], ys: List[float], dark_baseline: float = 0.0) -> dict:
    """将 I(phi) = a + A*cos(phi + phi0) 线性化为 a + b*cos(phi) + c*sin(phi) 闭式求解。"""
    s1 = float(len(phis))
    sc = sum(math.cos(p) for p in phis)
    ss = sum(math.sin(p) for p in phis)
    scc = sum(math.cos(p) ** 2 for p in phis)
    sss = sum(math.sin(p) ** 2 for p in phis)
    scs = sum(math.cos(p) * math.sin(p) for p in phis)
    sy = sum(ys)
    syc = sum(y * math.cos(p) for p, y in zip(phis, ys))
    sys = sum(y * math.sin(p) for p, y in zip(phis, ys))
    a, b, c = solve_3x3([[s1, sc, ss], [sc, scc, scs], [ss, scs, sss]], [sy, syc, sys])
    amp = math.hypot(b, c)
    return {"visibility": round(amp / max(a - dark_baseline, 1e-9), 4), "phi0_rad": round(math.atan2(-c, b), 4)}
```

同样，任何高吞吐原始流处理（如直方图统计、相关性曲线、傅里叶频谱分析）都一律卸载给沙箱脚本，绝不把原始采样数组送入 LLM 窗口。

### 阶段三：百字节 JSON 摘要 + 残差自检双回传
只向慢回路 LLM 返回不到 `150` 字节的紧凑摘要（拟合指标、剔除尖峰数、残差自检与 `raw_sha256`）和一张轻量残差散点图 PNG。其中 **Durbin-Watson（DW）统计量** 定义为 $\text{DW} = \frac{\sum (r_i - r_{i-1})^2}{\sum r_i^2}$：
- 如果残差是真正互不相关的随机白噪声，$\mathbb{E}[(r_i - r_{i-1})^2] = \mathbb{E}[r_i^2] + \mathbb{E}[r_{i-1}^2] - 2\,\mathbb{E}[r_i r_{i-1}] = 2\sigma^2 - 0 = 2\sigma^2$，因此 **$\text{DW} \approx 2.0$**；
- 一旦曲线尾部发生探测器平顶饱和或仪器缓慢漂移，相邻残差会连续同号（$r_i \approx r_{i-1}$），分子骤降，**$\text{DW}$ 远低于 `1.5`**，脚本立刻自动触发结构异常告警：

```python
def durbin_watson_and_tail_bias(residuals: List[float]) -> dict:
    """DW 接近 2.0 提示残差近似白噪声；远低于 1.5 常提示平顶截断或未建模漂移。"""
    num = sum((residuals[i] - residuals[i - 1]) ** 2 for i in range(1, len(residuals)))
    den = sum(r * r for r in residuals) or 1e-12
    tail = residuals[int(len(residuals) * 0.85):]
    tail_bias = sum(tail) / max(1, len(tail))
    return {"durbin_watson": round(num / den, 3), "tail_bias": round(tail_bias, 5)}
```

### 阶段四：血缘入库与可复现审计
将 `raw_sha256`、分析脚本哈希与拟合结论写入第 10 章的长期记忆库，保证任意人都能用同一份原始数据与脚本一键复现实验结论。

:::example 实测数据压缩比：5,000 点噪声曲线卸载效果
在配套脚本 [labs/12_eval_and_mzi_agent.py](../labs/12_eval_and_mzi_agent.py) 中，生成 5,000 个带高斯噪声与 6 个剧烈尖峰的干涉扫描点并运行 `compute_offload_fit()`：
- 经局部残差 MAD 去尖峰 + 闭式正弦拟合后，精准剔除全部 6 个离群点，一步恢复 `visibility_fit = 0.9395`（真实值 `0.9400`）；
- 回传给 LLM 的 JSON 摘要相比原始数组体积压缩比实测达 **`1,208.6×`（约 `1,200×`）**，既省 Token 又零算术幻觉。
:::

## 20.4 压轴交互模拟器：实时 2D 干涉斑与自主闭环准直

先手动拖动倾角 $(\Delta\theta_x, \Delta\theta_y)$ 与相位 $\Delta\phi$ 观察二维 CCD 条纹和扫描曲线变化，再点击「测试安全互锁（危险大步长）」验证越界拦截，最后点击「注入温漂扰动」并启动自主闭环准直：

[[widget:mzi-align-lab]]

## 20.5 全书收官双轨实验台 `stage-12`（MZI 闭环 + `pytest` / OpenTelemetry）

下面的实验台同步自全书压轴工程 [labs/12_eval_and_mzi_agent.py](../labs/12_eval_and_mzi_agent.py)（并在「**2. 真实主流生态 (SDK)**」标签页配套提供 [labs_ecosystem/07_pytest_edd_and_otel.py](../labs_ecosystem/07_pytest_edd_and_otel.py)，展示工业级 `pytest` EDD 回归门与 OpenTelemetry 分布式 Span 追踪）。它串联了无偏 `pass@k`、Paired Bootstrap 95% CI、GRPO 零方差清零、5,000 点计算卸载、安全互锁测试与 5 组域随机化数字孪生寻优，达成全部 5 场景 `V >= 0.97` 且 `0` 硬件违规。

[[workbench:stage-12]]

## 思考练习

<details><summary>思考练习 1（差分消噪推导）：假设输入激光源存在剧烈共模功率抖动 $I_{\text{in}}(t)$，同时读取 MZI 互补两端口 $I_1(t)$ 与 $I_2(t)$。请推导归一化差分信号 $S(t) = \frac{I_1(t) - I_2(t)}{I_1(t) + I_2(t)}$ 的结果，并说明哪两类噪声仍无法被它消除。</summary>

由 $I_1(t) - I_2(t) = I_{\text{in}}(t)V\cos\Delta\phi'$ 与 $I_1(t) + I_2(t) = I_{\text{in}}(t)$ 相除，共模项 $I_{\text{in}}(t)$ 上下抵消：
$$S(t) = \frac{I_1(t) - I_2(t)}{I_1(t) + I_2(t)} = V\cos\Delta\phi'$$
平衡探测差分法能实时抑制光源自身功率波动，但**无法消除**：① 两路探测器不对称的暗计数偏置；② 两路彼此独立的泊松散粒噪声（方差相加而非抵消）；③ 相位 $\Delta\phi'$ 本身的环境温漂。

</details>

<details><summary>思考练习 2（线性化三角展开符号核对）：对比两种常见拟合展开约定：① $I(\phi) = a + A\cos(\phi + \phi_0)$ 与 ② $I(\phi) = a + A\cos(\phi - \phi_0)$，各自展开为 $a + b\cos\phi + c\sin\phi$ 时，$\hat{\phi}_0$ 的 `atan2` 表达式分别是什么？为何闭式线性拟合比直接非线性迭代更适合封装成工具？</summary>

1. 由余弦和差角公式：
   - 约定 ①：$A\cos(\phi + \phi_0) = (A\cos\phi_0)\cos\phi + (-A\sin\phi_0)\sin\phi$，即 $b = A\cos\phi_0,\; c = -A\sin\phi_0 \implies \hat{\phi}_0 = \operatorname{atan2}(-c, b)$（与 `labs/12_eval_and_mzi_agent.py` 一致）；
   - 约定 ②：$A\cos(\phi - \phi_0) = (A\cos\phi_0)\cos\phi + (A\sin\phi_0)\sin\phi$，即 $b = A\cos\phi_0,\; c = A\sin\phi_0 \implies \hat{\phi}_0 = \operatorname{atan2}(c, b)$。
2. 闭式线性拟合属于严格凸二次最小二乘问题，拥有唯一全局最优解，**无需敏感初值、不会发散且耗时微秒级**；非线性迭代在初始相位差超过 $\pi/2$ 时容易陷入局部极小值或负振幅简并解。

</details>

<details><summary>思考练习 3（残差自检与多模态互补）：在分析 5,000 点扫描曲线时，若执行器在行程末端最后 15% 撞上限位发生“平顶截断”，线性拟合给出的 $R^2$ 仍可能高达 `0.98`。请设计两道互补自动告警防线。</summary>

1. **数值残差自检**：计算 Durbin-Watson 统计量与末端 15% 残差均值偏移——正常白噪声残差满足 `DW ≈ 2.0` 且末端均值接近 `0`，一旦末端发生平顶截断，相邻残差连续同号导致 `DW << 1.5` 且 `tail_bias` 显著偏离零线，脚本自动置位告警。
2. **轻量残差诊断图多模态复查**：将残差散点图输出为小体积 PNG 交由多模态模型抽检，平顶截断会在图尾形成醒目的斜线特征，弥补单一汇总标量的盲区。

</details>

:::summary 本章核心回顾
- **MZI 信号接口**：3 个受控连续参数 + 2 路互补输出；平衡差分 $S=(I_1-I_2)/(I_1+I_2)$ 可实时抵消光源共模抖动。
- **优化器工具化**：连续多维寻优交由受控 BO（GP+UCB，如 `BoTorch`/`Optuna`）或本地边界搜索工具完成，LLM 负责配置探索策略与异常决策。
- **计算卸载管线**：Parquet/HDF5/Zarr/Tiled 只读落盘 + `raw_sha256` → 局部残差 MAD 去尖峰 + 闭式正弦拟合（实测压缩约 `1,200×`）→ 百字节 JSON 摘要 + DW 残差自检与诊断图双回传。
- **双轨收官验证**：`stage-12` 同时提供零依赖内核实现与 `pytest` + OpenTelemetry 生产生态范例。
:::

延伸阅读：[Bluesky Tiled 文档](https://blueskyproject.io/tiled/)、[Zarr 科学数组格式](https://zarr.dev/)、[BoTorch 贝叶斯优化库](https://botorch.org/)、[ScienceAgentBench (ICLR 2025)](https://arxiv.org/abs/2410.05080)。
