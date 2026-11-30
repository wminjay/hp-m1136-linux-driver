# Pi CUPS 的 Letter 和 Legal 支持

基线为 `5161afc`。CUPS PPD 新增 Letter 和 Legal，保留 A4 默认值。Letter 和 Legal 的纸张尺寸、12 点四边距和 ZJS 纸型编号来自 Pi 上对应 M1136 的现有 hpcups PPD。独立筛选器以纸张尺寸和实际光栅宽高选择纸型，USB 后端独立核对 ZJS 纸型、页头尺寸和 JBIG 图像头。两条路径均使用当前独立编码器，离线测试使用 CUPS 与 Ghostscript 生成光栅。[配置](../../../driver_reimplementation/native/m1136-cups.ppd) · [筛选器](../../../driver_reimplementation/native/print_cups_filter.c) · [USB 后端](../../../driver_reimplementation/print_cups_usb.py)

| 纸型 | ZJS 纸型 | CUPS 光栅 | JBIG 画布 |
| --- | ---: | --- | --- |
| A4 | 9 | 4800 × 6827 | 4800 × 6827 |
| Letter | 2 | 4900 × 6400 | 4928 × 6400 |
| Legal | 3 | 4900 × 8200 | 4928 × 8200 |

Pi 上的 `cupstestppd` 通过。将同一份低覆盖率样张分别转换为 600 dpi 单面、单份作业，三份输出均通过 USB 后端格式检查。JBIG-KIT 解码逐行与原光栅比较，Letter 和 Legal 每行末尾的 28 个填充像素为白色。旧 A4 输出保持 3,079 字节且逐字节一致。三种纸型拼接成一个作业后，页记录与各自单页作业按原顺序逐字节一致。[Pi 转换](../../../toolchain/windows-driver-lab/linux-paper-sizes.roiesq/pi-filter.txt) · [独立解码](../../../toolchain/windows-driver-lab/linux-paper-sizes.roiesq/independent-decode.txt) · [混合纸型](../../../toolchain/windows-driver-lab/linux-paper-sizes.roiesq/mixed.txt)

将 Letter 每行最后一个字节的四个无效位全部置黑后，输出与原 Letter 逐字节一致。等效的 8 位灰度输入获得相同输出。纸型与光栅矛盾及末行截断均报错，标准输出为零字节。Mac 通过 22 项回归，Pi ARMv6 通过 20 项。后端测试核对纸型和 JBIG 尺寸相互矛盾时拒绝作业，未调用 USB 工厂。[光栅边界](../../../toolchain/windows-driver-lab/linux-paper-sizes.roiesq/pi-raster-boundaries.txt)

从 lab8 包提取 PPD 和筛选器，在 Pi 的私有 Unix socket 启动隔离 CUPS。分别以 `media=Letter` 和 `media=Legal` 提交 PDF，两个作业均完成，私有文件端口捕获与直接转换逐字节一致。隔离调度器已正常关闭。生产 CUPS 队列配置、四个服务状态及调用 ID、共享 USB 占用摘要和 lab7 安装版本在整个调度试验前后相同。本轮实体用纸为零，实机进纸与纸面几何待验证。[隔离 CUPS 回执](../../../toolchain/windows-driver-lab/linux-paper-sizes.roiesq/pi-file-port.txt)

Pi 上两次构建得到逐字节相同的 94,080 字节 ARMHF 安装包 `0.1.0~lab8`，SHA-256 为 `d8adbe14a238d84fea6c6ecf923cb07b93ec0d5d610d60cbab9e724f1a82786b`。[安装包](../../../toolchain/windows-driver-lab/linux-paper-sizes.roiesq/m1136-independent_0.1.0~lab8_armhf.deb) · [构建记录](../../../toolchain/windows-driver-lab/linux-paper-sizes.roiesq/pi-package.txt)

## PPD 0.6 的其余十种固定纸型

A6、A5、两种日本明信片、JB5、Executive、三种 16k 和 8.5 × 13 英寸 Foolscap 采用原厂 M1136 PPD 的纸张尺寸与可打印区域。Windows HPM1130SD.SDD 和现有 Windows ZJS 映射核对纸型编号。PPD 0.6 由此覆盖两份型号证据共同列出的 18 种固定纸型。[原厂 PPD](../../reference-source/hplip-3.22.10+dfsg0/ppd/hpcups/hp-laserjet_professional_m1136_mfp.ppd) · [Windows 字段映射](../print-zimf-job/MODE.md) · [独立 PPD](../../../driver_reimplementation/native/m1136-cups.ppd)

| PPD 纸型 | ZJS 编号 | Bookworm 和 macOS 光栅 | Ubuntu 光栅 |
| --- | ---: | --- | --- |
| A6 | 24 | 2283 × 3300 | 2280 × 3296 |
| A5 | 25 | 3300 × 4758 | 3296 × 4761 |
| Postcard | 71 | 2158 × 3300 | 2162 × 3296 |
| DoublePostcard | 72 | 3300 × 4525 | 3296 × 4525 |
| JB5 | 96 | 4002 × 5814 | 3999 × 5812 |
| Executive | 1 | 4150 × 6100 | 4150 × 6100 |
| 16k195x270 | 34 | 4308 × 6117 | 4306 × 6120 |
| 16k184x260 | 89 | 4150 × 5942 | 4147 × 5942 |
| 16k197x273 | 17 | 4450 × 6250 | 4450 × 6250 |
| FLSA | 10 | 4900 × 7600 | 4900 × 7600 |

实际 Bookworm CUPS 2.4.2／Ghostscript 10.00、Ubuntu CUPS 2.4.16／Ghostscript 10.06 和 macOS CUPS 分别生成光栅。Bookworm 和 Ubuntu 的 JB5 整数点值为 516 × 729，macOS 为 516 × 728。三套环境的原生滤镜和后端均通过，JBIG-KIT 逐行核对所有新增纸型的有效像素和填充。JB5 和 Monarch 共用 ZJS 96，两页同一作业按各自尺寸编码，纸型与光栅错配及页头与 JBIG 头错配均拒绝。此前八种纸型在各环境分别与 PPD 0.5 和其滤镜逐字节一致。65 项相关回归通过。[滤镜](../../../driver_reimplementation/native/print_cups_filter.c) · [后端](../../../driver_reimplementation/print_cups_usb.py) · [离线验证](validate.py)

用 `9ef584d` 的 PPD 和滤镜 C 源码作为基线。基线和候选滤镜使用同一份 `print_job.c`。解码器输出无文件头的 JBIG 像素行。

```sh
PYTHONPATH=. python3 analysis/reimplementation/linux-print-paper-sizes/validate.py \
  --filter /path/to/rastertom1136 --decoder /path/to/raw-jbig-decoder \
  --baseline-ppd /path/to/m1136-0.5.ppd --baseline-filter /path/to/rastertom1136-0.5
```

私有队列分别核对新建、原样 0.2 至 0.5 模板升级、重复初始化、管理员改版及符号链接。两套 Linux `cupstestppd` 在跳过系统滤镜路径检查后通过，并报告部分原厂选项名与 Adobe 标准名不同。实体进纸与纸面几何仍待验证。[队列准备](../../../tools/m1136_cups_prepare.sh)

Pi ARMv6 使用 lab51 包内滤镜和真实 Bookworm CUPS 核对 18 种固定纸型。十种新增纸型分别通过像素和填充的 JBIG 解码核验，原八种作业与 lab50 逐字节一致。JB5 和 Monarch 混合作业均使用 ZJS 96、各自保持原几何，交叉尺寸被拒绝。USB 传输计数保持 86。[ARMv6 核验回执](../../../toolchain/windows-driver-lab/pi-linux-fixed51.NuFVj8/pi-paper-sizes.txt)
