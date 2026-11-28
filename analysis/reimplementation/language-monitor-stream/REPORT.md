# HPM1210LM upper stream and default PJL startup

本轮完成独立语言监视器的上层读写阶段、地址分块、默认PJL启动及Windows属性/时间/取消后端。**整个驱动没有完成，P04继续开放。** 新DLL仍采用临时API，没有原监视器工厂、完整StartDoc/EndDoc或工作线程，不能作为安装替换件。

实现位于[流层头文件](../../../driver_reimplementation/native/language_monitor_stream.h)、[读写核心](../../../driver_reimplementation/native/language_monitor_stream.c)、[PJL生成器](../../../driver_reimplementation/native/language_monitor_pjl.c)和[Windows后端](../../../driver_reimplementation/native/language_monitor_stream_win32.c)。沿用[基础端口/作业层](../language-monitor-base/REPORT.md)，没有改动此前实现代码。

已接通的行为：

- 首次Write按0→1→2→3阶段启动；保留启动hook返回1/其他非零时零消费量、阶段4吞入数据和未知阶段成功但零消费量的分支。共享模式只委托pump，不把已报告消费量当作端口已发送量；实际共享内存和IPC仍缺。
- 数据按实际指针的4096字节地址边界分块，接受正数短写，遇到成功零写停止当前chunk。PJL各段分别按原无符号严格`elapsed > seconds*1000`超时重试，进度重置计时。不会自动重发失败写入。
- Read把底层失败且错误995映射为成功零字节，不清除该错误。写失败或零进度分别触发请求取消条件，以及1223/1236/1167错误条件；两个条件同时成立可调用两次。系统后端采用OpenPrinterA、SetJobA命令3和ClosePrinter。
- 默认启动为UEL加LF、JOB/可选USTATUS头、设置、空尾段。**启动末尾没有额外UEL。** 原构造器中的无LF UEL用于结束作业，不能挪到启动结尾。kind3省略制造商设置；reader且kind1才写命名JOB/USTATUS。
- 设置包括密度限制[-8,8]、JamRecovery、JobAttr4时间，以及RecentChange恰好为1时的DuplexImageAdjust、QuietMode、PowerSaveTime、可选InactiveOffTime。Duplex输入为无符号32位，按`(value-4)/2`输出一位小数；作业号及部分数值按有符号32位格式化。属性顺序和条件分支按原包恢复。

Windows后端只解析已加载SPOOLSS或WINSPOOL.DRV中的符号，不加载厂商DLL。属性访问权限8，取消权限0xf000c。SYSTEMTIME与PRINTER_DEFAULTSA均有架构布局断言。当前必须由调用者在base Start成功后显式传入kind、reader和named状态；还没有原StartDoc分类器。

原始依据保存在[original-contract.json](original-contract.json)和18份逐指令文件，覆盖两架构Read/Write、分块器、属性辅助函数、启动设置/头以及x64构造器。x86原包SHA256为`f6ada9fbe1a9b09c833dbc9e8fc26eaf5e468fca8c999126fc1c6581d694983f`，x64为`45b4c7342154213e5b6664c6bdd9b98cdc8572e50c4bbf21d929decf88ba7287`。只读取和反汇编，未执行原二进制。

验证结果：

| 检查 | 结果 |
|---|---|
| 本机优化、ASan/UBSan | 53个新场景与49个基础回归，各配置通过 |
| 独立Python字节期望 | 1,600组完整前缀、段偏移/长度、命名标志和容量不足不写输出通过；同向量也由两个C配置验证 |
| Pi ARMv6/GCC12、普通uid1000 | 105条命令全部0退出；53新场景、49基础回归、1,600向量通过，60.381秒 |
| Windows静态检查 | x86/x64 DLL与ABI客户端各一；DLL临时导出11个，仅8个KERNEL32导入；x64共33条展开记录，24个DLL目标及3个客户端目标覆盖 |
| 独立源码复建 | 包内17份源码/说明/许可证，四个PE逐字节一致；包内五项本机检查通过 |

本机记录见[host-final-result.json](host-final-result.json)，Pi见[pi-summary.json](pi-summary.json)，静态产物见[windows-audit.json](windows-audit.json)，复建见[source-only-rebuild/result.json](source-only-rebuild/result.json)。向量SHA256为`26c8f9c6f5495d8705fac13b297ab02c54e54588c1161857a8383d593a69331c`。Pi只编译并运行合成API，没有USB、root、服务/队列修改、实际打印或私人图像访问。没有任何Windows PE执行。

安全性和兼容性差异保持明确：原分块器有时信任失败后的非零计数，本实现只记录此前成功字节并阻塞；原属性getter忽略类型、长度和ClosePrinter失败，本实现要求DWORD/4字节并在未知句柄或清理失败后保留状态。普通缺失设置采用原种子默认值。重入、失效作业、越界计数、指针范围溢出会拒绝。阻塞状态及模块必须继续保留，不得再发送、重新初始化或用base End冒充完整上层收尾。

交付[源码与部分PE包](m1136-language-monitor-stream-partial.zip)共66,302字节、29文件，SHA256 `c13c3618b54d97a95146947ebecf8e604b749dc97a96cfe52166d1883c6e65a8`；[构建说明](BUILD.md)解释临时API和使用限制。[最终检查](final-check.json)保留本轮源码与证据核对。

下一步仍是原工厂/表注册、StartDoc分类与设置、状态解析、读线程/事件/共享映射和上层EndDoc/EOJ；之后还需实际Windows加载与spooler、物理打印/安全扫描、UI/SDK和安装卸载验证。当前源码包、合成测试或Pi成功均不能关闭这些缺口，也不缩减完整2012原包范围。
