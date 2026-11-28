# HPM1210LM native system policy

本轮把上一阶段EndDoc注入表中的作业/队列查询、设置写回及完成策略接到实际Win32调用，新增[系统接口](../../../driver_reimplementation/native/language_monitor_system.h)和[实现](../../../driver_reimplementation/native/language_monitor_system.c)。**原生读线程、PJL回复解析、完成队列和IPC投递所有者仍缺；没有Windows PE或真实spooler执行，P04及整个驱动目标继续开放。**

已接通的行为：

- GetJobA/W按借用作业句柄和快照作业号读取JOB_INFO_1，提取OFFLINE与DELETING位。辅助队列查询采用OpenPrinterA权限8、GetPrinterA级别2和EnumJobsA级别2，只统计Status恰好为零的行。查询保留原两次调用方式，队列变化导致普通失败时返回原默认值，不循环重试。
- SetPrinterDataA写入DWORD，管理员调用使用权限0xf000c；SetJobA/SetPrinterA操作及ClosePrinter均有实际接线。系统语言读取采用GetSystemDefaultLangID，随机同步标记仍由线程所有者提供。
- 完成流程先处理原命令，再原子减少32位计数；只有结果为零才触发all_done、关闭状态监听并生成清理通知。保留通知模式下named恰好为1、named为0及其他非零值的区别，UI回调代码3、SetPrinter命令4、旧系统删除5/新系统释放9及失败后删除5的顺序。
- 原状态消息为五个DWORD、20字节，魔数0x534d4c5a；清理事件10/值0，作业事件4/值4，带端口标识。消息投递及后续4字节作业信号仍由实际broker提供。作业命令使用快照作业号，通知故意采用端口当前作业号，保留原区别。
- 端口拥有临界区，借用事件、监听、UI目标和回调。绑定在读线程或延迟队列仍活跃时不能脱离；端口在有绑定、待完成计数或监听时不能销毁。原工厂/StartDoc须继续接当前打印机名、计数和端口生命周期，不能把初始化种子当作完整作业管理。

原始证据见[original-contract.json](original-contract.json)和19份两架构指令文件。原Win32/x64包SHA256分别为`f6ada9fbe1a9b09c833dbc9e8fc26eaf5e468fca8c999126fc1c6581d694983f`、`45b4c7342154213e5b6664c6bdd9b98cdc8572e50c4bbf21d929decf88ba7287`；只读取和反汇编。x64完成计数指令使用lock add -1后的零标志，本实现对应无符号原子递减并检查结果，保留零值下溢行为。

两架构原导入表均把八个辅助API列在WINSPOOL.DRV。已据此校正[基础系统适配](../../../driver_reimplementation/native/language_monitor_win32.c)和[流层系统适配](../../../driver_reimplementation/native/language_monitor_stream_win32.c)：借用作业查询优先SPOOLSS，辅助API优先WINSPOOL.DRV，支持另一个已加载模块的符号回退。当前不负责系统模块加载和引用持有，实际Windows模块/句柄兼容性仍待联调。

公开结构和两阶段缓冲区规则同时依据微软[WinSDK头文件](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/winspool.h)、[GetJob](https://learn.microsoft.com/en-us/windows/win32/printdocs/getjob)和[EnumJobs](https://learn.microsoft.com/en-us/windows/win32/printdocs/enumjobs)核对。[参考记录](windows-reference.json)与跨架构断言覆盖JOB_INFO_1/2、PRINTER_INFO_2、CRITICAL_SECTION和原子字段。只读取查询结构的必要数值，不处理或输出其文档名/用户字符串。

原版部分查询失败会遗留句柄，且忽略LocalFree/ClosePrinter错误。本实现释放正常失败路径中的已知资源；未知输出、释放失败、越界数量/尺寸及事件或broker不确定性会保留状态并阻塞，防止重复计数或通知。普通完成命令失败保留原容错顺序，并不构成物理出纸证明。查询预算默认16 MiB，可按DWORD配置；原版无此默认预算。线程/队列/IPC代理仍是必需的外部依赖，缺少可选hook时保持NULL，没有以空实现冒充原生所有者。

验证结果：

| 检查 | 结果 |
|---|---|
| 本机优化与ASan/UBSan | 89新场景、70 EndDoc、53流层、49基础场景，各配置通过；十项检查全部通过 |
| 字节与接口 | 既有EOJ/启动两组各1,600独立向量通过；新增消息检查核对20字节字段及小端字节，覆盖当前/快照作业号差异 |
| Pi ARMv6/GCC12，uid1000 | 当前17份源码、267条命令全部0退出，89+172场景和两组向量通过，201.972秒；原子字段链接系统libatomic |
| Windows静态检查 | x86/x64部分DLL与ABI客户端各一；DLL临时导出19项，只导入16个KERNEL32函数，无CRT/厂商依赖；x64共66条展开记录，DLL 50个初始目标加1个尾目标及客户端13个目标覆盖 |
| 独立源码复建 | 四PE逐字节一致，包内十项本机检查通过；25份源码、说明及许可证 |

详细记录见[本机](host-final-result.json)、[Pi摘要](pi-summary.json)、[Windows核对](windows-audit.json)和[源码复建](source-only-rebuild/result.json)。Pi只运行合成Win32和端口接口，未使用root、USB、真实打印、服务/队列修改或私人图像。早先模块优先级版本的Pi和PE结果保留，最终记录逐份固定到当前源码。

[交付包](m1136-language-monitor-system-partial.zip)共111,720字节、37文件，SHA256 `661b431c5b8099dda3bd39afeb7dba00b5363dca6dc30b24846125d82d05532f`。[构建说明](BUILD.md)说明SystemPortInit/Configure/Complete/Detach/Close和所有权条件；[最终检查](final-check.json)固定本轮代码与证据。没有InitializeMonitorEx/InitializePrintMonitor原名导出，不能据此注册替换原DLL。

下一步继续原生读线程、回复解析和IPC/完成队列投递，随后接原工厂/StartDoc与计数、实际Windows及安装卸载验证。UI/SDK、物理纸面和非敏感独立实扫也未完成。本轮没有缩减整个2012原包复刻范围。
