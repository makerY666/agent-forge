---
title: 异步并发调度：多工位并行、快慢双回路与乱序防护
part: 第四篇 · 规划、自主探索与异步多智能体
subtitle: Dual-Rate Control, Future-Based AsyncFC, Actor Buses, and Domain-Scoped Epoch Guards
intro: 深入解决多异构工具与多受控工位并行时的两大系统难题——如何守住毫秒级安全响应而不被秒级 LLM 阻塞，以及如何在异步乱序迟到的回包中避免旧报告覆盖新状态？
tldr_pain: 同步轮询多个慢服务时，单个长耗时任务会冻结整条队列；引入异步并发后，先发出但晚送达的过期结果又可能静默覆写刚刚修复的最新状态。
tldr_idea: 建立“快慢双回路 + Actor-per-Device 异步事件总线 + 优先级抢占 + 独立资源域 `epoch` 版本向量护栏”，在调度上尽量先派发最慢任务（LPT）重叠等待窗口。
tldr_gain: 能精确推导同步、整批并行与 Future 异步三种耗时模型及 LPT 规律，理解 AsyncLM / AsyncFC / Gaia2 / Async-RBench 核心洞见，并设计出带 TTL 租约与背压合并的并发骨架。
lab: true
workbench: false
---

## 13.1 为什么毫秒级响应不能等待大模型？（快慢双回路）

在真实生产监控、分布式系统运维或自动化实验控制场景中，**硬实时（Hard Real-Time）**与**软实时（Soft Real-Time）**的时间尺度相差两到三个数量级：
- **急停保护、限流熔断、过载断开、高频闭环稳态调节（PID 等）**通常要求 **$< 10\text{ ms}$（毫秒级）** 的确定性响应；
- 一次云端大模型推理调用（TTFT + Decode）的典型耗时在 **$500\text{ ms} \sim 5{,}000\text{ ms}$（秒级）**，遇网络抖动甚至超过 10 秒。

将硬实时安全保护串联进秒级、概率性的大模型推理循环里，属于高风险反模式。工业界与国家级自动化平台的标准架构是 **分层快慢双回路（Hierarchical Fast-Slow Dual-Rate Control）**：

:::example 毫秒级生死时速：对比“快回路本地急停”与“上报 LLM 决定是否急停”
假设某在线服务或实验台在 `t = 0 ms` 突发严重过载/强光冲击，耐受安全窗口仅有 **`50 ms`**：
- **错误方案（串进 LLM 慢回路）**：`t = 5 ms` 传感器上报 → `t = 120 ms` 拼装 Prompt 发出 HTTPS 请求 → `t = 780 ms` 云端模型刚吐出第一个字（TTFT）→ `t = 1,450 ms` 模型终于输出 `{"tool": "close_shutter"}` → 早已超出 50 ms 耐受窗近 **30 倍**，硬件已受损或服务已雪崩。
- **正确方案（快慢双回路解耦）**：`t = 0 ms` 突发超限 → `t = 3 ms` 本地确定性守护进程/PLC 检测到读数越过硬阈值，**不经网络、不经大模型**直接拉闸保护进入安全态 → `t = 10 ms` 异步向慢回路事件总线投递一条 `P0` 告警摘要；慢回路 LLM 在 1 秒后从容醒来，阅读完整遥测快照、定位根因并起草人工复查与恢复方案。
:::

| 控制回路 | 响应量级 | 执行主体 | 核心职责与设计原则 |
| :--- | :--- | :--- | :--- |
| **快回路（Fast Loop）** | **$< 10\text{ ms}$**（硬实时） | 本地确定性守护进程 / 控制器 / 硬件 PLC | 阈值熔断保护、硬限位锁死、高频反馈稳态控制、心跳看门狗 |
| **慢回路（Slow Loop）** | **$0.5 \sim 5\text{ s}$**（软实时） | 异步 LLM 智能体策略层 | 消费聚合摘要与告警、跨工位排程协调、根因排查与计划重编排 |

![多实验装置异步并发调度、快慢双回路与迟到报告拦截架构图](../assets/diagrams/13-sync-vs-async-timeline.svg)

## 13.2 三种调度模式的精确耗时推导与 LPT 规律

假设主智能体需要派发 $n$ 个相互独立的外部子任务（参考 *AsyncLM*, `arXiv:2412.07017` 与 *AsyncFC*, `arXiv:2605.15077` 的异步调用模型），第 $i$ 个任务由模型派发耗时 $G_i$ 与外部执行耗时 $E_i$ 组成：

1. **同步串行（Sequential Sync）**：发一个、原地阻塞等完一个，再发下一个：
   $$L_{\text{sync}} = \sum_{i=1}^{n} G_i + \sum_{i=1}^{n} E_i$$
2. **整批并行（Batch Parallel）**：一次性发出全部调用，但必须等最慢那个全部返回后才一起唤醒模型：
   $$L_{\text{batch}} = \sum_{i=1}^{n} G_i + \max_{1 \le i \le n} E_i$$
3. **Future 非阻塞异步流水线（Future-Based Async）**：借鉴 **AsyncFC（UC Berkeley, 2026）** 的符号占位符机制，宿主在派发耗时工具时立即返回一枚 **`Future` 句柄（异步小票）**，允许主智能体不原地等待而继续派发其他任务或优先消费最先完成的快报告：
   $$L_{\text{async}} \approx \max_{1 \le i \le n} \!\left(\sum_{j=1}^{i} G_j + E_i\right)$$

:::intuition 用“点奶茶拿取餐号”一分钟看懂 `Future` 符号占位符
在同步模式下，工具执行器就像一家只有 1 个窗口的小摊：你点完 A 必须傻站在原地等 6 秒拿到成品，才能去点 B。而在 **AsyncFC / Future 模式**下，当你调用 `launch_scan(station="A")` 时，执行网关在 `5 ms` 内立刻把一张“取餐号小票”回传给模型：
```json
{"status": "PENDING", "future_id": "fut_A_01", "eta_s": 6.0, "hint": "任务已在后台启动，可继续派发其他独立工位或等待事件通知"}
```
大模型收到小票后，立刻在下一毫秒继续派发 `B`（2s）和 `C`（4s），同时进入异步事件监听状态。谁先做好（比如 2 秒后 `fut_B_02` 率先摇铃），宿主就立刻把结果推送给模型先做分析——既把总等待时间压到了极限，又极大缩短了发现早期异常的**首响应延迟**。
:::

:::example 定量推演与 LPT 规律：3 个异构任务（$G_1 = G_2 = G_3 = 1\text{ s}$）
设任务 A 耗时 $E_A = 6\text{ s}$、任务 B 耗时 $E_B = 2\text{ s}$、任务 C 耗时 $E_C = 4\text{ s}$：
- **同步串行**：$(1+6)+(1+2)+(1+4) = 15\text{ s}$；
- **整批并行**：$(1+1+1) + \max(6, 2, 4) = 9\text{ s}$；虽然任务 B 在第 $3 + 2 = 5\text{ s}$ 时就已发现异常，却被迫干等到第 `9 s` 才通知模型。
- **Future 异步（按 `A, B, C` 派发）**：$\max(1+6,\; 2+2,\; 3+4) = 7\text{ s}$。不仅总耗时再压 2 秒，且 B 在第 `4 s`（$1+1+2$）就率先回报，大幅降低**首响应延迟**。
- **LPT 调度规律（Longest Processing Time First，最长处理时间优先）**：观察公式 $\max_i(\sum_{j=1}^i G_j + E_i)$ 可以发现，最慢的任务 $E_{\max}$ 越晚派发，前面累加的 $\sum G_j$ 就越长！把耗时最长的任务放在第 1 位先派发出去（按 `A(6s) → C(4s) → B(2s)` 降序），就能充分利用它的后台等待窗口重叠派发并消化短任务——例如若误按最短优先 `B(2s) → C(4s) → A(6s)`，总耗时立刻恶化到 $\max(1+2,\; 2+4,\; 3+6) = 9\text{ s}$！
:::

拖动下面时间线的三个耗时滑块并勾选「模拟迟到返回」，直观感受耗时差异与过期版本拦截效果：

[[widget:async-scheduler]]

## 13.3 异步世界的隐形陷阱：*Gaia2* 与 *Async-RBench* 的核心发现

当异步任务真正跑起来后，系统会面临同步时代根本不存在的时序一致性难题。2026 年的两项代表性基准——Meta 的 **`Gaia2`**（`arXiv:2602.11964`，动态异步独立演化环境）与 **`Async-RBench`**（`arXiv:2610.32429`，后台子任务乱序到达与动态重规划）——揭示了一个值得警惕的实证规律：**在后台报告实时逐份到达（Streaming Delivery）时，许多前沿大模型系统的整题成功率反而显著下滑。**

根源在于模型经常混淆异步消息里的**三个时间戳**：
- **`completion_ts`（实际完成时刻）**：后台工位干完活的真实时间；
- **`enqueue_ts`（入队时刻）**：消息被投递进总线的时刻；
- **`delivery_ts`（送达时刻）**：主智能体真正读到这份报告的时刻。

当任务 A 于 `t=1` 基于旧状态 `v1` 启动、耗时较长到 `t=10` 才送达，而任务 B 已在 `t=5` 发现异常并把状态推进到 `v2` 时，如果直接拿 A 的输出覆写状态，就会造成灾难性的**迟到覆盖（Stale Overwrite）**。

**确定性工程护栏（Epoch Version Guard）**：每当某资源域发生关键状态跃迁（例如触发 `P0` 安全保护或完成关键参数修正），单写者状态机就将该域的版本号 **`epoch[domain] += 1`**。每个异步任务在发起瞬间强制携带 `issued_epoch`，回包抵达时先过确定性校验：

$$\text{允许写入主状态} \;\iff\; \text{report.issued\_epoch} = \text{current\_epoch}[\text{report.domain}]$$

凡 `issued_epoch < current_epoch` 的迟到报告，只降级记入审计日志供追溯参考，**绝不允许覆盖当前新状态**。同时务必注意：**`epoch` 应按彼此独立的资源域拆分，避免全局共用单一 `global_epoch` 引发无关工位相互误杀活锁。**（第 14 章 `stage-11` 实验台会直接验证这一机制。）

:::example 逐秒复盘：域隔离 `epoch` 如何一边拦下迟到坏数据、一边不误杀无辜工位？
假设平台同时管着两台相互独立的工位 `dom_a` 和 `dom_b`，开局版本向量为 `epochs = {"dom_a": 1, "dom_b": 1}`：
- `t = 0.0 s`：并发派发两个常规扫描任务——任务 A（发往 `dom_a`，带邮戳 `issued_epoch = 1`）与任务 B（发往 `dom_b`，带邮戳 `issued_epoch = 1`）；
- `t = 2.0 s`：工位 `dom_a` 突发温度超限，一条 `P0` 告警插队进入队列。快回路立刻把 `dom_a` 切入安全态，并且**只递增 `epochs["dom_a"]` 为 `2`**（`epochs["dom_b"]` 保持为 `1`）；
- `t = 4.0 s`：工位 `dom_b` 的任务 B 完成返回，核对 `1 == epochs["dom_b"]`，**合法入账**（未被 `dom_a` 的故障误杀）；
- `t = 7.0 s`：工位 `dom_a` 那个早已过时的慢任务 A 迟到送达，它报告“一切正常，可继续升温”，但网关核对发现 `issued_epoch (1) < epochs["dom_a"] (2)`，立即标为 `STALE_DROPPED` 仅记审计日志，彻底避免旧报告解除安全态引发事故。
:::

:::tip Python 细节：测耗时为什么用 `time.monotonic()` 而不用 `time.time()`？
新手写超时或窗口计时常习惯写 `time.time()`（墙钟时间戳）。但电脑在后台会自动联网同步 NTP 校时，一旦系统时钟往回跳了 2 秒，`now - start` 就会变成负数导致定时器错乱；而 `time.monotonic()`（单调时钟）由操作系统内核保证**永远单向前进、绝不回拨**，因此任何耗时统计、TTL 租约与背压窗口都应使用单调时钟。
:::

## 13.4 多工位并发总线四大工程支柱

参考 OpenHands `EventStream` 与分布式系统经典的 **Actor 模型**（每个独立实体封装私有状态与消息邮箱，仅靠异步消息通信而不共享裸内存），同时调度多台异构工位通常依赖四根支柱：

1. **一工位一异步 Actor（Actor-per-Device）**：每台设备或外部服务拥有独立的任务队列、重试器与心跳探测。单个节点掉线超时不会阻塞其他健康工位。
2. **优先级抢占队列（Priority Queue）**：严格定义 `P0 急停/严重故障 > P1 预警重规划 > P2 常规回报 > P3 离线归档`。一旦 `P0` 事件入队，立即插队优先处置，并调用 `task.cancel()` 取消已过时的在途慢 LLM 请求。
3. **共享资源 TTL 租约锁（Lease Lock）**：当两个并发流程共用同一个独占资源（例如单一共享可调资源或写锁）时，须通过带**自动过期时间（TTL）**的异步租约锁互斥访问，防止持锁进程崩溃引发永久死锁；同时**急停与只读安全监测必须走旁路通道，绝不排在业务锁后面**。
4. **背压与事件合并（Backpressure & Coalescing）**：若底层传感器每秒产生上千条遥测采样，慢回路 LLM 根本无法逐条消费。消息总线应在队列前执行窗口聚合（仅保留**最新快照 + 时间窗口极值/均值/方差**），防止内存队列无界膨胀。

```python
# 核心骨架：优先级抢占 + 域隔离 epoch 拦截（完整版见 labs/11_async_multi_agent.py）
# 注意：存入 asyncio.PriorityQueue 的事件对象必须可比较（如 @dataclass(order=True) 或存入 (priority, seq, ev) 元组），否则同优先级时会触发 TypeError！
async def dispatch_events(pq: asyncio.PriorityQueue, epochs: dict) -> None:
    while not pq.empty():
        ev = await pq.get()                       # priority 最小者（P0）最先出队
        if ev.priority == 0:
            epochs[ev.domain] += 1                # 仅推进故障所属资源域的版本号
            trigger_fast_safe_action(ev.domain)   # 快回路立即进入安全态
            cancel_stale_llm_tasks(ev.domain)     # 取消基于旧版本在途推理
            continue
        if ev.issued_epoch < epochs[ev.domain]:
            audit_log.append(("STALE_DROPPED", ev))
            continue
        handle_event(ev)
```

### 互斥锁超时保护与“急停旁路”参考实现（防死锁与 TOCTOU 竞态）

先记住两个并发排错术语：**死锁（Deadlock）**是任务互相等待或同一协程重复申请**不可重入锁**（`asyncio.Lock` 一旦被自己持有，同一任务再 `acquire()` 就会原地永久卡死自己）；**TOCTOU 竞态**是指“检查状态时还安全，等拿到锁真正干活时外部已经急停了”。针对共享独占资源，下面 35 行 Python 展示了如何用 Python 3.11+ `asyncio.timeout`、持锁后二次复检 `safe_halted` 与急停取消在途任务构建健壮守卫：

```python
import asyncio, time
from typing import Optional

class LeaseResourceGuard:
    def __init__(self, resource_name: str, ttl_s: float = 5.0) -> None:
        self.resource_name = resource_name
        self.ttl_s = ttl_s
        self._lock = asyncio.Lock()
        self.safe_halted = False
        self.holder: Optional[str] = None
        self._active_task: Optional[asyncio.Task] = None

    async def run_exclusive(self, owner: str, coro_fn):
        """常规业务在超时保护下持锁执行；持锁后必须二次复检 safe_halted 防止 TOCTOU 竞态。"""
        if self.safe_halted:
            return {"ok": False, "error": f"{self.resource_name} 已进入急停锁定态，拒绝常规动作。"}
        async with asyncio.timeout(self.ttl_s):
            async with self._lock:
                # 关键：排队等锁期间可能已触发急停，拿到锁后必须立即复检！
                if self.safe_halted:
                    return {"ok": False, "error": f"{self.resource_name} 等锁期间已急停，中止执行。"}
                t0 = time.monotonic()
                self.holder = owner
                self._active_task = asyncio.create_task(coro_fn())
                try:
                    return await self._active_task
                finally:
                    # 若因超时或外层取消跳出 await，必须先取消并等待任务彻底收尾再释放 self._lock，
                    # 防止孤儿后台协程在锁释放后继续并发写入共享资源
                    if self._active_task is not None and not self._active_task.done():
                        self._active_task.cancel()
                        await asyncio.gather(self._active_task, return_exceptions=True)
                    self._active_task = None
                    self.holder = None
                    _ = time.monotonic() - t0

    def emergency_stop_bypass(self, reason: str) -> dict:
        """P0 急停严格旁路业务锁：立即置位并取消在途协程。"""
        self.safe_halted = True
        if self._active_task and not self._active_task.done():
            self._active_task.cancel()
        return {"ok": True, "action": "EMERGENCY_HALT", "resource": self.resource_name, "reason": reason}
```

:::tip 进阶选读 / 2026 前沿深潜：分布式 TTL 租约、TOCTOU 竞态与阻塞驱动陷阱
1. **为什么拿到锁后还要再检一遍 `safe_halted`（TOCTOU 防护）？**：TOCTOU（Time-of-Check to Time-of-Use）指“检查时刻状态安全，但等到真正拿到锁准备干活时环境已变”。协程可能在门口排队等锁等了 2 秒，这 2 秒里旁路急停早已落闸，因此进入 `async with self._lock:` 临界区第一行必须再次核对 `safe_halted`；且在 `finally:` 里必须对未完成的 `_active_task` 执行 `cancel()` + `await` 清理后再放锁。
2. **进程内 `asyncio.timeout` vs 真正的分布式/硬件 TTL 租约**：如果 `coro_fn()` 内部直接调用了一个**阻塞型 C 扩展或老式硬件驱动函数**且未放进独立子进程，Python 的 `asyncio` 无法强行打断内核态阻塞调用！因此在多进程集群或控制真实实验硬件时，真正的防死锁 TTL 租约必须由**外部协调者**（如 Redis/etcd 带自动续约与过期剔除的分布式租约键，或仪器侧独立的硬件心跳看门狗 PLC——超时未收到心跳自动断电/关闸）来强制回收。
:::

### 背压与窗口事件合并（Coalescing）参考实现
当底层传感器以每秒 500–1,000 条的速率上报遥测时，慢回路每 1 秒只需要读取一份汇总摘要，避免队列积压引发内存增长：

```python
import time

class WindowCoalescer:
    """将高频遥测流折叠为固定时间窗口摘要，仅向慢回路 LLM 推送聚合结果。"""
    def __init__(self, flush_interval_s: float = 1.0) -> None:
        self.flush_interval_s = flush_interval_s
        self.last_flush = time.monotonic()
        self.samples = []

    def push(self, value: float, alert_threshold: float):
        # 越过安全阈值时立刻旁路快回路告警，绝不等窗口结束
        if value >= alert_threshold:
            return {"kind": "P0_IMMEDIATE", "peak": value}
        self.samples.append(value)
        now = time.monotonic()
        if now - self.last_flush >= self.flush_interval_s and self.samples:
            summary = {
                "kind": "P2_WINDOW",
                "count": len(self.samples),
                "min": min(self.samples),
                "max": max(self.samples),
                "latest": self.samples[-1],
            }
            self.samples.clear()
            self.last_flush = now
            return summary
        return None
```

### 异步回包 8 类常见冲突速查表

| 冲突情境 | 典型表现 | 确定性处置策略 |
| :--- | :--- | :--- |
| **迟到（Late）** | 任务启动于旧版本，新状态变更后才送达 | 核对 `issued_epoch < current_epoch`，仅记审计不覆写 |
| **重复（Duplicate）** | 网络重传导致同一回包到达两次 | 按 `call_id` / `event_id` 去重 |
| **乱序（Out-of-Order）** | 先发出的 B 晚于后发出的 C 到达 | 依据 `completion_ts` 与 `seq` 排序，而非到达顺序 |
| **相互矛盾（Conflicting）** | 两路传感器对同一指标给出相反结论 | 标记 `conflict`，暂缓自动写入并升级诊断/复测 |
| **依赖未满足（Missing Dep）** | 下游报告早于其前置校准确认到达 | 暂存待决缓冲，满足前置状态后再消费 |
| **部分失败（Partial Failure）** | 3 路并发中 1 路超时、2 路成功 | 隔离错误保留健康结果，仅对缺失工位重试 |
| **已取消泄漏（Cancelled Leak）** | 上游已发 `P0` 取消，底层旧回包仍飘回 | 绑定任务句柄与 `epoch`，二次拦截丢弃 |
| **时钟漂移（Clock Skew）** | 不同主机系统墙钟不同步 | 状态顺序靠单写者逻辑 `epoch`/`seq`，耗时用单调时钟 `monotonic` |

## 13.5 压低慢回路自身延迟的四项实用手段

在确保快回路毫秒级独立护航的同时，慢回路 LLM 的响应速度同样决定系统体验：
1. **最大化 KV Prefix Cache**（第 03、08 章）：钉死静态规则与排序后的工具定义；
2. **分级模型路由**：将大部分常规状态分类与简单告警分拣交给超快小模型，复杂跨工位排障才升级给强推理模型；
3. **合并只读并发查询**：互不依赖的只读检查（查状态、读日志、查配置）尽量在单轮内并行派发；
4. **过期流式提前取消**：一旦主状态因 `P0` 跃迁而失效，立即断开无意义的冗余流式解码，节约耗时与计费。

## 思考练习

<details><summary>思考练习 1（定量调度分析）：设 3 个任务的派发耗时均为 $G = 1\text{ s}$，执行耗时为 $E_A = 10\text{ s}, E_B = 1\text{ s}, E_C = 1\text{ s}$。在 Future 异步模式下，对比按 **LPT（最长处理时间优先：`A, B, C`）** 与 **SPT（最短优先：`B, C, A`）** 派发的总墙钟耗时差多少？</summary>

- **按 LPT（`A, B, C`）**：$L_{\text{async}} = \max(1+10,\; 2+1,\; 3+1) = 11\text{ s}$；
- **按 SPT（`B, C, A`）**：$L_{\text{async}} = \max(1+1,\; 2+1,\; 3+10) = 13\text{ s}$。

两者相差 `2 s`（SPT 甚至退化得与整批并行 `3 + 10 = 13 s` 一样慢）。这揭示了一条清晰的调度启发：**非阻塞异步流水线应优先派发耗时最长的任务**，充分利用其后台等待窗口重叠派发并消化短任务。

</details>

<details><summary>思考练习 2（并发死锁诊断）：某系统用普通无超时 `asyncio.Lock` 保护一台共享设备。假设任务 1 持锁后在外部驱动调用中永久挂起；任务 2 随后申请该锁以读取急停状态；任务 1 的异常重连协程又尝试获取同一把锁。请指出系统遭遇的两种死锁/瘫痪以及根治方法。</summary>

1. **持锁饥饿（Starvation）**：任务 1 永不释放锁，导致等待同一把锁的健康任务与急停监测全部无限阻塞。
2. **非重入自死锁（Self-Deadlock）**：同一任务流程内再次申请不可重入的 `asyncio.Lock`，形成永久互等。
根治方式：① **急停与安全状态检测旁路化**，绝不排队等待业务锁；② 所有持锁业务动作统一包裹 `wait_for(..., timeout=TTL)`，超期自动回收租约并标记资源进入安全复位态。

</details>

<details><summary>思考练习 3（版本粒度权衡）：假设平台上有两套物理上完全独立、无共享依赖的工位 `Station_A` 与 `Station_B`。如果懒省事只维护一个全局 `global_epoch`，只要 `Station_B` 每 2 秒更新一次就让 `global_epoch += 1`，会对耗时 6 秒的 `Station_A` 长任务造成什么影响？</summary>

会引发严重的**误杀活锁（False Stale-Drop Livelock）**：`Station_A` 每次启动的 6 秒任务回来时，`global_epoch` 已被无关的 `Station_B` 推进了好几次，于是 `Station_A` 的合法结果次次被判定为 `issued_epoch < global_epoch` 而遭到丢弃。正确方案是按**独立资源域维护版本向量**（`epochs["dom_a"]`、`epochs["dom_b"]`、`epochs["shared_bus"]`），仅当存在共同依赖变更时才同步递增相关下游域的版本号。

</details>

:::summary 本章核心回顾
- **快慢双回路**：`<10 ms` 本地确定性快回路守护安全与稳态，`0.5–5 s` 慢回路负责异步 LLM 规划与排障。
- **异步重叠与 LPT**：Future 非阻塞派发同时压低总耗时与首响应延迟，优先派发最慢任务（LPT）效果最佳。
- **时序一致性**：区分 `completion_ts / enqueue_ts / delivery_ts`，以**资源域隔离的 `epoch` 版本向量**拦截迟到旧回包并防止跨工位误杀。
- **四大支柱**：Actor-per-Device、优先级抢占与在途取消、TTL 租约锁（急停旁路）、高频事件背压合并。
:::

延伸阅读：[Async-RBench (Zeng et al., 2026)](https://arxiv.org/abs/2610.32429)、[Gaia2 (Froger et al., 2026)](https://arxiv.org/abs/2602.11964)、[AsyncFC: Concurrency without Model Changes (Feng et al., 2026)](https://arxiv.org/abs/2605.15077)、[AsyncLM (Gim et al., 2024)](https://arxiv.org/abs/2412.07017)。
