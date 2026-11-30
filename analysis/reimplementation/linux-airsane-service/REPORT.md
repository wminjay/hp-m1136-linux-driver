# Pi 独立 AirSane 服务协调

## 平板图像核对后再发送 NextDocument

lineart6 每次读一行，PNG、JPEG 和 PDF 编码均不保留整幅源图。旧路径会丢弃多出的行、在提前 EOF 时补白，并在检查实际行数前先返回 HTTP 200。lineart7 在独立服务启用的平板路径中要求每行完整、总行数与设备协商一致、最后收到没有剩余字节的 EOF。无进展或异常长度同样导致作业中止。通用 AirSane 路径和进纸器继续沿用旧行为。

候选将编码结果写入 `/var/tmp` 的匿名文件。编码、EOF 和文件检查完成后才发送带准确 Content-Length 的 HTTP 200。HTTP/1.1 在采集和暂存阶段仍每隔 15 秒发送 HTTP 102。提前 EOF、多余数据或编码失败返回无响应体的 HTTP 503，确认取消返回空的 HTTP 404。独立服务使用 `M1136_AIRSANE_STRICT_DOCUMENT=1` 启用该路径。[对应补丁](exact-document-v0.4.16.patch) · [打包入口](../../../tools/build_m1136_airsane_deb.sh)

从固定上游归档逐项应用补丁，在隔离的 Debian 12 aarch64 容器用 GCC 12 构建。真实 AirSane 和 SANE 装载器通过合成夹具覆盖缺整行、缺部分行、多整行、多部分行和无进展，每项均观察到 `503`、零字节响应体及 `Aborted/0`。通用路径对短行仍返回原有补白图。PNG 像素、JPEG 完整标记、PDF 原始图像数据及 Content-Length 通过核对，HTTP/1.0 的线稿保持一位。延迟读取返回 `102 → 200`，活动读取取消返回 `404` 和 `Canceled/0`。一份 27,960,251 字节的合成 PDF 令 AirSane 服务峰值 RSS 增加 36 KiB。ARMv6 编译和实体 Pi 验收尚未执行。

Pi ARMv6 已从同一上游归档与七份补丁原生构建 lineart7。首次打包调用缺少可执行权限，改由 `sh` 调用同一打包脚本，复用已构建的 ARMv6 程序。打包器报告 `__aeabi_atexit` 提示，Pi 的 `libstdc++` 导出了匹配的 ABI 版本，`ldd -r` 通过。包内程序与构建产物逐字节一致，程序 SHA-256 为 `fd2da34ce68e77250f4be7935d6770fb12e8463a290cf7a8758b4f3d4068f29a`。[构建记录](../../../toolchain/windows-driver-lab/pi-airsane-exact.OqpWnK/pi-build.log) · [打包回执](../../../toolchain/windows-driver-lab/pi-airsane-exact.OqpWnK/pi-package.log) · [依赖核验](../../../toolchain/windows-driver-lab/pi-airsane-exact.OqpWnK/pi-relocations.log)

从包内解出的程序在私有套接字通过 ARMv6 合成测试。五种短、长或无进展输入均返回空的 HTTP 503，RGB 和一位线稿 PNG 数值完整，延迟响应依次返回 HTTP 102 和 200。安装候选 SHA-256 为 `d90fff4f2ea6c4128ce4174f6209b4f92add2b2ae179d8ca08c327f07386df4a`。候选仍在暂存目录，实体链路待验收。[ARM 安装候选](../../../toolchain/windows-driver-lab/pi-airsane-exact.OqpWnK/m1136-independent-airsane-lineart_0.4.16+lineart7_armhf.deb) · [ARMv6 隔离回执](../../../toolchain/windows-driver-lab/pi-airsane-exact.OqpWnK/pi-lineart7-smoke.log)

Pi ARMv6 又用同一 lineart7 实际程序和从 `951ef54` 编译的候选 SANE 模块交付一份 600 dpi 整幅合成文档。eSCL 显式选区正确传入完整平板 RGB8 工作进程。已核对 5100 × 7014、107,314,200 个原始像素字节，libpng 分行解码后摘要与源像素相同。HTTP 响应先发出九次 102，随后用带准确长度的 200 交付 107,517,133 字节 PNG，耗时 148.202 秒。作业报完成一页，重复取图返回 404。USB 传输计数保持 86。工作进程使用合成输入，实体采集及端到端耗时仍待验证。[复跑入口](lineart7-smoke/README.md#整幅彩色文档) · [ARMv6 整幅合成回执](../../../toolchain/windows-driver-lab/pi-escl-full-size.ajx90b/pi-full-escl.txt)

## 省略宽高时按当前扫描源选区

基线为 `1a23d2d`。用 Pi 上的 AirSane 现装版和从 lab36 源码编译的 SANE 后端进行隔离 eSCL 测试。能力接口公布 75、150、300 和 600 dpi。600 dpi 请求省略宽高时，首轮仍返回 200。合成工作进程收到的区域只有 `[0,0,584,425]` 百分之一英寸。旧版把以 300 dpi 表示的扫描源尺寸当成了请求分辨率下的像素数。明确指定的偏移选区已按原坐标传入。[首轮 eSCL 回执](../../../toolchain/windows-driver-lab/pi-escl-resolution.pyorCm/baseline.txt)

候选在选择 SANE 输入源和分辨率后，从对应选项读取省略维度的底边和右边。显式宽高继续使用请求中的单位和坐标。默认起点为零，指定的偏移保持有效。空区域或无可用边界时返回参数错误。600 dpi 全幅请求由 SANE 的像素预算拦截。[对应补丁](implicit-region-v0.4.16.patch) · [打包入口](../../../tools/build_m1136_airsane_deb.sh)

原生 Pi 复验覆盖 75、150、300 dpi 的默认整幅，600 dpi 的显式选区、只省略宽度和带偏移时省略宽高。六份合成 PNG 均逐字节匹配源像素。600 dpi 请求省略宽高且从原点开始时，现按整幅执行预算检查，作业以 `InvalidScanTicket` 中止，HTTP 503 为空响应体，没有启动采集进程。Mac 的 85 项网络与扫描回归通过。[候选 HTTP 回执](../../../toolchain/windows-driver-lab/pi-escl-resolution.pyorCm/candidate.txt) · [原生测试脚本](../../../toolchain/windows-driver-lab/pi-escl-resolution.pyorCm/fixture.py) · [PNG 核验](../../../toolchain/windows-driver-lab/pi-escl-resolution.pyorCm/verified-pixels.txt)

ARMv6 增量构建仅更换 `scanjob.cpp` 对象，复用其余经对照的对象。包内源码对应的 52 个编译相关文件已核对。[构建记录](../../../toolchain/windows-driver-lab/pi-escl-resolution.pyorCm/pi-build.txt) · [源码比对](../../../toolchain/windows-driver-lab/pi-escl-resolution.pyorCm/pi-source-check.txt)

同一候选通过竞争取图、活动扫描取消和取消后的下一份合成图像测试。ARMHF 包 `0.4.16+lineart6` SHA-256 为 `0b08e25f0bebd0d04f7d87a8a62f040b3905a5aad51b2f16b4c51f37367fd0df`，依赖 lab36，解包后的程序和补丁均逐字节核对。依赖扫描仍报告 ARM 的 `__aeabi_atexit` 警告，`ldd -r` 通过。Pi 仍安装 lab33 和 lineart5，真实扫描占用仍为 5 字节，打印机地址仍为 6。本轮未消耗打印纸。[并发与取消复验](../../../toolchain/windows-driver-lab/pi-escl-resolution.pyorCm/busy-regression.txt) · [软件包核对](../../../toolchain/windows-driver-lab/pi-escl-resolution.pyorCm/pi-package.txt)

## 连续扫描与并发状态

同一个 AirSane 服务进程连续完成四次实体扫描，依次为 150 dpi 彩色 JPEG、300 dpi 偏移灰度 PNG、150 dpi 一位线稿 PNG、150 dpi 彩色 JPEG。每次都核对了设备报告的区域和分辨率、USB 原始帧及 PNM。两个 PNG 的像素全部匹配，两次 JPEG 解码后的通道平均绝对误差均小于 5。四次成功作业均记录一张完成图像，重复取图返回 404，USB 占用在各次间归零。两次彩色作业的图像尺寸和区域一致。[四次扫描回执](../../../toolchain/windows-driver-lab/pi-escl-mixed-jobs.Qx1oCm/pi-series.txt)

第一份彩色作业执行时，第二个作业的取图收到 503 和空响应体，USB 归档只出现正在运行的一个采集。旧 SANE 包装层允许第二个请求打开会话并覆盖扫描仪的状态引用，直到该作业尝试实际采集，USB 层才拒绝它。扫描仪状态错误地从 Processing 变为 Idle，第一份作业仍为 Processing。首个候选仅保护状态引用，实机仍复现该问题。[原始状态对照](../../../toolchain/windows-driver-lab/pi-escl-mixed-jobs.Qx1oCm/baseline-contention.json) · [首个候选](../../../toolchain/windows-driver-lab/pi-escl-mixed-jobs.Qx1oCm/status-candidate/physical.txt)

修订将成功打开的 SANE 句柄登记在忙碌表中，关闭后释放登记，并同步读取和发布扫描仪的有效会话。隔离测试确认竞争请求在启动额外采集进程前返回 503，扫描仪和原作业持续报告 Processing。原作业取消后，下一份合成图像逐字节正确，扫描仪恢复 Idle。实体复验再次观察到竞争请求返回 503，扫描仪和原作业状态保持 Processing。[状态补丁](status-v0.4.16.patch) · [隔离复验](../../../toolchain/windows-driver-lab/pi-escl-mixed-jobs.Qx1oCm/session-candidate/synthetic.txt) · [实体复验](../../../toolchain/windows-driver-lab/pi-escl-mixed-jobs.Qx1oCm/session-candidate/physical.txt)

实体彩色作业结束后，扫描仪报告 Idle。接下来的 300 dpi 灰度选区重组出 1200 × 1500 像素，与 eSCL PNG 逐字节一致。219 项相关主机回归通过。ARMv6 增量构建重编译两份修改过的源文件，复用原构建的其余对象。Pi 已安装 `0.4.16+lineart5`，软件包 SHA-256 为 `b0f002e2bb4ae3671ad6ef077bc2230476a9b0558287d755d1260474a5d14c2f`。包内补丁、动态链接、包完整性、空 USB 占用和原打印服务状态均通过核对。[构建范围](../../../toolchain/windows-driver-lab/pi-escl-mixed-jobs.Qx1oCm/session-candidate/build-scope.txt) · [打包](../../../toolchain/windows-driver-lab/pi-escl-mixed-jobs.Qx1oCm/session-candidate/package.txt) · [部署](../../../toolchain/windows-driver-lab/pi-escl-mixed-jobs.Qx1oCm/session-candidate/deploy.txt)

## 150 dpi 线稿 PDF 实扫

Pi 已安装的 lab33 与 AirSane `0.4.16+lineart4` 通过私有 eSCL 套接字完成一次 150 dpi 平板线稿 PDF 作业。设备按 `[0,0,1169,826]` 百分之一英寸采集。取图先返回 102，再返回 200 和单页 PDF，随后索取下一页得到 404。176 个 USB 图像帧重组出的 1232 × 1760 灰度像素与 PGM 一致。按阈值 128 转为 1 位后，与 PDF 内嵌图像逐像素一致，共 460,637 个黑像素和 1,707,683 个白像素。[实扫回执](../../../toolchain/windows-driver-lab/pi-lineart-pdf.Ukso0z/pi-scan.txt) · [PDF 图像属性](../../../toolchain/windows-driver-lab/pi-lineart-pdf.Ukso0z/images.txt)

PDF 的 MediaBox 为 591.36 × 844.8 点，图像覆盖整页，两个方向均为 150 ppi。MuPDF 按 150 dpi 渲染与 PDF 内嵌图像完全一致。Poppler 提取的像素也一致，其强制缩放渲染有 87,503 个像素差异。USB 接口已释放，原打印队列恢复空闲。[页面尺寸](../../../toolchain/windows-driver-lab/pi-lineart-pdf.Ukso0z/pdfinfo.txt) · [渲染对照](../../../toolchain/windows-driver-lab/pi-lineart-pdf.Ukso0z/render.json)

## eSCL 活动作业取消

HTTP DELETE 发起 SANE 异步取消。正在运行的采集和句柄关闭由作业的工作线程顺序完成。底层以采集进程退出结果区分确认取消与未解决的设备 I/O。隔离验收覆盖待处理作业、活动作业、I/O 失败、重复取消和已完成作业。确认取消的取图返回 404，I/O 失败的取图返回 503，两者响应体均为空。下一次合成扫描的像素与已知输入一致，已完成作业仍保留完成状态。[AirSane 补丁](cancel-v0.4.16.patch) · [SANE 取消契约](https://www.sane-project.org/html/doc012.html) · [隔离验收](../../../toolchain/windows-driver-lab/airsane-cancel.RT63xP/synthetic.txt)

Pi 实体验收使用 lab33 的 SANE 后端和 `0.4.16+lineart4` 的 AirSane 候选。150 dpi 整页灰度作业在 START 后收到 eSCL DELETE。USB 帧确认 CANCEL3、ABORT4 和 RELEASE1，136 个设备图像帧保留在私有归档中。DELETE 返回 200，原取图连接先收到两次 102，最终返回 404 和空响应体。重复取图返回 404，共享 USB 占用归零。[设备与 HTTP 回执](../../../toolchain/windows-driver-lab/airsane-cancel.RT63xP/physical.txt)

同一个服务进程继续处理新的灰度选区。设备回报 `[100,100,300,300]` 百分之一英寸，30 个 USB 图像帧重组后的 296 × 300 像素与 PGM 和 eSCL PNG 逐字节一致。ARMv6 的 C 测试确认已取消与 I/O 失败返回不同状态，再用同一句柄核对完整 RGB 图像。219 项主机回归通过。实体断连仍待验收。[恢复与清理](../../../toolchain/windows-driver-lab/airsane-cancel.RT63xP/physical.txt) · [ARMv6 测试](../../../toolchain/windows-driver-lab/airsane-cancel.RT63xP/lab33-build.txt)

Pi 已安装 lab33 和 AirSane `0.4.16+lineart4`。lab33 相对 lab32 的数据载荷只更换了 SANE 后端。AirSane 在 ARMv6 增量构建中复用了经核对的未改动对象，包内附对应上游归档和四份补丁。两个包的实测二进制摘要与安装后的文件匹配，动态链接和包完整性检查通过，安装前后的原打印服务实例与队列状态通过核对。[lab33 构建](../../../toolchain/windows-driver-lab/airsane-cancel.RT63xP/lab33-build.txt) · [AirSane 打包](../../../toolchain/windows-driver-lab/airsane-cancel.RT63xP/package.txt) · [部署回执](../../../toolchain/windows-driver-lab/airsane-cancel.RT63xP/deploy.txt)

用已安装版本从 Mac 图像捕捉发起 300 dpi A4 彩色扫描，在 Pi 已记录 START 意图且 USB 占用非空时点击取消。Mac 恢复待扫且未保存文件，AirSane 记下 DELETE 200 和取图 200、8,272 字节。USB 证据显示正常整页采集和 RELEASE，未发送 CANCEL。后续连接记录确认，Mac 收到最终 200 之后才发送 DELETE。[首轮 Mac 取图日志](../../../toolchain/windows-driver-lab/airsane-cancel.RT63xP/mac/journal.txt) · [连接时序与对照](../mac-native-graphics/REPORT.md)

## eSCL 整页取图等待

独立 AirSane 在 HTTP/1.1 的 `NextDocument` 等待设备读取及证据归档时，每隔 15 秒发送一次无响应体的 HTTP 102。最终响应继续依据 SANE 启动与读图结果。ARMv6 隔离验收覆盖快速成功、延迟成功、延迟失败及 HTTP/1.0。响应序列分别是 200、102→200、102→503 和 200。逐字节验证三份成功的合成 PNG，并确认延迟失败的响应体为空。[源码补丁](processing-v0.4.16.patch) · [隔离验收记录](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/processing-candidate/verify-processing.txt) · [HTTP 1xx 语义](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.2)

Mac URLSession 的本地对照设定了 5 秒请求超时。无响应字节的连接在约 5 秒关闭，发送 102 的连接在约 9 秒收到完整的最终 200。实际图像捕捉随后从候选完成 300 dpi A4 彩色实体扫描，并在同一连接接收进度与最终图像。[本机对照](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/cfnetwork-fixture/requests.txt) · [Apple 请求超时定义](https://developer.apple.com/documentation/foundation/urlsessionconfiguration/timeoutintervalforrequest) · [Mac 实体验收](../mac-native-graphics/REPORT.md)

Pi 已安装 `0.4.16+lineart3`。ARMv6 构建重编译了修改过的源文件，并复用了源文件及编译参数已核对的对象。安装包随附上游归档、三份补丁和构建入口。包内二进制与实扫运行的二进制逐字节一致，动态链接检查通过。安装后两软件包通过完整性检查，原打印服务、空 USB 占用及既有打印回执均通过对照。ARMHF 包的 SHA-256 为 `5d6ec22b06fb57f9e28c96a80403cccca7150b00fb1df67d85c359ad86a4ea6c`。[构建记录](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/processing-candidate/build.txt) · [打包记录](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/processing-candidate/package.txt) · [部署回执](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/processing-candidate/deploy.txt)

## eSCL 定点选区坐标

已安装的 `0.4.16+lineart1` 对 300 dpi 灰度选区返回了完整的 1200 × 1500 图像。原始图像帧、PGM 和 PNG 的像素一致，但设备回报为 `[98,98,598,500]` 百分之一英寸，eSCL 请求换算后应为 `[100,100,600,500]`。窗口中的严格几何检查因此拒绝验收，设备释放和旧服务恢复仍通过。[请求与设备回执](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/gray-roi/pi-receipt.txt) · [按实际区域核对的原始像素](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/gray-roi/pi-observed-roi.json)

AirSane 在把像素转换为毫米后会取整，25.4 毫米因此变成了 25 毫米。候选针对 SANE 定点毫米选项直接传递转换值。整数毫米和像素选项继续沿用原取整规则。主机用候选代码验证四个定点毫米边界和三个旧取整场景。新版打包脚本将原线稿补丁和独立几何补丁一起纳入 `0.4.16+lineart2` 对应源码。[几何补丁](geometry-v0.4.16.patch) · [构建入口](../../../tools/build_m1136_airsane_deb.sh) · [主机边界核对](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/geometry-host.txt)

ARMv6 从已核对的上游归档和两份补丁构建了 `0.4.16+lineart2`。第一次临时挂载使用的 `/run` 带有 `noexec`，扫描服务在提交作业前因无法执行候选程序退出。原 CUPS 服务已恢复，设备占用为空。改用系统数据卷上的私有目录挂载同一候选，核对了运行进程的可执行文件摘要。[构建记录](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/pi-geometry-build.txt) · [启动诊断](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/geometry-retest/noexec.txt)

同一 300 dpi eSCL 请求返回 HTTP 200，设备回报的四条边为 `[100,100,600,500]`。100 个图像帧恢复了 1200 × 1500 的灰度图，PGM、PNG 和 USB 源像素逐字节一致。协议与 USB 均确认释放，原服务恢复。随后安装同一候选，核对包文件、可执行文件摘要、空闲队列、既有打印回执和服务调用 ID。物理位置仍待独立量测。39 项主机网络与扫描回归通过。[实体选区复验](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/geometry-exec-retest/pi-scan.txt) · [部署回执](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/pi-geometry-deploy.txt) · [ARMHF 安装包](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/m1136-independent-airsane-lineart_0.4.16+lineart2_armhf.deb)

部署后通过实际 systemd 服务复扫 150 dpi A4 线稿。设备回报右边界 `826` 百分之一英寸，符合 eSCL 的 `2478` 三百分之一英寸请求。旧取整版本回报 `827`。设备返回 1232 × 1760 的图像，176 个原始灰度帧按阈值 128 转换后与新 1 位 PNG 的每个像素一致。USB 占用归零，原队列恢复为空闲，两次验收均复用测试页。[已安装线稿复验](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/installed-geometry-lineart/pi-scan.txt)

## lab31 实体线稿

Pi 上已安装的 lab31 独立 SANE 后端与 `0.4.16+lineart1` AirSane 接收了一次 150 dpi A4 `BlackAndWhite1` 作业。复用彩色扫描的测试页，从 176 个设备图像帧恢复灰度源行，并从每行去除设备填充。eSCL 返回 HTTP 200 和 1240 × 1760 的 PNG。解析 PNG 头确认位深为 1。独立验收对源像素使用阈值 128，结果与 PNG 的 463,685 个黑像素和 1,718,715 个白像素逐点一致。

扫描协议及 USB 接口均确认释放，共享占用归零，原 CUPS 服务和空闲队列恢复。图像与原始帧留在 Pi 私有目录。本轮未提交打印作业。[实体线稿回执](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/lineart/pi-scan.txt) · [独立验收器](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/lineart/verify-lineart.py)

## eSCL 黑白线稿

Pi 上的 AirSane v0.4.16 仅公布 `Grayscale8` 和 `RGB24`。隔离的原版本经私有 Unix socket 接收 `BlackAndWhite1` 请求，返回 11×2 的 8 位灰度 PNG。[Pi 基线](../../../toolchain/windows-driver-lab/pi-airsane-lineart.GpsCcw/pi-baseline.txt)

补丁以 GPLv3 的 AirSane v0.4.16 为基线，完整提交为 `e96627ae7a85e700fbb353b23deacfba868869ad`。它从平板的 SANE 模式列表确认 `Lineart`，向 eSCL 公布 `BlackAndWhite1`。PNG 和 PDF 保留 1 位数据，JPEG 使用兼容的 8 位灰度编码。读取图像前核对 SANE 的格式、位深和行字节数。转换时按输出格式调整黑白极性及每行位填充。[上游源码与许可证](https://github.com/SimulPiscator/AirSane/tree/e96627ae7a85e700fbb353b23deacfba868869ad) · [补丁](lineart-v0.4.16.patch)

在 Pi 上从上述提交的源码树构建，传入本项目补丁的绝对路径。

```sh
git apply /path/to/lineart-v0.4.16.patch
cmake -S . -B build -DCMAKE_BUILD_TYPE=MinSizeRel
cmake --build build --parallel 1
```

Pi ARMv6 原生构建的候选 SHA-256 为 `8456369b29c4ca9e1641c4e50bd476cef868be046010372de48320512605d882`。隔离服务经私有 Unix socket 宣告平板线稿能力。对合成采集返回的 11×2 图逐像素核对，PNG 和 PDF 均为 1 位且全部 22 个像素匹配，JPEG 中 22 个采样的黑白分类匹配。灰度和彩色 PNG 的像素逐字节一致。不支持的进纸器请求没有返回文档，单页作业结束后重复取图返回 HTTP 404。Mac 通过 22 项网络、扫描和恢复回归。[Pi 构建](../../../toolchain/windows-driver-lab/pi-airsane-lineart.GpsCcw/pi-build.txt) · [Pi 原生验收](../../../toolchain/windows-driver-lab/pi-airsane-lineart.GpsCcw/pi-candidate.txt)

同一候选改用没有 `Lineart` 的 lab22 SANE 后端后，能力接口仅公布灰度和彩色。黑白请求的取图返回 HTTP 404 和空响应体。[lab22 兼容性](../../../toolchain/windows-driver-lab/pi-airsane-lineart.GpsCcw/pi-pre-lab23.txt) · [合成输出及摘要](../../../toolchain/windows-driver-lab/pi-airsane-lineart.GpsCcw/response.sha256)

隔离演练后，原 AirSane 二进制摘要、独立服务的停用状态和实际 `scan` 占用均通过核对。设备仍在旧 USB 地址 6。用纸 0 张。

## lab24 系统服务集成

独立服务使用可单独安装的 `m1136-independent-airsane-lineart` 包。包将已验收程序装到 `/usr/lib/m1136-independent/airsaned-lineart`，随安装包提供对应上游源码、补丁、许可证和构建入口。lab24 只改动独立网络启动器。安装线稿包时使用专用程序，缺少该包时沿用系统 AirSane。[构建入口](../../../tools/build_m1136_airsane_deb.sh) · [lab24 源码](../../../toolchain/windows-driver-lab/pi-airsane-integrated.HjMK2S/m1136-independent_0.1.0~lab24_source.tar.gz) · [线稿包](../../../toolchain/windows-driver-lab/pi-airsane-integrated.HjMK2S/m1136-independent-airsane-lineart_0.4.16%2Blineart1_armhf.deb)

Pi 已安装 lab24 和 `0.4.16+lineart1`。在安装线稿包前后分别启动系统的 `m1136-airsaned.service`，通过进程可执行文件和私有 Unix socket 的能力 XML 核对两种路径。安装后公布 `BlackAndWhite1`、`Grayscale8` 和 `RGB24`。`dpkg-shlibdeps` 报告 ARM 专用的 `__aeabi_atexit` 无法解析，实查 Pi 的 `libstdc++.so.6` 导出该符号，实际 systemd 服务成功装载。Mac 通过 23 项网络、扫描和恢复回归。[依赖与构建日志](../../../toolchain/windows-driver-lab/pi-airsane-integrated.HjMK2S/pi-addon-build.txt) · [安装验收](../../../toolchain/windows-driver-lab/pi-airsane-integrated.HjMK2S/pi-production.txt)

验收只读取能力。既有 AirSane、USB 占用、队列及服务前后一致。独立服务回到停用，等待实体重连后恢复和采集。用纸 0 张。

## 系统安装件与实际未确认占用

Pi 系统安装的 lab18 独立 CUPS 和 AirSane 同时运行在本地 Unix socket。保留首次实扫失败留下的实际 `scan` 占用，并在试验期间持有原扫描窗口恢复锁。对隔离打印队列的单页 A4 PDF 暂挂后恢复一次，独立后端报告上次 USB 操作尚待核对并返回 HOLD，CUPS 将同一作业无限期暂挂。在该作业保持暂挂时，本地 eSCL 提交灰度扫描请求返回 201，取图返回 HTTP 503、响应体为零字节。没有创建扫描采集目录或新的打印传输记录。[系统服务验收](../../../toolchain/windows-driver-lab/pi-lab18-live-lease.C4PobU/pi-smoke-v2.txt)

首轮脚本选择了 Pi journalctl 拒绝的时间格式。核对该轮打印已被 HOLD，清理后用接受的时间格式复验。复验中取消了打印与 eSCL 作业，停止两项独立服务，核对原服务状态、监听、队列配置、扫描占用和打印记录均一致。Mac 通过 33 项打印、扫描、重连和网络回归。设备仍使用故障时的 USB 地址 6，本轮用纸 0 张，真实重连与作业仍待验收。[首轮记录](../../../toolchain/windows-driver-lab/pi-lab18-live-lease.C4PobU/pi-smoke.txt)

基线为 `de59ab9`。lab12 提供单独的 `m1136-airsaned.service` 和仅加载 `m1136` 的私有 SANE 配置。独立服务由 `saned` 运行，附加 `lp` 组用于现有共享 USB 锁，图像存放在该服务独占的状态目录。包内服务入口绑定私有 Unix socket。旧 AirSane 和三个旧 CUPS 单元与独立服务有冲突及顺序关系，从而协调这些服务的切换。采集程序取得同一个 USB 锁后，再核对旧服务都已停止及当前 USB 身份。独立服务本身不在暂停集合内。[服务文件](../../../driver_reimplementation/systemd/m1136-airsaned.service) · [采集进程](../../../tools/scan_sane_worker.py) · [systemd 单元语义](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit)

新扫描入口检查固定 Pi、普通服务账号及专用 systemd cgroup。脱离专用服务的 `saned` 会被拒绝，原 uid 1000 的维护扫描入口仍按既有协调路径执行。设备忙、未确认的旧操作及活跃的旧服务阻止进入采集。每次捕获使用单独的叶目录，启动前的拒绝不会留下空目录。

Mac 通过 80 项相关回归，Pi ARMv6 通过 42 项。Pi 的 `systemd-analyze verify` 接受了包内服务文件。实际 systemd 临时进程以 `saned` 进入相同名称的 cgroup，验证专用账号和旧服务空闲。使用有效模板与模拟未确认扫描时，包内采集进程返回 BUSY，保留模拟占用且未创建采集目录。在进程持有另一份私有扫描锁时，以 `lp` 调用包内 CUPS 后端提交已核对的单页字节流，后端返回 HOLD。两端均未触及原生 USB 库。第一次演练等待时间不足并退出，调整等待后完整通过。[Pi 联合验收](../../../toolchain/windows-driver-lab/linux-airsane-service.mAfiTl/pi-role-check-v2.txt)

同一临时 systemd 服务随后运行 AirSane，通过私有 Unix socket 提交 eSCL 灰度作业。实际 SANE 装载器调用包内采集进程，模拟未确认扫描使采集进程返回 3，AirSane 返回 HTTP 503 且响应体为空。私有占用仍为 `scan`，没有创建捕获目录。联合演练与 eSCL 演练分别核对了生产 USB 地址、包版本、服务启动标识及配置摘要。[eSCL 忙态验收](../../../toolchain/windows-driver-lab/linux-airsane-service.mAfiTl/pi-escl-busy.txt)

Pi 两次编译得到逐字节相同的 102,584 字节 ARMHF `0.1.0~lab12`，SHA-256 为 `2cf731844060c1897236890c007ab64bca70d23aa6718b096f96dcf61a43a5f1`。生产仍运行 lab9，USB 仍为故障前地址 6。本阶段没有切换生产服务、实际扫描或使用纸张。实体扫描、共享锁下的实际独立打印、Mac 发现及完整 Windows 验收继续开放。换回旧服务前仍需核对遗留的 USB 占用，旧 HPLIP 路径本身不使用独立锁。[安装包](../../../toolchain/windows-driver-lab/linux-airsane-service.mAfiTl/m1136-independent_0.1.0~lab12_armhf.deb) · [构建记录](../../../toolchain/windows-driver-lab/linux-airsane-service.mAfiTl/pi-build.txt)
