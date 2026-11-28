# 原生C资源树与线程/缓冲区生命周期：无设备验证

日期：2026-11-07。最终验证时间`2026-11-07T16:40:48.472696+08:00`。

**本轮实际执行了独立编写的原生C代码，不再只是Python内存模型；但资源provider和传输内容仍是合成的，没有真实USB后端。**

- 旧Python全套 **511项通过**，0失败/错误/跳过。
- 新增 **22个原生场景**：普通构建、ASan+UBSan、TSan均通过；每轮含**200次串行传输**压力验证。
- 仅三个自有C/头文件的隔离ASan+UBSan构建也通过同样22个场景。
- 三个独立的故意错误控制程序分别被ASan/UBSan/TSan检出，确认检查器实际工作。
- 没有访问Pi/打印机，没有USB库链接、原厂DLL/HP插件执行、扫描、服务修改或部署。现有实机路径仍依赖HPLIP/HP插件。

不同构建重复的是同一组22个场景，不计成66个不同场景；200次循环也不冒充200种独立功能。没有把不同框架合并成“533项完整驱动验收”。详见[validation.json](validation.json)。

## 新文件与接口

- [scanner_owner.h](../../../driver_reimplementation/native/scanner_owner.h)
- [scanner_owner.c](../../../driver_reimplementation/native/scanner_owner.c)
- [接口合同与运行说明](../../../driver_reimplementation/native/README.md)
- [原生测试](../../../test_scanner_owner_native.c)
- [验证器](../../../tools/validate_native_owner.py)
- [检查器故意失败控制源文件](../../../tools/native_controls/)

这是C11/POSIX、一个控制线程、一个context/device/interface及一个在途transfer的受限原型，不是Windows DLL、TWAIN/WIA/SANE实现或稳定FFI ABI。**未连接现有Python `BoundedChannel/ScanBridge`**，之前53份源码/工具均未改动。

## 1. 资源树和部分初始化

资源provider按明确ID提供acquire/release/inspect结果：句柄、HELD/ABSENT/UNKNOWN事实及错误码分开。测试provider真正分配/释放小型堆对象，保留可查询的注册表；它们不是实际USB对象。

- 初始化报错但已经持有device时，保留device及context，禁止继续初始化interface；随后按子→父顺序显式清理。
- UNKNOWN且没有可用句柄不等于未分配；父资源保持受保护，不能盲目close。
- 错误/错ID/句柄矛盾的回报保留为证据，状态保持不确定；provider确认资源状态后才继续本地收尾，不恢复失败使用路径。
- release已确认ABSENT但同时报错时，保留“本地已释放”事实与原错误，不回退为HELD，也不说整次操作成功。
- 不确定释放不能直接重试；可信inspect与释放是不同操作。明确仍HELD可由调用者另行请求释放，每节点释放/检查各最多8次，没有自动重试循环。
- 过期预算在provider调用前被拒绝；迟到回报的已知事实仍保留。回调收到正timeout及30秒单次上限，但必须由provider自行履行，核心不能中止卡住的任意函数。

ABSENT必须表示该节点无残余资源/异步使用者，不能仅根据NULL句柄认定。`inspect`的证明力来自可信provider对其全部资源的掌握，不是C类型检查或测试本身能证明真实OS资源状态。测试中的“外部清理后检查”仅清理模拟堆对象；没有执行真实外部设备恢复。

## 2. 不再把“函数返回”当成“线程结束”

原生测试专门让工作函数返回后，**真实pthread TLS析构函数继续等待并访问原缓冲区及interface对象**：

1. 控制线程提交写入，原生层先复制输入；随后修改调用者原始输入不改变工作线程看到的内容。
2. 工作函数返回，`callback_returned=true`，但TLS析构还没有结束。
3. 观察期限到达，只能报告未join；retire、释放interface和dispose均被拒绝。
4. 测试显式放行TLS析构，独立joiner真正完成`pthread_join`后才发布join确认。
5. 此后才允许retire传输并从interface向上收尾。

因此没有使用一个“回调返回”布尔值代替真实join。joiner可能阻塞，但**控制线程的观察不会无限跟随它阻塞**：有界等待条件变量，不做无期限的控制线程join。这只限制单次观察；本层未限制重复observe的总次数/总期限，仍须接上已有Python恢复预算，不能把单次有界说成整体恢复有界。

### 回执自身的寿命

joiner没有owner/transfer/provider指针，只持有worker标识和独立回执。控制者和joiner分别持有回执引用：发布worker已join后，控制者可以释放传输树；joiner的最后操作仍受自己的回执引用保护。这避免“发布完成后，通知线程还在摸已经释放的资源树”。

joiner是detached线程，worker才被实际join。回执计数归零不表示能从外部精确观测joiner最后一条指令或OS线程对象已消失，只证明受此模块计数的回执分配已释放；不扩大为任意第三方后台线程都已结束。

## 3. 取消、结果和数据

- 原生取消仅是**合作式主机标记**，不调用`pthread_cancel`，不发送扫描CANCEL/RELEASE，不做USB reset。
- 忽略取消的工作函数可以继续执行；观察超时仍保留原生缓冲区和整个父链，禁止retire。
- 工作函数最终报告部分数据和错误时，按有效累计count保留字节；测试保留`01 02 00 ff 63`五字节，输出容量不足时不部分写入，不把剩余容量补成图像。
- count未知、类型标志不合法或超过容量时，不导出未初始化缓冲区为扫描数据。原生线程已join这一事实仍可单独成立，允许明确本地收尾，不代表图像有效。
- 回调内部`pthread_exit`导致没有正常结果时，使用明确的“无有效结果”初始状态，不能因结构清零而看起来像成功。
- 即使调用者绕过observe直接retire，错误结果也会使owner停止后续submit。
- retire是显式数据销毁，不是自动保存；真实上层必须先保存可确认的原始数据和错误。当前原型不提供完整扫描图像归档或迟到帧重建。

本轮完全未发送扫描锁/释放命令；**本地资源树被清理，不能推出打印机扫描锁已释放**。

## 4. 线程创建失败、重入和身份

先创建joiner，再启动worker。如果joiner创建失败，worker尚未开始；如果worker创建失败，joiner获得“未启动”的bootstrap结果后结束，不再引用资源树。两条故障路径都经过真实线程/堆计数测试。

owner必须先置零、由固定控制线程调用；活动owner拒绝重新初始化，资源provider回调内的重入被拒绝。owner生成号与调用生成号区分旧/跨owner票据；重新dispose/init也不会复用旧owner生成号。它们不是协议job ID、认证令牌或进程隔离边界。

## 5. 22个原生场景

1. 父子释放顺序、重复已完成释放不再次调用provider。
2. 初始化报错但部分资源已经持有。
3. UNKNOWN且没有句柄，检查后才能收尾。
4. 错资源ID回报不被接受。
5. 释放结果不确定，禁止盲目重试和先释放父对象。
6. 已释放事实与错误标签同时保留。
7. 过期预算不进入provider。
8. 迟到初始化仍保留持有事实。
9. 工作函数返回不等于TLS析构/线程结束，及写入原生副本寿命。
10. 取消后的部分读取、容量拒绝及字节保留。
11. 旧/跨owner票据拒绝。
12. 非法计数不变成有效数据。
13. 两种pthread创建失败。
14. 合作式取消不强杀工作线程。
15. 清理次数上限与测试provider的明确外部清理证据。
16. 未dispose的owner不能被重初始化覆盖。
17. pthread_exit无结果不冒充成功。
18. 资源回调重入拒绝。
19. 非控制线程owner调用拒绝。
20. 未observe直接retire也不恢复失败owner。
21. 非法类型/大小参数不提交。
22. 同一资源树200次串行传输、复制及retire。

## 6. 工具链失败没有隐藏

最初Homebrew clang **20.1.2**的ASan+UBSan程序启动超时，TSan程序退出`SIGSEGV`。随后用**完全不含扫描代码的smoke程序**复核：同样在进入main前分别超时/退出-11。因此未把这两次尝试算通过，也未通过修改C逻辑掩盖检查器启动问题；原始日志和二进制保留。

改用现有 `/usr/bin/clang`（Apple clang **21.0.0**）后，三种构建均通过。没有安装、更新或替换默认编译器。

另外分别运行独立、故意错误的程序：

| 检查器 | 故意错误 | 实际诊断 |
|---|---|---|
| ASan | 已free的堆指针读取 | `heap-use-after-free` |
| UBSan | 有符号整数溢出 | `signed integer overflow` |
| TSan | 无同步的共享变量写入 | `data race` |

这三个子进程预期非零退出，不是驱动原型中的缺陷，也不计作通过的正常功能测试。ASan/TSan没有报告本轮所跑正常场景中的问题，**不等于所有可能调度/内存错误已经被形式化排除**；未声称运行了LSan或证明整个进程RSS归零。

## 7. 证据与复现

```sh
cd /Users/jamie/m1136-power-research
.venv/bin/python tools/validate_native_owner.py
```

- 初始16场景源码在`source-first/`，构建/运行日志为`build-first.log`、`run-first.log`；中间20场景的检查器尝试日志/二进制也保留，最终结论以22场景快照与最终日志为准。
- 新的重初始化/提前退出回归分别在旧C实现上产生预期断言失败，见`regression-before-fix-*.log`；旧/新测试编译时使用一致版本的头文件，未制造C结构布局不匹配来伪造失败。
- 最终源码快照`source-snapshot/`，正常/检查器构建`final-*`，日志`build-*-final.log`、`run-*-final.log`。
- 检查器控制`control-*-expected-failure.log`，隔离构建`isolated-*.log`，旧Python回归`python-511.log`。
- **62份原始证据、53份此前源码/工具、7份历史验证JSON哈希均未改变**；版本链继续核对之前已登记的4次源码转换，本轮没有更改旧核心。
- 运行环境Darwin arm64，Python3.13.5、Apple clang21；Linux条件变量分支、Pi ARMv6、Windows未运行验证。

Native输出`device_calls=0`描述的是所选测试provider无设备调用的架构，不是内核USB审计计数。三个`live_*`只统计本模块的transfer/buffer/receipt分配；模拟资源另由fixture检查释放，不能扩展为整个OS/USB资源已经证明无泄漏。

## 8. 仍然缺少什么

**不能把一个异步USB提交函数放进worker、返回后join，就说USB也结束了。** 合同要求所有借用内存的原生使用者都在worker结束前停止。真正异步USB还必须完成取消、事件分派/完成回调和内核缓冲区寿命的核验，本轮没有证明这些。

下一步是明确Python完成票据到原生回报的适配及实际USB后端契约，核验原生API的完成屏障和全部异步使用者。还缺真实设备身份/独占/队列与服务协调、设置模板、实际消息捕获和取消/重复扫描验收。每次两个线程的原型也没有Pi1性能验收，不能直接部署。

目前无需用户操作设备。实机步骤另列具体操作、影响、隐私及恢复计划，再请用户确认；不会因为本轮推进而停止现有服务或自动扫描。

完整打印编码、TWAIN/WIA、SDK算法、Windows ABI、UI和安装卸载仍未完成，见[全包矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)。这是独立手写实现，不是双团队clean-room证明，也不改变原厂材料许可。
