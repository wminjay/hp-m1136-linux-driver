# Pi 独立 CUPS 服务

基线为 `a7f530e`。lab13 新增 `m1136-cupsd.service`，与独立 AirSane 使用同一个 USB 锁。CUPS 使用单独的本地套接字、打印状态、配置和作业目录。随包提供的配置仅运行独立 `m1136usb` 后端，PDF 经过 `pdftopdf`、`gstoraster` 和独立的 `rastertom1136`。第一次正常启动创建 `M1136Independent` 和与已安装版本一致的 PPD。以后启动沿用原本的队列配置和作业状态。包没有启用或启动任何服务。[CUPS 服务配置](../../../driver_reimplementation/systemd/m1136-cupsd.service) · [队列初始化](../../../tools/m1136_cups_prepare.sh) · [CUPS 路径说明](https://openprinting.github.io/cups/doc/man-cups-files.conf.html)

已通过 Mac 58 项、Pi ARMv6 34 项相关回归。Pi 两次原生构建得到逐字节相同的 104,030 字节 armhf 安装包，SHA-256 为 `630ff3d4b7fdac45afc5195d8f6fe9e2bd28e99ce60c6e4fb1deaee59360fa61`。Pi 用 CUPS 配置测试和 systemd 语法检查核对包内服务，连续执行两次初始化后队列文件与 PPD 摘要一致。[安装包](../../../toolchain/windows-driver-lab/linux-cups-service.5Bt2uK/m1136-independent_0.1.0~lab13_armhf.deb) · [构建记录](../../../toolchain/windows-driver-lab/linux-cups-service.5Bt2uK/pi-build.txt)

Pi 用两项临时 systemd 服务同时运行 CUPS 和 AirSane，启用私有临时目录与只读系统目录配置。第一次演练把测试根放在私有临时挂载覆盖的目录下，两个服务未能启动。将测试根移至独立的持久目录后，CUPS 使用包内初始化程序和实际后端执行 PDF 作业，AirSane 使用模拟图像进程。扫描进程持锁时，`M1136Independent-1` 被无限期暂挂。扫描返回一份灰度 PNG 后释放锁。CUPS 重启，暂挂作业仍在且未自动再次启动。AirSane 在这次重启期间保持运行。测试作业随后取消。[Pi 联合演练](../../../toolchain/windows-driver-lab/linux-cups-service.5Bt2uK/pi-coexistence-v2.txt)

在反向争用中，`lp` 身份持有同一测试锁并记录 `print`，AirSane 取图返回 HTTP 503、响应体为空，打印占用保持到模拟持有者确认释放。两服务均已退出。演练移除了测试副本的两个 USB 库。隔离安装及包内文件校验通过，两项服务均未启用。生产队列、服务、USB 地址和占用摘要前后相同，仍为 lab9 和故障前 USB 地址 6。这一轮没有实体打印、扫描或使用纸张。真实 USB 流程和 Mac 网络发现仍待验收。[隔离安装](../../../toolchain/windows-driver-lab/linux-cups-service.5Bt2uK/pi-isolated-install.txt)
