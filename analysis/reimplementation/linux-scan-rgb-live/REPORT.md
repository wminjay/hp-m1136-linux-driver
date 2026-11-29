# Pi 彩色实扫与 USB 传输恢复

基线为 `cc93509`。用户确认已放置非敏感彩色测试页。Pi 枚举到固定端口和序列号的 M1136，地址为 6。四项生产服务均为 active，打印队列空闲，共享锁为空。封存入口先完成空闲核验，暂停服务，再以普通用户启动一次 150 dpi RGB8 扫描。此次未提交打印作业。[封存包准备](../scan-usb/capture-entry-prep/20261129-074609-9cf38a/ssh.stdout)

GET 模板匹配，LOCK、SET、START 均得到设备确认。设备进入单页采集并报告格式 10、宽度和行距均为 1232。前两个图像块各有完整的 55440 字节像素源数据。第三块只收到 52368 字节，差 3072 字节。经查看原始 USB 传输边界，后续两个 IN 分别是下一块有效的 32 字节 ASP 头及 24 字节图像子头。随后扫描因分帧读错误停止。独立采集器保留原始证据和部分像素，未产生完整 PPM，也未收到 RELEASE 确认。用户的图像数据保留在 Pi 私有目录。[执行回执](../scan-usb/capture-execution/20261129-074859-ef9523/ssh.stdout)

Pi 内核在这一段采集期间报告 USB 提交错误 `-121`。按 libusb 1.0.26 源码，usbfs 在相关主控上可把大请求拆为多个 16 KiB URB，某些续传拒绝可表现为较短的成功返回。基于这个线索，Linux SCAN IN 单次请求收紧为 16 KiB，仍按 512 字节对齐。接收循环延后同步写入原始流和帧，发送意图仍在写 USB 前持久化。已确定本地 I/O 停止时单独关闭主机通道，设备协议所有权继续按实际释放证据判断。错误证据增加底层原因和已接收的有界字节。[libusb 1.0.26 usbfs 实现](https://raw.githubusercontent.com/libusb/libusb/v1.0.26/libusb/os/linux_usbfs.c) [Linux USB 主机接口](https://www.kernel.org/doc/html/v6.6/driver-api/usb/usb.html)

Mac 155 项相关测试通过。Pi ARMv6 通过最终 100 项测试，包括大读取是否按 16 KiB 提交、完整和受损图像流及故障底层证据。两次原生构建一致。lab4 包为 93262 字节，SHA-256 为 `d4d243bee4e53e776bf502b50f69726af0b67b95e278e33b50186a150e791cae`，已升级到 Pi。两种模式计划预览及 dpkg 文件检查通过，共享锁及服务状态在升级期间保持一致。[构建记录](../../../toolchain/windows-driver-lab/m1136-rgb-capture.Pfg0If/pi-lab4-build.txt) [部署记录](../../../toolchain/windows-driver-lab/m1136-rgb-capture.Pfg0If/pi-lab4-upgrade.txt)

原始运行的共享锁保存 `scan`，四项生产服务等待确认设备重新初始化后恢复。实机端的完整图像和故障改动仍需后续验证。
