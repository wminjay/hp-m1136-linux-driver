# 扫描会话—抽象传输的受限同步桥接

日期：2026-11-07。**新增67项测试，全套454项通过，0失败/错误/跳过。**
详细时间、环境、源码哈希见 [validation.json](validation.json)。

## 本轮实现与范围

- 新增 [`scanner_bridge.py`](../../../driver_reimplementation/scanner_bridge.py)：`ScanBridge`拥有一组事务模型/抽象通道，统一发送前校验、期限、错误与取消处理。
- 新增 [`scanner_bridge_demo.py`](../../../driver_reimplementation/scanner_bridge_demo.py)：正常、取消残行、迟到释放确认三个有限内存演示。
- 新增 [`test_scanner_bridge.py`](../../../test_scanner_bridge.py)、[`check_bridge_revision.py`](../../../tools/check_bridge_revision.py)、[`validate_scan_bridge.py`](../../../tools/validate_scan_bridge.py)。
- 对此前两个核心做了**有记录的公开接口扩充**，不再声称全部旧源码哈希不变，详见下文。

**全程Mac本地离线，没有联系Pi/打印机、执行原厂DLL/HP插件、扫描、修改服务或部署。** 仍只有内存后端，既有实机打印/扫描继续依赖HPLIP/HP插件。这不是原生USB驱动、完整扫描驱动或生产级服务调度器。

## 1. 单步调用与发送前约束

`begin()`先创建事务及总预算，再进行抽象claim；初始LOCK命令预算也包括claim耗时。不会在claim后自动发送LOCK。

`send(intent, explicit_header)`在时钟回调和任何读写之前验证：

- 必须是当前桥接实例实际返回的、尚未提交的`Intent`对象；不是仅比较数值ticket。别的会话中数值相同的意图、复制品、旧意图和已发待ACK的意图均拒绝。
- 完整主头必须由调用者显式提供并匹配操作、状态、负载长度；没有设备默认模板或猜测的job_id。
- 每次最多发送当前意图；SET仍分开32字节头/100字节体。不自动发送下一意图、重试短写或重发命令。

`poll()`只读取一帧；当前意图未发送时不读取，以免先消费本应由新命令解释的输入。完整正常帧交给事务模型，返回原`Delivery`及不可变`Frame`，不偷偷缓存/丢弃图像数据。

所有变更方法都有同步重入保护。后端/时钟回调不能在同一调用中重入cancel/send/close等操作。**这不是线程锁或安全沙箱**：只适用于单线程、独占使用本桥接及其后端的调用者；不能防止外部直接访问后端、私有对象或其他进程争用设备。

## 2. 最早截止时间与时钟

新增事务公开视图：`send_pending`、`last_time_ms`、`next_deadline_ms`。其中`next_deadline_ms`取命令、事件空闲和整体截止时间的最小值，NEW/DONE/FAILED时为None。

桥接在I/O前通过新公开方法`BoundedChannel.sample_time()`校验同一注入时钟，再检查事务期限，将最早期限交给实际通道调用。通道在开始回调前仍再次检查时间；测试覆盖“桥接预检后、实际写入前刚好过期”，此时**后端写入次数为0**，按确定未发送处理。

- claim耗时会消耗首次发送预算。
- 早到事件、重复cancel和单纯tick不会延长尚未完成的控制交换期限。
- 正常扫描事件可以按原模型刷新idle，但不能超过总期限。
- `tick()`只是本地时间检查，不是设备轮询/保活。
- 时钟故障处理只使用已经验证的时间观察，不为清理伪造“仍在期限内”的时间。

**桥接不能抢占阻塞回调，也没有后台计时线程。** 调用者必须驱动tick/poll；后端仍须兑现真实超时及完成/取消契约。cancel只在调用之间受理，不能即时打断正在执行的原生读写。

## 3. 错误与资源事实

写入回执先进入事务模型，之后才终止桥接：FULL但伴随错误/迟到仍保留可能的LOCK/START副作用；未知完成或中断按UNCERTAIN处理，不当作0字节。`KeyboardInterrupt/SystemExit`在保守记账后继续传播，不被换成成功或静默吞掉。

读取发生传输故障时：

- 原始/部分字节仍在`BridgeFault.transport_fault.received`中。
- 已settled的完整帧可以作为证据保留，但**不向图像消费者交付，也不推进事件状态或生成下一意图**。
- 只有已提交命令的匹配、零状态、空负载ACK才更新已知资源事实：LOCK→HELD、RELEASE→NONE；CANCEL确认不等于释放扫描资源。
- 因而完整迟到的RELEASE确认可以得到“scanner_ownership=none”，同时保持“phase=failed / outcome=failed / hard_stopped=true”。不误报成功，也不丢掉释放已确认的事实。
- 非零状态、错操作、非空负载、未settled的完整字节都不能冒充上述ACK。

普通协议拒绝和内容拒绝则保留原事务模型的清理规则。仅在原模型认为可信、通道仍可用时，调用者才能**显式**`request_cleanup()`、逐条send/poll。任何传输硬故障都阻止这种继续使用，不能拿协议层`cleanup_advice`证明坏通道仍可发送。

`failure`与`latest_failure`分别保留第一次故障和后续清理故障。一次失败后的清理完成可能是DONE但outcome仍FAILED。反过来，已确认的正常协议结束之后本地close失败，也不会抹掉原协议完成/释放事实；必须连同本地租约及桥接故障一起判断，不可只看一个枚举。

## 4. 取消、残留字节与显式关闭

桥接作为唯一发送者，可以证明尚未提交的LOCK/SET/START没有被发送。cancel此时可在本地记为NOT_SENT并撤回：未拥有扫描资源则结束，否则只生成RELEASE意图，不继续SET/START。

对已经提交的控制交换，取消仍等待相应ACK。进入扫描后取消产生CANCEL意图；确认CANCEL/Abort与确认RELEASE是不同步骤。排空的完整帧以`Delivery(kind='drained')`交回调用者，不删掉残行或暗中转成完整图像。

行处理保持独立：`RowAssembler`及原帧由消费者持有。消费者需要明确处理容量拒绝、残行和期望行数，并可调用`content_failed(reason)`；桥接没有自动spool、裁行、补白或图像编码。演示在EndPage后、读取EndJob之前核对行数。

`close_local(deadline)`只有终止/失败后才能调用，使用独立显式清理期限；**不发送扫描RELEASE**。底层仍禁止在可能有I/O在途时close。没有新增等待在途结束/解除隔离/重新打开接口的路径。

## 5. 三个隔离演示

见 [standalone-demo.json](standalone-demo.json)：

1. **正常**：命令`[0,7,2,1]`，两行像素`abc/def`、源字节`abcXdefY`均核验，设备资源和本地租约分别释放。另用25个确定随机种子改变读分片，输出源哈希一致。
2. **取消**：命令`[0,7,2,3,1]`；未完成行`abc`仍由行消费者持有，排空字节`X`仍由调用者持有，`image_complete=false`。
3. **迟到RELEASE ACK**：原命令仅各发一次；保留设备资源已释放的事实，但事务/桥接失败；之后显式本地close，没有自动恢复或重试。

这些都不是真实扫描消息回放，没有证明任何硬件设置模板有效。

## 6. 两处公开接口改版与历史证据

本轮有意修改：

- `scanner_session.py`：增加三个只读视图；抽出原ACK事实更新逻辑；`transport_failed(..., completed_frame=...)`可在失败、不推进状态的条件下记录匹配ACK事实。原调用形式保留。
- `scanner_transport.py`：增加公开`sample_time()`，避免桥接读取私有时钟/期限字段；原14个类方法的AST均保持一致。

修改前已保存 [baseline/](baseline/)；[intentional-revisions.json](intentional-revisions.json)记录旧/新SHA256与理由。**62份原始证据未变；此前41份实现/工具文件中39份未变、2份明确改版**。五个历史验证JSON哈希均保持原样，没有用454覆盖以前的112/183/238/314/387记录。

[revision-check.json](revision-check.json)另外比较旧/新Python事务模型：**1,000条确定随机轨迹、37,979次状态/错误比较一致**；包括正常流程前缀、错误、取消、清理及时间变化。它只验证有限输入上的旧Python接口回归，**不是原厂DLL/插件执行差分，更不是所有输入等价证明**。新桥接只使用事务/通道公开成员；没有增加新的原厂静态分析结论。

历史验证脚本绑定旧源码哈希，直接在当前改版工作树运行可能按设计拒绝这两处变化。当前使用下面的新验证器；复现旧阶段应使用各自的源码快照。今后的验证器也应沿显式修订记录处理哈希版本，不应把不同历史版本强行当成同一个哈希。

## 7. 验证与下一步

```sh
cd /Users/jamie/m1136-power-research
.venv/bin/python -m driver_reimplementation.scanner_bridge_demo
.venv/bin/python tools/validate_scan_bridge.py
```

- 原387 + 新67 = **454项**，无失败/错误/跳过；初测62项保留在`tests-first.log`，扩充后的全套及隔离日志另存。
- 新67项及三个演示在仅10个本项目运行模块的隔离目录中通过，不需要SDK清单或原厂文件。
- Python 3.13.5 / Darwin arm64运行；Python 3.11仅语法检查，没有Pi运行验证。
- 新桥接测试全为合成；完整回归依然包含较早管理协议的捕获回复。

下一优先项是原生传输的**在途I/O完成确认、缓冲区生命期和可验证的资源树回收契约**，先做受控适配/模拟，再考虑真实USB后端。尚缺设备身份、接口/服务独占、跨会话陈旧回复识别、真实模板、真实消息捕获与硬件取消/恢复验收；实机接入仍需另列可逆方案和明确授权。

全包打印编码、TWAIN/WIA、Windows ABI、SDK算法、UI/安装卸载目标继续按[验收矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)推进；本阶段不宣称整个驱动完成，也不宣称双团队clean-room或更改原材料许可。
