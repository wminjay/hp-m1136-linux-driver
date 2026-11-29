# Mac 原生打印面板与整页彩色扫描

## 图像捕捉取消的请求时序

使用 Pi 已安装的 lab33 和 AirSane `0.4.16+lineart4` 复测 300 dpi 整页。点击取消时，取图请求已发出 20.672 秒。此后 Mac 保持原连接，服务继续发送 102。最终 200 在取图请求第 78.807 秒送到 Mac，Mac 在 105 毫秒后发出 DELETE。USB 归档确认设备完成 2480 × 3506 整页并执行 RELEASE，未收到设备 CANCEL。Mac 没有保存图像，图像捕捉的 US Letter 和 Pictures 设置已恢复。[实际连接时序](../../../toolchain/windows-driver-lab/mac-cancel-wire.imCcWe/verified-timing.json) · [USB 结果](../../../toolchain/windows-driver-lab/mac-cancel-wire.imCcWe/capture-result.json)

使用无 USB 后端的合成扫描器做了四组对照。分别提前发送最终响应头、响应头加 6 字节 JPEG 前导、以及响应头加 16 KiB JPEG 图像数据。三次点击取消后，Mac 都等到模拟服务关闭取图连接才发送 DELETE。第四次对照使用带 `Retry-After: 3` 的 503。Mac 约每半秒重试，记录到 149 次取图，并在点击取消后继续重试至少 35 秒。本轮未找到能让该版本 Mac 客户端在活动取图中提前发出取消的响应方式。合成服务和临时 Bonjour 广播已撤下。[响应头及前导](../../../toolchain/windows-driver-lab/mac-cancel-wire.imCcWe/fixture/header-prefix-log.txt) · [JPEG 数据](../../../toolchain/windows-driver-lab/mac-cancel-wire.imCcWe/fixture/burst-log.txt) · [重试记录](../../../toolchain/windows-driver-lab/mac-cancel-wire.imCcWe/fixture/retry-log.txt)

## 实体扫描验收

300 dpi A4 整页已通过 Mac 图像捕捉验收。候选对尚未完成的 HTTP/1.1 取图每隔 15 秒发送一次 HTTP 102。在同一 TCP 连接上观察到五次 102，以及取图开始 77.819 秒时发出的最终 200。Pi 传出 9,859,138 字节，下一次取图返回 404。图像捕捉保存 2480 × 3506、300 dpi 的 JPEG，随后恢复 US Letter 和 Pictures。[网络状态序列](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/processing-candidate/wire-meta.jsonl) · [eSCL 服务日志](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/processing-candidate/scan-journal.txt) · [图像元数据](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/processing-candidate/mac-image-metadata.txt)

独立验收逐字节确认 234 个 USB 图像帧与 Pi 的 PPM 一致。Mac JPEG 解码后与 PPM 的 RGB 平均绝对误差为 4.18、2.81、6.19。设备报告的选区为 `[0,0,1169,827]` 百分之一英寸，扫描协议及 USB 接口均确认释放。临时监听撤下，原打印队列仍为空闲。[像素与释放回执](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/processing-candidate/verified.json) · [服务清理](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/processing-candidate/pi-window.txt)

2026-11-29，Mac 图像捕捉经 Bonjour 发现 Pi 上的独立扫描仪。Pi 局域网测试窗口仅放行本机 Mac，在同一张原稿上完成 150 dpi 彩色预览和 A4 整页扫描。整页请求从建立作业到传完首份文档用时约 42 秒。AirSane 返回 HTTP 200，传出 2,331,731 字节。客户端再次请求文档时收到 404，并保存一份 1248 × 1753、150 dpi 的 JPEG。[取图日志](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/native-150/scan-journal.txt) · [图像元数据](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/native-150/mac-image-metadata.txt)

独立校验将 117 个 USB 图像帧恢复成 RGB，逐字节匹配 Pi 保存的 PPM。Mac JPEG 解码后与 PPM 的 RGB 平均绝对误差分别为 3.99、2.51、4.56，采用 0 至 255 的通道标度。复核确认设备协议释放和 USB 接口关闭，USB 占用归零，临时局域网服务撤下，原打印服务恢复。图像捕捉恢复到 US Letter 和 Pictures。未新增打印页。[像素与释放回执](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/native-150/verified.json) · [服务清理](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/native-150/pi-window.txt)

加入 HTTP 进度响应前，300 dpi A4 的三次 Mac 请求均取得 2480 × 3506 的实体采集，客户端未保存文件。已安装版本采用原有超时时返回 503。将 AirSane 作业超时临时调到 300 秒时，请求约 156 秒后返回 200，响应体为零字节。候选在 USB 关闭后批量同步观察记录，保留 USB 命令发送前的落盘检查和成功回执前的同步检查。恢复原超时后，用候选复测 300 dpi，请求约 77 秒后失败，服务日志记录发送流不可写。[延长超时复验](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/lifetime-retest/timing.txt) · [批量同步复验](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/batch-retest/scan-journal.txt) · [Linux 同步语义](https://man7.org/linux/man-pages/man2/sync.2.html)

本机通过 216 项相关测试，覆盖批量同步先于成功回执、同步报错时拒绝发布清单。Pi 已安装 `0.1.0~lab32`，其安装包相对于 lab31 仅更改两个经实扫验证的扫描模块，SHA-256 为 `4a3823e039c042aa810f013aa4b23c9be950a4f96e8e2699d6bf261b1ddaf156`。安装后两软件包通过完整性检查，原服务实例、共享 USB 占用文件、设置模板和打印回执均通过对照。[构建](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/lab32/build.txt) · [部署](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/lab32/deploy.txt)

## 隔离服务验收

基线为 `5c8c53a`。在 Pi 从 lab14 安装包解出独立 CUPS 和 AirSane，使用临时 Bonjour 服务及合成扫描进程。测试副本的 USB 库已移除。macOS 27.2.1 的“预览”打开一页 A4 样张，原生打印弹出菜单显示 `HP LaserJet M1136 Independent (printpi)`。测试随后关闭打印面板，独立队列没有收到作业。没有更改系统打印配置。[Apple 打印面板说明](https://support.apple.com/guide/mac-help/prtct002/mac) · [Pi 服务与清理](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-cleanup.txt)

“图像捕捉”在“共享”下发现独立扫描器。首次扫描没有保存文件。启用临时服务的请求日志后确认，Apple AirScan 客户端默认获取 US Letter、300 dpi、RGB8 整页。原独立 SANE 后端的 4 Mi 彩色像素限额使 `sane_start` 返回参数错误，eSCL 取图返回 503。新实现支持 300 dpi 名义 A4 和 Letter 整页彩色，仍核对设备回报尺寸、行和完整源数据。300 dpi 彩色的线包记录上限为 32 MiB，含原生入站记录、帧和图像的总证据上限为 96 MiB。独立验收按顺序复核两份原始字节流的摘要，并逐行对照成像像素，避免额外重建整幅图像。[失败与复验日志](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-full-ui-outcome.txt)

修正后的 SANE 适配器接收相同的 Mac 请求，模拟源给出 2550×3294 彩色像素。eSCL 记录首份文档 200、第二次取图 404。Mac 图像捕捉保存了 2550×3294、300 dpi 的 JPEG，四区取样符合已知颜色，最大通道偏差为 1。扫描输出位置随后恢复为原来的 Pictures。[JPEG](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/Scan.jpeg) · [尺寸与 DPI](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/mac-image-metadata.txt) · [颜色复核](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/mac-pixel-verification.txt)

Mac 通过 62 项扫描回归。Pi ARMv6 通过 14 项回归，含 2478×3507 的 A4 彩色原始源行、PPM 像素、独立摘要和 300 dpi CLI 参数。Pi 测试进程的峰值常驻内存为 175072 KiB。ARMv6 两次构建生成逐字节相同的 lab15 安装包，大小 105700 字节，SHA-256 为 `00f1f235fe01e01700fb0f571f2f0a68c6796aa9f0cc5af6deca9e49317e8484`。从该包解出的 CLI 生成了 A4 整页彩色计划，报告 USB 设备及原生库未打开，也未创建采集目录。[Pi 回归日志](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-full-rgb-regression.txt) · [软件包构建](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-full-rgb-build.txt)

临时 CUPS 和 AirSane 服务已停止。生产版本仍为 lab9，硬件仍在故障时的 USB 地址 6，扫描占用与原服务状态在测试前后相符。本轮耗纸为零。实体打印、完整实扫和生产部署待恢复连接后验收。[Pi 清理与生产快照核对](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-cleanup.txt)

后续已安装 lab15，保留原扫描占用和服务状态。[Pi 系统升级](../linux-deb-deploy/REPORT.md)

在 Pi 的独立 `dpkg` 根中，实测 lab9 升级到 lab15、重装 lab15、降回 lab9，再卸载。每次安装都通过包内文件校验。原模拟扫描占用文件保留同一 inode、权限和内容，模拟打印记录的摘要也保持一致。安装只提供独立服务单元，默认没有启用单元或写入 LAN 配置。生产 USB 枚举、版本、服务状态、队列与占用摘要在演练前后一致。[升级与回滚记录](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-upgrade-check.txt)

从同一 lab15 安装包解出的 SANE worker 在 Pi 发送了合成 A4 整页的 26071038 个 RGB 字节，SANE 头、尺寸和流摘要全部匹配。错误的图像摘要及少一字节的 PPM 均在发送 SANE 头前被拒绝。[安装包 SANE worker 验证](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-packaged-worker-check.txt)
