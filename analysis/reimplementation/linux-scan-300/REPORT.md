# Pi 独立扫描的 300 dpi 支持

## lab32 整页灰度实体扫描

Pi ARMv6 的 lab32 和 AirSane `0.4.16+lineart3` 通过私有 eSCL 套接字完成 300 dpi A4 Gray8 整页。设备回报 `[0,0,1169,827]` 百分之一英寸与 2480 × 3506 像素。独立验收从 234 个 USB 图像帧恢复 8,694,880 个源像素，逐字节匹配 PGM 和 8 位灰度 PNG。eSCL 同一次取图先返回两次 102，随后返回 200，后续再取返回 404。设备协议和 USB 接口均已释放，原打印队列恢复空闲。[实体扫描与回执](../../../toolchain/windows-driver-lab/pi-gray300-full.bP8tu5/pi-scan.txt) · [独立验收器](../../../toolchain/windows-driver-lab/pi-gray300-full.bP8tu5/verify-gray-roi.py)

## lab31 整页彩色实体扫描

在 Pi ARMv6 上运行已安装的 lab31、独立 SANE 后端和 AirSane。沿用已确认的非敏感测试页及系统扫描模板，通过私有 eSCL 套接字提交一次 300 dpi A4 RGB24 作业。设备报告的区域为 `[0,0,1169,827]` 百分之一英寸，图像尺寸为 2480 × 3506。

取图返回 HTTP 200。独立验收将 234 个图像帧与采集阶段的 26,098,164 字节 USB 输入逐字节比较，从源行还原 26,084,640 字节 RGB 像素，再分别核对 PPM 和 eSCL PNG。设备报告、结束事件、协议 RELEASE、USB 释放和本地关闭均已确认。USB 占用归零，原 CUPS 服务恢复，队列空闲。未增加打印作业。47 项主机采集、回执与 SANE 回归通过。[实体扫描回执](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/pi-scan.txt) · [独立验收器](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/verify-live-rgb.py)

## lab10 软件准备

基线为 `d780643`。独立 Pi 扫描新增可选 `--dpi 300`，默认仍为 150 dpi。设置包继续使用已核对的 100 字节 GET 模板，仅改写分辨率、布局、平板区域和彩色位。300 dpi 来自已有的参数表与同一字段的原生采集实现。执行和独立验收都核对设备回报的 DPI、模式和区域，拒绝把另一分辨率的图像当作计划结果。[TWAIN 参数记录](../twain-settings/REPORT.md) · [Pi 设置与采集](../../../driver_reimplementation/scanner_capture.py) · [独立验收](../../../tools/scan_capture_verify.py)

300 dpi Gray8 的像素预算为 9 Mi，能容纳名义 A4 平板区域。RGB8 沿用 4 Mi 像素预算，300 dpi 需选择符合预算的区域。超预算请求在装载原生库或创建采集目录前拒绝。运行时继续检查实际像素、原始帧、行数和文件预算。命令行、封存计划、子进程参数及验收均携带同一 DPI。

Mac 通过 64 项相关回归。合成 A4 灰度流程产生 2478 × 3507 像素，对陆续返回的源行逐行去除两个已记录的填充字节，完成 PGM 后由独立验收逐字节复核。300 dpi 的 RGB8 小区域测试核对拆分的 BRG 平面和 PPM。命令行验证整页 Gray8 与选区 RGB8 计划，并拒绝超预算彩色整页。封存窗口模型确认 300 dpi 参数进入子进程调用并复验既有 150 dpi 路径。

Pi ARMv6 通过 41 项入口、原生绑定与图像验收回归。封存准备首次模型全部通过，准备脚本因旧的测试计数而拒绝。修正计数后，新一轮 33 项模型通过，300 dpi A4 灰度计划通过只读预览，本机也核对了封存源、计划与执行程序。封存准备没有运行 root 执行入口或打开设备，记录中的地址 6 只用于本次预览。[Pi 构建记录](../../../toolchain/windows-driver-lab/linux-scan-300.CQzrwX/pi-build.txt) · [封存准备回执](../scan-usb/capture-entry-prep/20261129-100633-5eff86/ssh.stdout) · [封存复核](../../../toolchain/windows-driver-lab/linux-scan-300.CQzrwX/sealed-review.txt)

在 Pi 的隔离根用 dpkg 安装 lab10 并核对安装文件。已安装入口确认 150 dpi 默认 Gray8 的设置摘要与 lab9 一致，生成 300 dpi Gray8 整页及 300 dpi RGB8 选区计划，并拒绝超预算 RGB8 整页。生产仍运行 lab9，升级前的 USB 故障状态未获得重连证据。本轮未提交打印或扫描作业，用纸为零。[隔离安装](../../../toolchain/windows-driver-lab/linux-scan-300.CQzrwX/pi-isolated-install.txt)

两次 Pi 构建得到逐字节相同的 94,466 字节 ARMHF 安装包，SHA-256 为 `4fd558e5565b4f39247eb1ba03df6ae608b8980bece0771662114e2abb730924`。[安装包](../../../toolchain/windows-driver-lab/linux-scan-300.CQzrwX/m1136-independent_0.1.0~lab10_armhf.deb)
