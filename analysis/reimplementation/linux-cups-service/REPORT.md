# Pi 独立 CUPS 服务

## UTF-8 中文纯文本

Pi 的 CUPS UTF-8 字体映射将汉字交给 AR PL UMing。lab19 的初始系统缺少该字体。原 `texttopdf` 仍返回成功，但渲染结果是四个位置出现同一占位字形。按 Raspberry Pi OS 软件仓库元数据核对并安装 `fonts-arphic-uming 0.2.20080216.2-11` 后，实际 CUPS 文件端口完成了两页中文文档。文本和重新提交的中间 PDF 产生逐字节相同的 ZJS，独立 JBIG 解码验证了两个 600 dpi A4 页面。[字体安装核验](../../../toolchain/windows-driver-lab/pi-cups-cjk.iDI9XR/pi-font-install.txt) · [Pi 文件端口回执](../../../toolchain/windows-driver-lab/pi-cups-cjk.iDI9XR/pi-fileport.txt)

解码后第一页显示“打印测试”，第二页显示“试测印打”。四个字形各不相同，逐字掩码在第二页按倒序完全匹配。该验收覆盖所示简体中文字符，实体输出仍待重连。隔离服务已停止，本轮用纸 0 张。[第一页字形](../../../toolchain/windows-driver-lab/pi-cups-cjk.iDI9XR/han-page-1.png) · [第二页字形](../../../toolchain/windows-driver-lab/pi-cups-cjk.iDI9XR/han-page-2.png) · [像素摘要](../../../toolchain/windows-driver-lab/pi-cups-cjk.iDI9XR/verified.txt)

Pi 系统已安装 lab20。软件包的安装文件与验收时的 lab19 逐字节一致，包元数据增加 `Recommends: fonts-arphic-uming`。扫描占用、原服务状态、USB 地址和打印记录经安装前后核对一致。[系统升级](../../../toolchain/windows-driver-lab/pi-cups-cjk.iDI9XR/pi-production-install.txt) · [对应源码](../../../toolchain/windows-driver-lab/pi-cups-cjk.iDI9XR/m1136-independent_0.1.0~lab20_source.tar.gz)

## 纯文本输入

lab19 的私有 CUPS 筛选器目录接入系统 `cups-filters` 的 `texttopdf`。在 Pi 文件端口提交一份自带分页符的纯文本文档，保留 `texttopdf` 生成的两页 PDF，再单独提交该 PDF。两个作业由独立 `rastertom1136` 产生逐字节相同的 A4、600 dpi ZJS，SHA-256 为 `6c65fee5fe77f3241161be3796f1fe8e6607c388199a08aa50cb70b7878fa931`。隔离服务已停止，生产快照一致。Mac 另通过 47 项打印、ZJS 和网络回归。[文件端口回执](../../../toolchain/windows-driver-lab/pi-cups-text.hSW1Dw/pi-fileport-v2.txt)

中间 PDF 能正常渲染，但首轮测试的 `pdftotext` 无法准确提取文字。改用独立 JBIG 解码核对最终两页像素和断行。OCR 读出两页标题及测试行，第二页一个数字被识别成斜杠。直接对照两页的十个数字字形，全部像素逐个匹配，次序相反。验收文本使用 ASCII 字符，其他字符集和实际纸面仍待验证。本轮用纸 0 张。[光栅核验](../../../toolchain/windows-driver-lab/pi-cups-text.hSW1Dw/verified.txt) · [倒序数字核验](../../../toolchain/windows-driver-lab/pi-cups-text.hSW1Dw/glyph-verification.txt)

Pi 系统已安装 lab19。安装包 SHA-256 为 `3e84d638a318ac833dab96f4f083c7967e5f981ac4e792a127cf19d0fb0384bc`。包内文件、扫描与管理计划、扫描占用、打印记录和原服务状态均通过核对。打印机仍使用故障时的 USB 地址 6。[系统升级](../../../toolchain/windows-driver-lab/pi-cups-text.hSW1Dw/pi-production-install.txt) · [对应源码](../../../toolchain/windows-driver-lab/pi-cups-text.hSW1Dw/m1136-independent_0.1.0~lab19_source.tar.gz)


## 拒绝截断的光栅作业

lab17 在隔离文件端口接受了两份截断的 PWG Raster。一份缺少最后的行数据，仍产生 1295 字节 ZJS。另一份声明三页却只带一页，产生 503 字节。两个作业均被旧链路标为完成。[旧行为回执](../../../toolchain/windows-driver-lab/pi-cups-short-raster.9vtYK5/pi-fileport.txt)

lab18 在启动 `rastertopdf` 前通过 libcups 读取输入每页的全部光栅行，并核对 PWG Raster 页头或 Apple Raster 文件头中的已声明页数；验证通过后才把同一文件交给转换器。对没有声明页数的输入，仍核对每个已读页的完整像素行。文件与标准输入两种入口均在 Pi 验证。[预检实现](../../../driver_reimplementation/native/print_raster_preflight.c) · [CUPS Raster API](https://openprinting.github.io/cups/doc/api-raster.html) · [输入管道回归](../../../toolchain/windows-driver-lab/pi-cups-short-raster.9vtYK5/pi-pipe.txt)

Pi 上，截断行数据、缺页 PWG Raster、缺页 Apple Raster 三例均因筛选器错误停止，各文件端口没有输出字节。测试随后取消了三个停止的作业。完整的三页 PWG 和一页 Apple Raster 仍完成转换，独立解码确认 A4、600 dpi、页数及测试图案。Mac 另通过 47 项打印与网络回归。隔离队列已停止，生产快照一致，本轮用纸 0 张。[lab18 文件端口回归](../../../toolchain/windows-driver-lab/pi-cups-short-raster.9vtYK5/pi-fileport-lab18.txt) · [有效作业解码](../../../toolchain/windows-driver-lab/pi-cups-short-raster.9vtYK5/verified.txt)

Pi 系统已升级到 lab18，核对安装文件、扫描与管理计划、原扫描占用、打印记录和服务状态。设备仍为故障时的 USB 地址 6。安装包 SHA-256 为 `3d8400a16dd7a6294943efd92af98d2364e42c392bfe9a794a231d396a331df8`。[系统升级](../../../toolchain/windows-driver-lab/pi-cups-short-raster.9vtYK5/pi-production-install.txt) · [对应源码](../../../toolchain/windows-driver-lab/pi-cups-short-raster.9vtYK5/m1136-independent_0.1.0~lab18_source.tar.gz)

## 多页、多份与逐份整理

用同一份三页、150 dpi A4 PWG Raster 合成文档在 Pi 的 lab17 私有 CUPS 文件端口提交三个作业。每个源页用不同数量的黑条标记。单份输出顺序为 `1,2,3`，两份逐份整理为 `1,2,3,1,2,3`，两份不整理为 `1,1,2,2,3,3`。三个 ZJS 作业的每个已编码页均为设备份数一。独立 JBIG 解码确认三个逻辑页在所有重复位置的像素与各自的单份输出逐字节一致，输出均为 A4、600 dpi。私有调度器已停止，生产快照一致，实体纸面及最大份数待验收。本轮用纸 0 张。[Pi 文件端口测试](../../../toolchain/windows-driver-lab/pi-cups-collation.7W7BI4/pi-fileport.txt) · [页序与像素核验](../../../toolchain/windows-driver-lab/pi-cups-collation.7W7BI4/verified.txt)

## PWG Raster 和 Apple Raster 输入

在 Pi 用 libcups 从同一幅 150 dpi A4 灰度测试图生成 PWG Raster 和 Apple Raster。隔离队列从现行 lab17 解出 PPD 和私有筛选器目录。CUPS 日志确认以 `image/pwg-raster` 和 `image/urf` 排队，均经过 `rastertopdf` 和独立 `rastertom1136` 到达文件端口。该路径使用现有 lab17 组件。[Pi 文件端口测试](../../../toolchain/windows-driver-lab/pi-cups-raster.IjYWx6/pi-fileport.txt)

两份完整 ZJS 的 SHA-256 均为 `28fea2752ebcb966ccf195c67fb79394d28b38f2e865c196ec4db3bab0e641a0`。独立 JBIG 解码确认 A4、600 dpi、4800×6827 和四条测试图案的几何与顺序。隔离 CUPS 已停止，Pi 原生产快照保持一致，实体出纸仍待重连。本轮用纸 0 张。[解码记录](../../../toolchain/windows-driver-lab/pi-cups-raster.IjYWx6/verified.txt)

## JPEG 和 PNG 输入

lab17 在私有 CUPS 筛选器目录接入系统 `cups-filters-core-drivers` 的 `imagetopdf`。Pi ARMv6 用 lab17 包内 PPD、筛选器和独立 CUPS 配置，在两个私有文件端口完成一份 PNG 和一份 JPEG。两张测试图解码后的源像素相同。CUPS 日志确认以两种图像 MIME 类型排队，并实际运行 `imagetopdf` 和 `rastertom1136`。[文件端口测试](../../../toolchain/windows-driver-lab/pi-cups-images.4EgcsM/pi-fileport.txt)

两次输出的完整 ZJS 逐字节相同，独立 JBIG 解码验证了 A4、单面一份、600 dpi、4800×6827 和四条测试图案的顺序及宽度。Mac 另外通过 72 项打印、网络和 ZJS 回归。隔离队列已停止，生产快照一致。本轮用纸 0 张。[图像及打印流核验](../../../toolchain/windows-driver-lab/pi-cups-images.4EgcsM/verified.txt)

lab17 已从对应源码归档在 Pi 构建并安装，安装包 SHA-256 为 `c677c9a80b71c637ed47459afcbd0915e8f4b9a0d53fbd4db809e5aad83ccf87`。系统检查保留原服务状态、打印记录和扫描占用。实体出纸仍待 USB 重连。[对应源码](../../../toolchain/windows-driver-lab/pi-cups-images.4EgcsM/m1136-independent_0.1.0~lab17_source.tar.gz) · [系统升级](../../../toolchain/windows-driver-lab/pi-cups-images.4EgcsM/pi-production-install.txt)

## 独立服务与打印队列

基线为 `a7f530e`。lab13 新增 `m1136-cupsd.service`，与独立 AirSane 使用同一个 USB 锁。CUPS 使用单独的本地套接字、打印状态、配置和作业目录。随包提供的配置仅运行独立 `m1136usb` 后端，PDF 经过 `pdftopdf`、`gstoraster` 和独立的 `rastertom1136`。第一次正常启动创建 `M1136Independent` 和与已安装版本一致的 PPD。以后启动沿用原本的队列配置和作业状态。包没有启用或启动任何服务。[CUPS 服务配置](../../../driver_reimplementation/systemd/m1136-cupsd.service) · [队列初始化](../../../tools/m1136_cups_prepare.sh) · [CUPS 路径说明](https://openprinting.github.io/cups/doc/man-cups-files.conf.html)

已通过 Mac 58 项、Pi ARMv6 34 项相关回归。Pi 两次原生构建得到逐字节相同的 104,030 字节 armhf 安装包，SHA-256 为 `630ff3d4b7fdac45afc5195d8f6fe9e2bd28e99ce60c6e4fb1deaee59360fa61`。Pi 用 CUPS 配置测试和 systemd 语法检查核对包内服务，连续执行两次初始化后队列文件与 PPD 摘要一致。[安装包](../../../toolchain/windows-driver-lab/linux-cups-service.5Bt2uK/m1136-independent_0.1.0~lab13_armhf.deb) · [构建记录](../../../toolchain/windows-driver-lab/linux-cups-service.5Bt2uK/pi-build.txt)

Pi 用两项临时 systemd 服务同时运行 CUPS 和 AirSane，启用私有临时目录与只读系统目录配置。第一次演练把测试根放在私有临时挂载覆盖的目录下，两个服务未能启动。将测试根移至独立的持久目录后，CUPS 使用包内初始化程序和实际后端执行 PDF 作业，AirSane 使用模拟图像进程。扫描进程持锁时，`M1136Independent-1` 被无限期暂挂。扫描返回一份灰度 PNG 后释放锁。CUPS 重启，暂挂作业仍在且未自动再次启动。AirSane 在这次重启期间保持运行。测试作业随后取消。[Pi 联合演练](../../../toolchain/windows-driver-lab/linux-cups-service.5Bt2uK/pi-coexistence-v2.txt)

在反向争用中，`lp` 身份持有同一测试锁并记录 `print`，AirSane 取图返回 HTTP 503、响应体为空，打印占用保持到模拟持有者确认释放。两服务均已退出。演练移除了测试副本的两个 USB 库。隔离安装及包内文件校验通过，两项服务均未启用。生产队列、服务、USB 地址和占用摘要前后相同，仍为 lab9 和故障前 USB 地址 6。这一轮没有实体打印、扫描或使用纸张。真实 USB 流程和 Mac 网络发现仍待验收。[隔离安装](../../../toolchain/windows-driver-lab/linux-cups-service.5Bt2uK/pi-isolated-install.txt)

## 同一 USB 上的扫描、打印、扫描

Pi 临时启用 `lab60+roi1200` 与 lineart10。在同一个独立 CUPS／AirSane 活跃窗口内顺次执行 150 dpi Gray8 选区扫描、一次 A4 PDF 提交、相同选区的第二次扫描。两次采集各取得 296 × 300 的 8 位 PNG，逐样本核对各自的 USB 帧和 PGM，并确认 RELEASE 和原生关闭。两次 HTTP 作业均正常完成，使用不同的原始采集目录与独立回执。

中间的私有 IPP 任务 6 使用 application/pdf、A4、单面、1 份及无横幅页。CUPS 日志确认一次 USB 后端启动并进入 Completed，唯一新的尝试记录为 3,079 字节和 SHA-256 `9838d32c97c3a51e88a5105c884e0d6215bd80c7a16d09af5358d959e25243a0`，与之前已确认出纸的同一 PDF 作业一致。用户现场确认本次出纸一张且标记完整，纸面尺寸待量测。

四个作业边界均核对原租约 inode、空租约、无 USB 持有者及空闲队列。USB 传输计数依次为 30123、30238、30243、30358。窗口退出码为 0，自动恢复 lab33／lineart5 和原 CUPS 活跃集，`HP_M1136` 空闲并接收作业。[实体交替与回退](../../../toolchain/windows-driver-lab/pi-lab60-alternation.UH23mJ/pi-physical-window.txt)

在 lab80 交付门槛盘点中，从 Pi 原 root 归档只读重放两次采集：以原校验器逐一复核清单、USB 帧、PGM、PNG、正常 RELEASE 与关闭，所得两份摘要均与原窗口记录一致。另复核 IPP 作业 6、唯一后端启动和尝试记录，作业 PDF 及记录的 ZJS 摘要与本机归档匹配。四个历史边界的队列、持有者和计数记录核对通过。重放在隐藏设备与网络的只读单元进行，未开启 USB、未出纸，仍是 lab60／lineart10 的历史实机证据。[归档复核](../../../toolchain/windows-driver-lab/local-lab80-gate-audit/pi-historical-alternation.txt)
