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
