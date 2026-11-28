# HPM1210LM upper EndDoc and default EOJ core

本轮实现上层作业结束的独立C控制流程，使用显式注入的生命周期服务。**原生读线程、队列、状态解析和spooler完成服务尚未接入；这不是完整Windows语言监视器，P04及整个驱动目标继续开放。** 没有执行任何Windows PE、厂商DLL或真实打印/扫描。

代码见[接口与服务契约](../../../driver_reimplementation/native/language_monitor_end.h)、[EndDoc/EOJ实现](../../../driver_reimplementation/native/language_monitor_end.c)。既有[流层](../language-monitor-stream/REPORT.md)只新增内部控制写入函数，复用原4 KiB地址分块、短写、严格无符号超时和不重放失败写入的规则，不改变已有用户Write行为。其余既有实现代码保持基线。

已恢复的控制分支：

- 三段EOJ：UEL+LF、普通或带有符号32位名称的EOJ、无LF的UEL。退出标志在首段成功后设置。NULL尾串与空尾串区别保留，后续通用关闭可发送USTATUSOFF和SYNCEND。
- 1223/1236/1167错误、Win9x专用OFFLINE、请求取消、正在删除、可选readback、命名作业待完成队列，以及普通5000ms/命名500ms事件等待。命名分支可交给延迟完成队列，保留读线程所有权。
- SYNCEND使用状态内持有的稳定令牌、原大写十六进制格式、单独LF和结束UEL，随后等待并确认线程退出。失败等待不会被当作线程已经退出。
- 未知语言路径保留准备、语言读取、Tsunami41查询、可选LANG写入和同步顺序；16种原语言及默认ENGLISH均覆盖。RecentChange任意非零值要求写回0。
- 上层EndDoc保留channel/shared/可选hook、kind3的前置通知、条件命令6、完成通知与base End顺序，之后释放缓冲区。hook非零且named时抑制base完成；原上层返回0，同时软件`finished`可以为1。这不是再次发送的依据，重复Finish被拒绝。

原始依据见[original-contract.json](original-contract.json)和24份指令文件，覆盖x86/x64结束入口、EOJ/等待/同步/清理及x64基础上下文初始化。原包SHA256分别为`f6ada9fbe1a9b09c833dbc9e8fc26eaf5e468fca8c999126fc1c6581d694983f`、`45b4c7342154213e5b6664c6bdd9b98cdc8572e50c4bbf21d929decf88ba7287`，没有执行。语言表16行按原x64指针和字节固定；Win9x标志由原工厂平台检查产生，目前要求调用者显式设置。

状态与命令定义同时核对了微软[WinSDK头文件](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/winspool.h)和[SetJob说明](https://learn.microsoft.com/en-us/windows/win32/printdocs/setjob)：状态位0x20为OFFLINE、0x4为DELETING；命令6和7分别表示已发往打印机与最后一页结束。软件调用这些命令不构成本项目物理出纸证据。[参考记录](windows-reference.json)保留具体来源。

服务层仍是必需的外部依赖：GetJob/EnumJobs策略、读线程启动/等待/停止、通知、延迟完成队列、注册表写回、完成计数/SetPrinter/SetJob后续操作、共享结束及缓冲区释放都必须有实际所有者。没有用空函数冒充默认Windows后端。后续线程应持有自己的下层读端口，并在服务回调中同步发布私有状态快照；不能并发修改EndDoc状态或调用被Finish锁住的`lms_read`。工厂、StartDoc分类、PJL回复解析和IPC仍需接通。

与原版的清理差异保持明确：不使用TerminateThread强行销毁线程；stop服务必须确认join，否则保留状态。未知写入、超限计数、失败等待或生命周期失败会阻塞，阻止继续发送及重复Finish。失败的defer/完成服务不会被当作成功。控制写入已失败时不再尝试语言和设置收尾。`finished`仅表明本轮软件EndDoc及清理返回，不表示物理作业成功；活读线程、延期队列和失败清理仍需各自保留代码及资源。

验证结果：

| 检查 | 结果 |
|---|---|
| 本机优化与ASan/UBSan | 70个新增EndDoc场景、53个流层及49个基础回归，各配置通过 |
| 字节期望 | 各1,600组独立Python EOJ/启动向量；容量不足不改输出、段偏移/长度、完整字节通过，同向量也由两个C配置验证 |
| Pi ARMv6/GCC12、uid1000 | 当前14份源码，177条命令全部退出0，70+53+49场景与两组各1,600向量通过，119.508秒 |
| Windows静态产物 | x86/x64 DLL和ABI客户端各一；DLL临时导出14项，仅8个KERNEL32导入；x64共47条展开记录、27个DLL及13个客户端代码目标覆盖 |
| 包内独立复建 | 四PE逐字节一致；八项本机检查通过；包内21份源码、说明及许可证 |

记录见[本机](host-final-result.json)、[Pi摘要](pi-summary.json)、[Windows静态核对](windows-audit.json)和[源码复建](source-only-rebuild/result.json)。新增向量SHA256为`985619e0bfb26a895a9f013573665e137a643504cd27f3637f7ec3ed24af95bc`。最终Pi未使用root、USB、服务、队列、物理打印或私人图像。之前两次Pi验证和构建失败的中间产物保留，当前证据固定到最后一版源码。

构建时发现x64结构复制及客户端自动初始化引入CRT memcpy，已分别改为显式字节复制和静态服务表，最终依赖检查通过。核对原代码时还修正了OFFLINE的平台条件、退出标志与语言查询顺序；最终场景断言覆盖这些区别，旧结果没有代替当前源码测试。

[交付包](m1136-language-monitor-end-partial.zip)为89,330字节、33文件，SHA256 `3385240ab1cecbcaae45ac56bd1e4e4dbec9325dbd4c876c2c3be09e5c345cab`。[构建说明](BUILD.md)说明临时EndConfigure/Finish/EOJ API；[最终核对](final-check.json)固定本轮源文件与证据。没有InitializeMonitorEx/InitializePrintMonitor原名导出，不能注册替换原DLL。

下一步是原生读线程和回复解析、完成队列/通知及系统服务接线，再完成原工厂/StartDoc/IPC和Windows真实spooler验证。独立扫描的安全玻璃台状态、打印纸面及完整UI/SDK/安装验收也仍待闭环。本轮增量不缩小2012原包完整复刻范围。
