# HPM1210LM PJL replies and portable reader loop

本轮新增[回复接口](../../../driver_reimplementation/native/language_monitor_reply.h)、[PJL分派](../../../driver_reimplementation/native/language_monitor_reply.c)及[可移植读循环](../../../driver_reimplementation/native/language_monitor_reader.c)。**Windows原生线程、完成队列、IPC/缓存存储所有者及原工厂/StartDoc尚未接通，P04与完整2012原包复刻目标继续开放；没有Windows PE或厂商DLL执行。**

原版两架构只读核对19个代码区间，覆盖缓冲、分帧、分派、读循环、耗材/属性解析和机型专用回复hook。[原始契约与常量](original-contract.json)固定原DLL摘要、指令、x64两组16字节状态表、十类报告前缀及颜色/节名指针。原x86/x64摘要仍分别为`f6ada9fbe1a9b09c833dbc9e8fc26eaf5e468fca8c999126fc1c6581d694983f`与`45b4c7342154213e5b6664c6bdd9b98cdc8572e50c4bbf21d929decf88ba7287`。

已实现的行为：

- 机型hook优先于通用分派。默认处理SERVICEID、DUPLEXIMAGEADJUST、QUIETMODE、POWERSAVETIME、INACTIVEOFFTIME及LANG，保留RecentChange门控和零电源值分支。scanf格式的空白可匹配零个字符；超长token有界拒绝并记录，避免越界。
- ONLINE、命名/通用START、END、CANCELED、同步标记和页面消息按原优先级处理。END使用完成命令7、CANCELED使用取消命令3，通过待完成队列回调查找已拥有的作业；并不直接对任意作业调用系统命令。保留END设置取消标志、CANCELED不设置该标志、RESULT异常及DELETING查询的区别。
- 内存、页数、状态码、纸盒和十类原始报告分派已有实现；状态先查机型表，再查通用表和五类区间。保留19999对应severity=30000，以及状态详情固定跳过20字节的原异常行为。耗材可按四种颜色分节，属性解析保留三种空白、字面量` = `、CRLF及MARSLOGEND规则。
- 每个ReadPort结果为一个批次，最多4095字节。NUL改为`!`，换页符终结帧；一帧请求退出后仍处理本批余下完整帧，未结束尾段在下一次读取前丢弃。该丢尾行为来自原线程，不是跨读拼包实现。新实现避免原重叠memcpy。
- 读循环保留初次无限等待、之后按秒数进行严格uint32超时比较、默认50ms轮询、995转换为零进展及失败触发完成/同步事件。增加所有者停止检查；实际ReadPort必须可取消或有限等待，函数自身不创建线程，也不负责取消/确认join。

效果回调的正数表示成功，零为普通失败或无接收者，负数为未知/致命错误并阻止状态复用。普通写设置/通知失败保留原容错顺序；未知效果不重放，失败帧和未处理原字节保留。回调借用数据，异步所有者须即时复制。busy只拒绝重入，不提供跨线程同步；读线程独占状态并发布快照，EndDoc不能并发修改它。[构建与所有权说明](BUILD.md)列出临时API及依赖。

报告存储目前经回调交出分节原数据，属性visitor只解析键值；原`.ini/.v2/.v3`缓存、版本/加密与Windows文件操作未实现。通知仍待实际broker，待完成作业仍待队列所有者。双面偏移按原`strtod(x)*2+4`并截断低32位；合法打印机半整数范围有独立往返检查，任意非标准文本的x86 x87中间精度和Windows CRT/区域设置尚未运行核实。Windows部分DLL新增MSVCRT.strtod系统依赖。

验证结果：

| 检查 | 结果 |
|---|---|
| 本机优化、ASan/UBSan | 79个新增回复/读循环场景及261个旧场景，两种配置通过；14项检查全部通过 |
| 独立数值对照 | 本机208,896项状态映射及16,116项双面偏移检查通过；C侧196,608项状态摘要和16,105项合法偏移往返在本机/Pi通过 |
| Pi ARMv6/GCC12，uid1000 | 21份当前源码、348条命令全部0退出；79+89+70+53+49场景、两组各1,600启动/EOJ向量及上述C侧对照通过，227.792秒 |
| Windows静态核对 | x86/x64部分DLL及客户端各一；DLL26个临时导出，16个KERNEL32函数和MSVCRT.strtod导入；x64共78条展开记录，DLL57个初始目标加1个尾目标、客户端13个目标覆盖 |
| 独立源码复建 | 四PE逐字节一致，包内14项本机检查通过；30份源码、说明及许可证 |

详细记录见[本机](host-final-result.json)、[Pi摘要](pi-summary.json)、[Windows核对](windows-audit.json)及[源码复建](source-only-rebuild/result.json)。[Pi首轮编译失败](pi-validation/20261126-224809-d92df7/ssh-result.json)和[取回的GCC日志](pi-validation/20261126-224809-d92df7/failure-retrieval/ssh.stdout)保留：旧267条命令通过，第268条在新增模块中因while之后同一行声明触发`-Werror=misleading-indentation`而停止，尚未运行新回复场景。仅拆开该行后重新构建/完整验证，两架构四PE与修正前逐字节一致，最终Pi记录固定到修正后的源码。


x64审计遇到新增浮点叶函数后，按微软[x64调用约定](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170)扩展本阶段的易失寄存器集合，涵盖XMM0–XMM5；仍检查无CALL、不改栈/非易失寄存器及有界控制流。旧审计源文件保持原摘要，[处理记录](audit-review.json)保留原因。此静态检查不等于Windows实际展开或装载测试。

[交付包](m1136-language-monitor-replies-partial.zip)共145,797字节、42文件，SHA256 `18d30ee6498e7615d724a527664179733ae9a5c2919a0fe975abca810c6f654c`。包含两架构部分DLL/客户端、源码和证据；[最终检查](final-check.json)固定本轮输入及结果。没有原监视器工厂导出，不能据此注册原DLL替代品。

下一步将本轮读循环/分派接入实际Windows读线程、事件和完成队列/IPC/缓存所有者，再接原工厂、StartDoc与计数。Windows spooler运行、安装卸载、UI/SDK、非敏感真实图像和物理纸面验收仍开放，没有缩减完整原包范围。本轮Pi验证只使用合成API，不访问USB、root、服务、队列、真实打印或私人图像。
