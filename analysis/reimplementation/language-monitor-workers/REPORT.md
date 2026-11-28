# HPM1210LM native reader and completion ownership

本轮新增[原生所有者接口](../../../driver_reimplementation/native/language_monitor_workers.h)和[实现](../../../driver_reimplementation/native/language_monitor_workers.c)，把已有回复/读循环及系统完成策略接到实际Win32线程、事件、锁和独立完成队列。**Windows PE仍未执行，原工厂/StartDoc与计数、IPC/缓存存储及完整安装/UI/SDK仍缺；P04与整个2012原包复刻目标继续开放。**

已实现的接线：

- WorkerInit拥有临界区、完成/同步/队列三个手动复位事件及持久完成线程，并持有端口active引用。WorkerStart创建实际读线程，两线程均请求原优先级-2；入口不依赖CreateThread尚未返回的句柄字段。读线程直接使用借用的不可变下层ReadPort，不经过EndDoc占用中的串行stream读入口。
- 读线程独占PJL状态，通过锁保护的控制副本接收作业号、等待目标、退出条件和同步标记；批次快照先发布，再触发完成/同步事件。新增[EndDoc发布钩子](../../../driver_reimplementation/native/language_monitor_end.c)，在每次控制写入前发布，命名等待号在EOJ前建立，覆盖回复早于发送返回的时序。工作线程不并发读写EndDoc对象。
- WorkerBind组合SystemConfigure与原生wait/reset/start/stop/defer/random服务。队列复制作业号和独立系统完成上下文，保留默认命令6；END标记7，CANCELED标记3，读线程退出时剩余未标记作业按5处理。完成仍走既有原子计数、通知、SetPrinter及版本化作业释放策略。
- 当前拥有的作业若在延迟入队前收到终结回复，会先锁存再交给复制的队列项；未知作业不执行系统命令。单个终结结果只消费一次。WorkerUnbind在EndDoc已finished后释放绑定，将读线程和排队副本的生命周期留给端口所有者；队列没有指向原EndDoc/stream/base的借用指针。
- WorkerStop请求协作停止，并动态使用可用的CancelSynchronousIo；WorkerJoin确认线程已发信号、读取非259退出状态并关闭句柄。超时或观察失败保留同一线程、端口、代码和状态，可稍后再次观察。关闭失败不自动重试，完全不调用TerminateThread。
- WorkerClose拒绝仍有绑定、队列项、在途或保留失败项的所有者；满足条件后确认两线程退出并关闭句柄，再关闭事件、删除锁、释放端口引用。未知清理、部分完成或效果失败阻止新作业，保留副本和步骤，避免重复减计数、命令或通知。

原版[两架构23段代码与契约](original-contract.json)只读取、反汇编，覆盖排队/查找/标记/完成、读线程退出排空、启动和复位。原队列元数据为x86 12字节/x64 16字节、默认6、排空5，原读线程替换路径使用TerminateThread。新实现使用私有合并分配和单一持久完成线程，代替原每次回复创建但不确认回收的线程；接受首个终结结果、锁存提前回复及完整join属于明确的并发/资源修正，不宣称复现原不安全列表竞争或强制终止副作用。

Win32接口依据微软[CreateThread](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createthread)、[WaitForSingleObject](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject)、[GetExitCodeThread](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getexitcodethread)及[CancelSynchronousIo](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-cancelsynchronousio)核对，[参考记录](windows-reference.json)保留依据。取消请求并不证明完成，取消可能错过新进入的读取；下层必须有限等待或支持取消，未确认的读线程继续保留。取消API从Vista提供，XP/更老提供者与当前Windows系统CRT线程生命周期仍待平台验证。两线程入口只返回0/1，具体读错误另行记录，避免259退出码歧义。

验证结果：

| 检查 | 结果 |
|---|---|
| 本机优化、ASan/UBSan | 44个线程/队列场景及19次额外提前回复复测，各配置通过；另340个旧场景与数值/字节对照回归，16项检查全部通过 |
| ThreadSanitizer | 当前源码真实pthread模型44场景+19复测通过，无报告；队列、控制/快照、取消及清理均使用并发线程 |
| Pi ARMv6/GCC12，uid1000 | 当前24份源码、412条命令全部0退出；44场景+19复测、旧340场景、196,608项状态摘要、16,105项偏移及两组各1,600启动/EOJ向量通过，312.949秒 |
| Windows静态核对 | x86/x64部分DLL和客户端各一，DLL35个临时导出，24个KERNEL32函数及MSVCRT的strtod/rand导入；x64共103条展开记录，DLL96个初始目标加1个尾目标，客户端20个目标覆盖 |
| 独立源码复建 | 四PE逐字节一致，包内16项本机检查通过；34份源码、说明与许可证 |

详细记录见[本机](host-final-result.json)、[线程检查](thread-sanitizer-result.json)、[Pi摘要](pi-summary.json)、[Windows核对](windows-audit.json)及[源码复建](source-only-rebuild/result.json)。线程检查的参数、输入摘要和复现命令均保留；Pi只有普通用户合成Win32/端口模型，不作为Windows内核或打印机线程实测。

首轮测试的[夹具清理缺陷](initial-fixture-failure.json)保留：故障场景测试结束时先释放了合成事件、后join等待线程，17个子场景失败并被ASan定位。已将测试清理改为先join全部线程，再释放全部事件；该修正未改变生产线程实现。两架构[初次DLL链接](windows-x64-before-explicit-copy/link-dll.stderr)发现大结构赋值生成CRT memcpy，改为已有有界字节复制；[客户端链接](windows-x64-before-client-zero/link-client.stderr)另将大型零初始化改为静态BSS。全部失败目录、当时源快照和最终记录保留。

[交付包](m1136-language-monitor-workers-partial.zip)共176,083字节、47文件，SHA256 `af8f60a0e6b60648397f592013129f8d42070e9ec413646633aca686dbc80fdc`；包含两架构部分DLL/客户端、当前源码和证据。[最终检查](final-check.json)固定本轮输入、差异与结果。没有InitializeMonitorEx/InitializePrintMonitor原名导出，不用于注册原监视器替代品。

[构建与生命周期说明](BUILD.md)列出九个Worker临时API及所有权规则。效果回调仍须拥有独立、线程安全且足够长寿的设置/状态/通知/缓存引用；upper notify_deleting、release_buffers仍为实际上层工厂必需依赖，可选readback/shared/end hook保持可选，没有用成功空实现冒充默认所有者。所有入口由调用方串行管理；未来工厂须在用户I/O前获取快照，并在所有者销毁前阻止base/lower Close。

原工厂/StartDoc分类和outstanding递增、真正IPC投递/状态服务器、版本化加密缓存、上层共享/缓冲所有者及Windows spooler装载/实际打印仍未闭环。Windows安装卸载、UI/SDK、非敏感真实图像和物理纸面验收也保持开放。已有Pi实机打印/扫描控制证据未改写；本轮不使用root、USB、服务/队列修改、真实打印或私人图像。
