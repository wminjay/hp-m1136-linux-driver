# Pi 独立 CUPS 单页暂挂演练

## lab27 自动接管打印接口

独立 CUPS 核对设备地址、固定端口、序列号和接口描述符后，可临时解除打印接口 `1-1.3:1.0` 的 `usblp` 绑定，完成释放后恢复并核对绑定。恢复失败会作为清理失败返回，保留共享 USB 占用。扫描与管理保留原有的严格接口申请。[原生实现](../../../driver_reimplementation/native/device_usb_linux.c) · [libusb 1.0.26 Linux 实现](https://raw.githubusercontent.com/libusb/libusb/v1.0.26/libusb/os/linux_usbfs.c)

Mac 上通过 42 项相关回归。Pi 以实际 CUPS 账号 `lp` 使用候选包完成接口申请和释放，核对 `usblp` 已恢复，全程没有发送打印载荷。随后将 Pi 安装升级至 lab27，核对两个独立服务保持原调用、原打印尝试文件摘要一致、共享占用为空且队列空闲，并确认 eSCL 继续公布 `BlackAndWhite1`。没有增加打印作业或用纸。lab27 的实体出纸与用原测试页实扫仍待验收。[Pi 构建](../../../toolchain/windows-driver-lab/pi-cups-usblp.IeiFi5/pi-build.txt) · [实机接口探针](../../../toolchain/windows-driver-lab/pi-cups-usblp.IeiFi5/pi-probe.txt) · [部署记录](../../../toolchain/windows-driver-lab/pi-cups-usblp.IeiFi5/pi-deploy.txt)

ARM 安装包 SHA-256 为 `c60ab8a3c91570a0c8511ed10d80cc1c257d95a6f196fb70cf6a5c7b0d0a6a90`。对应源码归档 SHA-256 为 `2669c70503947735e2adb83e357138f211252aa4bbed8bcdd5060d44d298920a`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-cups-usblp.IeiFi5/m1136-independent_0.1.0~lab27_armhf.deb) · [源码归档](../../../toolchain/windows-driver-lab/pi-cups-usblp.IeiFi5/m1136-independent_0.1.0~lab27_source.tar.gz)

## 同一张测试页的 eSCL 扫描准备

单次验收脚本核对 M1136 身份、队列和共享 USB 占用，经本地 eSCL 请求一页 150 dpi A4 灰度图。保留 HTTP 回执和扫描文件，并核对服务本次生成的唯一采集目录。验收器读取 USB 采集与关闭回执，核对 PGM 摘要，再将 eSCL PNG 解码后的像素与 PGM 逐字节比对。Mac 与 Pi 的合成图像验证覆盖匹配页及六种失败，包括像素不同、损坏的 PGM 和 USB 未确认释放。[单次采集脚本](scan-one-sheet.sh) · [像素验收器](verify-gray-scan.py) · [Pi 结果与脚本摘要](../../../toolchain/windows-driver-lab/pi-physical-recovery.81zLw2/pi-gray-verification.txt)

Pi 私有模拟服务核对了 A4 请求、HTTP 201/200、唯一的取图请求、合成像素及重复运行的拒绝。实体页放置确认后才运行扫描。[Pi 单次性演练](../../../toolchain/windows-driver-lab/pi-physical-recovery.81zLw2/pi-gray-escl-rehearsal.txt)

## lab26 实体打印

Pi 内核记录到固定端口上地址 4 的打印机断开，并识别同一设备以地址 5 接回。重连工具核对原扫描回执、设备身份和队列，随后清空待恢复的扫描占用，启动独立 CUPS 与 AirSane。实际 CUPS 显示 `M1136Independent`，本地 eSCL 公布 `BlackAndWhite1`。[重连预检](../../../toolchain/windows-driver-lab/pi-physical-recovery.81zLw2/preflight.txt) · [恢复回执](../../../toolchain/windows-driver-lab/pi-physical-recovery.81zLw2/restored.txt)

实际 CUPS 提交 `M1136Independent-4`，输入为已核对的单面 A4 PDF，指定一页一份和关闭封面。首次恢复暂挂作业时，内核 `usblp` 绑定了该打印接口，后端在写入前返回 HOLD。核对共享占用为空、该作业的 USB 尝试文件尚未生成及 USB 节点没有用户态持有者后，只解除地址 5 对应设备的接口 `1-1.3:1.0` 上的 `usblp` 绑定，并恢复同一个作业。

CUPS 记录该作业完成一次。持久尝试记录为 3079 字节，SHA-256 为 `9838d32c97c3a51e88a5105c884e0d6215bd80c7a16d09af5358d959e25243a0`，与已独立解码的单页流一致。USB 占用已清空，独立队列无未完成作业。纸面观察及用同一张测试页完成实体扫描待用户确认。[实体作业回执](../../../toolchain/windows-driver-lab/pi-physical-recovery.81zLw2/print-completed.txt)

基线为 `01acf8d`。Pi 的生产默认队列 `HP_M1136` 仍使用 HPLIP 的 `hp:/usb/` 后端。为核对重连后要使用的独立路径，在私有 Unix socket 启动了隔离 CUPS，使用已安装 lab9 的 PPD、筛选器和 `m1136usb:/printer` 启动器。测试只暂存 Python 模块，未暂存原生 USB 库。私有队列使用一页 A4 样张、一份、单面，关闭封面。隔离的共享文件预置 `scan`，对应原扫描释放未确认的情形。[演练脚本](rehearse.sh) · [样张记录](../print-cups-single-sheet/REPORT.md)

最初提交为手工暂挂。CUPS 记录作业后，筛选器和后端均无启动记录。对隔离作业执行一次恢复后，筛选器只生成一份 3,079 字节的流，SHA-256 为 `9838d32c97c3a51e88a5105c884e0d6215bd80c7a16d09af5358d959e25243a0`，与已独立解码的样张逐字节一致。独立后端因模拟共享占用返回 3，CUPS 将同一作业无限期暂挂，没有生成打印尝试标记。清除模拟占用后，观察期内后端启动次数仍为一，作业保持暂挂，最后由 CUPS 确认取消。[Pi 演练记录](../../../toolchain/windows-driver-lab/linux-print-held-one-sheet.mU5Mlb/pi-rehearsal-v2.txt)

第一次演练的测试副本因私有 umask 使 `lp` 无法读取复制的 Python 模块，调度器中止了该隔离作业。后续复制保留了包内文件权限，完整演练通过。Mac 上 27 项后端、绑定和重连恢复回归通过。隔离调度器已退出。生产 USB 地址、lab9 安装版本、四项服务状态及调用 ID、队列配置和共享占用摘要在成功演练前后均一致。未使用实体纸张，重连后的实际输出、纸面尺寸和扫描仍待验收。
