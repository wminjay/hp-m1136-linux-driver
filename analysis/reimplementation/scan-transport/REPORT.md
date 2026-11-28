# 扫描抽象传输、在途I/O与本地通道生命周期

日期：2026-11-06。**新增73项测试，全套387项通过，0失败/错误/跳过。**
机器、时间、哈希和命令结果见 [validation.json](validation.json)。

## 本轮交付及证据边界

新增独立标准库实现：

- [`scanner_transport.py`](../../../driver_reimplementation/scanner_transport.py)：有界抽象通道、类型化后端回报、写入回执和本地租约；没有真实USB后端。
- [`scanner_transport_simulation.py`](../../../driver_reimplementation/scanner_transport_simulation.py)：有限内存字节流、短读/短写/错误/耗时脚本，无线程或设备访问。
- [`scanner_transport_demo.py`](../../../driver_reimplementation/scanner_transport_demo.py)：内存读写→既有FrameDecoder→ScanSession→RowAssembler的有限演示。
- [`test_scanner_transport.py`](../../../test_scanner_transport.py)、静态检查及验证工具。

**没有连接Pi/打印机，没有新扫描、服务修改、部署或执行原厂二进制。** 既有打印/扫描仍依赖HPLIP及HP插件。这不是Windows DLL、SANE后端或完整USB适配器，也不是原厂失败路径的执行等价复刻。

## 1. 读写契约与预算

`BoundedChannel`仅调用注入的`claim/read/write/close`。当前唯一随项目提供的后端是内存模拟器；未来接真实后端不自动获得硬件操作授权。

- 读返回`ReadResult(data, eof, settled, error)`：不可变字节、明确EOF、是否已结束及有界错误标签分开记录。**零字节读不是EOF，也不是扫描完成。**
- `read_frame()`每次恰好读取一帧，不预读下一帧；按32字节主头和声明长度继续读取，复用既有分帧校验。任意短读可以继续，但期限不会随进展刷新。
- 默认负载上限16MiB、每次请求最多64KiB、每帧最多65,536次读调用、最多8次连续零进展；第9次零进展失败。正进展重置零读连续计数，但不重置总调用预算。
- 截止时间是注入的绝对单调毫秒值。传给后端的超时始终为正，默认单次最多30,000ms，配置最大3,600,000ms；**不会把0传入可能把它解释为无限等待的API**。
- **Python无法抢占阻塞的后端回调。** 实际硬超时、异步完成/取消确认和缓冲区生命期必须由真实后端实现；冻结假时钟测试仅验证调用次数预算，不是实机实时性证明。
- 读失败保留已观察字节。坏魔数、截断、超长声明、无进展、EOF及后端错误都不触发重同步/reset。违规超长返回的证据片段最多再取64KiB，并标记截断；这些预算不等于总RSS上限，也不约束外部后端/调用者持有的数据。
- 完整但迟到/伴随错误的、已settled的帧可以附在`TransportFault.completed_frame`中，**仍抛异常，不当成功交付**。未settled回报即使字节看起来完整也不提供此确认。

`write_segments()`只接收一或两段不可变正长度字节，每段最多64KiB，整个调用共用一个绝对期限。

| 回报 | 写入事实与行为 |
|---|---|
| 全部段的确切字节数均已settled | 回执可为FULL；不等于设备ACK或命令成功，伴随错误/迟到仍抛异常 |
| 首段确切0字节，且已settled | NOT_SENT；终止，不忙等重写 |
| 正短写、前段已发而后段0字节 | UNCERTAIN；记录已确认字节下界，不补发前缀/后缀 |
| 字节数未知、抛异常、回报无效或未settled | UNCERTAIN；不把未知计数当0，不自动重试 |

`intent_segments()`要求调用者提供**完整显式WireHeader**并匹配当前意图的操作、状态和负载长度。只允许本配置的LOCK/SET/START/CANCEL/RELEASE；SET分成32字节头和100字节体两次模拟写入，其余只有主头。保留全部未知头字，不生成设备默认值。

这只是结构绑定，不证明某个Intent确为会话当前待发票据，也不证明合成设置对硬件有效。没有实现生产调度器；调用者仍须在任何I/O之前检查会话、票据、独占状态与最早的命令/空闲/总期限，不能事后才让`record_send()`发现重复发送。

## 2. 四类事实不得混淆

1. 已确认传输字节数与不确定副作用；
2. I/O是否可能仍在途；
3. **本地**通道租约`NONE/HELD/UNKNOWN`；
4. `ScanSession`中的**设备扫描资源**`NONE/POSSIBLE/HELD`。

claim/close只有明确回报才能更新本地所有权。迟到的claim成功仍保留待关闭句柄；迟到但已确认的close成功仍保留“本地已释放”事实，同时操作报超时。关闭错误或例外不会假装已释放，也不会自动重复close。

未settled或无法确认完成的回调会隔离通道；不继续读写，也不调用close释放可能仍被使用的资源。写入段保留引用，但这**不是对任意原生后端内存安全的证明**：后端必须自己持有原生缓冲区直至完成。此受限版本没有在途完成收割/解除隔离接口，需要后续适配与外部恢复，不能通过修改私有状态或重建对象假装恢复。

明确已settled的故障后可以另给期限显式关闭本地通道；**它不发送协议RELEASE/CANCEL，也不改变设备锁所有权**。`cleanup_advice`只是协议模型的建议，不能证明出错的传输实例仍可执行该建议。

底层provider必须管理真实设备句柄、接口claim及部分初始化的完整资源树。`acquired=False, settled=True`必须意味着本次没有遗留的本地资源，而不仅是某次接口claim失败。当前模拟租约不是已经验证的libusb独占/接口释放实现。

## 3. 三个隔离演示

- **正常**：内存命令顺序`[0,7,2,1]`，实际调用内存后端的段长`[32,32,100,32,32]`；短读和零读经分帧/事务传到行处理，得到两行`abc/def`，源字节`abcXdefY`全部保留。设备释放ACK和本地close分别完成。
- **短写**：LOCK仅确认7字节，立即失败且不重试；之后显式关闭本地句柄。结果为`local_channel_lease=none`，但`scanner_ownership=possible`，不能宣传扫描资源已释放。
- **未结束写入**：LOCK计数0但`settled=False`，不是“未发送”；保留32字节段，不发起close，设备所有权仍可能存在。

另有测试把迟到完整ACK的证据显式交给原事务模型：它保留锁已确认的事实，同时保持超时失败、不产生下一条发送。此示例不等于已实现所有伴随错误ACK的调度政策。

## 4. 静态复核及有意不照搬的行为

[`transport-evidence.json`](transport-evidence.json)记录15条Windows指令、4个IAT/API名称及11项HPLIP参考源码片段。没有执行Windows代码、插件或libusb设备操作，也不是对Pi安装二进制的动态验证。

- WIA读函数`0x10003b80`和写函数`0x10003cb0`使用ReadFile/WriteFile、WaitForSingleObject、GetOverlappedResult。写等待常量`0x10003d14: push 0x7530`为30,000ms。
- `ERROR_IO_PENDING=0x3e5`、`ERROR_IO_INCOMPLETE=0x3e4`分支及`0x10003c2f/0x10003d55: push 1`对应后续等待完成路径；不能只看到前面的有限wait就认定整个函数有相同硬截止时间。
- 保存的HPLIP `musb.c`参考源码中，bulk读写包装返回`actual_len`而没有保留`libusb_bulk_transfer`的返回码；独立契约因此分开字节数、错误与settled。
- 写线程可给原生bulk write很长的72小时超时，外层条件变量等待超时后可能留下active writer。不能由“上层超时返回”推断“不曾发送/可以释放缓冲区”。
- `musb_raw_channel_write`会继续正短写的后缀，零进展则报错。新实现**有意不继续短写**，是严格配置，不声明这条路径与HPLIP等价。
- 参考源码包含零包等待、0秒转换为正超时、Marvell扫描`ff/ff/ff`接口选择；claim可能detach，release可能pthread_cancel并关闭接口。**本轮没有复制自动detach、清除halt、USB reset、取消线程或猜测其完成保证。**

这是选定指令和源码事实核验，不是完整控制流/ABI/竞态证明，也不是历史USB掉线根因的新结论。

## 5. 验证、修正和可重现记录

```sh
cd /Users/jamie/m1136-power-research
.venv/bin/python -m driver_reimplementation.scanner_transport_demo
.venv/bin/python tools/validate_scan_transport.py
```

- 最终：原314 + 新73 = **387项**；新73项及三种演示在仅9个本项目运行模块的隔离目录中通过，不需要原厂文件、SDK清单或真实扫描消息。
- **62份原始证据与35份此前实现/工具文件哈希未变**；四个历史验证JSON也保持原哈希。未修改此前运行核心。
- Python 3.13.5 / Darwin arm64运行；Python 3.11仅语法检查，未在Pi执行。
- 新增测试全部合成；全套回归仍包含较早管理协议的捕获回复，不能称全套都是合成数据。
- `tests-first.log`保存66项初测；`tests-new.log`保存68项扩充测试。首轮全验证为71新项/385总项，保存在`validation-first.json`、`tests-all-first.log`及`source-snapshot-first/`。
- 随后审查发现：有效后端错误标签可能被**后续分帧错误或时钟错误遮蔽**。补上标签传播及2项测试；在首版快照上运行这2项，得到预期的5个断言/子测试失败，保留于`regression-before-fix.log`。当前73新项/387总项已全部通过，见`validation-final-run.log`及当前快照；未用新版结果覆盖初版记录。

## 6. 尚未完成与下一步

优先补会话—传输的受限调度桥接：发送前票据检查、统一最早期限、完整但迟到/带错ACK的事实与失败传播，以及取消期间的交付/残留字节所有权。再设计原生USB后端的安全可中断调用、完成确认与资源树回收。

真实集成仍缺设备身份复核、服务/队列保护、独占/争用策略、有效设备模板、扫描通道原始消息捕获及回放、真实取消/释放/重复扫描验收。需另列可逆方案并取得操作授权，不能直接把内存后端替换为USB调用后运行合成演示。

打印编码、Windows ABI/TWAIN/WIA、SDK算法、UI、安装/卸载等全包目标仍按[验收矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)逐项推进。本轮不是双团队clean-room过程，也没有改变原材料许可。
