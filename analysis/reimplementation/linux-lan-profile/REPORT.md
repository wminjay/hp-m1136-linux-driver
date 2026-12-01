# Pi 独立驱动的 Mac 网络验收

## LAN AirSane 的本机状态查询

配置 `lan.conf` 时，切换工具通过配置的 IPv4 地址查询 AirSane 的 `ScannerStatus`。Linux 为这条本机连接选择同一个 IPv4 地址作为源地址。若 `clients` 只列客户端地址，旧访问规则会拒绝该查询，切换或回退可能因无法确认扫描器空闲而停止。新生成的 AirSane 规则允许配置地址的一个 `/32`，保留客户端及其余拒绝规则。CUPS 规则保持原样。 [状态检查](../../../tools/m1136_cutover.py#L97) · [访问规则](../../../tools/m1136_network.py#L131)

在无外部网络和 USB 的 ARM64 Bookworm 容器中，通过真实 AirSane 和合成 SANE 设备复现了这一行为。使用相同 `ScannerStatus` 路径时，旧规则拒绝本机地址，新规则返回 HTTP 200。指定客户端在两次测试中均返回 HTTP 200，未列入的地址在两次测试中均被拒绝。源码修复待随下一版驱动包交付。 [离线回放](../../../toolchain/windows-driver-lab/local-airsane-lan-self.20261201/replay.sh) · [回放回执](../../../toolchain/windows-driver-lab/local-airsane-lan-self.20261201/replay.txt)

## Mac PDF 到实体 USB

Pi 保持 lab33，仅在维护窗口为 `M1136Independent` 开启共享并监听 `1631`。访问规则限于本次 Mac 的地址。Mac 通过 IPP 提交已校验的低覆盖率 A4 PDF，单面一份。独立 CUPS 的作业 `M1136Independent-5` 依次执行 `pdftopdf`、`gstoraster`、`rastertom1136` 和 `m1136usb`，状态为 `completed`。USB 尝试记录为 3079 字节，SHA-256 `9838d32c97c3a51e88a5105c884e0d6215bd80c7a16d09af5358d959e25243a0`，与此前独立解码的单页流一致。CUPS 的纸张完成计数为 0，用户在现场确认实际输出一张且标记完整。实体尺寸尚未量测。[单页解码](../print-cups-single-sheet/REPORT.md) · [Mac 提交](../../../toolchain/windows-driver-lab/pi-ipp-physical.iL4qp3/submit.log) · [Pi 结果](../../../toolchain/windows-driver-lab/pi-ipp-physical.iL4qp3/pi-final.log)

完整 `Get-Printer-Attributes` 返回了队列空闲、接收作业及 PDF 支持，但 Mac 的通用测试脚本报告 CUPS 私有的 `printer-type` 枚举值 0。实际 `Print-Job` 与 `Get-Job-Attributes` 通过。窗口结束后，独立队列关闭共享，`1631` 停止监听，临时 LAN 配置已移除，原 `HP_M1136` 继续通过 `631` 接收作业。共享 USB 占用文件为空。[IPP 状态](../../../toolchain/windows-driver-lab/pi-ipp-physical.iL4qp3/printer-before.log) · [恢复回执](../../../toolchain/windows-driver-lab/pi-ipp-physical.iL4qp3/window.log)

基线为 `26f76bb`。lab14 为独立 CUPS 和 AirSane 增加可选的管理员配置 `/etc/m1136-independent/lan.conf`。缺少配置时两个入口继续只使用本地 Unix socket。启用 LAN 后，CUPS 监听指定 IPv4 地址，Bonjour 发布由该队列的共享属性控制。AirSane 绑定指定接口，客户端访问名单支持 IPv4 与 IPv6。CUPS 管理入口只允许本机管理员。独立 CUPS 限定后端列表，并接入系统 `rastertopdf` 处理所公告的 Apple Raster 数据。[LAN 配置](../../../tools/m1136_network.py) · [CUPS 配置参考](https://www.cups.org/doc/man-cupsd.conf.html) · [AirSane 访问规则](https://github.com/SimulPiscator/AirSane#access-file)

在已验证的 lab13 私有安装副本上覆盖 lab14 同源配置工具和新增的 Apple Raster 路由。临时服务仅允许指定的 Mac，测试副本中移除了原生 USB 库。Mac 的原生 Bonjour 工具发现并解析了 `_ipp._tcp` 的 `_universal` 子类型及 `_uscan._tcp`，获得独立队列的 IPP 路径和扫描器的 eSCL 路径。原生 `ipptool` 核对打印机名称、A4 能力及 PDF 支持，并分别提交合成 A4 PDF 和 Apple Raster，响应均为 `pending-held`。隔离 Pi 显式恢复 Apple Raster 作业后，作业到达独立后端并因模拟扫描占用再次暂挂。两个测试作业均已取消，无 USB 发送。[IPP Bonjour](../../../toolchain/windows-driver-lab/linux-lan-profile.62EBOS/mac-resolve-ipp.txt) · [IPP PDF](../../../toolchain/windows-driver-lab/linux-lan-profile.62EBOS/mac-held-job.txt) · [IPP Apple Raster](../../../toolchain/windows-driver-lab/linux-lan-profile.62EBOS/mac-held-urf.txt) · [Pi 转换回执](../../../toolchain/windows-driver-lab/linux-lan-profile.62EBOS/pi-process-urf.txt)

Mac 经 Bonjour 指向的 eSCL 地址取到合成 RGB PNG，独立解码逐字节核对全部 18 个 RGB 字节。第二次取图返回 404，IPv4 和 IPv6 链路本地访问能力均得到 HTTP 200。未列入访问规则的 Pi LAN 地址访问测试时连接被拒绝。[eSCL Bonjour](../../../toolchain/windows-driver-lab/linux-lan-profile.62EBOS/mac-resolve-escl.txt) · [eSCL 像素复验](../../../toolchain/windows-driver-lab/linux-lan-profile.62EBOS/mac-scan-pixels.txt)

Mac 与 Pi ARMv6 各通过 38 项相关回归。最终包在 Pi 上两次构建逐字节相同，为 105,590 字节，SHA-256 为 `f4671b9d8163b02496aa99b629710fb6dff92478924a8f4e752e4d9951771e76`。隔离安装及文件校验通过，最终包内网络入口、队列初始化、打印后端和 Apple Raster 路由与实测副本逐字节一致。两个临时网络端点均已停止，其 Bonjour 记录不再被 Mac 发现。生产快照一致，仍运行 lab9，USB 仍为故障前地址 6。本轮用纸 0 张。Mac 系统图形界面、真实 USB 打印与扫描、完整 Windows 仍待验收。[安装包](../../../toolchain/windows-driver-lab/linux-lan-profile.62EBOS/m1136-independent_0.1.0~lab14_armhf.deb) · [隔离安装](../../../toolchain/windows-driver-lab/linux-lan-profile.62EBOS/pi-final-package.txt) · [清理记录](../../../toolchain/windows-driver-lab/linux-lan-profile.62EBOS/pi-cleanup.txt)
