# PJLPass / AppRequest request-job routing

本轮把标准工厂的 `ZlmsPJLPass` 与 `ZlmsAppRequest` 文档名前缀从直接 error50 拒绝，接入原厂 class-3 作业流程。两个名字均保持大小写敏感前缀匹配，允许附加后缀；DOC_INFO_2 的 mode-1 通道优先。**完整驱动仍未完成：HTTP共享缓冲、状态服务器、可选UI/模型hook、其余平台/SDK/安装与Windows及实机完整验收继续开放。**

[工厂源码](../../../driver_reimplementation/native/language_monitor_factory.c)只改变上述分派：请求跳过注册表端口分类、超时探测和零字节读取，沿用既有设置读取、PJL JOB、用户数据写入、读回、EOJ、完成控制与释放。PJLPass名称不代表这里是纯原始字节透传；原启动/结束hook仍执行。HTTP前缀仍在启动lower作业前以50拒绝，没有把它落入普通打印流程。

原x86 StartDoc在RVA `0x30c3`、原x64在 `0x4118` 写入class3；前方两个前缀比较分别控制分支。[原始契约](original-contract.json)固定两份DLL摘要、ANSI/Unicode字面量、分支机器码与30个原始函数块的反汇编。没有执行原厂代码。工厂继续使用[上一轮明确的按接纳状态消费一次策略](../language-monitor-counting/REPORT.md)，保留原始内部逐次模式；本轮没有改变计数策略、原入口/槽表、模块驻留和未知清理结果的保留规则。

新增11个工厂场景覆盖两个精确名字、各自附加后缀、大小写/短名近似、通道优先、lower StartDoc失败后的再次接纳、两个连续请求、请求到双向及双向到请求、没有WritePort的空作业。验证包括首写精确字节、分次用户数据、含NUL/255的二进制回复、995读中止归零、结束控制顺序7/9/6/7/9、单次计数、关闭和模块释放。原special拒绝场景改为尚未实现的HTTP名字。首次测试的通道断言误查了拥有句柄命令表；实际base调用记录在借用打印机计数。已修正fixture并保留[失败输出](initial.stderr)、[初始fixture](initial-fixture.c)和[结果](initial-result.json)，没有为此改生产代码。

| 验证 | 结果与范围 |
|---|---|
| 本机完整回归 | 25项unittest通过；工厂34场景及既有IPC/缓存/线程/回复/系统/结束/流/基础回归，包含优化与ASan/UBSan |
| ThreadSanitizer | 当前34个工厂场景通过，使用真实pthread |
| Pi ARMv6 / GCC12 / uid1000 | 32份当前源码；269条命令全部0退出且无超时，远端402.148秒，SSH实际wait0 |
| Pi场景构成 | 工厂34+19次延迟复测，系统94，IPC36+19次并发复测，线程44+19次竞态复测，另有4次编译 |
| Windows交叉构建/静态检查 | 两架构各DLL和探针，共4个PE；x86 DLL92,160字节、x64 DLL108,544字节；原双入口及诊断导出、52个DLL系统导入、x64总174条展开记录 |
| 包内源码独立复建 | 四个PE逐字节一致；包内工厂两项检查通过；48份对应源码/说明/许可证、62个归档条目 |

原始证据：[本机](host-final-result.json)、[线程检查](thread-sanitizer-result.json)、[Pi](pi-summary.json)、[两架构静态检查](windows-audit.json)、[源码复建](source-only-rebuild/result.json)、[变更对照](changes.diff)。本机/Pi的Win32、spooler与管道是合成API；线程为真实pthread，工厂缓存仍由UTEnc=4关闭，缓存独立格式/文件模型在既有本机回归中覆盖。没有root调用、USB、服务/队列修改、打印或私人图像访问。Windows PE执行次数仍为0。

[交付包](m1136-language-monitor-requests-partial.zip)为280,505字节，SHA256 `052d4cd5708adacad4ef3581fbfc9e928b0600edd94533b3de778dd8c655fd55`，不含原厂二进制。构建与范围见[BUILD](BUILD.md)。该包为未注册的部分实现；静态构建及合成验证不证明Windows控制效果或物理设备兼容。

同时准备了[HTTP共享缓冲静态契约](http-shared-contract.json)：固定10个原始代码块、DWORD相对偏移布局、事件与四参数读写回调。实际x64指令证明回调使用RCX/RDX/R8D/R9，反编译文本漏掉的长度和完成计数参数已补正；另补出x86反编译清单漏掉的0x4a60线程入口和0x4a90泵。对取得的71个模块组进行[字面量搜索](http-peer-search.json)，只在两架构LM发现该映射名字；这只能说明尚未定位创建者，不能证明其不存在，也没有把材料范围缩小。HTTP生产实现和对端仍是下一步，不能计为已支持。
