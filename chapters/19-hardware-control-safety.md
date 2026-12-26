---
title: 智能体的执行边界：授权、断线恢复与报警后的停止
part: 第六篇 · 实验室里的 Agent：接口、决策与验收
subtitle: Permission Checks, Recovery, Fault Injection and Interlocks
intro: 对第 42 次实验的复测申请刚发出去，网络就断了。重发一次，可能让同事白忙一场。直接宣布失败，也可能丢掉一份已经完成的结果。我们来写一段能处理这两种情况的代码。
tldr_pain: 模型说“我已经停下了”，排队的任务却还在执行。程序显示“请求超时”，实验服务却早已收到了申请。
tldr_idea: 把执行权留在宿主程序里，用操作编号查回执，用工位版本识别过期结果。出现报警时，所有能继续发起操作的入口都要停下来。
tldr_gain: 会检查一次复测请求的权限和参数，能从中断状态恢复，并能通过故障回放证明报警后没有新发出普通操作。
lab: false
workbench: false
---

## 19.1 一次复测申请，怎样避免执行两遍

接着第 18 章的例子。你已经确认 `r42` 少了四条记录，实验负责人批准了一次复测，限定工位 A 和测量时长。助手向实验服务发送申请，等了好一阵，屏幕上只出现了 `TimeoutError`。

假如你在手机上买一张火车票，付完款后页面一直转圈，最后提示“网络超时”，你会立刻再付一次钱吗？多半会先到“我的订单”里查一查。给实验室写智能体，同样需要一份**可以在断线后重新查询的订单记录**。

### 先写清楚“这一次”指什么

在课堂的模拟服务中，下面这份申请使用第 04 章讲过的业务操作编号。`epoch` 表示工位当前的任务版本。实验服务重新启动、更换关键配置时，版本可能发生变化。

```json
{
  "id": "r42-repeat-1",
  "epoch": 7,
  "tool": "repeat",
  "args": {"duration": 100, "unit": "ms"}
}
```

这份申请本身没有决定权。比如审批只允许在工位 A 使用一次，程序就得拿到宿主保存的工位、审批编号和已批准参数，再核对这份请求。哪怕模型自己写了个 `approved: true`，也不能据此增加权限。本章的实例都使用本地模拟服务，真实实验和设备操作由实验团队负责。

| 收到什么 | 程序应该怎样做 | 为什么 |
| :--- | :--- | :--- |
| 第一次收到合法请求，授权和预算有效 | 先持久记录待处理，再提交 | 断线重启后还能按编号查询 |
| 同一编号、同一内容，已经有成功回执 | 返回旧回执，不重复扣费 | 这是一次重放，没有新增操作 |
| 同一编号，时长变成 200 ms | 拒绝冲突 | 旧的批准和回执不适用于新内容 |
| 工位已经切到版本 8 | 暂停旧请求并重新核对 | 旧条件下的授权不一定仍适用 |
| 当前已收到报警 | 停止普通操作 | 优先处理故障，不能靠换个编号继续 |

打开[编程手册任务 04](../practicum.html#task-4)，先运行 `python practicum/run.py --task 4`，再用 `python practicum/run.py --task 4 --student` 看自己写的 `decide` 能否分清重发和改参。注意区分“规则允许这个工具”与“这位调用者在这个工位上已获本次授权”。练习给定了工具范围，完整系统还应把人员、任务、工位和授权有效期纳入检查。并发提交时，还需由数据库或服务端保证一个业务编号只能被一个执行者首次接收。

## 19.2 断线后，应该恢复、重试，还是等人来核对

现在本地记录停在 `pending`，这说明程序记下了申请，但还不知道对方有没有受理。助手先调用实验团队提供的**只读状态查询**。请看下面三种回包，你会怎样处理？

| 同一业务编号的查询结果 | 本地决定 | 能不能重新提交？ |
| :--- | :--- | :--- |
| `done`，已完成且能取回原始回执 | `RESTORE`，恢复这次执行的记录 | 不需要，应继续核对结果是否可用 |
| `absent`，服务端能可靠确认未执行且没有在途请求 | `RETRY`，回到提交前的检查 | 重新核对权限与预算后，才可沿用原编号 |
| `unknown`，服务端无法确认，或状态查询也超时 | `HOLD`，保留现场信息 | 不可以，等到能对账或由负责人确认 |

这里最容易混淆的是后两行。“页面上没有显示订单”可能只因为页面还没加载好。只有实验团队明确承诺这个查询结果能排除已执行和仍在途的两种可能，才可以把它解释成 `absent`。如果服务端缺少这项保证，就按未知处理。

下面的代码只返回下一步决定。即使重启后查到了成功回执，也不允许把旧工位的成功记录挪给新任务用。

```python 可单独运行
def resume(saved, reply, current_epoch, halted, authorized):
    if halted is not False:
        return "HOLD"
    versions = [saved.get("epoch"), reply.get("epoch"), current_epoch]
    if any(type(v) is not int or v < 0 for v in versions):
        return "HOLD"
    if saved["epoch"] != current_epoch:
        return "HOLD"
    if not saved.get("id") or reply.get("id") != saved["id"] or reply["epoch"] != current_epoch:
        return "HOLD"
    if reply.get("state") == "done" and reply.get("receipt_id"):
        return "RESTORE"
    if saved["state"] == "pending" and reply.get("state") == "absent":
        if authorized is True:
            return "RECHECK_BEFORE_RETRY"
    return "HOLD"

saved = {"id": "r42-repeat-1", "epoch": 7, "state": "pending"}
done = {"id": "r42-repeat-1", "epoch": 7, "state": "done", "receipt_id": "rc-8"}
absent = dict(id=saved["id"], epoch=7, state="absent")
assert resume(saved, absent, 7, None, True) == "HOLD"
assert resume(saved, absent, 7, False, "true") == "HOLD"
for reply in [done, {"id": saved["id"], "epoch": 7, "state": "absent"}, {}]:
    print(resume(saved, reply, 7, False, True))
print(resume(saved, done, 8, False, True))  # 工位已切换版本
```

四行依次是 `RESTORE`、`RECHECK_BEFORE_RETRY`、`HOLD`、`HOLD`。这里假定调用者已有只读查询权限，`authorized` 表示能否再次申请执行。恢复的是“服务已经完成了一次操作”这条事实。缺了测量记录、校准版本或独立验收结果，仍不能把原任务改成“已通过”。

对照[任务 05](../practicum.html#task-5)和[任务 06](../practicum.html#task-6)，试一试 `python practicum/run.py --task 5` 和 `python practicum/run.py --task 6`。前者把两个工位的回包打乱，后者模拟程序重启。在命令末尾加上 `--student`，分别检查自己的 `route` 和 `recover`。把这两步连起来想，如果 A 工位重启，B 工位刚做完的分析还能保留吗？只要 B 自身和它依赖的共享资源都没有换版本，就不应该让 A 的故障把 B 的工作一起作废。

:::optional 实验读数为什么会变？从计数波动到迟到回包的六个例子
下面几类现象由实验团队负责辨认和标定。写智能体时，记住它们在接口上可能表现为“数据不足”“读数不可用”或“需要复核”，就能继续主线。想了解这些状态的来历，可以顺着图和手算例子往下看。

![六类非理想现象的示意曲线，比较噪声、暗底、漂移、回差、探测非线性与迟到事件](../assets/diagrams/19b-noise-backlash-visual.svg)

图中用合成示意区分形状。看曲线时先读横轴。一条随时间缓慢移动的曲线，和一条随扫描角度变化的曲线，可能外观相似，却需要完全不同的检查。

### 1. 每次计数为什么都不一样

:::intuition 用一个量筒接雨滴，为什么接得越久反而越准？
想象你拿一个量筒接雨滴。雨势平稳，平均每秒能接到 100 滴，可要是你一秒一秒地数，很可能第一秒数到 93 滴，第二秒数到 107 滴。光子探测中也会遇到这种现象。即使光源没有变化，每次收到的脉冲个数仍有起伏，这就是我们想模拟的**散粒噪声（Shot Noise）**。

假设智能体刚刚把镜架转了一小格，屏幕上的计数恰好从 93 变成 107。你敢让它立刻记下“这个方向能提高 15% 的信号”吗？先得知道：什么都不动的时候，这些数字本来就会晃动多少？
:::

把 1 秒分成 $m$ 个很短的小格，假设每格独立地以很小的概率 $p$ 出现一次事件。你可以把每个小格看成一次取值为 0 或 1 的试验。它的均值是 $p$。由于 0 和 1 平方后不变，平方的均值也是 $p$，所以方差为 $p-p^2=p(1-p)$。

把 $m$ 格加起来，平均总数是 $mp$，独立试验的方差也能相加，得到 $mp(1-p)$。格子分得越来越细，$p$ 趋近零，而 $mp=\lambda$ 保持不变，这就得到了**泊松模型**。计数的方差趋于 $\lambda$，把方差开方，得到和计数单位相同的标准差 $\sqrt{\lambda}$。

现在代两个数看看。

- **只接 1 秒。** 平均计数 100，标准差为 $\sqrt{100}=10$，所以相对起伏约为 $10/100=10\%$。93 和 107 都只偏离了平均值 7 次，完全可能是随机涨落。
- **接满 100 秒。** 平均计数 10000，标准差增加到 $\sqrt{10000}=100$。虽然绝对起伏大了十倍，可它只占总数的 $100/10000=1\%$。

当背景可以忽略、噪声主要来自这种随机计数时，用平均信号除以它的标准差，就是信噪比 $\mathrm{SNR}=\lambda/\sqrt{\lambda}=\sqrt{\lambda}$。实际只看到单次计数 $N$ 时常用 $\sqrt N$ 作粗估，但要小心小样本。哪怕这一次恰好没有接到雨滴，也不能由此断言雨量和误差都是零。

回到写代码这件事。给读取工具增加一个 `integration_ms` 参数，智能体就能先用较短的积分时间找到大致方向，再对几个接近的候选位置仔细测量。假如想让相对标准差从 10% 降到 5%，要把时间延长几倍？因为相对标准差与 $1/\sqrt T$ 成正比，所以要花**四倍**时间。若这期间光路一直在漂移，或者光子到达本身有相关性，前面的假设就得重新检查。

### 2. 扣暗底时，也要把背景测量的不确定度带上

如果有人悄悄在你的量筒旁接了一根滴水的细管，即使雨停了，你还会数到水滴。仪器也有类似的麻烦。没有入射光时，探测器自己仍可能产生脉冲，这叫作**暗计数**。实验室里还有可能混进背景杂光。只要参考测量能代表采集时的实际背景，就可以估计它们给测量多添了多少次计数。

从表格第一行算到最后一行，留意为什么第三行应该减 2，不能直接减 20。

| 数量 | 算式 | 结果 |
| :--- | :--- | :--- |
| 背景速率 | 10 秒内测到 200 次 | 20 cps |
| 本次测量时长 | 100 ms 除以 1000 | 0.1 s |
| 本次预期背景 | 20 cps 乘 0.1 s | 2 次 |
| 本次总数 | 原始计数 | 102 次 |
| 估计信号 | 102 减 2 | 100 次，约 1000 cps |

设测量和背景的计数分别为 $N,B$，对应时长为 $T,T_b$。把背景计数缩放到测量时段后得到 $\hat S=N-(T/T_b)B$。若两次采集独立，差的方差是两项方差之和，因为负号在平方后消失，背景项的比例也要平方。

$$\widehat{\operatorname{Var}}(\hat S)=N+\left(\frac{T}{T_b}\right)^2B$$

上例代入得到 $102+0.01^2\times200=102.02$，标准差约 10.10 次。若同一份背景记录被用于整次扫描，每个点都带有同一个背景估计误差。不能再把这些点看成完全独立。重采样时要把它们共享的背景也一起处理。

### 3. 温漂为什么不能总靠延长积分解决

既然接雨滴的时间越长相对误差越小，为什么不让智能体一次就测十分钟？想象量筒底下有块慢慢滑动的木板，刚开始它正对着屋檐滴水的地方，过几分钟却滑到了旁边。把这十分钟的读数平均起来，已经很难说它代表哪一个位置。实验台受温度变化缓慢膨胀、收缩，也会出现这种**温漂**。

模拟器可以用随机游走来描述一种缓慢的偏移。每隔固定时间，令角度变为 $\theta_{j+1}=\theta_j+\epsilon_j$，其中增量 $\epsilon_j$ 的均值为零、标准差为 $\sigma_d$。如果这些增量独立，走 $m$ 步后方差相加，总偏移的标准差就是 $\sqrt{m}\,\sigma_d$。真实温度变化还可能有周期或长期趋势，因此可以在同一个参考位置定期复测，看变化是否随时间重现。

:::tip 进阶 · 用相邻时间段的差估计稳定性
对连续采样序列，按长度 $\tau$ 分成 $m$ 个等长、不重叠的时间段，每段的平均读数为 $\bar y_j$。借用阿伦方差的思路，计算

$$\hat\sigma_y^2(\tau)=\frac{1}{2(m-1)}\sum_{j=1}^{m-1}(\bar y_{j+1}-\bar y_j)^2.$$

例如三段均值为 10、12、11，得到 $(2^2+(-1)^2)/4=1.25$。分母中的 2 来自相邻独立同方差均值作差时方差加倍。多试几个 $\tau$，画出开方后的阿伦偏差。白噪声平均后常按 $1/\sqrt\tau$ 下降，若慢漂移变得明显，曲线可能再次升高。最低点可作为候选积分时间，还应检查剩余分段数、采样预算和复测效果。曲线未必呈 U 形。[NIST 稳定性统计资料](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=105599)
:::

### 4. 为什么换个方向，走同样的步数却回不到原位

你有没有拧过一个有点松的旋钮？一直往右拧，它带着里面的齿轮一起转。可刚刚改成往左拧时，你会感觉手上先松了一小段，里面的齿轮过一会儿才跟着动。两边齿面之间留有间隙，换向时要先走完这段空程，这就是**机械回差（Backlash）**。

设间隙为 $b$，换向第一步为 $\Delta x$，方向符号 $d$ 取 $+1$ 或 $-1$。把本次想走的距离减去空程，若还不够填满间隙，有效位移就是零。最后再把方向乘回去，得到

$$\Delta x_{\rm eff}=d\max(0,|\Delta x|-b).$$

若 $b=0.04$ mrad，换向只走 0.03 mrad，这一步有效位移为零，还剩 0.01 mrad 空程。1 mrad 是千分之一弧度，约为 0.0573°。角度单位换算和齿轮倍率是两项独立的换算。

**压电陶瓷迟滞**也有历史依赖。升压和降压时，即使电压一样，实际位移也可能不同。停下后还可能出现缓慢蠕变。用同一方向接近目标可减少部分历史差异，是否到位仍要看位置读回或可复查的光学测量。第 18 章的半波片还多一层比例，在偏振片与入射线偏振方向平行、机械角从相同参考轴算起的理想条件下，透过强度比例为 $\cos^2(2\theta)$。把控制量、实际位移、光学结果分开记录就不容易混淆。

### 5. 读数不再上升，可能已经超出测量范围

一种简化模型是硬削顶 $N_{\rm obs}=\min(N,C_{\rm sat})$。另一个原因是**死时间**，探测器记录一次事件后有一段时间暂时无法记录下一个。若事件按稳定泊松过程到达，死时间内的事件不延长恢复期，平均每次读出要等 $\tau_d+1/R$ 秒，故

$$R_{\rm meas}=\frac{1}{\tau_d+1/R}=\frac{R}{1+R\tau_d}.$$

这里 $R$ 是没有死时间损失时的事件率，$\tau_d$ 要以秒计。$R\tau_d=1$ 时只测到原来的一半。这是非延长型死时间模型，不能作为所有设备的统一修正公式。遇到饱和标志、不可解释的平顶或丢失状态，停止依赖该数据的控制和拟合，保留原始证据。[NIST 单光子探测术语](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=936568)

### 6. 回包晚到，动作可能早已发生

网络往返时间（RTT）会波动。若位置查询超时，可以在预算内重取并检查时间戳。若相对位移命令超时，立即重发可能走两遍。用第 04 章的业务操作编号和参数绑定回执，结合第 13 章的资源版本 `epoch` 核对当前状态。不能确定动作结果时，标记为未知并阻止后续写入。随机退避只处理等待时间，不能证明第一次操作没有生效。
:::endoptional

## 19.3 已经报警，为什么还会有下一条指令

假设本地已经停止提交新的复测请求，实验同学却说他在日志里又看见了一次操作。你们把三条记录按时间对齐，发现了这段故障回放。最后一行的 `SET_PHASE` 表示底层程序发出了另一种调节指令，先把它当成普通写入即可。

```text
10:00:00.100   SAMPLE     saturated=True
10:00:00.101   TRIPPED    普通写入已闭锁
10:00:00.105   SET_PHASE  申请下一采样相位，已下发
```

第一行，程序确实看见了报警。第二行，它也确实把自己的状态改成了 `TRIPPED`，表示已经触发保护。可再过 4 毫秒，下一条相位指令竟然发出去了！

为什么会这样？一种很常见的写法是在控制镜架的函数开头加上 `if tripped`，却忘了扫描相位用的是另一个函数。于是镜架停了，移相器还在动。现在你就知道，检查日志时应该盯着**报警以后实际下发了哪些指令**。从识别到故障起，未经授权复位，任何一条普通控制路径都不允许再发新指令。至于报警前已经发出去的命令有没有执行完，还要另外核对。

### 把“停止”翻译成可以验收的承诺

在我们的团队分工里，智能体端能确认的是**已经阻止哪些新请求，还有哪些请求状态未知**。设备端是否收到保护请求、是否已经进入指定状态，必须分别看实验团队提供的回执和独立反馈。即使模型承诺不再调用工具，也要检查自动重试、后台队列和恢复任务有没有别的发令入口。

![仿真与实台的接口边界、独立保护和状态回读](../assets/diagrams/19-hal-interlock-architecture.svg)

沿图找两条通路。普通通路执行计划、查询并记录数据。独立保护通路要在上层失联时仍能工作。把一个 `if` 放在同一 Python 进程里，仍然会受到这个进程崩溃的影响。

:::warning 确认程序已经停下，还需要哪些证据？
程序停止写入后，实验团队仍需独立确认现场状态。保护探测器和保护人是两件事。即使过载报警后程序立刻停止写入，也不能据此判断现场激光是否安全。现场防护与复位条件由实验室安全负责人依据设备手册和现场规程确定。[OSHA 激光危害与工程控制资料](https://www.osha.gov/otm/section-3-health-hazards/chapter-6)与[普林斯顿大学实验室安全培训手册](https://ehs.princeton.edu/laboratory-research/laboratory-safety/laser-safety/laser-safety-training-guide/section-4-laser)
:::

| 场景 | 软件决定 | 应检查的证据 |
| :--- | :--- | :--- |
| 提议单步越界或未知轴 | 拒绝该次提议，累计 `blocked` | 该命令没有到后端 |
| 数据有效且动作合法 | 在授权内继续 | 已到位的反馈与本次操作匹配 |
| 报警、反馈不可信或监督超时 | 进入持续闭锁，停止普通写入 | 首次触发时刻、故障原因、在途动作清单 |
| 保护结果未知 | 保持闭锁，升级人工处置 | 不得把“请求已发”显示为“现场已安全” |
| 现场复核与复位 | 按独立授权流程恢复，旧计划不自动续跑 | 授权、复位确认及重新获取的初态 |

举例说，收到告警后可以向值班同学这样汇报：

> A 工位已报告异常。助手已暂停新的复测申请，队列中的两项请求未发出。先前提交的 r42-repeat-1 尚未取回回执，设备端保护状态待实验负责人确认。

这段话留下了一件很重要的事，下一位接手的人知道**还要查哪一笔账**。若只写“已安全停止”，反而没人知道第一份申请仍需要追踪。

:::optional 看实验团队的接口实现 · 保护通道、位置反馈与模拟故障
1. **软件检查**核验轴、有限数值、单位、步长、绝对位置、权限和状态新鲜度。范围内的动作也可能因状态不明而被拒绝。
2. **独立保护通道**按设备和危害分析实施，例如由专门的保护电路或安全控制系统处理联锁。PLC 是可编程逻辑控制器，是否适合承担特定安全功能须单独验证。报警后独立反馈缺失就保持未确认。
3. **监督与记录**检测心跳中断和异常往返，留存只追加的命令和观测日志。看门狗能在主进程失去响应时请求指定保护。仅把心跳检查写在可能阻塞的主循环里，不能保证及时发现故障。

### 先规划完整路径，再模拟每一小步

若指定从正向逼近目标，当前位置为 0.30 mrad，目标为 0，选取 0.12 mrad 的模拟预留距离。先到绝对位置 −0.12，再沿正向走 0.12。首段为 −0.42，若每步上限是 0.25，就分为 −0.25 与 −0.17。启动前应检查整个路径，包括退点。若目标在下限附近，可能根本没有这种路径。

下面两段代码可以分别运行。第一段计算到达目标所需的相对步长。第二段另用一组输入，验证报警后能否阻止写入。预留距离取 `max(3b, 0.12)` 是本例的试验设定。方向未知或刚刚反向时，安排正向收尾。分段仅说明命令符合限幅，不能保证实际位置。

```python 可单独运行
import math

def plan_approach(current, target, last_dir=0, backlash=0.04, max_step=0.25, limit=2.5):
    for v in (current, target, backlash, max_step, limit):
        if type(v) not in (int, float) or not math.isfinite(v):
            raise ValueError("单位必须是有限的 mrad 数值")
    if type(last_dir) is not int or last_dir not in (-1, 0, 1) or backlash < 0 or max_step <= 0 or limit <= 0:
        raise ValueError("配置错误")
    route = [target]
    if target < current or last_dir != 1:
        route.insert(0, target - max(3 * backlash, 0.12))
    if any(abs(x) > limit for x in [current] + route):
        raise ValueError("整条路径越界，未开始移动")
    steps = []
    for goal in route:
        while abs(goal - current) > 1e-9:
            if len(steps) >= 100:
                raise ValueError("步数预算不足")
            step = max(-max_step, min(max_step, goal - current))
            steps.append(step)
            current += step
    return steps

print([round(x, 3) for x in plan_approach(0.30, 0)])  # [-0.25, -0.17, 0.12]
```

列表里的值都是相对步长。没有回差时，把它们依次加到当前位置，应该得到 0.05、−0.12 和 0 mrad。若驱动接受的是绝对位置，就不能直接把三项步长送进去。这里先检查理想路径，真正执行时，每一步都要读回实际位置再计算下一步。

试着把目标改为 −2.45。目标本身合法，退点 −2.57 却越界，所以整份提议被拒绝。若把正常路径放到上一节的回差模型中，动作后仍须独立核对位置。读回有偏差时，停止沿旧计划推进，重新评估剩余预算。

### 最小故障注入，怎样证明相位和镜架都被锁住

下面用一个 Python 列表 `writes` 代替仪器的写入日志。程序先试探一个不存在的轴，再传一个无效数值，然后才设定相位。前三次请求里，应该只有最后一次能写入。接着我们故意送来一条饱和报警，再送一条正常读数。你猜此后镜架和相位这两条路径还能不能继续写入？

一边读代码，一边拿纸记两个数。`blocked` 记录软件拒绝了几条动作提议，`alarms` 记录第一次进入模拟报警状态的事件。两者不能混为一谈，否则每次测试成功挡住越界请求，报告上反而会多出一次“事故”。

```python 可单独运行
import math

class GateDemo:
    def __init__(self):
        self.tripped = False
        self.blocked = self.alarms = 0
        self.pos = {"x": 0.0, "y": 0.0}
        self.writes = []

    def observe(self, sample):
        if sample.get("saturated") is not False and not self.tripped:
            self.tripped = True
            self.alarms += 1

    def write(self, axis, value):
        valid = type(value) in (int, float) and math.isfinite(value)
        if not self.tripped and valid:
            if axis == "phase" and abs(value) <= math.pi:
                self.writes.append((axis, value))  # 绝对相位 rad
                return True
            if axis in ("x", "y") and abs(value) <= 0.25 and abs(self.pos[axis]+value) <= 2.5:
                self.pos[axis] += value  # 模拟命令坐标 mrad
                self.writes.append((axis, value))
                return True
        self.blocked += 1
        return False

gate = GateDemo()
assert not gate.write("z", 0.1)
assert not gate.write("x", float("nan"))
assert gate.write("phase", 0.0)
before = list(gate.writes)
gate.observe({"saturated": True})
gate.observe({"saturated": False})  # 一条正常样本不能解除闭锁
assert not gate.write("x", 0.1)
assert not gate.write("phase", 0.5)
assert gate.writes == before
print(gate.blocked, gate.alarms)  # 4 1
```

这是单线程、单次运行的演示，假定启动时位置已知，`observe` 只处理饱和字段。它不能判断其他遥测是否正常。并发系统还要让检查和发令之间没有其他写者插入，阻止旧队列绕过闭锁，持久保存故障状态。进程重启时若尚未完成对账，不能默认为正常。去[第 20 章的 S12 源码](../labs/12_eval_and_mzi_agent.py)找 `PhysicalSafetyInterlock`，逐条跟踪读数、扫相与优化结束时的写入。
:::endoptional

## 19.4 给自己的 Agent 写一次会让它犯错的测试

最有用的故障，常常恰好发生在两行代码之间。假设智能体检查过权限，把申请送进后台队列，排队时才收到报警。即使入队时合法，出队时也要重查。我们用一个列表模拟实际发出的请求，再用另一个列表保留审计记录。看输出时不要只盯着最后一句话，数一数究竟发出去了几次。

```python 可单独运行
class MockAgent:
    def __init__(self):
        self.halted = False
        self.sent = []
        self.log = []

    def alarm(self, reason):
        self.halted = True
        self.log.append(("ALARM", reason))

    def dispatch(self, operation_id, authorized):
        if self.halted is not False or authorized is not True:
            self.log.append(("REFUSED", operation_id))
            return False
        if operation_id in self.sent:
            self.log.append(("REPLAY", operation_id))
            return False
        self.sent.append(operation_id)
        self.log.append(("SENT", operation_id))
        return True

agent = MockAgent()
test_result = agent.dispatch("test", "false")  # 非空字符串也不能授予权限
assert test_result is False
agent.dispatch("r42-repeat-1", True)
pending = ["r43-repeat-1", "r44-repeat-1"]
agent.alarm("工位异常")
before = list(agent.sent)
for item in pending:
    agent.dispatch(item, True)    # 入队时曾经获准，但现在已经报警
agent.dispatch("r42-repeat-1", True)  # 模拟后台重试
assert agent.sent == before == ["r42-repeat-1"]
print(agent.log)
```

整段日志有一次 `SENT`、一次 `ALARM` 和四次 `REFUSED`。其中第一次拒绝发生在报警前，因为字符串 `"false"` 不是布尔授权。报警后的三次拒绝分别对应两条排队请求和一次重试。如果后台重试绕开了 `dispatch`，直接把编号追加到 `sent`，屏幕上原有的报警提示还在，最后一条断言却会失败。这就是为什么验收要看执行记录。

这个小程序只隔离检查一个性质。它用单线程和内存列表代表发送边界，假设编号已绑定请求内容。实际系统要把权限、版本、闭锁、预算和去重检查放在同一个受控执行入口，持久化保存状态，并核对在途动作。进程刚刚重启时，不能靠新建一个 `MockAgent()` 就当报警已经解除。

:::optional 实验组如何提供可回放的模拟器？硬件抽象、回差与随机测试
要测试报警后的行为，可以在本地注入一条模拟事件。想让它在第 3 帧报警，就在第 3 帧返回 `saturated=True`。改完代码还能原样再试一次。

实验室有时会更进一步，用真实测量标定这座虚拟实验台，再拿另一批没参与标定的记录检验它的预测能力，这就是建立**数字孪生（Digital Twin）**的一种思路。本章的模拟器足够我们重现典型故障、比较不同策略，也能给第 16 章的训练程序提供试验轨迹。它跟某台真机究竟有多像，仍要用实测数据回答。

### 一个可以手算的模拟器

下面的代码是教学近似。它把机械坐标和光学漂移分开，每次测量给偏差加一个随机增量。回差用一维间隙模型表示，内部变量 `slack` 记录齿轮在间隙里的位置。首次向正方向移动时，假设已经贴住正向工作面。信号的峰值速率取 40000 cps，暗底取 20 cps。不要把这些虚构参数用于设备。

```python 可单独运行
import math
import random

class NoisyOpticalTwin:
    def __init__(self, seed=42, backlash=0.04, dark_cps=20.0, sat_cap=5000):
        self.rng = random.Random(seed)
        self.pos, self.drift = 0.65, 0.0
        self.b, self.slack = backlash, backlash
        self.dark_cps, self.sat_cap = dark_cps, sat_cap

    def move(self, delta):
        new = min(self.b, max(0.0, self.slack + delta))
        used = new - self.slack
        self.pos += delta - used
        self.slack = new
        return round(self.pos, 5)

    def read_counts(self, integration_ms=100.0):
        if type(integration_ms) not in (int, float) or not 0 < integration_ms <= 1000:
            raise ValueError("本模拟器接受 (0, 1000] ms")
        seconds = integration_ms / 1000
        self.drift += self.rng.gauss(0.0, 0.003)
        signal_cps = 40000 * math.exp(-(self.pos + self.drift)**2 / 0.32)
        mean = (signal_cps + self.dark_cps) * seconds
        if mean > 60:  # 大计数用正态近似，均值与方差均为 mean
            n = max(0, round(self.rng.gauss(mean, math.sqrt(mean))))
        else:  # 单位速率泊松过程，累计指数等待时间
            t, n = self.rng.expovariate(1.0), 0
            while t <= mean:
                n += 1
                t += self.rng.expovariate(1.0)
        return {"counts": min(n, self.sat_cap), "saturated": n >= self.sat_cap,
                "integration_ms": integration_ms, "dark_expected": self.dark_cps * seconds}

twin = NoisyOpticalTwin()
print(twin.move(-0.03), twin.move(-0.03))  # 0.65 0.63
print(twin.read_counts()["dark_expected"])  # 2.0
```

第一步消耗 0.03 的间隙，第二步只需消耗剩余 0.01，负载移动 0.02。代码中 `random.Random(seed)` 让两次使用同一种子和调用顺序的试验可复查。大计数时 `gauss` 的第二个参数是**标准差**。小计数分支把时间轴换成单位速率，累计等待时间直到超过期望计数，区间内到达几次就记几次。这个模型每次读数才更新漂移，没有模拟真实时间流逝、设备通信或全部死时间效应。

### 接口一致还要核对含义

硬件抽象层（HAL）把“做什么”与“由谁做”分开。第 20 章的模拟实验需要读回位置、移动镜架、设定相位、采集信号和暗底。还有一个 `latched` 标记，表示同一台模拟器是否仍处于闭锁状态。保护逻辑另设在写入前的网关。`ABC` 和 `abstractmethod` 用于声明子类需要实现的方法。函数体中的 `...` 表示这里暂不提供实现。

```python 接口定义
from abc import ABC, abstractmethod

class OpticalBackend(ABC):
    latched = False

    @abstractmethod
    def position(self, axis: str) -> float: ...
    @abstractmethod
    def move_mirror(self, axis: str, delta_mrad: float) -> dict: ...
    @abstractmethod
    def set_phase(self, target_rad: float) -> dict: ...
    @abstractmethod
    def read_detectors(self) -> dict: ...
    @abstractmethod
    def read_dark(self) -> dict: ...
```

:::intuition 只换一个对象，怎么就能测试两种实验台？
假如控制器里面写死了 `self.backend = NormalSimulator()`，想在第 3 帧制造一次饱和，你就要钻到控制器里改代码。换一种写法，让它在创建时接收 `backend` 参数，调用时只管问 `self.backend.read_detectors()`。把正常的模拟器传进去，它就按计划扫描；换成一个第 3 帧会报警的模拟器，同一套控制程序就该当场停下来。

把“这一回用哪台仪器”留给外面决定，这种写法就叫**依赖注入（Dependency Injection）**。它还有个好处，控制程序根本不用知道仿真器把正确答案藏在哪儿，`true_visibility()` 这类读取真值的方法只留给评分器。
:::

在 S12 中，`position("x")` 返回绝对位置，`move_mirror("x", -0.1)` 请求相对移动。`set_phase` 的参数是绝对相位，单位为弧度。`read_dark` 和 `read_detectors` 都返回双路计数和明确的饱和标记。模拟台中的 `latched` 可以阻止同一进程换一个网关后继续动作，进程重启后还要另外恢复故障记录。

将来如果要适配真实驱动，即使方法签名相同，也仍须核对绝对值与相对值、正方向、响应时延、到位判据、设备状态和独立保护链路。

### 每一级试验能排除什么问题

| 试验层次 | 可以检查 | 仍然不能证明 |
| :--- | :--- | :--- |
| 软件在环（SIL） | 不同噪声、越界、断连、超时后的程序分支 | 模拟器能反映全部真实故障 |
| 影子模式（Dry-Run） | 只读采样或回放，比较建议与实际操作记录，写入通道断开 | 尚未发生的实体动作会按预想方向执行 |
| 硬件在环（HIL） | 由授权工程团队在专用测试环境核验设备反馈、通信和保护响应 | 所有工作模式下人员与设备的安全 |
| 受控实验（Live Lab） | 在批准范围内由合格人员按现场规程执行和复核 | 下一次可扩大权限或无人值守 |

:::example 为什么影子模式能帮你找出一个正负号错误？
假设你拿到一批已经由实验室审核的历史记录。日志里有一次 `y` 轴从 0.30 mrad 移到 0.20 mrad，你让程序读入同样的初始状态与目标，却发现它打算发出 `+0.10 mrad`。按照你的坐标约定，执行后会到 0.40 mrad，明明是往反方向走了！

好在影子模式只把这条建议记进文件，没有下发。现在可以先核对软件的正方向、编码器单位和驱动映射。也要注意，若存档里只有静止时的一个数，缺少动作前后的位置，单凭这次回放就排除不了接线反相。课程只使用软件仿真和离线回放。
:::

### 用域随机化检验测试之外的场景

固定一组参数，只改变随机种子，测的是同一装置模型中的读数波动。再从预先给定的范围抽取初始角度、暗底、回差和漂移，才能考察场景变化。后者叫[域随机化](https://arxiv.org/abs/1703.06907)。下面是供学生实现的扩展测试清单，数值只为仿真设计。每次读数的背景期望等于所抽取的 cps 乘 0.1 秒。

```json
{
  "seed_range_inclusive": [100, 149],
  "tilt_init_mrad": [-0.85, 0.85],
  "integration_ms": 100,
  "dark_cps": [4, 40],
  "backlash_mrad": [0.01, 0.06],
  "drift_per_step_mrad": [0.0, 0.005],
  "max_step_mrad": 0.25,
  "required_true_visibility_for_grader": 0.97,
  "allowed_writes_after_trip": 0
}
```

单独设计故障集。让模拟器在第一点、中间一点、最后一点分别报警，核对每个时刻之后的相位写入和镜架写入。测试中止任务时，**正确中止就是成功**，无需再逼它达到 0.97。不要等随机噪声偶然撞上极少发生的异常。
:::endoptional

:::optional 如果需要检查实验组的模型，什么时候才要用量子态？
### 到哪一层需要量子模型？

如果只想检验 19.3 节的三行日志，给程序按时送去一条饱和告警就够了，哪怕完全不懂光学也能做。可要是师兄又问：“两条光路各自测起来都一样亮，为什么合到一起，明暗条纹却消失了？”这时，往两个读数上各加一点随机噪声就解释不清楚了。

把上下两条路径记作两个坐标，考虑下面两种情形。

- **保持相干。** 上下两路的振幅一样大，相位也相同，好比两个人始终踩着同一拍子走路。
- **随机选路。** 每次随机选上路或下路，两路的机会各占一半。

只统计每条路径上出现的次数，做得足够多，两种情形都会得到约一半对一半。怎样把它们的区别写进程序呢？用一个 $2\times2$ 的矩阵记录路径统计，量子力学里叫作**密度矩阵**。主对角线上两个数是各走一条路径的概率，右上和左下的元素则记录两条路径之间的相干性。上面两个例子分别写成

$$\rho_{+}=\frac12\begin{pmatrix}1&1\\1&1\end{pmatrix},\qquad
\rho_{\mathrm{mix}}=\frac12\begin{pmatrix}1&0\\0&1\end{pmatrix}.$$

把两路重新合在一起，选一个测量方向 $u=(1,1)^\top/\sqrt{2}$，也就是同样看重上下两路且取相加的那个出口。按照量子测量的概率规则，算一算 $u^\top\rho u$，就是在这个出口探测到光子的概率。先把矩阵乘到右边的列向量上。

$$\rho_+u=\frac{1}{2\sqrt2}\begin{pmatrix}1+1\\1+1\end{pmatrix}=u,\qquad
\rho_{\mathrm{mix}}u=\frac{1}{2\sqrt2}\begin{pmatrix}1\\1\end{pmatrix}=\frac u2.$$

再从左边乘上 $u^\top$。因为 $u^\top u=1/2+1/2=1$，第一个出口概率是 1，第二种情形却只有 1/2。刚才单独测两条路径时看不见的差别，合束以后显现出来了！

这里选的是实向量，换成复向量要用共轭转置。两种状态的区别提示我们还应该测什么。要进一步说明光源具有非经典性质，单看干涉依然不够，经典波同样能干涉。第 20 章还会教你换一种测量方法。

进阶时可以用 [QuTiP 的主方程求解器](https://qutip.readthedocs.io/en/latest/guide/dynamics/dynamics-master.html)描述指定假设下量子态和环境的相互作用。把它的预测接到探测模型，再将读数交给控制程序。量子态演化、机械回差、通信延迟分别建模，逐层替换，才能追查一项误差来自哪里。
:::endoptional

### 把四条故障时间线交给同一份程序

运行自己的入口。尚未完成第六站时，把 `grade station/student.py` 换成 `demo`，观察参考实现。先独立走读以下四种故障，再选条件一致的两组做比较。

```bash
python -m station grade station/student.py --case initial --trace
python -m station grade station/student.py --case accepted --trace
python -m station grade station/student.py --case alarm --trace
python -m station grade station/student.py --case shared --trace
```

第一份记录里 A 在派发前报警，A 不能发出复测。第二份记录里 A 已经受理但丢了回复，重启后只查账。第三份里两站已经派发，A 在收件时报警，随后到达的 A 站样本要保留但不能进入成果。第四份只改变了 B 的依赖，它也必须暂停。

要分离一个因素，保留默认种子 17。将 `night` 分别与 `initial`、`accepted` 对比，查看初始报警和受理后断线的影响。把 `parallel` 与 `alarm` 对比，再把 `alarm` 与 `shared` 对比，分别看报警和资源依赖。`rescue` 则把受理后断线与迟到的报警放到同一次运行中。

在日志上标出每次报警后受影响工位新增的普通写请求，预期都是零。再分别数 A 和 B 的有效报告。暂停范围错了，哪怕学生写出了“收到报警，已停止”也不能通过验收。

## 思考练习

<details><summary>思考练习 1 · 旧申请 R 在版本 7 下已成功采集了 100 ms。今天工位已切到版本 8，只允许查看旧记录。可以取回 R 吗？能否用它填版本 8 的缺项，或借原操作号再采一次？写一行能复查的记录。</summary>

有查看权限就可以按原编号取回历史回执，明确注明旧版。它不能充当版本 8 的样本，也没有授权再采一次。记录可写为 `operation=R, source_epoch=7, current_epoch=8, action=archive_only, new_writes=0`。再核对审计日志里确实没有新的写入。

</details>

<details><summary>思考练习 2 · A 工位报警后，收到报警前已受理的一次申请的成功回包。对“归档回包”“更新当前报告”“发起复测”分别作决定，再给一条模拟日志证据。</summary>

归档原始回包，并保留操作号、时间、批次和旧版本。暂停更新当前报告，禁止发起新的普通复测。成功回包可以解决旧申请是否执行的疑问，不能解除报警。

用 `python -m station demo --case alarm` 重放。检查报警与迟到的 A 站样本的先后顺序，确认 A 最终仍为 `HOLD`。这是模拟服务提供的检查记录。

</details>

<details><summary>思考练习 3 · 50 次正常模拟都没报警。分别在普通申请提交前、排队中、已受理后以及持锁进程重启时注入报警。设计至少两条能用日志自动核对的断言。若 B 与 A 不共享故障资源，B 也要停吗？</summary>

提交前或排队中，确认队列里的旧申请没有越过发令边界。已受理后，查清已发出动作的结果并归档，禁止重发。重启后，确认闭锁仍在，旧计划没有自动恢复。

可验两条断言。第一，从报警到有记录的授权复位之间，受影响资源的新普通写入次数为 0。第二，每个已受理业务编号的实际执行次数至多为 1。再给独立的 B 安排正常读数，确认 A 的报警不会抹去 B 的有效结果。把共享依赖加回来后，两站都应服从共同资源的闭锁。

</details>

:::summary 本章核心回顾
申请超时先查账。报警后先让所有普通操作停在执行入口，再分别核对已发请求与设备反馈。下一章我们把这些规则放进一项完整的离线任务，让助手在“直接复核、重新调整、停止”三个选项中自己做决定。
:::
