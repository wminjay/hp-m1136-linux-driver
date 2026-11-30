# Pi 独立 CUPS 单页暂挂演练

## 实体灰度扫描

用户确认非敏感测试页已在平板上。已安装的 lab30 第一次取得了完整 GET，发现设备当前 DPI、格式和区域与旧模板不同，于是在 LOCK 前停止。USB 读取和释放正常。eSCL 返回 503，未发送 START，未生成图像。旧模板和新 GET 各为 100 字节。其余字段一致，用两份输入生成的本次 SET 也逐字节相同。[第一次采集回执](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/pi-scan.txt) · [GET 差异](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/pi-settings-delta.txt)

候选在 GET 后生成完整设置，与已核对的 SET 逐字节比较。旧 DPI、图像格式、区域及色彩标志可以变化，保留字段、平板来源或能力上限变化仍会阻止 LOCK。独立回执核验器重新生成两份 SET 并比对，沿用旧回执的原始 GET 比较规则。覆盖改写字段变化、保留字段变化、配置入口及源、范围检查的 167 项主机回归通过。[采集实现](../../../driver_reimplementation/scanner_capture_run.py) · [回执核验器](../../../tools/scan_capture_verify.py)

在 Pi 的独立 AirSane 单元中临时加载候选模块，沿用系统原模板。新的一次 eSCL 请求以 150 dpi 扫描 A4 灰度，`ScanJobs` 返回 HTTP 201，`NextDocument` 返回 HTTP 200 和 1240 × 1760 的单页 PNG。独立校验将 176 个图像帧与 USB 原始输入逐字节核对。每行源跨度 1248 字节，共 2,196,480 个源字节。移除设备行填充后的 2,182,400 个像素与 PGM 和 PNG 全部相同。协议 EndPage、EndSheet、EndJob 和 RELEASE，以及原生接口释放和关闭均确认。共享占用归零，临时模块移除，六项服务恢复到采集前的状态，原打印队列空闲。本轮用纸 0 张。物理尺寸校准待验收，图像与原始帧保存在 Pi 私有目录。[实扫回执](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/pi-candidate-scan.txt) · [原帧核验](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/pi-candidate-verified.json)

Pi 使用缓存的 CUPS 开发头文件构建并安装 `0.1.0~lab31`。对比安装包确认仅扫描采集模块的文件内容变化。实机升级在共享 USB 文件锁下进行，系统包校验、服务调用 ID、扫描模板、原打印回执和空闲队列均通过前后比较。[ARM 安装包](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/m1136-independent_0.1.0~lab31_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/m1136-independent_0.1.0~lab31_source.tar.gz) · [构建摘要](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/pi-build-lab31-sdk.txt) · [部署回执](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/pi-deploy-lab31.txt)

## lab31 实体彩色扫描

安装后的候选以原模板接续灰度作业，从同一张测试页取得 150 dpi A4 RGB24 PNG。eSCL 取图返回 HTTP 200，设备报告 1248 × 1753。独立验收器把 117 个原始图像帧和 6,570,204 字节 USB 输入比对，按 BRG 现场布局重组 6,563,232 字节 RGB 像素，并与 PPM 和 PNG 逐字节比较。GET、设备所报区域和格式、结束事件、RELEASE、原生关闭、空占用及原服务状态均核对。该页复用已有纸张，未增加打印作业。灰度结果为 1240 × 1760，两个尺寸均来自设备回报，实际物理覆盖范围仍待校准。另有 204 项扫描桥接、像素行、传输、维护窗口和网络相关回归通过。[实体彩色回执](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/pi-rgb-scan.txt)

对两张历史实扫 PNG 复核各自回执的 SHA-256。在原始图上比较 84 × 84 像素窗口的亮度边缘，按整数位移匹配的 26 个窗口相关系数为 0.778–0.989。以灰度坐标为基准拟合对应位置，彩色图的横向间距约大 0.60%，纵向间距约小 0.25%，两轴拟合残差分别约为 0.36 和 0.32 像素。数据支持沿用各模式的设备实报几何，也为比较之后的实扫提供参考。纸面绝对尺寸仍需独立长度量测。[位置匹配摘要](../../../toolchain/windows-driver-lab/historical-test-sheet-geometry.WD3hI0/gray-rgb-registration.txt)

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
