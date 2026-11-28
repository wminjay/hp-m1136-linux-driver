# Standard factory completion-count ownership

本轮修复了标准工厂TCP/class-3路径的计数回绕：一次StartDoc仍只接纳一个计数，同一作业状态的两次完成调用现在只消费一次；端口可正常结束和关闭。新增连续TCP、TCP转双向以及计数不变量检查。**这不代表整个驱动完成：没有Windows或物理TCP测试，特殊HTTP/共享请求、状态服务器、可选模型hook、平台/UI/SDK/安装与完整验收继续开放。**

[系统接口](../../../driver_reimplementation/native/language_monitor_system.h)与[完成实现](../../../driver_reimplementation/native/language_monitor_system.c)保留两种内部策略：

| 策略 | 用途与行为 |
|---|---|
| COUNT_EACH=0 | 系统接口的原默认值；每次完成都递减uint32，原回绕行为保留 |
| COUNT_ONCE=1 | [标准工厂](../../../driver_reimplementation/native/language_monitor_factory.c)选择；独立counter_consumed标记让每个作业状态最多消费一个已接纳计数 |

这是**明确的工厂生命周期兼容差异**。原x64 EndDoc在class-3路径有两次到完成函数的调用，完成函数含无条件递减；[指令证据](count-policy-evidence.json)固定0x47cb、0x4881、0x539b及来源摘要。没有执行原DLL，也没有声称原版只扣一次。原内部逐次模式继续通过其既有underflow模型；工厂不多加一次StartDoc计数来抵消两个结束调用。

新策略在端口锁下先验证接纳数，再消费。重复完成保留原SetJob/SetPrinter/UI/作业消息控制顺序，不再次递减、触发all_done或关闭零计数监听。独立所有权标记与诊断调用次数分开，所以诊断DWORD回绕不会让已消费状态再拿走一个计数。新绑定/队列节点独立拥有各自的接纳计数；无接纳数的首次消费以5023拒绝，并在任何spooler控制之前停下。既有部分清理失败的保留和禁止重放规则继续生效。

TCP模型确认控制命令仍为7、9、6、7、9；计数轨迹从此前的1→0→`0xffffffff`变为1→0→0。两个连续TCP作业和TCP到双向切换均可结束、关闭并释放模块。计数修复没有删除class-3路径、改PJL有效载荷、减少控制调用或用返回成功的空结束函数替代它。内部结构有新增字段，需按[BUILD](BUILD.md)整组复建；原13/14槽表、MONITOREX与六DWORD诊断ABI保持。

验证结果：

| 检查 | 结果及范围 |
|---|---|
| 本机优化、ASan/UBSan和旧回归 | 25项unittest检查通过；工厂23场景、系统94场景以及既有IPC/缓存/worker/回复/EndDoc/流/基础与数学/字节向量在范围内 |
| 新计数用例 | 重复完成、两个独立状态各消费一次、无接纳数拒绝、无效策略拒绝、诊断次数回绕；原逐次回绕仍有覆盖 |
| ThreadSanitizer | 当前23个工厂场景，真实pthread，无报告 |
| Pi ARMv6/GCC12，uid1000 | 当前32份源码、258条命令全部0退出且无超时；23工厂+19次延迟复测、94系统、36 IPC+19次并发复测、44 worker+19次竞态复测，385.756秒 |
| 两架构静态检查 | x86 DLL92,160字节/探针3,072字节；x64 DLL108,544字节/探针3,584字节；原双导出及诊断入口、DLL52个系统导入；x64共174条展开记录，DLL110初始目标加4尾目标覆盖 |
| 源码独立复建 | 四PE逐字节一致，包内工厂两项检查通过；48份源码/说明/许可证，62个归档条目 |

证据见[本机](host-final-result.json)、[线程](thread-sanitizer-result.json)、[Pi](pi-summary.json)、[原始契约](original-contract.json)、[Windows静态核对](windows-audit.json)及[源码复建](source-only-rebuild/result.json)。Windows探针仍仅构建。Pi跑合成Win32/spooler/管道与真实pthread，工厂缓存仍由UTEnc=4关闭，缓存的独立格式/文件模型在本机回归内；没有root、USB、真实队列/服务修改、打印或私人图像访问。

[交付包](m1136-language-monitor-counting-partial.zip)共278,892字节，SHA256 `9da270a2bde16a4b1c8614d6ee7f67c3c18fa89e4997e27fd3ab6d0f3d082421`，含当前相关独立源码和两架构部分DLL/探针，不含原厂二进制。实际Windows中的控制效果、原调用路径可达性、平台兼容及物理打印仍需确认；原完整目标和P04继续开放，不能据这些合成检查注册替换生产驱动。
