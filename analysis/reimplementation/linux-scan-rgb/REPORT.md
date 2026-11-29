# Pi 独立 150 dpi 彩色扫描

基线为 `201832c`。扫描命令新增 `--mode RGB8`。沿用设备设置模板和扫描事务，选定布局 10、彩色标志 1，并将每个源行的 B/R/G 三个有独立行距的平面交错为 RGB 像素。源帧和填充计数保留。仅在单页、作业完成、RELEASE 确认和本地通道关闭后写入完整 PPM。默认 Gray8 仍产生原有 PGM 和回执字段。[设备设置证据](../scan-usb/REPORT.md) [Windows 色彩采集接线](../../../driver_reimplementation/native/wia_acquire.c)

独立回执校验器从原始 IN 和协议帧重建 PPM，检查源行长度、稳定行距、通道排列、期望像素尺寸和输出摘要。断在一个源行内时不产生完整 PPM。Mac 上 271 项相关回归通过。另一个 1239 × 1754 的合成作业验证了 6524880 个源字节、5262 个填充字节及完整的 6519635 字节 PPM。像素逐字节一致。[全尺寸合成结果](../../../toolchain/windows-driver-lab/m1136-rgb-capture.Pfg0If/full-model.txt)

Pi ARMv6 运行 265 项相关回归通过。两次原生构建的 armhf 包逐字节一致，大小 92908 字节，SHA-256 为 `74b3e0af60354c14e69bf9fe4d93f972297c8512fd81f19df44c36daca430130`。源码解包时 Debian tar 忽略了 Mac 的来源扩展属性，两个构建均正常完成。[安装包](../../../toolchain/windows-driver-lab/m1136-rgb-capture.Pfg0If/m1136-independent_0.1.0~lab3_armhf.deb)

Pi 系统已从 lab2 升级到 lab3。dpkg 文件校验通过，共享 USB 锁的 inode、权限和内容一致，四项 CUPS/AirSane 服务启动标识与原生产队列路由一致。安装后的命令使用已保存的设备模板分别预览 Gray8 和 RGB8，两次均未打开设备。此阶段未提交打印作业。[Pi 更新记录](../../../toolchain/windows-driver-lab/m1136-rgb-capture.Pfg0If/pi-upgrade.txt)

Pi 已重新识别 USB 设备，端口、序列号及描述符摘要与项目设备一致。直接调用后端和管理员级 CUPS 发现均返回独立设备 URI。已按当前地址 6 封存 RGB8 扫描包，Pi 另通过 25 项封存入口测试、计划预览及设备缓存核验，Mac 通过执行载荷静态复核。包的 SHA-256 为 `00d10b6a14db6cb51235e1edf634112ddcfae480c073acb98d3e2fded8c5aaa2`。设备实扫、物理 ROI、SANE 后端和网络扫描仍待验收。[实扫准备记录](../scan-usb/capture-entry-prep/20261129-074609-9cf38a/ssh.stdout)
