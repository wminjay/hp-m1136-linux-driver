# Pi 独立 SANE 后端

## SANE 灰度和彩色对比度

`contrast` 接受 −100% 至 +100% 的 SANE 定点值，默认 0，按与亮度相同的规则换算成十分之一百分点。SANE 暂存交付像素时，先应用现有亮度偏移及 0–255 限幅，再映射对比度。RGB8 逐通道处理。原 Windows 灰度路径映射显示调色板并保留索引，SANE Gray8 则直接交付等效显示灰度。Lineart 禁用该选项，继续以独立阈值输出一位图。原厂负对比度可把调色板的黑白端点映射到灰阶，一位 SANE 图像无法表示这两个灰阶。原 USB 帧、PNM、工作进程参数和采集回执均保留原样。[Windows 像素与调色板证据](../twain-edit-palette/REPORT.md#原程序与像素顺序证据) · [SANE 后端](../../../driver_reimplementation/native/sane_m1136.c)

复用的整数查找表源文件 `scan_contrast.c` 的 SHA-256 为 `f64eda779e5742e0f63304f194125be1fdcc6475f89eac14e74b4e4c37bb6e6c`。原指令对照的 2,169 份 LUT 汇总 SHA-256 为 `e1bb23490153d9b16496a65684c18362f1f1eff5db416bff69709bdfc7e03100`。冻结的 +100% 和 −68.3% 两份 256 字节表摘要依次为 `5e6a89f0268dc05c5648378b327d72a68dbf7d392ee3c08c2007f00eb8da792f` 和 `dbc2120ca26f70f361c2fbebf552f0e3b5fe55c8a5fd51ee45cdd4a65b8ae2c1`。灰度样本 128 经 +50% 亮度及 −68.3% 对比度后为 144，调换处理次序时为 167。[数值证据及边界](../scan-contrast/REPORT.md) · [冻结向量](../../../test_capture_contrast_vectors.h)

Linux aarch64 上的真实 `scanimage` 通过 SANE DLL 加载候选，逐字节对照六份跨暂存分块的合成 PNM，包含中性、近零、正负对比度、与亮度叠加及预览。每次均核对合成 worker 的原始摘要和参数。原生优化和 ASan／UBSan 测试核对模式切换、忙态、超界和 Lineart 位图。10 项数值与 worker 回归通过，默认整幅模型再次逐字节核对 107,314,200 字节和 EOF。源归档检查确认查找表代码与头文件均随包提供。此次验收未访问 Pi 或实体设备。[真实 scanimage 夹具](verify_contrast.py) · [原生回归](../../../test_sane_m1136_cancel.c)

Pi ARMv6 用 lab54 对应源码与真实 `scanimage` 复验六组输出，字节和 worker 摘要均匹配。按已解包的原生模块查询到默认 0、范围 −100% 至 +100% 的选项，线稿对比度请求仍在启动前拒绝。USB 缓存计数为 86，对比度实体采集待验证。[Pi 构建和对照](../../../toolchain/windows-driver-lab/pi-sane-contrast54.OpU4iL/pi-contrast.txt)

## SANE 灰度和彩色亮度

`brightness` 接受 −100% 至 +100%，默认 0。SANE 定点输入换算为原厂 TWAIN MEMORY 使用的十分之一百分点，Gray8 与 RGB8 分别采用原厂的偏移系数及舍入规则，每个交付样本独立限制在 0–255。亮度只作用于交付暂存中的像素，原始 USB 帧、设置、PNM 和摘要保留。Lineart 使用独立的 `threshold`，切换模式后恢复同一打开句柄先前设置的亮度。[原厂亮度对照](../twain-brightness/REPORT.md) · [SANE 实现](../../../driver_reimplementation/native/sane_m1136.c)

隔离 Debian ARM64 的原生优化和 ASan／UBSan 构建通过。真实 `scanimage` 逐字节核对了 Gray8 负分数、RGB8 最小值和 Lineart 阈值 75% 的合成图。原生测试另核对中性值、正负限幅、名义尺寸、EOF、模式切换及亮度和阈值分别保留。[原生测试](../../../test_sane_m1136_cancel.c)

Pi ARMv6 的原生测试及真实 `scanimage` 也通过。−100% 的灰度和开启预览的 RGB8 输出均逐字节匹配预期裁剪值，USB 传输计数保持 86。新亮度选项的实体扫描仍待验收。[ARMv6 亮度回执](../../../toolchain/windows-driver-lab/pi-sane-brightness.qhdC9C/pi-brightness.txt)

## SANE 预览

SANE 前端可按标准设置布尔选项 `preview`。默认关闭。开启时实际采集最高 150 dpi，前端选择的 75 dpi、模式和选区继续传给同一个工作进程。读取 `resolution` 始终返回用户值，关闭预览立即恢复该值对应的采集参数。150 dpi 上限沿用 TWAIN 预览的分辨率，选区保留给 SANE 前端控制。XSane 在设置预览选区和分辨率后开启这个选项。[SANE 1.06 预览接口](https://sane-project.gitlab.io/standard/api.html#preview-mode-option) · [XSane 实现](https://sources.debian.org/src/xsane/0.999-10/src/xsane-preview.c/) · [TWAIN 预览采集](../twain-live-preview/REPORT.md#实际行为)

Linux aarch64 上，真实 `scanimage` 通过 SANE DLL 加载新后端并发现 `--preview`。600 dpi A4 请求开启预览后按 150 dpi 采集，75 dpi 偏移选区按 75 dpi 采集，关闭预览的同一偏移选区按 600 dpi 采集。三份合成 PPM 的像素均逐字节相符，关闭预览的 600 dpi A4 请求仍超出普通像素预算。原生测试核对同一句柄的开关、参数重载、回传像素和读图期间的忙状态。此前的 75 dpi Gray8 整幅实体结果对照过原始 USB 帧，SANE 预览选项本身仍待实体确认。[SANE 后端](../../../driver_reimplementation/native/sane_m1136.c) · [原生测试](../../../test_sane_m1136_cancel.c) · [75 dpi 实体采集](../linux-scan-reconnect-retry/REPORT.md)

Pi ARMv6 同样通过原生 C 回归及真实 `scanimage` 的三组选择。后端加载自私有 SANE 目录，三个合成 PPM 均回传 2 × 2 的 12 个预期 RGB 字节，USB 传输计数保持 86。[ARMv6 预览核验](../../../toolchain/windows-driver-lab/pi-sane-preview.UPPXdI/pi-preview-verified.txt)

## 分块采集在 ARMv6 的验证

采集进程把原始 USB 记录和协议帧分批写入原有 v1 归档，把重组后的像素行暂存到磁盘。文件同步后释放对应原生证据，调用次数及预留字节预算继续累计。命令意图仍在发送前同步。SANE 前端等工作进程完整退出后才交付图像，独立核验器分块校验归档、逐行重组原始像素并对照最终 PNM。[原生证据](../../../driver_reimplementation/scanner_linux.py) · [采集](../../../driver_reimplementation/scanner_capture_run.py) · [独立核验](../scan-capture-streaming-verify/REPORT.md)

用同一份合成 600 dpi RGB8 选区对比 `fa2554e` 与 lab45。夹具为 3600 × 2592，传入 28,055,808 字节原始像素及行填充。输出 PPM 的 SHA-256 均为 `8f5d352b4ff297aec5202c62b4041641432f4e73484d0638639dbac2f2d89d59`。ARMv6 采集进程峰值 RSS 从 127,197,184 字节降至 16,183,296 字节，Mac 从 147,488,768 字节降至 28,246,016 字节。Pi 的新版样本与模型回归并行运行，耗时不能视为独立吞吐量对比。[夹具](../../../toolchain/windows-driver-lab/scan-native-memory.oktOWg/capture-profile.py) · [Pi 基线](../../../toolchain/windows-driver-lab/scan-native-memory.oktOWg/pi-capture-baseline.log) · [lab45 运行](../../../toolchain/windows-driver-lab/pi-linux-spool45.ey4uQd/pi-build-benchmark.log)

ARMv6 原生 SANE 另逐字节验证 27,959,283 字节合成 RGB、跨分块线稿、取消、完整写入后的工作进程失败和短写。测试程序测得前端峰值 RSS 增量为 0 KiB。64 MiB 原生输入合成测试的主机峰值 Python 分配由 69,900,627 降至 177,432 字节。本轮 Pi 验证只使用合成输入，默认分辨率和像素预算保持原有范围。[Pi 前端](../../../toolchain/windows-driver-lab/scan-native-memory.oktOWg/pi-sane-spool.log) · [原生历史基准](../../../toolchain/windows-driver-lab/scan-native-memory.oktOWg/benchmark.jsonl)

Pi 上的两份选区归档各含 455 个文件。454 个内容摘要相同，事件日志因改为按发生顺序归档而变化。固定源码在 ARMv6 上以 Python 优化模式通过 54 项采集、归档核验和原生 USB 替身测试。[归档对照](../../../toolchain/windows-driver-lab/scan-native-memory.oktOWg/pi-profile-parity.log) · [Pi 模型回归](../../../toolchain/windows-driver-lab/scan-native-memory.oktOWg/pi-integrated-models.log)

## 1200 dpi 原厂证据与实体探测范围

HP 手册第 96 页列明硬件上限为 1200 ppi，软件增强上限为 19,200 ppi。原厂 TWAIN 将设备请求限制在 1200 dpi，只有更高的输出档位才在主机上插值。这台设备原有 HPAIO 探测和 eSCL 能力记录都列出 1200。现有独立 USB 实扫最高已核验至 600 dpi 选区。[HP 用户手册](https://h10032.www1.hp.com/ctg/Manual/c01760651.pdf#page=110) · [原厂 TWAIN 路径](../twain-high-dpi/REPORT.md) · [原 HPAIO 探测](../../focused/scan-options-20261103.txt)

首个候选请求为 1200 dpi Gray8、平板来源和距左、上边各 1 英寸的 1 × 1 英寸选区。按上、左、下、右顺序，选区为 `(100,100,200,200)`，单位为百分之一英寸。名义像素数为 144 万，实际行列以设备回报为准。沿用实体 GET 的保留字段，仅改写 DPI（偏移 `0x0c`）、Gray8 布局 6（`0x3c`）、矩形（`0x40`–`0x4c`）及色彩标志 0（`0x60`）。由已有实体 GET 模板生成的候选 SET 摘要为 `0f39c347283ea86c02564aac6139fc00e2178d07f35984a53bd45c3f841d961d`。

设置探测先核对 GET、LOCK、SET、RELEASE 和关闭。后续一次实体采集需要核对设置回报、Gray8 行跨度、有效宽度、行数、结束事件、RELEASE、原始帧和 PNG 像素。若要测定实际光学分辨能力，需要比较同一区域的 600 和 1200 dpi 已知精细靶标。当前证据来自源代码和既有回执，独立 1200 dpi 实体采集及 SANE 接入仍待验证。

## SANE 前端分块暂存图像

SANE 前端以 16 KiB 分块写入 `/var/tmp` 的匿名临时文件。文件系统不支持 `O_TMPFILE` 时，前端先以专有权限创建文件并解除目录链接，再写入像素。前端确认完整帧、管道 EOF 及工作进程正常退出后才发布文件描述符和实际图像参数。取消、截断、尾随数据、工作进程失败和本地写入失败都会丢弃未发布帧。线稿在分块过程中保持每行位序和填充，输出文件只保留转换后的位图。分辨率与像素预算沿用现有范围。

600 dpi 整幅 Lineart 完成后，匿名文件按实际的每行字节数和行数截短。ARM64 Bookworm 的合成工作进程报告 5001 × 6900。旧代码把预留文件截至 34,506,900 字节的 Gray8 长度，修复后截至 4,319,400 字节的 1 位位图长度。原生夹具在句柄打开时检查实际文件长度、逐行位序和 EOF；真实 `scanimage` 的 PBM 全部字节也与预期一致。开扫前的空间预留和图像交付条件照旧。 [原生回归](../../../test_sane_m1136_cancel.c) · [离线回执](../../../toolchain/windows-driver-lab/local-lineart-spool.20261201/candidate.log) · [scanimage 核对](../../../toolchain/windows-driver-lab/local-lineart-spool.20261201/scanimage.log)

在隔离的 Debian 12 aarch64 容器中，GCC 12 优化构建和 ASan／UBSan 构建均通过。两个构建逐字节核对同一份 27,959,283 字节 RGB 图像，前端峰值 RSS 增量均为 0 KiB。原生测试还核对文件尺寸限制导致的短写、完整输出后的工作进程失败、尾随数据及描述符回收，并验证三行宽 32,771 像素的线稿在分块间的结果。验收使用合成工作进程，未操作 Pi 或实体设备。[原生测试](../../../test_sane_m1136_cancel.c) · [工作进程夹具](../../../tools/sane_cancel_worker_fixture.py)

### 最后像素交付后立即释放暂存

旧后端在最后一次 `sane_read` 成功交付像素后，仍持有匿名图像文件，直到句柄关闭、重新扫描或参数变化。新测试在读完 27,959,283 字节 RGB 后、客户端保留句柄且还没读 EOF 时核对描述符，在 lab72 源码上复现残留。修复后最后一次成功读立即关闭文件；保留实际参数和稳定 EOF，零长度读不会提前丢弃未读图像。原生测试还核对同句柄复扫、阻塞模式及参数变更后的状态，以及 600 dpi 整幅线稿在最后一行交付后没有匿名文件残留。取消过程中不改变工作进程或 USB 处置。

ARM64 的优化及 ASan／UBSan 构建、Pi ARMv6 的优化构建均通过。两边的真实 `scanimage` 从合成工作进程收到同一份 4,319,400 字节整幅线稿，核对所有位和行填充，PBM 摘要一致。随后用 lab73 包内二进制在 Pi 重放并得到相同 PBM。ARM64 另通过 1200 dpi 固定灰度选区及灰度／彩色条带的合成 `scanimage` 回放，主机 292 项扫描回归通过。这些测试没有实体 USB，也未切换生产。[ARM64 基线和修复](../../../toolchain/windows-driver-lab/local-sane-spool-retirement/arm64.txt) · [Pi ARMv6 和 scanimage](../../../toolchain/windows-driver-lab/local-sane-spool-retirement/pi.txt) · [Pi 包内回放](../../../toolchain/windows-driver-lab/local-sane-spool-retirement/pi-packaged-sane.log) · [1200 dpi 条带](../../../toolchain/windows-driver-lab/local-sane-spool-retirement/strips-arm64.txt)

### 客户端取消读取时丢弃未读图像

在采集已结束、客户端尚未读完时，`sane_cancel` 仍只设置可从信号处理器使用的标记，不直接关闭其它调用可能正在使用的文件描述符。之后 `sane_read` 发现标记会关闭并丢弃暂存，返回 `CANCELLED` 和零字节；重复读仍为 `CANCELLED`。若客户端不再发起读取，关闭句柄或重新开始时仍会清理。不改变采集中取消所需的设备协议与恢复条件。

ARM64 上用新原生用例复现 lab73 源码在 `CANCELLED` 之后仍持有文件的行为，优化及 ASan／UBSan 构建均通过修复后的测试。Pi ARMv6 也验证了尚未读图和只读一部分就取消的两种情况，以及同句柄的正常复扫。真实 `scanimage` 配合合成工作进程重放整幅线稿，PBM 仍逐字节相同。以上不涉及实体 USB。[ARM64 基线和修复](../../../toolchain/windows-driver-lab/local-sane-cancelled-spool/arm64.txt) · [Pi 回放](../../../toolchain/windows-driver-lab/local-sane-cancelled-spool/pi.txt)

### USB 已释放后的交付取消

USB 采集已明确结束并关闭后，工作进程还要核验图像再通过管道发送像素。lab77 的这一阶段不再使用采集时的取消处理，SIGTERM 会直接终止进程，SANE 报 I/O 错误。工作进程现在仅对已确认关闭的图像，在交付期间捕获取消，并在校验块、输出块和最终 flush 前后检查取消。若取消发生在核验期间，不发帧头；若已发部分数据，退出状态 130 使 SANE 不发布该帧并清理暂存。未知采集结果及图像损坏仍不被当作正常取消，也不改变 USB 租约或硬件取消规则。

新测试在第一块像素写出时注入实际 SIGTERM；lab77 基线仍进入原信号处理器，修订版返回取消且不发送后续块。原生测试用写入帧头和部分像素后退出 130 的工作进程，验证 SANE 返回取消、没有可读图像或遗留文件描述符，随后仍可正常扫描。主机 92 项回归、ARM64 原生隔离测试及 Pi ARMv6 的 9 项工作进程测试和原生隔离测试通过。lab78 已纳入修订，并在 Pi 重新通过包内测试；没有访问实体 USB。[包验收](../linux-deb/REPORT.md#lab78-的扫描交付取消候选)。[Pi 验证](../../../toolchain/windows-driver-lab/local-sane-worker-delivery-cancel/pi-targeted.log) · [基线](../../../toolchain/windows-driver-lab/local-sane-worker-delivery-cancel/lab77-baseline.txt) · [原生模型](../../../toolchain/windows-driver-lab/local-sane-worker-delivery-cancel/arm64-native.txt)

## 分块交付与高分辨率预算

SANE 工作进程先分块核对完整 PGM／PPM 的头、长度和原回执摘要，校验通过后才发出 `M113` 头。发送前逐块重算累积摘要，发送过程中出现的变化使工作进程退出失败。SANE 只有在收齐图像并确认子进程实际退出 0 后才提供像素。采集阶段及实体设备原始帧、USB 读入和回执格式继续沿用当前路径。输出报错发生在已确认 RELEASE、关闭及归档之后。[工作进程](../../../tools/scan_sane_worker.py) · [SANE 后端](../../../driver_reimplementation/native/sane_m1136.c)

对 3072 × 3072 的合成 RGB8 图像，旧、新工作进程输出均为 28,311,568 字节，SHA-256 为 `a4f69cdc4af4ae8530229e687b1fd6aa62815084714a09cb2f0ef83878d3ade5`。Mac `tracemalloc` 测得工作进程交付函数的峰值 Python 分配由 28,316,527 降至 168,292 字节，单次发送最多 65,536 字节。255 项采集与工作进程回归通过。Debian 12 aarch64 的实际 SANE C 后端对分别输出部分图像和完整图像后退出 2 的替身均返回 I/O 错误，`sane_read` 提供零字节，下一次成功图像逐字节一致。[工作进程用例](../../../test_scan_sane_worker.py)

按当前选区单位和计划的向上取整规则，A4 使用右边界 826，整平板使用 850，底边均为 1169。设备回传可能有行补齐或不同的有效像素数。下表为计划像素且不计线缆帧头、附加行填充和运行时内存。

| 请求 | 像素 | Gray8 字节 | RGB8 字节 |
| --- | ---: | ---: | ---: |
| 600 dpi A4 | 4956 × 7014 | 34,761,384 | 104,284,152 |
| 600 dpi 整平板 | 5100 × 7014 | 35,771,400 | 107,314,200 |
| 1200 dpi A4 | 9912 × 14028 | 139,045,536 | 417,136,608 |
| 1200 dpi 整平板 | 10200 × 14028 | 143,085,600 | 429,256,800 |

现有采集进程同时保留原生 IN 历史、解出的协议帧和重组行。在生成 PNM 时还创建连续像素和连续 PNM，各有近一份图像大小。设线缆有效数据量为 `W`，像素量为 `P`，该时刻约需 `2W + 3P`，以下界 `W >= P` 计算，600 dpi 整平板 RGB8 将占 511.71 MiB，尚未计入 Python、系统和服务。1200 dpi 整平板单张 RGB8 已占 409.37 MiB，连同 C 的完整图像缓冲也需单独控制。两份 USB 归档与一份 PNM 的磁盘下限分别约为 307.03 MiB 和 1228.11 MiB。独立验收器当前读入所有归档并拼接源帧，有同量级的内存压力。[采集保留对象](../../../driver_reimplementation/scanner_capture.py) · [原生 IN 历史](../../../driver_reimplementation/scanner_linux.py) · [独立验收器](../../../tools/scan_capture_verify.py)

当前限制仍为 9 Mi 像素、16／32 MiB 帧证据、64 MiB 原生提交预算及 64／96 MiB 文件归档。1200 dpi 的整平板计划还超过现有 10,000 行限制。后续扩大范围需要将原生 IN、解析帧和光栅行按受控预算写入私有文件，逐块核对帧与像素关系并独立验证证据；同时保留截断、超时、取消及断连时的原占用处理。600 dpi 整幅需用同一张有标记的已知原稿测量 ARMv6 上的实际峰值内存、磁盘余量和 180 秒采集总期限，再核对实际行列、四边、源字节、RELEASE 和占用。1200 dpi 还需先按原厂物理采集上限的参考，以预算内小选区核对实体 SET、设备回报和帧格式。本轮未访问 Pi 或 USB，支持范围仍为既有 75／150／300 dpi 与预算内 600 dpi。[原厂物理采集上限的参考](../twain-high-dpi/REPORT.md) · [75 和 600 dpi 实测](../linux-scan-reconnect-retry/REPORT.md#整机断电后的恢复与-75600-dpi-实扫)

## SANE 线稿阈值

原厂 TWAIN 根据亮度改变黑白转换阈值。独立 Linux 后端使用标准 SANE `threshold` 选项直接设置同类截止点，取值为 0–100%。选项仅在线稿模式可用，同一打开句柄切回线稿时保留设置。默认 50% 对应已有实扫验证的 8 位截止点 128。Gray8 采集和选区沿用现有流程。设备结束、RELEASE 和完整灰度图均确认后，低于截止点的像素写为黑色，按最高位优先打包并按行补零。AirSane 继续使用默认阈值。[原厂阈值行为](../twain-brightness/REPORT.md) · [SANE 后端](../../../driver_reimplementation/native/sane_m1136.c)

Debian 12 aarch64 隔离容器中的 GCC 12 普通构建和 ASan／UBSan 构建均通过。原生夹具校验 0、25、50、75、100% 的极性、截止点、行填充、无效参数、有效读图期间的忙态，以及切换模式时的选项刷新与阈值保持。真实 `scanimage` 1.2.1 加载本次 SANE 后端，由合成工作进程提供源图，`--mode Lineart --threshold 75` 得到逐字节一致的 11 × 2 PBM。另有 253 项采集与工作进程回归通过。本轮无实体 USB、Pi 操作或部署。[原生用例](../../../test_sane_m1136_cancel.c)

ARMv6 实机验收可复用带有跨截止点灰阶的同一张非敏感原稿。在相同 DPI 与物理选区分别采集两个阈值，逐像素将每份 PBM 与该次作业保留的原始灰度图对照，同时确认来源帧、实际行列数、USB RELEASE 和共享占用已清理。600 dpi 整幅和 1200 dpi 仍待采集预算与设备验证。

Pi ARMv6 的 lab43 已用真实 `scanimage` 和同一张非敏感原稿验证 25% 与 75%。两次均请求 150 dpi、100 mm 方形区域，选项量化为 100.076 mm，设备均返回 584 × 600。逐位比对确认 PBM 与各次保存的原始 Gray8 图一致，须为黑色的像素分别为 14,094 和 42,447。所有采集文件与清单摘要相符，协议 RELEASE、USB 关闭及共享占用清理均通过。原图留在 Pi 私有目录。[ARMv6 实扫回执](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/scan-threshold.log)

## 75 dpi 整页和 600 dpi 选区

基线为 `2aec930`。Linux 独立采集、SANE 后端和密封命令行入口新增 75 和 600 dpi，适用于 Gray8 和 RGB8。SANE 线稿使用原来的 Gray8 转换。75 dpi 支持 A4 整页。600 dpi 沿用 9 Mi 像素上限，可请求预算以内的选区。超出上限的请求在启动采集进程前返回参数错误。默认仍为 150 dpi。独立核验器继续检查请求与设备报告的 DPI、选区及完整像素。[采集核心](../../../driver_reimplementation/scanner_capture.py) · [SANE 后端](../../../driver_reimplementation/native/sane_m1136.c) · [独立核验器](../../../tools/scan_capture_verify.py)

Mac 的 98 项相关测试通过。合成帧逐字节核对了 75 dpi A4 灰度和 600 dpi 偏移灰度选区，以及四种分辨率的 RGB 行重组。有界输出保留实际源行，无需填补缺失像素。Pi ARMv6 的原生 SANE 测试确认 75 dpi 默认 A4 参数为 620 × 877，600 dpi 整平板请求在启动工作进程前被拒绝，600 dpi 小选区按计划传入合成工作进程并完整取回测试像素。首轮夹具把平板最大宽度代入默认 A4，复核后修正。并行测试时扩大了合成取消夹具的等待窗口，修订后的原生测试独立通过。[Pi 原生测试](../../../toolchain/windows-driver-lab/pi-scan-dpi.GG4LYA/pi-native-verified.txt)

lab36 已在 Pi 原生构建，armhf 软件包 SHA-256 为 `dc6909ccd0555ebd430101fb9d7862907552424aedcdb760c4ce868a31a88498`。候选包仍在暂存目录，Pi 生产包为 lab33。打印机仍使用设置读取失败时的 USB 地址 6，75 dpi 与 600 dpi 实扫待验收。[构建回执](../../../toolchain/windows-driver-lab/pi-scan-dpi.GG4LYA/pi-build.txt) · [对应源码归档](../../../toolchain/windows-driver-lab/pi-scan-dpi.GG4LYA/m1136-independent_0.1.0~lab36_source.tar.gz)

Pi 的 `scanimage` 从解包的 lab36 动态库读取到四种分辨率，默认 150 dpi。600 dpi 彩色偏移选区的密封准备通过 Pi 上 41 项模型和实际命令行预览，未打开 USB。首轮模型通过后，预览暴露了远程准备脚本遗漏 600 dpi 参数，修正后重新封装核对。此份准备回执绑定 USB 地址 6，设备重新枚举后需要按新地址重新准备。[scanimage 选项](../../../toolchain/windows-driver-lab/pi-scan-dpi.GG4LYA/pi-scanimage-options.txt) · [密封准备回执](../scan-usb/capture-entry-prep/20261129-194726-1697f6/ssh.stdout)

## 1 位线稿

lab23 的 `m1136:flatbed` 新增 `Lineart`，沿用 150/300 dpi、毫米选区和 Gray8 采集。完整灰度帧通过原有校验后，低于 128 的采样值转为黑色。按 SANE 的 1 位格式，以每行最高位起排，行尾未使用位补零。默认模式仍为灰度。[SANE 图像传输规范](https://sane-project.gitlab.io/standard/1.04/environment.html) · [后端实现](../../../driver_reimplementation/native/sane_m1136.c)

Pi ARMv6 的真实 `scanimage` 用合成采集进程获得 11×2 的 PBM，逐字节核对阈值、黑白极性和逐行填充。同一后端的灰度和 RGB 输出也逐字节匹配，截断及尾随数据均无图像输出。原采集取消测试通过，Mac 通过 18 项采集和恢复回归。实体采集及 AirSane 线稿传输仍待验证。[Pi 原生测试](../../../toolchain/windows-driver-lab/pi-sane-lineart.EZyuCc/final/pi-scanimage.txt)

Pi 从对应源码归档构建 lab23，epoch 为 `1795955200`。安装包为 109734 字节，SHA-256 为 `6787886845abe9ad6c2ca703a7566708cbcc88abea36e0eb297558d3f35df1ec`。[安装包](../../../toolchain/windows-driver-lab/pi-sane-lineart.EZyuCc/final/m1136-independent_0.1.0~lab23_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/pi-sane-lineart.EZyuCc/final/m1136-independent_0.1.0~lab23_source.tar.gz)

Pi 已安装 lab23。和 lab22 相比只有 SANE 动态库的内容变化，系统 `scanimage` 已列出三种模式。部署前后 USB 仍为故障时的地址 6，原扫描占用、CUPS spool 与服务状态一致。用纸 0 张。[系统安装记录](../../../toolchain/windows-driver-lab/pi-sane-lineart.EZyuCc/final/pi-production-install.txt)

## 采集进程的取消信号

Pi ARMv6 的原生测试将前端线程的 SIGTERM 屏蔽，同时将该信号设为忽略。lab15 启动的合成采集进程没有处理 SANE 发出的 SIGTERM。修正版用独立的进程信号设置启动采集进程，取消后 SANE 不返回像素，前端的信号设置保持一致。同一个句柄随后取得另一张 2×2 合成彩色图，12 个 RGB 字节和流结束状态均匹配。Mac 另通过 37 项采集、USB 和重连回归。[Pi 原生回归](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/pi-native-cancel.txt) · [C 测试](../../../test_sane_m1136_cancel.c) · [合成采集进程](../../../tools/sane_cancel_worker_fixture.py)

从对应源码归档在 Pi 上两次构建 lab16，安装包逐字节一致，大小 106016 字节，SHA-256 为 `6a285b65f490c738a7b03b51200319620c7488db751065d414a0592b2d5dbc4f`，构建 epoch 为 `1795945172`。隔离升级验证保留原扫描占用，包内仅 SANE 动态库内容变化。最终 ARMv6 动态库通过实际装载和初始化。[安装包](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/m1136-independent_0.1.0~lab16_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/m1136-independent_0.1.0~lab16_source.tar.gz) · [隔离升级](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/pi-isolated-install.txt)

Pi 系统已升级到 lab16。生产队列、独立打印记录、原服务和待恢复的扫描占用核对一致。扫描和管理入口通过计划检查，实体设备仍在故障时的 USB 地址。采集进程收到取消信号后的真实 USB 清理仍待重连后验证。本轮用纸 0 张。[系统升级](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/pi-production-install.txt)

## 初次接入 SANE

基线为 `29b259b`。新增 `m1136:flatbed` SANE 后端，接受 150/300 dpi、Gray8/RGB8 和毫米选区。调用端的毫米值四舍五入到协议的百分之一英寸。后端复用现有 Pi 扫描入口、USB 占用与扫描过程的取消处理，只有完整图像、协议释放与本地关闭均确认后才输出图像。SANE 的 `start` 等待本次取得整幅有界图像，`read` 提供精确的尺寸、行字节和像素。仅支持阻塞读取。进程处理中取消请求由信号安全标志传递，硬件清理仍取决于正在执行的调用返回。[SANE API](https://sane-project.gitlab.io/standard/api.html) · [后端](../../../driver_reimplementation/native/sane_m1136.c) · [采集进程](../../../tools/scan_sane_worker.py)

Pi ARMv6 上真实的 SANE 动态装载器和 `scanimage` 发现 `m1136:flatbed`。用一个合成采集进程核对默认 150 dpi Gray8 和自定义选区的 300 dpi RGB8，`scanimage` 交付预期的 P5/P6 像素。短数据、尾随数据、设备忙和采集中 SIGINT 均产生对应失败结果，输出无图像。Mac 通过 78 项扫描入口、SANE 进程、USB 与相邻打印回归。[Pi scanimage 日志](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/pi-sane.txt)

隔离 AirSane 仅监听私有 Unix socket，关闭 mDNS 和热插拔。eSCL 能力显示灰度、彩色和 150/300 dpi。HTTP 彩色取图返回 3×2 PNG，独立解压并逆滤波后全部 18 个 RGB 字节一致。第二次取图返回 404，扫描器状态回到 Idle。AirSane 自己先将毫米坐标四舍五入到整毫米，本次 300 dpi 选区最终进入后端的百分之一英寸矩形为 `[20,12,71,110]`。[Pi AirSane 日志](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/pi-airsane-v2.txt)

两次 Pi 原生构建生成逐字节相同的 101,324 字节 ARMHF `0.1.0~lab11`。SHA-256 为 `2ac1affcfb721033874c9bf335b26179c1be8badd00bd32a10105e3b0a19822c`。隔离 dpkg 安装校验通过，ELF32 ARM 导出 13 个 SANE ABI 入口。包默认不往 SANE 配置注册后端。采集进程要求管理员提供受信模板及摘要，缺少时返回拒绝访问，无图像输出。Pi 已配置的默认扫描服务保持原配置。[安装包](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/m1136-independent_0.1.0~lab11_armhf.deb) · [隔离安装](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/pi-isolated-install.txt)

生产 Pi 仍运行 lab9，打印机仍在原故障 USB 地址。物理采集入口目前沿用既有维护窗口，要求暂停旧服务。常驻 AirSane 的实机采集需要独立完成 USB 协调及通知切换。300 dpi 彩色仍有选区像素预算。此次 SANE 与 eSCL 测试的图像来自合成采集进程，未启动实体扫描或打印。
