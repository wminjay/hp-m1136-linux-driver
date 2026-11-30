# Pi 独立 SANE 后端

## SANE 线稿阈值

原厂 TWAIN 根据亮度改变黑白转换阈值。独立 Linux 后端使用标准 SANE `threshold` 选项直接设置同类截止点，取值为 0–100%。选项仅在线稿模式可用，同一打开句柄切回线稿时保留设置。默认 50% 对应已有实扫验证的 8 位截止点 128。Gray8 采集和选区沿用现有流程。设备结束、RELEASE 和完整灰度图均确认后，低于截止点的像素写为黑色，按最高位优先打包并按行补零。AirSane 继续使用默认阈值。[原厂阈值行为](../twain-brightness/REPORT.md) · [SANE 后端](../../../driver_reimplementation/native/sane_m1136.c)

Debian 12 aarch64 隔离容器中的 GCC 12 普通构建和 ASan／UBSan 构建均通过。原生夹具校验 0、25、50、75、100% 的极性、截止点、行填充、无效参数、有效读图期间的忙态，以及切换模式时的选项刷新与阈值保持。真实 `scanimage` 1.2.1 加载本次 SANE 后端，由合成工作进程提供源图，`--mode Lineart --threshold 75` 得到逐字节一致的 11 × 2 PBM。另有 253 项采集与工作进程回归通过。本轮无实体 USB、Pi 操作或部署。[原生用例](../../../test_sane_m1136_cancel.c)

ARMv6 实机验收可复用带有跨截止点灰阶的同一张非敏感原稿。在相同 DPI 与物理选区分别采集两个阈值，逐像素将每份 PBM 与该次作业保留的原始灰度图对照，同时确认来源帧、实际行列数、USB RELEASE 和共享占用已清理。600 dpi 整幅和 1200 dpi 仍待采集预算与设备验证。

## 75 dpi 整页和 600 dpi 选区

基线为 `2aec930`。Linux 独立采集、SANE 后端和密封命令行入口新增 75 和 600 dpi，适用于 Gray8 和 RGB8。SANE 线稿使用原来的 Gray8 转换。75 dpi 支持 A4 整页。600 dpi 沿用 9 Mi 像素上限，可请求预算以内的选区。超出上限的请求在启动采集进程前返回参数错误。默认仍为 150 dpi。独立核验器继续检查请求与设备报告的 DPI、选区及完整像素。[采集核心](../../../driver_reimplementation/scanner_capture.py) · [SANE 后端](../../../driver_reimplementation/native/sane_m1136.c) · [独立核验器](../../../tools/scan_capture_verify.py)

Mac 的 98 项相关测试通过。合成帧逐字节核对了 75 dpi A4 灰度和 600 dpi 偏移灰度选区，以及四种分辨率的 RGB 行重组。有界输出保留实际源行，无需填补缺失像素。Pi ARMv6 的原生 SANE 测试确认 75 dpi 默认 A4 参数为 620 × 877，600 dpi 整平板请求在启动工作进程前被拒绝，600 dpi 小选区按计划传入合成工作进程并完整取回测试像素。首轮夹具把平板最大宽度代入默认 A4，复核后修正。并行测试时扩大了合成取消夹具的等待窗口，修订后的原生测试独立通过。[Pi 原生测试](../../../toolchain/windows-driver-lab/pi-scan-dpi.GG4LYA/pi-native-verified.txt)

lab36 已在 Pi 原生构建，armhf 软件包 SHA-256 为 `dc6909ccd0555ebd430101fb9d7862907552424aedcdb760c4ce868a31a88498`。候选包仍在暂存目录，Pi 生产包为 lab33。打印机仍使用设置读取失败时的 USB 地址 6，75 dpi 与 600 dpi 实扫待验收。[构建回执](../../../toolchain/windows-driver-lab/pi-scan-dpi.GG4LYA/pi-build.txt) · [对应源码归档](../../../toolchain/windows-driver-lab/pi-scan-dpi.GG4LYA/m1136-independent_0.1.0~lab36_source.tar.gz)

Pi 的 `scanimage` 从解包的 lab36 动态库读取到四种分辨率，默认 150 dpi。600 dpi 彩色偏移选区的密封准备通过 Pi 上 41 项模型和实际命令行预览，未打开 USB。首轮模型通过后，预览暴露了远程准备脚本遗漏 600 dpi 参数，修正后重新封装核对。此份准备回执绑定 USB 地址 6，设备重新枚举后需要按新地址重新准备。[scanimage 选项](../../../toolchain/windows-driver-lab/pi-scan-dpi.GG4LYA/pi-scanimage-options.txt) · [密封准备回执](../scan-usb/capture-entry-prep/20261129-194726-1697f6/ssh.stdout)

## 1 位线稿

lab23 的 `m1136:flatbed` 新增 `Lineart`，沿用 150/300 dpi、毫米选区和 Gray8 采集。完整灰度帧通过原有校验后，低于 128 的采样值转为黑色。按 SANE 的 1 位格式，以每行最高位起排，行尾未使用位补零。默认模式仍为灰度。[SANE 图像传输规范](https://sane-project.gitlab.io/standard/1.04/environment.html) · [后端实现](../../../driver_reimplementation/native/sane_m1136.c)

Pi ARMv6 的真实 `scanimage` 用合成采集进程获得 11×2 的 PBM，逐字节核对阈值、黑白极性和逐行填充。同一后端的灰度和 RGB 输出也逐字节匹配，截断及尾随数据均无图像输出。原采集取消测试通过，Mac 通过 18 项采集和恢复回归。实体采集及 AirSane 线稿传输仍待验证。[Pi 原生测试](../../../toolchain/windows-driver-lab/pi-sane-lineart.EZyuCc/final/pi-scanimage.txt)

Pi 从对应源码归档构建 lab23，epoch 为 `1795955200`。安装包为 109734 字节，SHA-256 为 `6787886845abe9ad6c2ca703a7566708cbcc88abea36e0eb297558d3f35df1ec`。[安装包](../../../toolchain/windows-driver-lab/pi-sane-lineart.EZyuCc/final/m1136-independent_0.1.0~lab23_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/pi-sane-lineart.EZyuCc/final/m1136-independent_0.1.0~lab23_source.tar.gz)

Pi 已安装 lab23。和 lab22 相比只有 SANE 动态库的内容变化，系统 `scanimage` 已列出三种模式。部署前后 USB 仍为故障时的地址 6，原扫描占用、CUPS spool 与服务状态一致。用纸 0 张。[系统安装记录](../../../toolchain/windows-driver-lab/pi-sane-lineart.EZyuCc/final/pi-production-install.txt)

## 采集进程的取消信号

Pi ARMv6 的原生测试将前端线程的 SIGTERM 屏蔽，同时将该信号设为忽略。lab15 启动的合成采集进程没有处理 SANE 发出的 SIGTERM。修正版用独立的进程信号设置启动采集进程，取消后 SANE 不返回像素，前端的信号设置保持一致。同一个句柄随后取得另一张 2×2 合成彩色图，12 个 RGB 字节和流结束状态均匹配。Mac 另通过 37 项采集、USB 和重连回归。[Pi 原生回归](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/pi-native-cancel.txt) · [C 测试](../../../test_sane_m1136_cancel.c) · [合成采集进程](../../../tools/sane_cancel_worker_fixture.py)

从对应源码归档在 Pi 上两次构建 lab16，安装包逐字节一致，大小 106016 字节，SHA-256 为 `6a285b65f490c738a7b03b51200319620c7488db751065d414a0592b2d5dbc4f`，构建 epoch 为 `1795945172`。隔离升级验证保留原扫描占用，包内仅 SANE 动态库内容变化。最终 ARMv6 动态库通过实际装载和初始化。[安装包](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/m1136-independent_0.1.0~lab16_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/m1136-independent_0.1.0~lab16_source.tar.gz) · [隔离升级](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/pi-isolated-install.txt)

Pi 系统已升级到 lab16。生产队列、独立打印记录、原服务和待恢复的扫描占用核对一致。扫描和管理入口通过计划检查，实体设备仍在故障时的 USB 地址。采集进程收到取消信号后的真实 USB 清理仍待重连后验证。本轮用纸 0 张。[系统升级](../../../toolchain/windows-driver-lab/sane-cancel-signals.Eb8f7K/pi-production-install.txt)

## 初次接入 SANE

基线为 `29b259b`。新增 `m1136:flatbed` SANE 后端，接受 150/300 dpi、Gray8/RGB8 和毫米选区。调用端的毫米值四舍五入到协议的百分之一英寸。后端复用现有 Pi 扫描入口、USB 占用与扫描过程的取消处理，只有完整图像、协议释放与本地关闭均确认后才输出图像。SANE 的 `start` 等待本次取得整幅有界图像，`read` 提供精确的尺寸、行字节和像素。仅支持阻塞读取。进程处理中取消请求由信号安全标志传递，硬件清理仍取决于正在执行的调用返回。[SANE API](https://sane-project.gitlab.io/standard/api.html) · [后端](../../../driver_reimplementation/native/sane_m1136.c) · [采集进程](../../../tools/scan_sane_worker.py)

Pi ARMv6 上真实的 SANE 动态装载器和 `scanimage` 发现 `m1136:flatbed`。用一个合成采集进程核对默认 150 dpi Gray8 和自定义选区的 300 dpi RGB8，`scanimage` 交付预期的 P5/P6 像素。短数据、尾随数据、设备忙和采集中 SIGINT 均产生对应失败结果，输出无图像。Mac 通过 78 项扫描入口、SANE 进程、USB 与相邻打印回归。[Pi scanimage 日志](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/pi-sane.txt)

隔离 AirSane 仅监听私有 Unix socket，关闭 mDNS 和热插拔。eSCL 能力显示灰度、彩色和 150/300 dpi。HTTP 彩色取图返回 3×2 PNG，独立解压并逆滤波后全部 18 个 RGB 字节一致。第二次取图返回 404，扫描器状态回到 Idle。AirSane 自己先将毫米坐标四舍五入到整毫米，本次 300 dpi 选区最终进入后端的百分之一英寸矩形为 `[20,12,71,110]`。[Pi AirSane 日志](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/pi-airsane-v2.txt)

两次 Pi 原生构建生成逐字节相同的 101,324 字节 ARMHF `0.1.0~lab11`。SHA-256 为 `2ac1affcfb721033874c9bf335b26179c1be8badd00bd32a10105e3b0a19822c`。隔离 dpkg 安装校验通过，ELF32 ARM 导出 13 个 SANE ABI 入口。包默认不往 SANE 配置注册后端。采集进程要求管理员提供受信模板及摘要，缺少时返回拒绝访问，无图像输出。Pi 已配置的默认扫描服务保持原配置。[安装包](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/m1136-independent_0.1.0~lab11_armhf.deb) · [隔离安装](../../../toolchain/windows-driver-lab/linux-sane-backend.l7NMfJ/pi-isolated-install.txt)

生产 Pi 仍运行 lab9，打印机仍在原故障 USB 地址。物理采集入口目前沿用既有维护窗口，要求暂停旧服务。常驻 AirSane 的实机采集需要独立完成 USB 协调及通知切换。300 dpi 彩色仍有选区像素预算。此次 SANE 与 eSCL 测试的图像来自合成采集进程，未启动实体扫描或打印。
