# Pi 独立 CUPS 单页 A4 验收

基线为 `9d7e80a`。采用一张低覆盖率的合成 A4 PDF，带四角标记、横纵各一根 100 mm 刻度尺和黑白方框。Pi 上安装了 `m1136-independent 0.1.0~lab5`，`dpkg -V` 未报告安装文件偏差。[单页 PDF](../../../toolchain/windows-driver-lab/cups-single-sheet.0QVwGc/one-sheet.pdf)

Pi 通过包内 PPD 和 `cupsfilter`，使用 `pdftopdf`、`gstoraster` 和包内 `rastertom1136` 生成 ZJS。隔离 `cupsd` 只监听私有 Unix socket，配置的唯一目标为本地文件，后端程序目录为空。第一次隔离调度缺少 `cups-exec` 入口，文件作业停在筛选器启动。第二次补齐系统调度辅助程序路径后，`M1136OneSheet-1` 完成，捕获与独立 `cupsfilter` 输出逐字节一致。两个隔离调度器均已停止，四个生产服务的状态、调用 ID 和 USB 共享锁摘要在成功运行前后相同。[调度回执](../../../toolchain/windows-driver-lab/cups-single-sheet.0QVwGc/pi-file-port-v2.txt)

捕获通过生产 USB 后端的格式检查。ZJS 包含一页、一份、600×600 dpi，画布为 4800×6827。JBIG-KIT 独立解码的 4,096,200 字节像素和 Pi 单独输出的 CUPS Raster 像素逐字节相同。光栅页头确认单面，黑像素占 0.98%。Pi 的打印机仍使用故障前的 USB 地址，本轮未送印。真实进纸、纸面几何和墨粉极性仍待观察。[离线检查结果](../../../toolchain/windows-driver-lab/cups-single-sheet.0QVwGc/verified.json)

| 输入或结果 | SHA-256 |
| --- | --- |
| A4 PDF | `78922b56363121520d59a0f0a9f4f1230d23d1fa093cf2f268bb1e16fcffb643` |
| 文件端口 PJL/ZJS，3079 字节 | `9838d32c97c3a51e88a5105c884e0d6215bd80c7a16d09af5358d959e25243a0` |
| CUPS Raster | `3ec4a5581df89321f8ae27fec76d8adb3811d45b43581319bbd5d8ae475a2ea1` |
| 解码后的二值像素 | `09e475749ef6823e1aee0a3334866cbbf0c0cad648c16a63a7ff4ff916cd73f2` |

## 从 lab56 安装包重放已出纸样张

用户确认 Mac IPP 的这一 A4 样张出一张且标记完整。将其原始 PDF 和已归档的 CUPS Raster 在 Pi 上分别经常规 lab56 包内滤镜重放，PDF、Raster 各走文件和标准输入。四份输出均为 3079 字节，与已发送至设备的 ZJS 逐字节一致。PDF 两条路径使用包内 PPD、`pdftopdf`、系统 Ghostscript 和包内 `rastertom1136`。本轮只写隔离文件，实体 USB 缓存计数为 86。[实体出纸证据](GEOMETRY.md) · [四路逐字节比对](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-lab56-a4-replay.txt)
