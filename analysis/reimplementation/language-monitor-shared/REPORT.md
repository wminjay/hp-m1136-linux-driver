# HTTP共享映射消费端与队列停止竞态

本轮接通 `ZlmsHttpServer` 的共享映射消费端：原映射名、魔数、PID/文档匹配、五个事件、并行读写请求和结束释放进入标准工厂。同时修复了**本项目旧完成队列实现**的停止信号丢失竞态。**整个驱动仍未完成：实际Windows运行、原协议对端/状态服务器集成、可选UI/机型hook、其余平台/SDK/安装与完整实机验收继续开放。** 既有2012包目标不变，没有把未定位的外部对端增加为新的材料范围。

[原生共享所有者](../../../driver_reimplementation/native/language_monitor_shared.c)打开 `zlmsflimflam`，验证 `0x3a9eef78`、对端PID与完整文档字符串。读/写请求块分别位于8/0x224，包含相对数据偏移、长度、结果、最后错误和实际字节数，五个事件名位置为0x1c/0x120、0x238/0x33c及0x440，文档从0x544开始。DWORD布局在两个Windows架构保持相同；不会把映射中的DWORD解释为本机指针。

[工厂接线](../../../driver_reimplementation/native/language_monitor_factory.c)保留HTTP的普通端口分类，跳过默认PJL启动、PJL读线程与文档通知。`WritePort` 的用户参数是启动触发，实际设备数据来自共享请求；测试用7字节触发完成5,000字节映射写入，二者分别记录。读线程直接借用不可变lower ReadPort；写循环使用既有4 KiB边界/取消策略。995读取仍转为成功/零字节。重复WritePort不会重启已完成的pump。EndDoc在确认读线程退出后关闭共享所有者，保持未命名作业的6/7/9控制及base结束；DOC_INFO_2通道模式优先，绕过映射。流状态新增 `confirmed_shared`，与普通用户、控制和触发计数分开，需整组重建。

每次请求重置其事件，调用一次对应读/写，再发布结果和应答。正常对端停止与**没有停止握手的进程退出**分开：后者以1067失败并保留未确认作业，不能据此标记已发送。未知I/O完成或清理结果保留相关对象，不自动重放。超时join可以继续观察同一线程句柄；失败的close/free不会当作已确认未发生而再次执行。所有者在释放映射、端口或模块之前确认异步读者结束。同步lower I/O的实际Windows行为和取消仍需实测；事件轮询周期不是硬件I/O硬截止。

边界与明确差异见[BUILD](BUILD.md)：初始连续已提交RW映射区域限制偏移/长度，非空数据不得覆盖协议/文档区，事件名260字节、文档转换4,096 ACP字节；映射、对端进程和全部事件必须有相同owner SID，因此要求READ_CONTROL。没有修改对象安全描述符、令牌或权限。SID相同不证明该PID实际创建了映射。范围查询和布局参考[VirtualQuery](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualquery)、[MEMORY_BASIC_INFORMATION](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-memory_basic_information)；描述符权限/寿命参考[GetSecurityInfo](https://learn.microsoft.com/windows/win32/api/aclapi/nf-aclapi-getsecurityinfo)。HTTP绑定使用新的未命名状态，不携带上个PJL作业的命名标志；该混合路径的原Windows行为没有执行验证。此前工厂按状态消费一次的计数策略及内部逐次兼容模式继续保留。

完整回归还暴露了旧队列竞态：队列在锁内读stop后重置wake，而关闭方此前在锁外设置stop并唤醒，可能被后续reset抹掉。首次27项回归中lower-start-fail关闭失败；[定位复测](race-result.json)第422次捕获worker join超时258。现在[停止标志与wake在同一临界区发布](../../../driver_reimplementation/native/language_monitor_workers.c)，join在锁外执行。[可控时序](queue-stop-proof.json)让保存的本项目修复前源码确定失败，修复后20次通过；[当前源码1,000次启动失败/关闭](factory-stress-result.json)也通过。这不是原厂代码执行或原厂竞态证明。

| 验证 | 实际结果与覆盖范围 |
|---|---|
| 当前完整本机回归 | 29项unittest通过，工厂46、共享所有者56，以及既有IPC/缓存/普通线程/回复/系统/结束/流/基础与数值回归；优化和ASan/UBSan在范围内 |
| ThreadSanitizer | 工厂、共享所有者及可控队列时序三项检查全部通过，真实pthread |
| 新共享场景 | 名字/文档/魔数、映射与权限/归属、事件失败、读写/二进制回复、零/短传输、越界与元数据覆盖拒绝、对端退出、等待/重置/应答失败、线程创建/观察/join/close/free/unmap失败、重复pump及压力循环 |
| 新工厂场景 | 12项HTTP集成：空作业、连续作业、两方向普通双向切换、通道优先、单向/类3、995、写失败/非法范围后的禁止重放及同owner拒绝；5,000字节映射数据逐字节核对 |
| Pi ARMv6/GCC12，uid1000 | 两轮共520条命令全部0退出、无超时；当前版本相关378条检查由236条编译依赖完全未变的队列/IPC/系统/普通线程检查及142条修订后的共享/工厂检查组成 |
| 当前Pi场景构成 | 工厂46+19延迟、共享56+19压力、IPC36+19并发、系统94、普通线程44+19竞态、可控队列1+19复测，另有6次相关编译；37份当前源码全部固定 |
| 两架构静态检查 | x86 DLL98,304字节/探针3,072；x64 DLL114,688/探针3,584；原双导出及诊断入口不变，DLL61个导入；x64共189条展开记录，DLL115初始目标及5个尾目标覆盖 |
| 源码独立复建 | 仅从ZIP源码重建的四PE逐字节相同；包内工厂两项检查通过；55份对应源码/说明/许可证、69个归档条目 |

[Pi证据](pi-summary.json)明确记录两轮源码差异：首轮378条完成后，仅shared.c及其测试的进程退出语义改变；首轮共享/工厂结果不用于证明新语义。第二轮只重新编译/运行这两组142条，四个复用组不编译这两个变动C文件，全部头文件、实际依赖C及fixture输入逐项相同。没有把520条都说成当前版本检查，也没有在观察超时后重启同一进程。两轮远端合计858.392秒，SSH两次均实际wait0，合计874.066秒。

证据：[本机](host-final-result.json)、[线程](thread-sanitizer-result.json)、[静态原始契约44块](original-contract.json)、[Windows静态审计](windows-audit.json)、[源码复建](source-only-rebuild/result.json)、[既有文件变更](changes.diff)。早期失败均保留：[首次HTTP双作业fixture](initial-factory-result.json)因模拟回复序列未按作业重置，修正了fixture；[首次完整回归](host-initial-result.json)暴露上述真实队列竞态；[可控fixture初始设置失败](queue-stop-initial-setup-result.json)因漏掉必需借用的all_done事件，补上后才执行有效的旧/新代码对照；[进程退出审阅前快照](before-peer-exit-fix/)保留旧测试/本机结果，不作为修订后行为的证据。

包内Win32/spooler/映射/管道API以及Pi的对应API均为合成，pthread为真实；工厂缓存仍用UTEnc=4关闭，独立缓存格式/文件模型在本机回归中。没有root、USB、服务/队列改动、打印或私人图像访问。**Windows PE执行次数仍为0；探针只有构建结果。**

[交付包](m1136-language-monitor-shared-partial.zip)共305,160字节，SHA256 `2c10dea9970b271b1547f44896977520802567ac989df32eb29b3535c6eea919`，不含原厂二进制。它是未注册的部分消费端实现，不能据此关闭P04或完整驱动。对取得的71个代码组作了[对端定位记录](peer-locator.json)：映射名称/魔数目前仅见于两架构LM；GC/PP/SDK存在其他映射创建调用，已见GC/PP直接点为未命名文件映射或ZSPOOL用途。尚未定位HTTP生产者；这不是其不存在的证明，也没有扩大或缩小原包范围。下一步继续原对端/状态服务器、可选效果及Windows集成，同时保留整体矩阵中的其他未完成项。
