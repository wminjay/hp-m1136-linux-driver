# 进程代理的读取、关闭和期限中断窗口修正

验证：**2026-11-08 15:26:35 +08:00**。新增8项测试，**全套867项Python测试通过，0失败/错误/跳过**。本轮是已有合成provider的边界修正，不是新的生产launcher或Linux设备provider。

## 先复现，再修复

检查上一阶段代理的部分初始化和收尾路径后，新增8项测试直接对原版运行，得到**5个断言失败、3通过、0错误**。完整日志保存在`tests-before-fix.log`，原运行文件事先保存至`baseline/driver_reimplementation/scanner_process_provider.py`。

### 1. 消耗性读取结果未知后不再读取

管道read会消耗字节。原版若实际read已完成但返回被中断，或把结果追加到回复缓冲时中断，`collect_late()`仍会尝试下一次read。这样剩余字节不再有已确认的连续前缀，不能继续按原帧边界解析。

现新增只读事实`facts['read_outcome_unknown']`：在read前置为未知，只有结果通过检查且完整追加后才清除。可确认的BlockingIOError无字节结果可以清除；可见中断、错误或追加中断保持未知。`collect_late()`、底层receive及dispose均不能越过该状态；已有前缀保留为诊断，不修补或重新归属丢失字节。

两个回归分别覆盖：真实pipe read后注入KeyboardInterrupt；真实read后在bytearray追加完成处注入中断。后一种保留24字节头，但仍不根据部分Python状态擅自解除未知。测试driver显式要求worker退出并取得自己的waitpid回执，代理保留至driver进程退出；不声称不确定结果均已就地清理。

### 2. close的未知状态先于尝试标记

原版先把名字写入`_close_attempted`，再进入包围close的try。若在标记写入后、try之前中断，重入收尾会看到“已尝试、无未知标志”，跳过尚未执行的close，并可能错误标记`closed=True`。

现先置`_close_unknown=True`，再写尝试标记并调用close，仅在正常返回后清除。未知状态阻止任何后续close，不重试可能已复用的fd。

测试在标记插入后精确注入中断，确认管道仍未关闭；只在fixture中对自己的worker发送SIGKILL并回收，随后dispose必须拒绝，不能把未关闭管道报为已关闭。生产代理没有新增发送信号的逻辑。

### 3. readiness返回后再次核对期限

原版在select前检查期限，但select返回时即使时限已过且fd ready，仍可能发起一次read/write。现于每次select返回后、实际I/O之前再次检查原绝对期限。

两个回归使用真实管道/readiness及受控单调时钟，在等待返回处跨过期限，验证后续os.read/os.write调用次数为零。不是声称测试了某种特定内核调度迟延，也不保证Python可抢占原生调用或消除检查后被抢占的所有窗口。

## 另外三项验证

- 首个管道set_blocking已生效、返回被中断：代理仍在保留表中，可发现并显式收尾。
- 第二个管道配置失败：第一个已配置的部分实例仍保留，不自动杀进程或关句柄。
- 已知BlockingIOError不误作消耗性读取结果未知；有界等待后正常取得原回复。

这些只覆盖**已获得可信Popen对象之后**的初始化。Popen创建本身的部分启动、未知PID、内部fork/exec阶段异常、安全权限/路径策略及生产launcher仍未解决。

## 结果与修订记录

- 新8项＋上一进程阶段31项：39项通过；同样39项在仅7个运行模块/3个测试文件的隔离目录通过。
- **867项全套通过**。同一新测试模块的完整AST不变，换回原版代理在隔离目录重跑，仍为8项中5个预期断言失败/0错误，不是导入、fixture构造或接口缺失造成的错误。
- 旧原生映射24普通/23 ASan+UBSan场景，以及既有10/20/15/22场景的普通/ASan+UBSan/TSan产物核对哈希后重跑；3个检查器正向故障控制仍产生预期诊断。**没有新native/sanitizer构建，未把这些结果当作Python代理或整个CPython的检查器验证。**
- 上一阶段116份源码/工具/基线中115份不变，仅下列代理有显式修订；旧测试模块、worker、InjectedReader、私有日志和C源码均未改。
- 当前119份源码快照，62原始证据、17份历史验证JSON、34参考资料、26既有原生产物及上一阶段持久合成证据均核对。累计7条源码修订链可追溯。

唯一旧文件修订：

```text
driver_reimplementation/scanner_process_provider.py
旧 dc65475cc3b7804ee2fd2c8a9677082c54a4ae76a49628dcf59a8b13bac52382
新 27e7eec15c6d2ee9fad8c23b8a937c8417bff298403d9cea96e0252dfdb91d17
```

[validation.json](validation.json)、[validation-first.json](validation-first.json)；成功运行目录：`runs/20261107-232622-171735/`。原版、首轮失败、修复后日志及隔离旧版失败全部保留，没有运行旧固定输出验证器改写历史。

```sh
.venv/bin/python tools/validate_process_boundary.py
```

## 范围不变

本轮仅本机合成子进程、管道和匿名映射测试；没有新增外部源下载、Pi连接、USB/usbmon/netlink/sysfs访问、捕获、扫描、设备命令、安装部署或服务调整。Darwin arm64/Python3.13.5实际执行，Python3.11仅语法解析，Linux/Pi/Windows运行及Pi1/整页性能未测。

`capture_complete=False`保持不变。子进程回执不是内核usbmon注销或USB完成证明；文件字节一致也不是捕获完整/断电耐久证明。详见[前一阶段](../process-provider/REPORT.md)和仍未批准执行的[捕获计划](../usb-contract/CAPTURE-PLAN.md)。安全launcher、真实Linux provider/身份监测和全驱动其他模块仍需继续开发；现有打印扫描仍使用HPLIP/HP插件。
