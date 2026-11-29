# 图像信息只读查询、参数验证与导出暂存

整个驱动仍未完成。本轮将保留预览的 INFO 查询与实际导出分开，并修正无效 MEMORY 参数的验证顺序及未完成导出的释放顺序。两个TWAIN前端共用核心；没有执行原生Windows或真实扫描。

## 功能变化

查询保留队首的 INFO 现在只计算该页自己的裁剪、DPI/百分比缩放、方向及输出格式元数据，不分配缓冲、不运行像素渲染、不弹出或释放原图、不改变导航计数。每页编辑的方向与标量快照独立建立，避免用当前选中页的方向替换队首记录。实际 MEMORY/NATIVE/FILE GET 才按原有最终管线生成独立输出；已知渲染/分配失败保留原图，未知释放继续隔离且不重试。

已知作业取消且没有当前页时，先按原版报告取消；MEMORY 的空结构/空数据、少于16384或超过INT32_MAX的长度在等待生产者或选择图像之前拒绝，包括原异常状态。保留图的NATIVE空输出/错误机制、FILE未配置等也在取页前拒绝；这些后两类是独立适配器验证，未宣称本轮已执行对应原完整导出入口。Source区分生产者预取页和已开始导出的页，pending不再仅依靠state7推测是否已消费，包含分配/锁定失败后仍在state6的已取页。

在state6放弃导出时，Source待传队列和UI剩余主图先清理，然后退休当前输出；若UI释放未知，当前独立输出及模块引用保留，后续调用不再次释放。RESET仍沿用上一阶段的独立保留槽及完整退休规则。

## 验证依据

- 410份实际原DS_Entry/INFO/MEMORY与向量指令观察：36份INFO不弹出，288份无效MEMORY头先拒绝，12份取消优先以及正常入口与2份worker错误后不弹出的观察。SDK信息填充、worker像素、底层传输、MFC/OS是明确替身；本轮观察证明入口/选择/出队次序，不证明整个SDK渲染或原元数据数学。
- 新28个实际绑定流程在优化和ASan/UBSan运行，覆盖四格式、三传输、重复只读INFO、无效参数、分配后重试、放弃时UI清理失败和禁止重试。288份无效头和12份取消优先逐项比较返回值/condition/state/队列/active，调用者结构字节保持不变。真实最终像素与既有冻结参考逐字节核对；原有逐页不同编辑/裁剪/缩放及737个设置流程继续覆盖元数据与最终输出的一致性。
- 首轮发现INFO快照未同步队首的方向，导致报告尺寸与实际输出不一致；按逐页记录修正后优化/检测通过，未改冻结像素或尺寸参考。完整回归还发现预检抢先覆盖取消结果，按原入口优先级修正并新增12份取消对照；没有修改旧取消预期。相关失败保留为开发历史，不计为当前资格。
- 独立源码目录的155项方法分两组并行、本轮全部重新运行通过。4次交叉构建形成6份当前TWAIN PE，包内源码重建逐字节一致；其他12份不依赖本轮修改的数值PE没有重建。没有Windows/DSM/GDI原生加载或运行。
- Pi普通uid1000/ARMv6验证41个生产对象O2、2份测试入口O0、2个ELF。最终修订重编twain_core，40个对象按未变源码/头和对象哈希从本轮此前成功编译中复用；两份测试入口重新编译。43条构建/运行命令执行288份无效头、12份取消优先、28个新绑定流程及9个私有预览模式，SSH返回0、stderr为空。远程运行101.90秒，目录`/home/jamie/m1136-driver-builds/export-staging-20261128-181744-7743e9`。无root、真实USB、scanner START、服务、VM或用户文档操作。
- 源码包354项、7820292字节，SHA256 `756b8f951cb0d111f81f374c2690f1b0fb100d65223e846e93a80bb7c0565a12`；路径`analysis/reimplementation/twain-export-staging/source-20261128-181749-d56658/m1136-export-staging-source.zip`。见[BUILD.md](BUILD.md)。不含商业二进制、预编译PE或真实图像。

## 未完成的契约

原空队列的缓存INFO、原state7缓存有效标志、全部Get+active投影、完整MEMORY/NATIVE/FILE导出与SDK失败/异常ABI、原工作线程的无限等待及所有取消/异常状态仍开放。独立预算、预取页与新作业前退休策略也不等于完整原分配器。完整共享来源/纸张发现、UI/SDK、Windows原生、非敏感实扫、打印其余模式、WIA/内核、安装卸载/回滚及整个GOAL.md未完成。参见[remaining-gates.json](remaining-gates.json)。

## Win32 句柄式 MEMORY 缓冲区容量

基线为 `8e5a22b`。TWAIN 的物理选区端点继续使用原前端已核对的截断行为。Win32 两个数据源现在对成功锁定的 MEMORY 句柄调用 `GlobalSize`。驱动拒绝声明长度超过实际分配容量的缓冲区，解锁并返回 `TWCC_BADVALUE`。本次复制和传输行进度均为零，可用有效句柄重试当前页。指针式传输仍使用应用传入的缓冲区长度。[TWAIN 端点对照](../twain-selection/REPORT.md) · [微软 GlobalSize](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-globalsize)

优化和 ASan/UBSan 回归验证未知容量、短容量、输出字节未变、锁平衡及有效容量重试。另通过绑定前端的合成设备测试以及正常句柄、指针像素解码和待传队列回归。两种架构的绑定候选已重建并核对 `KERNEL32.GlobalSize` 导入。合并 ISO 的 79 个文件读回一致，SHA-256 为 `7918a7ee3e25f87a9fe288d6d01ec02108a85b2a41f76a38ef824708df076efa`。本轮使用主机模型及交叉构建验证，实际 Windows 句柄路径和实体扫描待验收。[通用验收介质清单](../../../toolchain/windows-driver-lab/twain-memory-handle.9Q3Uye/guest/media-result.json)

## x86 和 x64 WinPE 句柄验收

基线为 `221490f`。在两台隔离 WinPE 来宾中使用同架构的官方 TWAIN DSM 2.5.1，运行绑定数据源的实际 TWAIN 前端和合成 USB 对端。客户端每次申请可移动的 Win32 内存句柄，先声明比 `GlobalSize` 多一个字节的长度。验收要求返回 `TWCC_BADVALUE`、传输零行、整块缓冲区保留原值且句柄锁计数归零。随后以同一实际容量重试，核对从第零行开始、像素正确、句柄再次解锁并可由应用释放。[Microsoft GlobalSize](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-globalsize) · [Microsoft GlobalFlags](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-globalflags)

每种架构分别通过 12 个预览、12 个流式和 12 个 worker 回退流程，另通过 3 个取消流程。60 页中有 20 页走句柄验收，覆盖黑白、灰度、RGB 和索引色。两台来宾均显示 `DSM_EXIT=0`、`RETIRE_EXIT=0` 和 `EMPTY_DIR_EXIT=0`。此处记录控制台目视结果。两份 ISO 各有 5 个文件通过解包逐字节核对。测试结束后关闭两台机器，恢复并逐字节核对原数据光盘。主机另通过 18 项 TWAIN 内存、绑定前端及事件回归。该轮使用合成图像，完整 Windows 安装及真实 USB 仍待验收。[x86 介质清单](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/media-x86.json) · [x64 介质清单](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/media-x64.json) · [关机状态](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/vm-after.txt)
