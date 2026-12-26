---
title: 异步并发调度：多工位并行、快慢双回路与乱序防护
part: 第四篇 · 规划、自主探索与异步多智能体
subtitle: Dual-Rate Control, Future-Based AsyncFC, Actor Buses, and Domain-Scoped Epoch Guards
intro: 三个工位分别要等 6 秒、2 秒和 4 秒。怎样让最先完成的一份报告及早派上用场？又怎样保证等待期间发生的故障不会被一份迟到的旧报告掩盖？
tldr_pain: 同步轮询时，慢任务拖住后面的请求。改成并发后，先发出却晚送达的结果又可能覆盖新的校准记录。
tldr_idea: 在本地独立处理保护事件，让模型在较慢的时间尺度安排任务。报告带上任务发起时的版本号，写回前重新核对所有依赖。
tldr_gain: 算出串行、整批并行与 Future 异步流水线的耗时，解释最长任务优先的适用条件，验证取消、超时和迟到报告的处理结果。
lab: true
workbench: false
---

## 13.1 为什么毫秒级响应不能等待大模型？（快慢双回路）

还记得第 00 章餐厅里那位服务员吗？厨师烧菜要五分钟，服务员把菜单交给后厨，转身就能去招呼下一桌。可如果后厨响起了火警，谁也不会让服务员先去问一圈客人，等大家商量好再决定怎么办。

想想平时写的下载程序。某个文件还没下完，你就可以去下载第二个。可如果用户已经撤回授权，就不能等所有下载结束再决定是否还要写文件。智能体同样要分清哪些事情可以等，哪些事情必须及时处理。

我们拿实验室提供的模拟接口来举例。把每个“工位”理解成一个会接收任务、返回结果的服务即可，服务底层怎样完成测量由上游负责。一边等 A 工位传回六秒钟的扫描结果，一边请 B 工位核对仪器型号，这很合理。可要是上游已经报告“饱和”（读数超出了可靠范围），我们还在等云端模型把一整段分析写完，就有麻烦了。

:::tip 初读时，先带着两个问题往下走
第一，三个工位各等 6 秒、2 秒、4 秒，为什么最后只用 7 秒就能收齐结果？第二，收到一个写着“正常”的结果，为什么有时必须丢弃？先跟着时间线手算一遍，再跑 13.4 的 `replay()`。等你要处理多工位共用一台仪器的情况，再回来细读调度证明、租约和窗口统计。
:::

回到 Python，协程执行到 `await` 时，若等待的结果还没准备好，它可以把控制权交还给事件循环。这时其他已经就绪的任务就有机会运行。哪怕只有一个 CPU 核心，几次等待也能重叠，这叫**并发**。若 A 和 B 两台设备同时在实际采集，设备还实现了**并行**。

那么，给保护程序单独开个协程就够了吗？想一想，要是另一个协程调用了一个迟迟不返回的同步函数，保护程序什么时候才能轮到？这就引出了比“平均多快”更重要的一个问题，**最晚什么时候必须做完？**

- **硬实时（Hard Real-Time）**要求在规定条件下守住截止时间。评估它时，我们得沿着从发现异常到确认进入安全状态的整条路径，核算最坏情况。
- **软实时（Soft Real-Time）**允许偶尔迟到。例如诊断报告晚了两秒，实验员会多等一会儿。至于报告里提议的动作还能不能执行，要看这两秒里实验条件有没有变化。

:::example 把两种处理方式放到同一条时间轴上
假设模拟器在 `t = 0 ms` 报告故障，题目要求 50 ms 内确认保护动作已经生效。以下数字都是为方便算账而设的，1 秒等于 1,000 毫秒。

**方案一，先问大模型。** 第 5 毫秒，传感器上报异常。第 120 毫秒，请求才组装好。第 780 毫秒，模型开始输出第一个词片。直到第 1,450 毫秒，我们才收齐它提议的动作。算一算，光是等这份回答，就用掉了允许时间的 29 倍！而且从收到方案到真正完成操作，还隔着执行和确认两步。

**方案二，把保护动作交给独立的本地回路。** 第 3 毫秒检测到越限，第 4 毫秒发出保护指令，第 9 毫秒收到设备进入安全状态的反馈。第 10 毫秒，模型所在的慢回路才接到告警，开始查找原因、整理时间线、起草复核建议。

现在把第二个方案里第 9 毫秒的反馈抹掉。屏幕上应该写什么？只能写“已请求保护，状态未确认”，并继续禁止新动作。这一行日志的区别，正是前面学过的“提议、执行、收据”在实验台上的具体含义。
:::

| 控制回路 | 教学示例中的时间尺度 | 执行主体 | 职责 |
| :--- | :--- | :--- | :--- |
| 快回路 | 毫秒级 | 本地控制器、独立保护装置或可编程逻辑控制器（PLC） | 执行限位、保护、心跳监测。常规反馈控制如 PID 也在本地运行，不能代替独立保护。 |
| 慢回路 | 一次模型调用可能需 0.5–5 秒，也可能更长 | 宿主调度器与模型 | 读取汇总、解释异常、安排复测、请求人工复核。 |

所谓**快慢双回路**，就是把表中两项职责分开。即使把慢回路的网络拔掉，快回路也应该能独立完成自己的工作。我们在这里用模拟器练习分工。普通 Python 进程、优先队列、一次按时完成的测试都不能保证真实装置的响应上界。真机的保护标准取决于具体设备与实验室的风险评估，参见第 19 章。

![同一组任务的三条时间线：串行 15 秒、整批 9 秒、异步 7 秒及迟到报告](../assets/diagrams/13-sync-vs-async-timeline.svg)

## 13.2 点三杯奶茶，为什么会等出三种不同的时间？

假设你给同学点三杯奶茶。店里只有一位店员负责录单，每杯录单花 1 秒。后厨有三台机器，分别做 A、B、C 三杯，制作时间为 6 秒、2 秒和 4 秒。机器之间互不影响。我们从你开始点单算起，到三杯都做好为止。

先别急着套公式。用手指沿着上图走一遍，问问自己，**店员录第二杯的时候，第一台机器开工了没有？**

| 店员如何安排 | A 开工 → 做好 | B 开工 → 做好 | C 开工 → 做好 | 全部做好 |
| :--- | :--- | :--- | :--- | ---: |
| 做完一杯，再录下一杯 | 1 → 7 | 8 → 10 | 11 → 15 | 15 秒 |
| 三杯全部录完，后厨一起开工 | 3 → 9 | 3 → 5 | 3 → 7 | 9 秒 |
| 录好哪一杯，那台机器就开工 | 1 → 7 | 2 → 4 | 3 → 7 | 7 秒 |

把奶茶换成三份扫描报告，店员换成负责依次生成请求的模型，三台机器换成各自独立的工位，就得到了下面的计算。把生成并发出第 i 个请求的时间记作 $G_i$，工位收到请求后的执行时间记作 $E_i$。实际经过了多少秒叫**墙钟时间**，就像拿着秒表站在柜台边计时。

### 从三杯推广到 n 份请求

**第一行，同步串行（Sequential Sync）。** 每个任务都要先花 $G_i$ 秒发出，再等 $E_i$ 秒。各段没有重叠，把所有时间加起来。

$$L_{\text{sync}} = \sum_{i=1}^{n} G_i + \sum_{i=1}^{n} E_i$$

**第二行，整批并行（Batch Parallel）。** 先把请求全部准备好，再一起开工。三台机器的时钟同时开始走，所以后半段只看最慢的那台。若模型一次生成整批请求，下式第一项要换成实测的整批生成时间。

$$L_{\text{batch}} = \sum_{i=1}^{n} G_i + \max_{1 \le i \le n} E_i$$

**第三行，非阻塞异步流水线（Future-Based Async）。** 第 i 个任务只需等第 1 到第 i 份请求生成完毕，随即开始自己的工作。括号里的加法算出每个任务的完成时刻，最外面的最大值找出最后交卷的那一个。
   $$L_{\text{async}} \approx \max_{1 \le i \le n} \!\left(\sum_{j=1}^{i} G_j + E_i\right)$$

:::intuition 那么，程序里的 Future 到底是什么？
奶茶还没做好，店员就递给你一张写着“取餐号 01”的小票。你可以拿着它继续点单，等听到叫号再去取。类似地，`asyncio.Future` 是一个用来接收未来结果的对象。任务还在运行时，你先拿到这个对象，稍后再通过它取得结果，或者得知任务为什么失败。

模型不能直接拿着 Python 对象跨网络通信。宿主可以给它分配一个编号，例如 `launch_scan(station="A")` 先返回这样一张“小票”。

```json
{"status": "PENDING", "future_id": "fut_A_01", "eta_s": 6.0, "hint": "任务已在后台启动，可继续派发其他独立工位或等待事件通知"}
```
小票是应用自己设计的消息。模型拿到它以后，可以继续安排 B、C。假如下一个任务要求“把 A 的计数除以积分时间”，小票上的 6 秒能拿去除吗？不能。`eta_s` 是预计还要等多久，连计数值都还没有拿到。要等 A 成功返回，核对这次测量的实际积分时间与单位，才能计算。
:::

:::example 再算一遍，最长的任务应该先发吗？
把 $G_1=G_2=G_3=1$、$E_A=6$、$E_B=2$、$E_C=4$ 代回三条公式。串行是 $(1+6)+(1+2)+(1+4)=15$ 秒，整批并行是 $3+\max(6,2,4)=9$ 秒，异步按 A、B、C 发出则是 $\max(1+6,2+2,3+4)=7$ 秒。

再试试按外部执行时间从长到短派发，也就是**最长处理时间优先（LPT）**。把顺序改成 A、C、B，三份报告分别在第 7、6、5 秒完成。换成最短优先 B、C、A，则分别在第 3、6、9 秒完成。

如果你急着看 B 的诊断，最短优先让你第 3 秒就能看到。要是你想尽早收齐三份报告，先发 A 更合适。还要留意，A、B、C 和 A、C、B 都能在第 7 秒收齐，最优排法可能不止一种。
:::

### 为什么先发长任务能缩短最后一份报告的等待？

假设只交换相邻的两个任务，前面的工作已经用去 $t$ 秒。短任务 S 和长任务 L 的执行时间满足 $E_S \le E_L$。若先短后长，最后完成的是 L，结束时间为 $t+G_S+G_L+E_L$。交换后只需看两项：

- L 结束于 $t+G_L+E_L$，省去了等 S 派发的时间。
- S 结束于 $t+G_L+G_S+E_S$，也不晚于原来的最后时刻。

这次交换没有改变后面任务的派发时刻。如此反复，把所有“短在前、长在后”的相邻任务逐一交换，就得到按 $E_i$ 降序的一个最优顺序。

这个论证允许每次派发耗时不同，前提是它与次序无关，工位足够、任务相互独立，暂且忽略重试和结果汇总。假如三杯奶茶都要用同一台封口机，就得再算排队时间。实验里多台设备共用一台光源，也要重新检查这个前提。想进一步了解模型怎样在等待工具时继续生成请求，可以对照 [AsyncLM](https://arxiv.org/abs/2412.07017) 和 [AsyncFC](https://arxiv.org/abs/2605.15077)。

下面先将执行时间设成 6、2、4，核对最后完成的时刻，再交换滑块的值试出最快拿到第一份报告的排法。开启迟到模拟时，留意哪些结果还可提交。

[[widget:async-scheduler]]

## 13.3 结果已经算完，为什么还不能用？

[Gaia2](https://arxiv.org/abs/2602.11964) 把智能体置于会自行演化的环境，用写入动作检验执行过程。[Async-RBench](https://arxiv.org/abs/2610.32429) 在 200 道可执行任务上控制后台报告到达的时机。作者测试的 9 个系统在该协议下，异步送达时平均成功率为 26.0%，整批送达为 29.7%。这项比较提醒我们，缩短等待与提高交付率需要分别验证。它没有证明所有异步程序都会降低成功率。

想象一下，下午四点收到一封信，信里写着“设备一切正常”。你会马上让助手恢复扫描吗？先看看落款。信也许是上午寄出的，下午两点设备已经出了故障。对照程序的事件记录，可以把“这封信什么时候到的”再分细一点。
- **`completion_ts`（实际完成时刻）**：后台工位干完活的真实时间；
- **`enqueue_ts`（入队时刻）**：消息被投递进总线的时刻；
- **`delivery_ts`（送达时刻）**：主智能体真正读到这份报告的时刻。

假设 A 在第 1 秒根据第一版校准表 `v1` 开始计算。第 5 秒，B 发现校准有误，换成了 `v2`。第 10 秒，A 的结果终于到达。即使它的计算一步都没错，拿它覆盖当前状态仍会把旧的校准结果带回来，这叫**迟到覆盖（Stale Overwrite）**。

怎样让程序自己识别这种情况？给每份校准表标上版本号 `epoch`。发任务时，在工单上抄一份当时的版本，叫 `issued_epoch`。更换校准表时，由负责这份状态的程序把版本号加一。交卷时先核对工单上的版本与当前版本是否一致。

$$\text{版本检查通过} \iff \text{report.issued\_epoch} = \text{current\_epoch}[\text{report.domain}]$$

若版本小于当前值，就是旧报告。若大于当前值，先查版本来源或存储是否不同步。两者都只留档，不写入当前业务状态。匹配后还须查重复、授权、质量与故障闭锁。比较与写入须在同一个受保护操作里完成，否则两步之间可能又发生改变。

:::example 逐秒复盘：哪份报告仍然有效？
假设平台同时管着两台相互独立的工位 `dom_a` 和 `dom_b`，开局版本向量为 `epochs = {"dom_a": 1, "dom_b": 1}`：
- `t = 0.0 s`：并发派发两个常规扫描任务——任务 A（发往 `dom_a`，带邮戳 `issued_epoch = 1`）与任务 B（发往 `dom_b`，带邮戳 `issued_epoch = 1`）；
- `t = 2.0 s`：快回路报告 `dom_a` 温度超限并锁定。宿主记录一次故障，递增 `epochs["dom_a"]` 到 2，`dom_b` 仍为 1。队列里的 P0 是告警通知，实际保护不等出队。
- `t = 4.0 s`：工位 `dom_b` 的任务 B 完成返回，核对 `1 == epochs["dom_b"]`，仍然保留 B 的有效结果；
- `t = 7.0 s`：即使 A 的旧报告写着“正常”，`1 < 2` 使其只能归档为 `STALE_DROPPED`。即便收到版本 2 的正常报告，也无权自动解除闭锁。
:::

:::tip Python 细节：测耗时为什么用 `time.monotonic()` 而不用 `time.time()`？
本机测耗时可用 `time.monotonic()`，两次读数相减，不受系统墙钟回拨影响。它的起点没有统一日历意义。跨主机日志另记 UTC 时间、来源、序号和任务 ID，不能直接比较两台机器的单调时钟读数来判定先后。
:::

**试着给两条日志排序。** 假设两台计算机用网络时间协议（NTP）校时，各自的绝对时刻仍可能有 5 毫秒误差。A 记录为第 100 毫秒，B 为第 106 毫秒。把它们画成区间就是 [95,105] 和 [101,111]，两者相交，不能单靠这两个时间戳判定顺序。若 B 的结果携带 A 刚签发的任务编号，才有额外的因果证据。对需要精确相对时刻的光子符合实验，第 20 章直接使用同一时间基准下的合成标签，切勿把普通网络日志当成光子时间标签。

## 13.4 从单工位到多工位

如果实验室有两张光学台，干脆给每张台安排一位“值班员”。别人无权直接改它的记录，要办事就往它的信箱里交工单。值班员一次处理一张，记录本始终由它保管。这样的对象叫 **Actor**。日后要查“谁改了 A 台的状态”，就从 A 的信箱和记录本查起。

有了值班员，还会遇到四个很具体的问题。

1. **A 台的网络断了，B 台也得等吗？** 给每个工位各自的队列、超时与重试额度，B 就能继续处理自己的事。这是“一台设备一个 Actor”的用意。
2. **普通工单排了几百张，告警也要等吗？** 给故障通知标 P0，预警标 P1，常规报告标 P2，归档标 P3。优先队列先取数字最小的那一张。但值班员手头正在做的事不会自动被打断，实际保护必须有独立通道。
3. **两台共用一台仪器，谁先用？** 让使用者先领一张有有效期的借用单。到期后还想再使用，需要重新获得授权。这就是租约，有效期常写作 TTL。下面还会讨论旧借用单为什么必须在设备入口复核。
4. **每秒收到一千份读数，助手读不过来怎么办？** 可以让上游按下游的处理能力放慢发送，这叫背压。也可以把普通读数按时间窗口合并，保留最新值、极值、均值和方差。异常告警要单独送出。

### 动手复现迟到与重复

下面只演示**已收齐的一批通知**怎样出队。`(priority, seq, ...)` 先比较优先级，再用唯一的入队序号打破平局。工位 A 和 B 各有自己的版本，二者又都依赖上游同一份光源校准。只需把这份校准看成两项任务共享的配置文件。代码在单一消费者里更新状态，比较与写入之间没有 `await`。

```python
import asyncio

async def replay():
    now = {"A": 1, "B": 1, "source": 1}
    halted, seen, accepted = set(), set(), []
    queue = asyncio.PriorityQueue()
    # (优先级, 入队序号, 事件 ID, 工位, 发起版本, 光源版本)
    for ev in [(2, 1, "scan-A", "A", 1, 1), (2, 2, "scan-B", "B", 1, 1),
               (0, 3, "fault-A", "A", 1, 1), (2, 4, "scan-B", "B", 1, 1)]:
        await queue.put(ev)
    while not queue.empty():  # 生产者已经结束，才可以据此退出
        priority, seq, uid, station, version, light = await queue.get()
        if uid in seen:       # 本例保证重复 ID 的消息内容相同
            print(uid, "duplicate")
            continue
        seen.add(uid)
        if priority == 0:
            halted.add(station)
            now[station] += 1
            print(uid, "halted")
        elif (version, light) != (now[station], now["source"]):
            print(uid, "stale")
        elif station in halted:
            print(uid, "locked")
        else:
            accepted.append(uid)
            print(uid, "accepted")
    return accepted

assert asyncio.run(replay()) == ["scan-B"]
```

预期顺序为 `fault-A halted → scan-A stale → scan-B accepted → scan-B duplicate`。若把当前光源版本改成 2，A、B 的旧读数都失效，断言也会提醒你修改预期。真实事件 ID 若相同却内容不同，应记录冲突。连续接收消息时用明确的结束信号，队列暂时空了不代表采集结束。

### 检查过一次，拿到锁后为什么还要再查？

把 `asyncio.Lock` 想成共享仪器间唯一的一把钥匙。你排队前看了一眼门口的牌子，写着“可以使用”。等了两秒才拿到钥匙，其间恰好有人把牌子翻成“故障停用”。如果你拿起钥匙就开门，排队前那一次检查便失去了作用。这种**检查时刻与使用时刻不一致**的问题，常写作 TOCTOU。

另一个陷阱是自己拿着钥匙，又去排队等同一把钥匙。`asyncio.Lock` 不允许同一任务反复获取，程序可能一直等下去，形成死锁。

下面的例子使用 Python 3.11 及以上版本。初读可以先看最下方 `trial()` 的三件事：启动慢任务、等它真正开始、模拟收到故障。再回头在 `run_exclusive` 中找一找，`safe_halted` 出现了几次？每次都防住了哪种情况？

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
                except (asyncio.CancelledError, Exception):
                    # 已启动操作的结果不明，先锁住后续写入，再把异常交还调用者
                    self.safe_halted = True
                    raise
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
        return {"action": "CANCEL_REQUESTED", "resource": self.resource_name, "reason": reason}

# 同一个文件继续，模拟正在运行的任务中途收到故障
async def trial():
    guard = LeaseResourceGuard("A")
    started = asyncio.Event()
    async def slow():
        started.set()             # 通知外部，已经开始工作
        await asyncio.sleep(60)   # 可以被取消的等待
    job = asyncio.create_task(guard.run_exclusive("scan", slow))
    await started.wait()
    print(guard.emergency_stop_bypass("overload")["action"])
    try:
        await job
    except asyncio.CancelledError:
        print("协程确认取消")
    print((await guard.run_exclusive("again", slow))["ok"])

asyncio.run(trial())
```

运行时应依次看到 `CANCEL_REQUESTED`、协程确认取消、`False`。最后一项表示故障后新工作被拒绝。这里的超时从尝试拿锁时开始计时，`asyncio.timeout` 会请求取消，清理过程可能更久。设备侧动作是否停止，需要独立确认。参见 [Python 任务取消语义](https://docs.python.org/3/library/asyncio-task.html#task-cancellation)。

:::tip 进阶阅读：分布式 TTL 租约与阻塞驱动
如果两位值班员在不同计算机上，各自的 Python 锁就管不到对方了。让外部协调者发放借用单。假设 A 拿到编号 41，随后掉线。到期后 B 拿到了 42 号。过了一会儿 A 恢复联网，仍拿着 41 号来发指令，该怎么办？

只要仪器入口已登记 42 号，就应拒绝 41 号。这个随授权递增、由资源端核对的编号叫 `fencing token`。若设备自己不能检查，就让所有写入都经过同一个能核验编号和有效期的代理。这样，续租、过期和真正拒绝旧写入才连得起来。

阻塞驱动占住事件循环时，程序甚至可能来不及发出取消请求。把阻塞工作放到单独线程或进程能改善调度，但取消等待也不会撤回外部动作。对结果未知的写入先闭锁、核对回执与设备状态。让独立的硬件保护与心跳看门狗处理宿主失联。
:::

### 背压与窗口事件合并（Coalescing）参考实现
若每秒输入 1,000 个读数，模型每秒只读一份摘要，该怎样保留尖峰？下面用一秒窗口汇总，时间由调用方送入，便于重播测试。读数先经过独立的保护路径，下面的 P0 只表示给慢回路的额外通知。

```python
import math

class WindowCoalescer:
    def __init__(self, interval=1.0):
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("窗口宽度须为有限正数")
        self.interval = interval
        self.start = self.previous = None
        self.count = 0

    def flush(self):
        if not self.count:
            return None
        row = dict(count=self.count, latest=self.latest, low=self.low,
                   high=self.high, mean=self.mean, variance=self.m2/self.count)
        self.count = 0
        return row

    def push(self, t, x, threshold):
        if not all(math.isfinite(v) for v in (t, x, threshold)):
            raise ValueError("读数无效，暂停自动处理")
        if self.previous is not None and t < self.previous:
            raise ValueError("须按同一时钟的采样时间排序")
        self.previous = t
        closed = None
        if self.count and t - self.start >= self.interval:
            closed = self.flush()
        if not self.count:
            self.start, self.low, self.high = t, x, x
            self.mean = self.m2 = 0.0
        self.count += 1
        self.latest = x
        self.low, self.high = min(x, self.low), max(x, self.high)
        delta = x - self.mean
        self.mean += delta/self.count
        self.m2 += delta*(x - self.mean)
        return closed, ("P0" if x >= threshold else None)

w = WindowCoalescer()
print(w.push(0, 2, 5))
print(w.push(0.2, 6, 5))
print(w.push(1.2, 3, 5))
print(w.flush())
```

运行前先猜一下，第二次 `push` 时只过了 0.2 秒，能收到告警吗？能，读数 6 已经超过阈值 5。于是前两次依次返回 `(None, None)` 和 `(None, 'P0')`，第三次才结算上一窗口。

再验算一下摘要。2 和 6 的均值是 4，各自与均值相差 −2 和 2。把偏差平方后取平均，得到方差 4。程序没有把所有读数装进列表，而是每次用新旧均值更新平方偏差和 `m2`。第二个点到来时，旧均值是 2，新均值是 4，所以这一项增加了 (6−2)×(6−4) = 8。再除以样本数 2，正好是 4。

最后一次 `flush()` 收下尚未满一秒的尾段。若采集持续进行，哪怕没有新点也要求准时发送，就要另加定时器。实际使用时还应单独保留原始数据，给慢队列设容量上限，积压时合并普通摘要并记录合并数。

### 异步回包 8 类常见冲突速查表

| 冲突情境 | 典型表现 | 确定性处置策略 |
| :--- | :--- | :--- |
| **迟到（Late）** | 任务启动于旧版本，新状态变更后才送达 | 核对 `issued_epoch < current_epoch`，仅记审计不覆写 |
| **重复（Duplicate）** | 网络重传导致同一回包到达两次 | 按 `call_id` / `event_id` 去重 |
| **乱序（Out-of-Order）** | 先发出的 B 晚于后发出的 C 到达 | 先按任务依赖与来源序号校验，时钟只作辅助 |
| **相互矛盾（Conflicting）** | 两路传感器对同一指标给出相反结论 | 标记 `conflict`，暂缓自动写入并升级诊断/复测 |
| **依赖未满足（Missing Dep）** | 下游报告早于其前置校准确认到达 | 暂存待决缓冲，满足前置状态后再消费 |
| **部分失败（Partial Failure）** | 3 路并发中 1 路超时、2 路成功 | 保留健康结果。只读请求可限额重试，写入先对账 |
| **已取消泄漏（Cancelled Leak）** | 上游已发 `P0` 取消，底层旧回包仍飘回 | 绑定任务句柄与 `epoch`，二次拦截丢弃 |
| **时钟漂移（Clock Skew）** | 不同主机时钟读数不一致 | 用依赖版本与递增序号判断因果，本机用单调时钟量时 |

## 13.5 压低慢回路自身延迟的四项实用手段

保护回路独立后，再优化慢回路带来的等待时间。
1. **复用前缀缓存**（第 03、08 章）。保持静态规则和工具顺序稳定，并测量缓存命中率。
2. **分级模型路由**。先用本地规则分类，再试小模型或高推理档位，分别记录错误与延迟。
3. **合并只读并发查询**：互不依赖的只读检查（查状态、读日志、查配置）尽量在单轮内并行派发；
4. **取消过期流**：关闭不再有用的解码流，记录服务端是否确认取消与实际计费，不能假定断开客户端后工作自动停止。

### 从调度实验走到交付评测

在根目录运行 `python labs/11_async_multi_agent.py --offline`。先别急着看最后的 PASS，试着翻译输出里的三个字段。

- `speedup` 是串行耗时除以并发耗时。若看到 1.77，说明这次串行耗时约为并发的 1.77 倍。你的机器上不必恰好也是这个数。
- `stale_dropped` 列出被拦下的旧报告。应该能看到 `station_a_old`，同时 B 台的正常报告没有被丢弃。
- `domain_isolation_ok` 把好几项检查合在了一起。打开 [S11 的 bus_passes](../labs/11_async_multi_agent.py)，沿着 `was_running`、`cancel_ack`、`denied` 和 `lease_fenced`，分别找出“当时正在工作”“协程回应了取消”“后续请求被拒绝”“旧租约无法继续写入”的证据。

还有一个 `blind_verifier_passed`，它回答的是“谁来检验做出来的东西”。下一章我们专门讨论这个问题。

比较两种调度方式时，让它们面对同一批任务、故障顺序和资源上限。分别记录第一份有效结果、所有结果到齐、独立验收完成三个时刻。假设方案甲在 7 秒到齐，因采用过期校准多复测了 5 秒，方案乙 9 秒到齐、1 秒验收。甲至少需要 12 秒，乙 10 秒交付。若甲根本未通过，保留失败与已花时间，不能只删掉慢样本再比较均值。

## 思考练习

<details><summary>思考练习 1（定量调度分析）：设 3 个任务的派发耗时均为 $G = 1\text{ s}$，执行耗时为 $E_A = 10\text{ s}, E_B = 1\text{ s}, E_C = 1\text{ s}$。在 Future 异步模式下，对比按 **LPT（最长处理时间优先：`A, B, C`）** 与 **SPT（最短优先：`B, C, A`）** 派发的总墙钟耗时差多少？</summary>

- **按 LPT（`A, B, C`）**：$L_{\text{async}} = \max(1+10,\; 2+1,\; 3+1) = 11\text{ s}$；
- **按 SPT（`B, C, A`）**：$L_{\text{async}} = \max(1+1,\; 2+1,\; 3+10) = 13\text{ s}$。

两者相差 2 秒。若目的是尽快拿到第一份报告，LPT 需要 3 秒，SPT 只需 2 秒。改了目标，排程选择也会改变。

</details>

<details><summary>思考练习 2（并发死锁诊断）：某系统用普通无超时 `asyncio.Lock` 保护一台共享设备。假设任务 1 持锁后在外部驱动调用中永久挂起；任务 2 随后申请该锁以读取急停状态；任务 1 还打算在持锁时等待一个同样需要这把锁的重连协程。请分别解释长时间持锁和等待重连这两种风险。</summary>

1. **持锁饥饿（Starvation）**：任务 1 永不释放锁，导致等待同一把锁的健康任务与急停监测全部无限阻塞。
2. **循环等待**。若任务 1 在持锁时等待重连完成，而重连又在等任务 1 释放锁，两者就不能继续。若任务 1 自己再次等待同一把锁，则是自死锁。

应让保护与安全状态监测走独立路径。常规请求限时，锁内避免再次申请同一把锁。超时后记录结果未知，检查设备是否完成动作，确认之前保持闭锁。

</details>

<details><summary>思考练习 3（版本粒度权衡）：假设平台上有两套物理上完全独立、无共享依赖的工位 `Station_A` 与 `Station_B`。如果只维护一个全局 `global_epoch`，只要 `Station_B` 每 2 秒更新一次就让 `global_epoch += 1`，会对耗时 6 秒的 `Station_A` 长任务造成什么影响？</summary>

这可能造成**活锁（Livelock）**，系统不断重试，却一直无法提交结果：`Station_A` 每次启动的 6 秒任务回来时，`global_epoch` 已被无关的 `Station_B` 推进了好几次，于是 `Station_A` 的合法结果次次被判定为 `issued_epoch < global_epoch` 而遭到丢弃。正确方案是按**任务依赖的资源分别维护版本号**（`epochs["dom_a"]`、`epochs["dom_b"]`、`epochs["shared_bus"]`），仅当存在共同依赖变更时才同步递增相关下游域的版本号。

</details>

:::summary 本章核心回顾
- **快慢双回路**：独立保护先处理故障，模型稍后诊断。发出取消请求、协程结束、设备进入安全状态要分别确认。
- **异步重叠与 LPT**：在本章的独立工位模型下，先派发执行时间最长的任务能最小化全部结果到齐的时间。第一份结果和最终验收时间要另算。
- **时序一致性**：区分 `completion_ts / enqueue_ts / delivery_ts`，以**资源域隔离的 `epoch` 版本向量**拦截迟到旧回包并保留无关工位的有效结果。
- **并发总线**：按设备隔离状态，按优先级出队。取消请求、租约过期和窗口汇总分别处理不同问题。
:::

延伸阅读：[Async-RBench (Zeng et al., 2026)](https://arxiv.org/abs/2610.32429)、[Gaia2 (Froger et al., 2026)](https://arxiv.org/abs/2602.11964)、[AsyncFC: Concurrency without Model Changes (Feng et al., 2026)](https://arxiv.org/abs/2605.15077)、[AsyncLM (Gim et al., 2024)](https://arxiv.org/abs/2412.07017)。
