# HPM1210LM native three-format status cache

本轮新增[缓存接口](../../../driver_reimplementation/native/language_monitor_cache.h)、[独立编解码](../../../driver_reimplementation/native/language_monitor_cache.c)、[Windows文件后端及读线程接线](../../../driver_reimplementation/native/language_monitor_cache_win32.c)与[初始常量](../../../driver_reimplementation/native/language_monitor_cache_tables.h)。CacheWorkerInit现在为已有PJL报告提供实际默认store_report，写入原`.ini/.v2/.v3`格式。**Windows PE仍未执行；原工厂/StartDoc计数、IPC/状态服务器、上层缓冲/共享所有者、安装/UI/SDK及完整实机验收仍缺，P04与整个原包目标继续开放。**

实现的行为：

- 按UTEnc原规则选择模式：成功读到0对应3，1/2/3保持，越界值关闭；读取失败使用显式fallback。缓存对象拥有查询打印机句柄并确认关闭。ANSI或关闭模式不写报告；启用的Unicode对象从当前架构GetPrinterDriverDirectoryW取得目录，保留OS主版本对应的`\2\UT\`/`\3\UT\`路径、首个端口名、原禁用字符过滤及大小写敏感的LPT别名。
- 两架构的18个P常量和1,024个S常量逐字节一致，共4,168字节，[来源与摘要](table-source.json)固定到原文件。密钥扩展、轮函数及小端DWORD块由独立C实现。产品不调用OpenSSL或厂商函数；系统OpenSSL仅用于独立测试对照。
- `.v2`保留4字节小端明文长度头和8字节块；解码检查长度并忽略填充内容。`.v3`保留明文字节。旧`.ini`保留2,048字节分块、4,096字节工作区、逻辑8字节但物理16字节步长、偏移0/8的两个DWORD及尾部扫描规则，不能替换成普通连续ECB，也不宣称对所有旧长度都能无损往返。
- 原`.v2`文件加密对已向上取整的malloc/HeapAlloc缓冲区加密，尾部未初始化。本实现置零，避免把不确定的进程内存带入文件；长度头/有效载荷的解码规则兼容，不宣称随机填充密文逐字节等同。旧格式的空块尾扫描可能越过缓冲区，本实现限定在已知范围，跳过空读取的未定义行为。空密钥、溢出、坏长度及过长转换有界拒绝。
- Windows更新过程持有独占、删除即关闭的端口锁文件，先读/解码旧缓存，再在同一目录创建独占暂存文件，经实际WritePrivateProfileStringW写属性并刷新/读回，编码和FlushFileBuffers后才发布。已有目标使用ReplaceFileW及唯一旧数据备份，保留目标属性/DACL；新目标使用不带覆盖的MoveFileExW。替换失败可能移名，保留路径、备份、句柄、缓冲区及步骤，不假定回滚、不自动重试。
- 旧格式变体在新目标确认发布后才清理；解析/转换/普通短读写错误丢弃已拥有的暂存更新，旧目标不先删除。Flush、替换及未知关闭/释放/暂存删除失败阻止复用。成功发布后的可选旧格式清理失败单独计数。相较原先删除/覆盖目标、忽略profile写入错误的顺序，这些是明确的数据与资源保护差异。
- CacheWorkerInit接管store_report并转发其余效果；原生读线程/队列仍使用原有所有权规则。CacheClose拒绝活的worker引用，必须先完成WorkerClose，再在worker对象仍存活时CacheReleaseWorker，最后关闭缓存。缓存致命失败传播到读线程的场景有覆盖，未用返回成功的空存储冒充默认后端。

[原始指令与契约](original-contract.json)包含两架构35段代码和数学常量，原DLL仅被读取/反汇编。原全局模式/密钥改为每个缓存对象独立，并用锁序列化更新；默认每缓冲区/文件预算16 MiB，可按DWORD配置。模式1保留最多99个UTF16代码单元的低字节；模式2使用系统ANSI转换并限99字节；模式3忽略密钥。空/过长结果路径拒绝，跨进程锁、实际profile合并、UTF16/ACP、DACL、替换失败后的文件状态与崩溃恢复仍需Windows验证。

Windows接口依据微软[目录查询](https://learn.microsoft.com/en-us/windows/win32/printdocs/getprinterdriverdirectory)、[profile写入](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-writeprivateprofilestringw)、[ReplaceFileW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-replacefilew)及[MoveFileExW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw)核对。[参考记录](windows-reference.json)保留依据。profile刷新本身可返回0，代码通过暂存读回而不是把0当作普通写失败；文件替换不使用忽略ACL错误的选项，也不把同一API调用或合成模型当作Windows崩溃持久性证明。

验证结果：

| 检查 | 结果 |
|---|---|
| 本机优化、ASan/UBSan | 60个缓存场景及1,458组独立向量，各配置通过；旧384场景、19次线程复测及原数值/字节对照回归，21项检查全部通过 |
| 独立数学对照 | OpenSSL 3.6.2的99组扩展密钥、6,336组块及666组格式/别名对照通过；已记录独立库摘要，不把该库打入产品 |
| ThreadSanitizer | 当前25份输入、真实pthread模型60场景与1,458向量通过，无报告 |
| Pi ARMv6/GCC12，uid1000 | 当前29份源码、474条命令全部0退出且无超时；缓存60场景/1,458向量、旧384场景+19复测、两组各1,600启动/EOJ向量及状态/数值对照通过，444.708秒 |
| Windows静态核对 | 两架构部分DLL与客户端各一；DLL47个临时导出、37个KERNEL32函数及MSVCRT.strtod/rand导入；x64共129条展开记录，DLL120初始目标加1尾目标、客户端20目标覆盖 |
| 独立源码复建 | 四PE逐字节一致，包内21项本机检查通过；40份源码、说明及许可证 |

详细记录见[本机](host-final-result.json)、[独立对照](oracle-summary.json)、[线程检查](thread-sanitizer-result.json)、[Pi摘要](pi-summary.json)、[Windows核对](windows-audit.json)和[源码复建](source-only-rebuild/result.json)。合成文件模型验证调用参数、流程、保存/保留及错误传播，不证明Windows真实profile、ACL、跨进程或崩溃恢复行为。

[Pi首轮](pi-validation/20261126-235036-1ecbd1/ssh-result.json)在首条缓存编译上超过90秒，未运行场景；[随后按精确目录核对进程](pi-validation/20261126-235036-1ecbd1/process-inspection/ssh.stdout)确认没有遗留编译进程。[第二轮GCC记录](pi-validation/20261126-235531-c3531f/failure-retrieval/ssh.stdout)定位到复用夹具入口的static声明位置，仍未运行场景。已在旧线程夹具增加显式入口链接属性钩子，保留严格告警，并校正GetPrinterDataA夹具的DWORD返回类型；产品源码未因这两处夹具修正改变。缓存编译单独采用240秒预算，所有子命令拥有独立进程组，超时回收后保存实际退出结果。两轮失败、取回记录及当时源码快照均保留。

[交付包](m1136-language-monitor-cache-partial.zip)共243,569字节、54文件，SHA256 `d12a4723fedfacafd08fc8e5e50878cd2f9d9050d2b2c09dd9e3bae517fae158`，含两架构部分DLL/客户端、当前源码与证据。[最终检查](final-check.json)固定本轮输入、差异与结果。没有原监视器工厂名称导出，不能注册为完整驱动替代品。

[构建与所有权说明](BUILD.md)列出十二个Cache临时API及三种格式差异。原工厂/StartDoc分类和计数、系统模块驻留、状态/设置其他默认效果、真正IPC投递/状态服务器、上层共享/缓冲所有者及Windows spooler装载仍未闭环。Windows安装卸载、UI/SDK、非敏感真实扫描和物理纸面验收也保持开放。本轮仅普通用户合成文件/Win32模型和数学对照，没有root、USB、真实队列/服务修改、打印或私人图像访问；没有缩小完整原包复刻范围。
