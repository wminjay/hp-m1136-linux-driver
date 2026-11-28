# 受限 JBIG 流式导出已实现，完整打印 DDI 仍未接通

本阶段核对原打印链，新增可原生调用的 `JBIG_Start/StartEx/Write/End`，让编码核心能够按原模块边界接收行数据、逐条带回调。没有把整页编码推迟到 End，也没有把一个只有入口表的 DLL 当作完整打印驱动。

原包 `HPM1210SD.DLL` 的 `DrvEnableDriver` 返回24项 GDI DDI 表，通过 GC 导入调用压缩器；SD 的 TX 虚拟 getter 返回构造时置零的独立字段。静态表、SDK索引和原始哈希见 `original-boundary.json`。GDI 的入口表契约参见 [微软 DrvEnableDriver 文档](https://learn.microsoft.com/en-us/windows/win32/api/winddi/nf-winddi-drvenabledriver)。原24项 DDI、SDDM/DEVMODE/图形调用和 GC 其余导出尚未接入；新 DLL 不是 HPM1210GC 的完整替代品。

## 实现及当前范围

`print_jbig_abi.c/.h` 实现 stdcall 四导出，保留原序号155…158和 cdecl 输出回调。`print_jbig_win32.c` 使用进程堆。共享 QM/条带算法从 `print_job.c` 提取到私有 `pj_encode_stripe`，原整页三模式和作业 API 保留，原输入/输出约定不变。

Start 立即回调20字节规范化 BIH；Write 同步复制本次行，在完整条带到达时输出，以4075字节拆分回调，保留跨条带概率、TP和两行上下文；End 回调 `(NULL,0,context)` 后释放。结束不足条带不补像素或强制编码。支持多个实例，拒绝同一实例的递归 Write，递归 End 不释放外层仍在使用的对象。分配失败在首次回调前清理，失败的 Write 保留错误状态直到 End。

**这是明确有界的 M1136 两行路径：** DWORD 对齐宽度，单平面，支持选项位0x5c，TP可开关；非零 TX 要求宽度至少160。L0=0选择 min(128,height)，MX按已观察规则限制，ORDER和OPTIONS高位按原 Start 处理。原参数 TX=0 不移动模板，正 TX 在首条带后生效，负 TX 在首条带前生效；MX=16本身不触发公开编码器的即时自适应搜索。原整页 API 的显式 `two-line-at16` 仍是此前公开策略，不因这个 ABI 变成原厂 Windows 策略。

最多64M像素/8MiB紧凑栅格/16MiB回调数据。每个实例只保存一个条带、前两行、概率状态及有界输出缓冲区，Write 返回后不借用调用者像素。对未实现配置、过量/短行、别名和资源失败明确返回失败；与原始未验证输入和第二次分配失败的行为差异没有冒充兼容。三行 GC、非 DWORD 宽度及原全部特殊/异常输入继续开放，独立整页 API 的已有三行模式保持。

StartEx 的额外优化提示不选择原版 CPU 路径；新核心统一使用可移植整数算法。列明样本的字节一致不能代替原优化实现和完整 Windows 原生对照。

## 验证

`host-05/cases.bin` 是99,220字节合成夹具，SHA-256 `6292a0880c158e64a3b92b7b1536abae2838706357526a3be9567253c56ca587`。包含67个原始代码观察场景和8个显式边界拒绝。原始 GC SHA-256 为 `346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6`，通过有界 Unicorn x86 指令执行观察；只以夹具代替分配/释放、cookie检查、处理器特性保存值及调用者回调，原整数编码与栈探测指令没有替换。每次调用核对 stdcall 栈和非易失寄存器；不是 Windows 加载整个原 DLL。

| 实际运行 | 结果 |
| --- | --- |
| 本机 O2、ASan+UBSan | 各75场景、186次Write、457次完整回调、45,836字节通过 |
| Pi armv6l/ELF32，uid1000，GCC12.2 O0/O2 | 两版均通过同一75场景 |
| WinPE x64 10.0.19041.1288 | 同一75场景通过，STREAM_EXIT=0 |
| 原整页/作业回归，本机两版、Pi两版、WinPE x64 | 各362场景通过，WinPE JOB_EXIT=0 |
| 独立生命周期，本机 O2/ASan+UBSan | 双图交错与串行字节一致、4次递归回调保护、无残留分配 |
| x86 Windows | 交叉构建通过，尚未原生执行 |

63个完整图像的原流通过新编译公开 JBIG 解码器还原全部像素；其余4个是原 End 不补行或单条带正 TX 尾标记的边界样本，不当完整图像通过。公开参考保留此前已披露的两处边界保护，未静默改上游。原整作业回归另有306幅独立编码/回解核对、64KiB分块和原子失败检查。主机/Pi流式测试另外检查3处分配失败与输入/堆保护区；这些堆注入检查没有冒充 Windows 原生堆故障注入。

## 未解决的原观察差异必须保留

初轮 `host-04` 有16个窄宽度非零 TX 字节差异，见 `native-comparison-01.json`；原输出在公开解码中也出现不完整或像素不同。`mmx-width-diagnostic.json`、`first-comparison.json` 还记录部分优化路径和三行路径的疑点。最终有界接口明确拒绝窄宽度非零 TX、三行和非 DWORD 宽度；这是**覆盖缺口，不是这些原范围已修复或已验收**。原全部优化分支、异常边界和完整 GC 仍需继续核对。

67个最终原观察中包含8个处理器特性开启的 TP 样本，其余使用明确的特性关闭夹具；不能外推为所有 MMX/全部模式已通过。独立整数 lane 检查在两个样本中分别核对3910/3948个实际 MMX 运算，没有发现该步值差异；这既不证明完整原算法正确，也不能认定问题来自模拟器。窄宽度/三行初探和失败记录保持原样，不用后来通过的子域覆盖它们。原 DLL 尚未在完整 Windows 作原生对照。

## 交付与继续工作

WinPE 实际结果保存在 `windows-native-observation.json`，是从 CUA 控制台观察的人工转录，不是自动导出的 guest 原日志。使用本阶段当前 x64 PE；测试后关闭本次窗口、恢复原 ISO，未接受 EULA、未安装完整 Windows、未修改原暂停 VM。没有 spooler、PnP注册或真实USB。

`delivery.py` 打包必要 C 源码、许可证和两份合成夹具，再从独立解压目录运行六组本机测试、重建双架构两种模块/客户端共8个相同 PE。它不包含 HP 二进制，也不在交付重建中重新生成原代码观察。见 [BUILD.md](BUILD.md) 和 `delivery-result.json`。

本阶段是原打印模块边界的一项实现进展。DrvEnablePDEV/Surface、绘图、分页/DEVMODE、原厂FED/完整自适应、真实spooler/完整Windows安装、GC其余导出和更多设备/纸面验收继续开放。P01/P02及整个驱动未完成。
