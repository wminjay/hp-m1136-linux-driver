# Pi 扫描设置答复的尾随数据检查

基线为 `a449776`。Linux 通道按 USB 包大小提交 IN 请求，一次已完成的原生读取可能包含多于一帧的数据。设置 GET 原本在提取首个完整答复后关闭本地通道，随后可能发送扫描 LOCK。现在先检查该次读取已缓存在通道中的剩余字节。发现尾随字节便保留解析后的答复、原生读取和字节数，只清理已确认无调用在途的本地查询通道，并停止本次运行。共享扫描占用保留，封存窗口仍将该结果视为待核对。配置入口通过同一检查，扫描主通道继续支持正常的分段和多帧读取。[扫描入口](../../../driver_reimplementation/scanner_capture_run.py) · [配置入口](../../../driver_reimplementation/scanner_configure.py)

Mac 通过 51 项扫描、封存窗口与原生绑定回归，Pi ARMv6 通过 43 项扫描、打印和原生绑定回归。回归使用实际编译的 C 绑定及替代 libusb 调用，将匹配模板的 132 字节 GET 答复和 32 字节额外帧放在同一个 IN 返回里。两个入口都只执行 open、GET write、read、close，保留完整原生返回，并且从未申请第二个通道或发送 LOCK、SET、START。[Pi 回归](../../../toolchain/windows-driver-lab/linux-scan-settings-tail.vIf7Sd/pi-build.txt)

重新核对原 Pi 实扫时，设置通道共收到 132 字节，与 GET 答复逐字节相符。随后第三个图像块声明 55,440 字节，原生记录中在下一有效图像头出现前只返回 52,368 字节。末段六次读取均报告原生成功，故障仍缺 3,072 字节，且设备 RELEASE 保持未确认。本次改动改善的是 GET 阶段的拒绝路径，图像传输修订仍待重连后实测。[原实扫元数据复查](../../../toolchain/windows-driver-lab/linux-scan-settings-tail.vIf7Sd/previous-scan-metadata.txt)

Pi 两次构建得到相同的 94,148 字节 ARMHF `0.1.0~lab9` 安装包，SHA-256 为 `090a8be65443f1a67a0e1a06c586d63b4e91211f3f7f4cb0667670a7b5bc7eb9`。解包核对了两份扫描源码，筛选器、PPD 和后端均与 lab8 逐字节一致。lab9 在生产 Pi 上从 lab7 升级成功，安装审计及文件校验通过，保留了旧扫描占用、服务状态、队列和队列使用的 PPD。USB 地址仍为 6。[安装包](../../../toolchain/windows-driver-lab/linux-scan-settings-tail.vIf7Sd/m1136-independent_0.1.0~lab9_armhf.deb) · [隔离检查](../../../toolchain/windows-driver-lab/linux-scan-settings-tail.vIf7Sd/pi-isolated-package.txt) · [生产升级](../../../toolchain/windows-driver-lab/linux-scan-settings-tail.vIf7Sd/pi-production-upgrade.txt)

安装后的 `Gray8`、`RGB8` 150 dpi 计划入口均通过。已安装的 CUPS 筛选器离线生成相同的 A4 单页作业，输出摘要与 lab7 相同。本轮用纸为零。[安装后入口复验](../../../toolchain/windows-driver-lab/linux-scan-settings-tail.vIf7Sd/pi-installed-entrypoints.txt)
