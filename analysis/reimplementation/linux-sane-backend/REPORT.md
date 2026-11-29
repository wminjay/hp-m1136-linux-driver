# Pi 独立 SANE 后端

基线为 `29b259b`。新增 `m1136:flatbed` SANE 后端，接受 150/300 dpi、Gray8/RGB8 和毫米选区。调用端的毫米值四舍五入到协议的百分之一英寸。后端复用现有 Pi 扫描入口、USB 占用与扫描过程的取消处理，只有完整图像、协议释放与本地关闭均确认后才输出图像。SANE 的 `start` 等待本次取得整幅有界图像，`read` 提供精确的尺寸、行字节和像素。仅支持阻塞读取。进程处理中取消请求由信号安全标志传递，硬件清理仍取决于正在执行的调用返回。[SANE API](https://sane-project.gitlab.io/standard/api.html) · [后端](../../../driver_reimplementation/native/sane_m1136.c) · [采集进程](../../../tools/scan_sane_worker.py)

Pi ARMv6 上真实的 SANE 动态装载器和 `scanimage` 发现 `m1136:flatbed`。用一个合成采集进程核对默认 150 dpi Gray8 和自定义选区的 300 dpi RGB8，`scanimage` 交付预期的 P5/P6 像素。短数据、尾随数据、设备忙和采集中 SIGINT 均产生对应失败结果，输出无图像。Mac 通过 78 项扫描入口、SANE 进程、USB 与相邻打印回归。[Pi scanimage 日志](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/pi-sane.txt)

隔离 AirSane 仅监听私有 Unix socket，关闭 mDNS 和热插拔。eSCL 能力显示灰度、彩色和 150/300 dpi。HTTP 彩色取图返回 3×2 PNG，独立解压并逆滤波后全部 18 个 RGB 字节一致。第二次取图返回 404，扫描器状态回到 Idle。AirSane 自己先将毫米坐标四舍五入到整毫米，本次 300 dpi 选区最终进入后端的百分之一英寸矩形为 `[20,12,71,110]`。[Pi AirSane 日志](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/pi-airsane-v2.txt)

两次 Pi 原生构建生成逐字节相同的 101,324 字节 ARMHF `0.1.0~lab11`。SHA-256 为 `2ac1affcfb721033874c9bf335b26179c1be8badd00bd32a10105e3b0a19822c`。隔离 dpkg 安装校验通过，ELF32 ARM 导出 13 个 SANE ABI 入口。包默认不往 SANE 配置注册后端。采集进程要求管理员提供受信模板及摘要，缺少时返回拒绝访问，无图像输出。Pi 已配置的默认扫描服务保持原配置。[安装包](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/m1136-independent_0.1.0~lab11_armhf.deb) · [隔离安装](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/pi-isolated-install.txt)

生产 Pi 仍运行 lab9，打印机仍在原故障 USB 地址。物理采集入口目前沿用既有维护窗口，要求暂停旧服务。常驻 AirSane 的实机采集需要独立完成 USB 协调及通知切换。300 dpi 彩色仍有选区像素预算。此次 SANE 与 eSCL 测试的图像来自合成采集进程，未启动实体扫描或打印。
