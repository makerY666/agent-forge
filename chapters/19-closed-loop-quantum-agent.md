---
title: 量子光学闭环实战：计算卸载、优化器封装与 MZI 自主准直
part: 第六篇 · 科研实战：量子光学实验自主智能体
subtitle: Compute-Offload Pipelines, Bayesian Optimization Tools, and End-to-End MZI Agent
intro: 全书架构集大成收官。从零基础信号视角理解马赫-曾德尔干涉仪（MZI）控制问题（附符号严格修正的波振幅参考推导），掌握将贝叶斯优化（GP+UCB）封装为智能体工具、海量实验数据计算卸载管线（含符号一致的闭式正弦拟合）以及 `stage-12` 真实 API 闭环实战。
tldr_pain: 实验系统持续产出海量原始曲线与时间标签，直接塞进 LLM 上下文必然爆窗且算术出错；多维连续调参若让大模型口头猜浮点数或做网格穷举，既缓慢又易在噪声中发散。
tldr_idea: **数据流**走“HDF5/Zarr/Parquet/Tiled 落盘 + SHA-256 → 沙箱向量化计算卸载 → 百 Token JSON 摘要与残差图双回传”；**控制流**由 LLM 编排封装好的贝叶斯/坐标搜索工具与安全互锁门，各司其职。
tldr_gain: 理解 MZI 互补输出与差分消噪原理，掌握局域残差 MAD 去尖峰与闭式最小二乘拟合（1,200× 数据压缩），并在浏览器模拟器与 `stage-12` 真实 API 实验台完成 5 场景零违规闭环。
lab: true
workbench: true
---

## 19.1 零基础理解 MZI 闭环控制问题（先信号模型，后选读推导）

对于智能体工程师而言，无需掌握复杂的干涉仪搭建工艺，只需要看清 **马赫-曾德尔干涉仪（MZI，Mach-Zehnder Interferometer）** 对控制软件呈现的输入-输出信号接口：

- **输入（3 个受控浮点参数）**：两个微调倾角 $(\Delta\theta_x, \Delta\theta_y)$（决定两束光空间重合度，重合越好对比度 $V$ 越高）以及一个相对相位 $\Delta\phi$（决定能量在两个出口之间怎样分配）。
- **输出（2 个互补带噪传感器读数）**：端口 1 光强 $I_1$ 与端口 2 光强 $I_2$，满足近似能量守恒 $I_1 + I_2 \approx I_{\text{in}}$。
- **核心优化目标**：通过受安全互锁限制的小步调节，把**对比度（Visibility）** $V = \frac{I_{\max} - I_{\min}}{I_{\max} + I_{\min}}$ 推升并稳定在目标阈值（如 `>= 0.97`），同时锁定工作相位。

:::intuition 零光学基础直觉：用“两条水波汇合”一分钟看懂 MZI 与对比度 $V$
完全不需要懂电磁场波动方程，把激光想象成水面上的规则波纹即可：
1. 激光先被分束镜 `BS1` 分成上、下两路完全相同的波纹，走完各自的光路后再在 `BS2` 重新汇合；
2. 移相器 `PZT` 用来微调其中一路的波峰位置（相位差 $\Delta\phi'$）：当两路波峰正好撞上波峰时，能量全部叠加冲进亮端口 $D_1$（$I_1$ 达到最大、$I_2$ 跌至最小）；当波峰撞上波谷互相抵消时，能量就全部转去端口 $D_2$；
3. 如果反射镜 `M1` 有倾角偏移 $(\Delta\theta_x, \Delta\theta_y)$，两束光在出口处“歪着擦肩而过”、重叠面积变小，波峰波谷抵消不干净，亮端口不够亮、暗端口不够暗，对比度 $V$ 就会按高斯包络迅速跌落；一旦把 $(\Delta\theta_x, \Delta\theta_y)$ 调回 `(0, 0)`，两条光完美重合，对比度 $V$ 就飙升逼近 `1.0`。
:::

在我们的实验模型中（以亮端口标定作为参考零相位，后文选读说明该约定），信号关系非常简洁：

$$I_1(\Delta\phi') = \frac{I_{\text{in}}}{2}\bigl(1 + V\cos\Delta\phi'\bigr), \qquad I_2(\Delta\phi') = \frac{I_{\text{in}}}{2}\bigl(1 - V\cos\Delta\phi'\bigr)$$

$$V(\Delta\theta_x, \Delta\theta_y) = V_0 \exp\!\left(-\frac{\Delta\theta_x^2 + \Delta\theta_y^2}{2\sigma_\theta^2}\right)$$

:::intuition 物理背景选读：波振幅矩阵推导与相位零点符号约定
若用标准无损对称 50:50 分束镜矩阵 $B = \frac{1}{\sqrt{2}}\begin{pmatrix}1 & i \\ i & 1\end{pmatrix}$ 与移相矩阵 $P(\Delta\phi) = \begin{pmatrix}e^{i\Delta\phi} & 0 \\ 0 & 1\end{pmatrix}$ 计算从端口 1 入射的单色光振幅（完全重叠 $V = 1$ 极限）：
$$\begin{pmatrix}E_1 \\ E_2\end{pmatrix} = B\,P(\Delta\phi)\,B\begin{pmatrix}E_{\text{in}} \\ 0\end{pmatrix} = \frac{1}{2}\begin{pmatrix}1 & i \\ i & 1\end{pmatrix}\begin{pmatrix}e^{i\Delta\phi} & 0 \\ 0 & 1\end{pmatrix}\begin{pmatrix}1 \\ i\end{pmatrix}E_{\text{in}} = \frac{E_{\text{in}}}{2}\begin{pmatrix}e^{i\Delta\phi} - 1 \\ i(e^{i\Delta\phi} + 1)\end{pmatrix}$$
取模平方 $|e^{i\Delta\phi} \mp 1|^2 = 2(1 \mp \cos\Delta\phi)$，严格得到：
$$I_1(\Delta\phi) = |E_1|^2 = \frac{I_{\text{in}}}{2}(1 - \cos\Delta\phi), \qquad I_2(\Delta\phi) = |E_2|^2 = \frac{I_{\text{in}}}{2}(1 + \cos\Delta\phi)$$
可见在原始坐标下，$\Delta\phi = 0$ 时光全部从端口 2 出射（暗端口 $D_1$、亮端口 $D_2$）。实际软件标定中，常将参考零点平移半个周期（令 $\Delta\phi' = \Delta\phi - \pi$，即利用 $\cos(\Delta\phi - \pi) = -\cos\Delta\phi$），使得 $\Delta\phi' = 0$ 时 $I_1$ 达到最大值，从而与上式及本节交互模拟器/`labs/12` 中的约定完全一致。
:::

![MZI 物理光路、海量实验数据计算卸载管线与自主准直闭环图](../assets/diagrams/19-mzi-closed-loop-agent.svg)

## 19.2 将连续优化器（贝叶斯优化）封装为智能体工具

假设一个多元件实验台共有 $d = 6$ 个连续自由度。如果每个维度仅均匀采样 10 个点，网格穷举就需要测量 $10^6 = 1{,}000{,}000$ 次——按每次 0.5 秒计算耗时长达 5.8 天。更关键的是，**不要让大模型通过自然语言一轮一轮猜测浮点角度**（延迟高、样本效率低、在噪声下容易震荡）。

智能体工程师的正确分工是：**把高效的连续优化算法封装为受安全网关保护的工具，由 LLM 负责判断何时启动、配置搜索边界、解读诊断报告以及在卡住时切换策略。** 其中最常用的是 **贝叶斯优化（Bayesian Optimization, BO）**。

:::intuition 零概率基础看懂高斯过程（GP）：会自己画“把握阴影带”的智能拟合曲线
普通曲线拟合只会给你画一条细线，却不告诉你“线上的哪一段靠谱、哪一段纯属瞎猜”。**高斯过程（Gaussian Process, GP）** 就像一根系在已知观测钉子上的弹性橡皮筋：
- 在你**已经实测过**的参数位置附近，橡皮筋被钉子牢牢按住，不仅知道均值预测 $\mu(x)$，而且上下波动的不确定度阴影带 **$\sigma(x)$ 极窄**；
- 在两个相距很远、**从未测过**的空白区域，橡皮筋可以自由上下鼓包，阴影带 **$\sigma(x)$ 明显变宽**，诚实地提醒算法：“这块地方我心里没底，可能藏着更高的山峰”。
:::

因此，贝叶斯优化由两个清晰积木组成：

1. **代理模型（Surrogate Model，常用高斯过程 GP）**：基于已采样的少量观测点，同时估计任意未测点 $x$ 处的期望指标均值 **$\mu(x)$** 与不确定度标准差 **$\sigma(x)$**。
2. **采集函数（Acquisition Function）**：例如直观的 **UCB（Upper Confidence Bound）**——留意它与第 11 章树搜索 UCT 的思想完全同源：
   $$\alpha_{\text{UCB}}(x) = \mu(x) + \kappa\,\sigma(x)$$
   每一步只在廉价虚拟代理模型上选出“预期分高或不确定度大”的下一个候选点 $x_{\text{next}}$，交由安全互锁门校验后在设备/孪生上实测一次并更新 GP。在典型低维平滑连续调优任务中，BO 所需采样次数常远少于网格穷举。

:::example 手算体会 $\kappa$ 如何实现“先粗扫探路，再精细锁峰”
假设高斯过程当前预测出两个候选调节位置：
- **位置 A（已测点附近）**：预期对比度 $\mu(A) = 0.86$，不确定度极小 $\sigma(A) = 0.02$；
- **位置 B（大片未测空白区）**：预期对比度 $\mu(B) = 0.72$，不确定度很大 $\sigma(B) = 0.15$。

对比开局粗扫（设较大探索权重 `κ = 2.5`）与后期精调（收紧至 `κ = 0.5`）：
- **粗扫阶段（`κ = 2.5`）**：$\alpha(A) = 0.86 + 0.05 = 0.91$，而 $\alpha(B) = 0.72 + 0.375 = \mathbf{1.095}$ → 优先去空白区 B 探路，避免死守局部小山包；
- **精调阶段（`κ = 0.5`）**：$\alpha(A) = 0.86 + 0.01 = \mathbf{0.87}$，而 $\alpha(B) = 0.72 + 0.075 = 0.795$ → 收拢步幅在已知高峰 A 附近精细打磨。

这就是为何第 19.2 节工具契约把 `kappa` 暴露给 LLM：大模型不必逐次猜浮点数，只需在开局设高 `kappa`、中期看收敛报告后下调 `kappa` 并缩小搜索窗即可。
:::

```json
// 将连续优化器封装为受控工具：由 LLM 决策启动时机与边界，而非口头猜浮点角
{
  "name": "run_bo_alignment",
  "description": "在当前安全行程内执行有预算的贝叶斯优化（GP+UCB），返回收敛指标与耗时。",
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

## 19.3 海量科研数据计算卸载管线（Compute-Offload 四步蓝图）

当多路传感器、高速时间标签仪或图像相机持续产生 GB 级原始数据时，标准智能体数据工程管线分为四个解耦阶段：

### 阶段一：流式落盘与不可变溯源
- 时间序列与表格数据优先采用 **Parquet**（列式压缩，配合 DuckDB / Polars 快速聚合过滤）；
- 多维扫描矩阵与图像堆采用 **HDF5 / Zarr**（分块压缩，配合第 17 章的 **Bluesky Tiled** 按切片远程读取）；
- 原始文件一律设为只读并计算 `raw_sha256`，禁止分析脚本原地覆盖。

### 阶段二：沙箱 `CodeAgent` 向量化计算卸载
- **局部邻域残差 MAD 稳健滤波（剔除尖峰）**：对周期正弦曲线做全局中位数 MAD 会漏掉落在波谷处的异常尖峰；改用局部邻域残差 $r_i = y_i - \text{median}(y_{i-2}, y_{i-1}, y_{i+1}, y_{i+2})$ 与 $\text{MAD} = \text{median}(|r|)$（稳健尺度 $\hat\sigma \approx 1.4826 \cdot \text{MAD}$），即可精准识别并剔除宇宙射线或瞬态震动尖峰。

:::intuition 7 个数手算看懂：为什么去尖峰要用中位数 MAD，而不用“均值 ± 3 倍标准差”？
假设 7 个连续采样点本来平滑递增，偏偏中间第 4 个点被瞬态震动撞出一个离谱尖峰：`[0.50, 0.52, 0.54, 9.80, 0.58, 0.60, 0.62]`。
- **如果用传统“均值 ± 3σ”**：这个 `9.80` 自己把整组均值拉高到 `1.88`、把标准差撑爆到 `3.50`，于是 `均值 + 3σ = 12.38 > 9.80`——**尖峰把自己藏进了“正常范围”，传统算法完全漏检**。
- **改用中位数（Median）与 MAD**：排序后中位数稳稳停在 `0.58`（丝毫不受 `9.80` 影响），各点离中位数的绝对偏差为 `[0.08, 0.06, 0.04, 9.22, 0.00, 0.02, 0.04]`，偏差的中位数 `MAD = 0.04`（估计稳健尺度 $\hat\sigma \approx 0.06$）。`9.80` 偏离中位数超过 `150 倍` $\hat\sigma$，一瞬间便被精准揪出剔除。
:::

- **闭式线性化最小二乘拟合（无初值发散风险）**：采用统一三角展开约定：

$$I(\phi) = a + A\cos(\phi + \phi_0) = a + b\cos\phi + c\sin\phi$$

其中 $b = A\cos\phi_0$、$c = -A\sin\phi_0$。因为表达式对未知参数 $(a, b, c)$ 完全是线性的，直接求解 $3 \times 3$ 正规方程即可一步获得唯一全局最优解，再反解对比度与相位偏移：

$$\hat{V} = \frac{\sqrt{\hat{b}^2 + \hat{c}^2}}{\hat{a}}, \qquad \hat{\phi}_0 = \operatorname{atan2}(-\hat{c}, \hat{b})$$

下面 20 行纯标准库 Python 展示了如何一步构造 $3\times 3$ 正规方程 $X^\top X \beta = X^\top y$ 并用克莱姆/高斯消元求得唯一全局最优解（完整可运行版见 `labs/12_eval_and_mzi_agent.py`）：

```python
import math

def linear_sine_fit(phis: list, ys: list) -> dict:
    """将 I(phi) = a + A*cos(phi + phi0) 展开为 a + b*cos(phi) + c*sin(phi) 一步闭式求解。"""
    s1 = float(len(phis))
    sc = sum(math.cos(p) for p in phis)
    ss = sum(math.sin(p) for p in phis)
    scc = sum(math.cos(p) ** 2 for p in phis)
    sss = sum(math.sin(p) ** 2 for p in phis)
    scs = sum(math.cos(p) * math.sin(p) for p in phis)
    sy = sum(ys)
    syc = sum(y * math.cos(p) for p, y in zip(phis, ys))
    sys = sum(y * math.sin(p) for p, y in zip(phis, ys))
    # 求解 3x3 对称线性方程组 A * [a, b, c]^T = [sy, syc, sys]^T
    a, b, c = solve_3x3([[s1, sc, ss], [sc, scc, scs], [ss, scs, sss]], [sy, syc, sys])
    amp = math.hypot(b, c)
    return {"visibility": round(amp / max(a, 1e-9), 4), "phi0_rad": round(math.atan2(-c, b), 4)}
```

其他高吞吐算子遵循同一原则——例如单光子时间标签相关性统计 $g^{(2)}(\tau)$——一律在沙箱脚本内完成向量化直方图聚合，不向大模型上下文传递原始时间戳列表。

### 阶段三：精炼摘要与诊断图双回传
仅将不足 `150` 字节的紧凑 JSON 摘要（拟合参数、剔除异常数、残差指标与 `raw_sha256`）以及一张轻量残差诊断图 PNG 回传给慢回路 LLM。图像能够有效防止“仅看 $R^2$ 漏掉局部平顶截断”的统计盲区。同时，分析脚本可内置轻量数值残差自检指标——例如**Durbin-Watson（DW）相邻残差自相关统计量**：

```python
def durbin_watson_and_tail_bias(residuals: list) -> dict:
    """DW 接近 2.0 表示残差近似白噪声；远低于 1.5 常提示平顶截断或未建模漂移。"""
    num = sum((residuals[i] - residuals[i - 1]) ** 2 for i in range(1, len(residuals)))
    den = sum(r * r for r in residuals) or 1e-12
    tail = residuals[int(len(residuals) * 0.85):]
    tail_bias = sum(tail) / max(1, len(tail))
    return {"durbin_watson": round(num / den, 3), "tail_bias": round(tail_bias, 5)}
```

### 阶段四：血缘入库与可复现审计
将 `raw_sha256`、分析脚本哈希与经核验的结论写入第 10 章的长期语义记忆库，确保后续任意团队成员均可从原始数据与固定脚本重新复现全部统计结论。

:::example 实测压缩比：5,000 点噪声曲线卸载效果
在配套脚本 [labs/12_eval_and_mzi_agent.py](../labs/12_eval_and_mzi_agent.py) 中，生成 5,000 个含高斯噪声与 6 个剧烈尖峰的干涉扫描点并运行 `compute_offload_fit()`：
- 若直接序列化原始数组传入上下文，体积极大且模型拟合精度极差；
- 经确定性计算卸载后，精确剔除全部 6 个离群尖峰，一步恢复 `visibility_fit = 0.9395`（真实值 `0.9400`），且回传 JSON 摘要压缩比超过 **1,000 倍**。
:::

## 19.4 压轴交互模拟器：实时 2D 干涉斑与自主闭环准直

先手动拖动倾角 $(\Delta\theta_x, \Delta\theta_y)$ 与相位 $\Delta\phi$ 观察二维 CCD 条纹和扫描曲线变化，再点击「测试安全互锁（危险大步长）」验证越界拦截，最后点击「注入温漂扰动」并启动自主闭环准直：

[[widget:mzi-align-lab]]

## 19.5 全书收官实战：内嵌实验台 `stage-12`（真实 API 编排 MZI 闭环）

下面的实验台同步自全书压轴工程 [labs/12_eval_and_mzi_agent.py](../labs/12_eval_and_mzi_agent.py)。它把第 15–19 章核心能力融为一体：验证无偏 `pass@k`、Paired Bootstrap 95% CI 与 GRPO 零方差组清零，然后由真实 OpenAI-Compatible 模型自主编排 **5,000 点计算卸载分析工具、安全互锁测试工具与 5 组域随机化数字孪生寻优基准工具**，达成全部 5 场景 `V >= 0.97` 且 `0` 安全违规。

[[workbench:stage-12]]

## 思考练习

<details><summary>思考练习 1（差分消噪推导）：假设输入激光源存在剧烈共模功率抖动 $I_{\text{in}}(t)$，同时读取 MZI 互补两端口 $I_1(t)$ 与 $I_2(t)$。请推导归一化差分信号 $S(t) = \frac{I_1(t) - I_2(t)}{I_1(t) + I_2(t)}$ 的结果，并说明哪两类噪声仍无法被它消除。</summary>

由 $I_1(t) - I_2(t) = I_{\text{in}}(t)V\cos\Delta\phi'$ 与 $I_1(t) + I_2(t) = I_{\text{in}}(t)$ 相除，共模项 $I_{\text{in}}(t)$ 上下抵消：
$$S(t) = \frac{I_1(t) - I_2(t)}{I_1(t) + I_2(t)} = V\cos\Delta\phi'$$
该平衡探测差分法能实时抑制激光源自身功率抖动，但**无法消除**：① 两路探测器不对称的暗计数偏置；② 两路彼此统计独立的泊松散粒噪声（方差相加而非相消）；③ 相位 $\Delta\phi'$ 本身的环境温漂。

</details>

<details><summary>思考练习 2（线性化三角展开符号核对）：对比两种常见拟合展开约定：① $I(\phi) = a + A\cos(\phi + \phi_0)$ 与 ② $I(\phi) = a + A\cos(\phi - \phi_0)$，各自展开为 $a + b\cos\phi + c\sin\phi$ 时，$\hat{\phi}_0$ 的 `atan2` 表达式分别是什么？为何闭式线性拟合比直接非线性迭代更适合封装成工具？</summary>

1. 由余弦和差角公式：
   - 约定 ①：$A\cos(\phi + \phi_0) = (A\cos\phi_0)\cos\phi + (-A\sin\phi_0)\sin\phi$，即 $b = A\cos\phi_0,\; c = -A\sin\phi_0 \implies \hat{\phi}_0 = \operatorname{atan2}(-c, b)$（与 `labs/12_eval_and_mzi_agent.py` 一致）；
   - 约定 ②：$A\cos(\phi - \phi_0) = (A\cos\phi_0)\cos\phi + (A\sin\phi_0)\sin\phi$，即 $b = A\cos\phi_0,\; c = A\sin\phi_0 \implies \hat{\phi}_0 = \operatorname{atan2}(c, b)$。
2. 闭式线性拟合属于严格凸二次最小二乘问题，拥有唯一全局最优解，**无需敏感初值猜测、不会发散且耗时极短**；直接非线性迭代则容易因初始相位偏移超过 $\pi/2$ 而陷入局部极小值或负振幅简并解。

</details>

<details><summary>思考练习 3（残差自检与多模态互补）：在分析 5,000 点扫描曲线时，若执行器在行程末端最后 15% 撞上限位发生“平顶截断”，线性拟合给出的 $R^2$ 仍可能高达 `0.98`。请设计两道互补自动告警防线。</summary>

1. **数值残差自检**：按自变量 $\phi$ 分箱检验相邻残差的自相关性（例如 Durbin-Watson 统计量）或检查区间末端的局部残差均值偏移——正常白噪声残差在零线两侧随机波动，一旦末端出现连续同号系统性偏差即可自动置位告警标志。
2. **轻量残差诊断图多模态复查**：输出一张小体积残差散点图 PNG 供多模态模型审阅，平顶截断会在图尾形成醒目的斜线/折线系统特征，有效弥补单一汇总标量指标的盲区。

</details>

:::summary 本章核心回顾
- **MZI 抽象接口**：3 个受控连续参数 + 2 路互补输出；平衡差分 $S=(I_1-I_2)/(I_1+I_2)$ 可实时消除共模功率抖动；选读矩阵推导与实验亮端口约定严格统一。
- **优化器工具化**：多维连续调参由受控 BO（GP + UCB）或本地搜索工具完成，LLM 专司高层编排与异常处理。
- **海量数据卸载**：Parquet/HDF5/Zarr/Tiled 落盘 + `raw_sha256` → 沙箱向量化脚本（邻域 MAD 去尖峰 + 符号一致闭式正弦拟合）→ 百 Token JSON 摘要与残差图双回传。
- **全书收官验证**：`stage-12` 串联科学评测、GRPO、计算卸载、互锁检查与 5 场景数字孪生零违规基准。
:::

延伸阅读：[Bluesky Tiled 文档](https://blueskyproject.io/tiled/)、[Zarr 科学数组格式](https://zarr.dev/)、[Bayesian Optimization Review (Shahriari et al., 2016)](https://ieeexplore.ieee.org/document/7352306)、[ScienceAgentBench (ICLR 2025)](https://arxiv.org/abs/2410.05080)。
