# HPM1210LM native local notification broker

本轮新增[管道所有者](../../../driver_reimplementation/native/language_monitor_ipc.c)、[接口和ABI](../../../driver_reimplementation/native/language_monitor_ipc.h)，并通过IpcAttach把已有PJL回复notify和系统完成broadcast/job_signal接到实际Win32命名管道调用。**这仍是部分复刻：没有执行Windows PE，原工厂/StartDoc、状态服务器启动/请求、默认UI/监听hook、其他默认效果、上层共享/缓冲、安装/SDK及完整实机验收继续开放。** P04与完整原包目标均未关闭。

行为与接线：

- 保留原20字节头：五个小端DWORD依次为ZLMS magic、类别、事件、端口号和载荷长度。头与载荷仍分两条管道消息发送。无载荷通知只写头；作业完成为类别0/事件4加独立DWORD作业号，事件10没有载荷。原工厂配置的管道名仍是必需输入，不猜测一个默认名称。
- 拥有监听线程、停止事件、安全描述符及每个连接的句柄、事件、OVERLAPPED、4 KiB写缓冲和计数存储。首个实例在初始化返回前创建；没有现存连接时也使用首实例约束，避免把既有同名服务当作本所有者。处理已连接竞态535和异步997；默认写入/取消观察各1秒，线程join为5秒。
- 同一收件人的头和载荷在锁内组合投递，异步期间只借用其拥有的缓冲。超时在发起线程CancelIo，随后查询完成；仍未完成或无效观察时保留请求与数据并阻止复用。短写/已完成断管只移除该收件人，不补写或重发消息；过计数、未知close/free及未知取消完成保留所有者。Stop可重新观察同一线程句柄，不创建新线程；失败线程句柄关闭不重试。
- IpcAttach须先于worker初始化，保存原效果和监听/UI代理，返回组合效果；缓存可继续包装该效果表。系统完成的event-4头和当前作业号在broadcast回调中一起发送，随后的job_signal确认同一载荷，不重复发送。普通notify同样有实际投递，没有返回成功的空通知函数。
- BrokerClose拒绝活绑定。先完成作业并关闭worker、释放缓存的worker引用，再SystemPortClose、IpcRelease，最后关闭缓存和broker；借用对象、回调和代码一直保持驻留。构建包内的Windows本地探针若不能确认关闭，会保留模块直到进程退出。

[原始契约](original-contract.json)固定两架构共18段通知/监听/广播代码及原DLL摘要，DLL只被读取和反汇编。原使用进程全局列表、空DACL、继承句柄、TerminateThread及部分写循环。本实现采用每对象所有者、可确认join、不继承句柄和本地读取ACL；保留协议内容，但不复现这些不安全行为。还明确改变了失败后的收件人处理、每收件人消息组合和“任一完整收件人即投递成功”的返回规则；原函数常取最后一次写入结果。255个活动客户端及4 KiB载荷是本轮资源预算，原255实例参数表示系统允许范围内不限实例。

Windows行为依据微软[命名管道访问权限](https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights)、[连接与已连接竞态](https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-connectnamedpipe)、[CancelIo](https://learn.microsoft.com/en-us/windows/win32/fileio/cancelio)和[完成观察](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-getoverlappedresult)核对。ACL拒绝网络主体，向系统/管理员/所有者授予完全访问，向本地已认证客户端授予读取及FILE_WRITE_ATTRIBUTES，不授予创建管道实例的权限。Windows实际ACL、消息读取模式、取消时序、255客户端负载与早期OS仍需实测。

初始实现按一般异步写建议传空计数指针；复核[WriteFile文档](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-writefile)确认Windows 7例外后，改为连接拥有的非空计数存储。完成字节仍只取GetOverlappedResult，夹具故意将即时计数写成`0xdeadbeef`，证明不会误用它。修正前的PE、本机/线程检查及Pi快照保存在[修正前目录](before-win7-count)和[历史Pi摘要](pi-before-win7-count-summary.json)，未冒充最终源码结果。[参考记录](windows-reference.json)列出所用接口依据。

验证结果：

| 检查 | 当前结果 |
|---|---|
| 本机优化、ASan/UBSan及既有回归 | 23项unittest检查通过；IPC 36场景、缓存/worker/回复/系统/EndDoc/流/基础及原数值/字节向量均在范围内 |
| ThreadSanitizer | 当前源码36个IPC场景通过，包括真实pthread四发送者并发，无报告 |
| 完成集成 | 真实读线程收到END，经独立完成队列、系统计数/监听清理/UI代理到IPC，两收件人各收到END头/载荷、清除头、完成头/作业号，确认不重复发送 |
| Pi ARMv6，uid1000 | 当前26份源码，120条命令均0退出、无超时；36个IPC场景+19次并发复测、44个worker场景+19次竞态复测，179.616秒 |
| 两架构静态检查 | x86 DLL80,384字节、x64 DLL95,232字节；客户端各3,584字节；54个临时API、45个DLL系统导入；x64共145条展开记录，DLL143初始目标+1尾目标覆盖 |
| 源码包复建 | 四PE逐字节一致，包内IPC两项检查通过；44份源码/说明/许可证，58个归档条目 |

详细证据见[本机结果](host-final-result.json)、[线程检查](thread-sanitizer-result.json)、[Pi摘要](pi-summary.json)、[Windows静态核对](windows-audit.json)及[源码复建](source-only-rebuild/result.json)。Pi仅运行Linux ARMv6合成Win32/管道模型及真实pthread，不运行Windows PE，不访问真实命名管道、USB、队列、服务或打印机，不读取私人图像。

首轮夹具两处断言失败已保存在[初始失败记录](initial-fixture-failures.json)：未确保监听请求已发出就要求取消，以及START样例错误地在NAME等号周围加空格。后来加入的完成集成场景首次超时，记录及当时源码保存在[超时记录](worker-completion-timeout.json)；它以unknown语言进入EndDoc，缺少既有夹具使用的LANG响应前置，补齐后通过。没有用空成功代理跳过生命周期，也没有调整产品解析规则或无限放宽超时来通过这些场景。

[交付包](m1136-language-monitor-ipc-partial.zip)共254,032字节，SHA256 `a69db5852f7a16f40e713d113f9bd575b917d174886d5fe9436a424a11840646`。它含两架构部分DLL/本地探针、全部相关独立源码和证据，**不含原厂二进制，不可注册为完整替代驱动**。所有权、七个新增临时API及构建步骤见[BUILD](BUILD.md)。

原监视器工厂/StartDoc分类与计数、spooler/代码驻留、实际设置/online/status默认效果、状态服务器程序启动及请求通道、默认UI/监听hook、上层共享/缓冲和Windows安装运行仍未闭环。Windows 5.x、完整扫描模式、真实图像、UI/SDK及物理纸面验收也继续开放。本轮没有缩小“完成整个驱动的复刻”的范围。
