# 独立扫描设置、资源锁定与释放的实机验证

## 1200 dpi 灰度选区配置资格

单独选择 `gray-1200-roi-configure-v1` 才启用 1200 dpi 设置。该模式只接受 Gray8 和 `[100,100,200,200]` 百分之一英寸的平板选区。以历史实机 GET 的 100 字节正文为模板，保留未涉及的字段。独立核验器逐字节检查 GET6、LOCK0、SET7、RELEASE1 的原始命令和成功回执。本模式在提交层禁止 START，并在两个 USB context 分别限制为 128 KiB、256 次原生操作。执行需要独占 USB 租约和新输出目录。封存维护执行到一次性入口后即不能重用同一份准备包。[配置入口](../../../tools/scan_configure_once.py) · [回执核验](../../../tools/scan_configure_verify.py)

62 项普通进程模型通过，包括历史模板的 SET 正文 SHA-256 `0f39c347283ea86c02564aac6139fc00e2178d07f35984a53bd45c3f841d961d`、错误选区、重新计算摘要后仍被拒绝的畸形回执、提前拒绝 START、原生限额及租约归还。封存执行程序也在本机通过生成和语法检查。本轮未操作 Pi 或扫描器。

实机配置验证可在受支持的旧服务维护窗口内，由 `tools.scan_pi_configure_prepare --native-build <fresh-build> --profile gray-1200-roi-configure-v1` 准备并审查当次包，再由 `tools.scan_pi_configure_execute --prepared <prepared-dir>` 执行一次。两者通过 `python -m` 调用。该封存窗口当前要求旧 CUPS 服务活动。1200 dpi 图像采集仍需独立验证 START、像素布局、实际宽高和字节数、本机及协议释放。SANE 和 eSCL 公开分辨率继续以 600 dpi 为上限。[准备入口](../../../tools/scan_pi_configure_prepare.py) · [执行入口](../../../tools/scan_pi_configure_execute.py)

Pi ARMv6 对 USB 地址 4 暂存了两版配置探测。原版通过 62 项模型及 CLI 预览。可签发同引导和同设备配置回执的 `cb67c0b` 版，通过 66 项模型及预览，复核生成的封存执行程序为 102,289 字节。两版 SET 摘要均与历史模板一致。新版实际配置执行仍未消费，等待空闲观察结束。[原版准备回执](../../../toolchain/windows-driver-lab/pi-linux-printquality47.cDOhUx/builder/analysis/reimplementation/scan-config/preparation/20261130-152738-097d9b/ssh.stdout) · [新版准备回执](../../../toolchain/windows-driver-lab/pi-sealed-next-scans.IGUdg1/builder/analysis/reimplementation/scan-config/preparation/20261130-155102-96b268/ssh.stdout)

## 1200 dpi 灰度选区采集资格

成功配置、核验释放并恢复服务后，封存配置执行才在原有 root 控制目录生成资格回执，并返回 `qualified_by`。回执绑定当次开机、USB 节点、原生库、GET 模板和完整 SET 的摘要。封存采集窗口打开并核验这份 root 所有的回执，在启动普通用户采集子进程前一次性消费资格，并把只读描述符交给子进程。子进程持共享 USB 租约，重新核对设备身份、GET 投影与资格回执，才可发送 START。

合成模型覆盖 1196 × 1200 的 Gray8 图像、1216 字节源行跨度、拆分 USB 帧、逐字节 PGM、协议 RELEASE 和本地关闭。采集最多接受 1280 × 1280 像素及 1536 字节源行跨度，两条 USB 通道采用分开的原生预算。封存根程序在本机生成并通过语法检查。本轮未操作 Pi 或扫描器，SANE 和 eSCL 的公开分辨率保持最高 600 dpi。

已审查的配置包名称确定后即可预置采集包。准备步骤只选定这份配置回执的位置，核对计划并运行模型。采集仍要求同一次开机、同一 USB 节点、同一个原生库和成功配置实际写出的 root 回执。

```sh
python3 -m tools.scan_pi_capture_prepare \
  --native-build <fresh-build> --profile gray-1200-roi-capture-v1 \
  --mode Gray8 --dpi 1200 --roi 100 100 200 200 \
  --qualified-by <reviewed-config-package-name>
```

执行配置后，核对 `scan-config-window-finished`、服务恢复、SET 应答、RELEASE 及返回的 `qualified_by`。其值应与预置采集包引用的配置包一致。此时可用当前已确认的非敏感原稿或空玻璃台状态执行采集。

```sh
python3 -m tools.scan_pi_capture_execute \
  --prepared <reviewed-capture-preparation-dir> --source-kind non-sensitive
```

## lab32 启动后取消与下一作业

在 Pi 上通过已安装的独立采集命令发起 150 dpi A4 灰度扫描。验证程序持有实际采集子进程的 pidfd，观察 START 意图后向该进程发送一次 SIGTERM。原始 USB 帧给出 START 应答，设备收到 CANCEL3 后回 ABORT4，再确认 RELEASE1。父进程实测退出码为 130，协议所有权和共享 USB 占用归零。保留 1,004,400 个部分像素供核验，完整 PGM 未生成。[实体取消回执](../../../toolchain/windows-driver-lab/pi-scan-active-cancel.G8H8Dh/pi-cancel.txt) · [信号及复核](../../../toolchain/windows-driver-lab/pi-scan-active-cancel.G8H8Dh/pi-reverify.txt)

后续使用同一张测试页，通过已安装的 AirSane 服务发起新的 150 dpi 灰度选区。设备确认区域为 `[100,100,300,300]` 百分之一英寸。源行跨度为 304 字节，每行有效宽度为 296 像素。30 个 USB 图像帧重组后的 296 × 300 像素逐字节匹配 PGM 和 eSCL PNG。两次窗口均恢复原打印服务，队列为空，零新增打印页。[取消后实扫](../../../toolchain/windows-driver-lab/pi-scan-active-cancel.G8H8Dh/recovery.tb8jKh/pi-scan.txt) · [后续 eSCL 取消验收](../linux-airsane-service/REPORT.md)

维护回执核验器现在要求已接纳的取消事件及与实际命令相符的终止帧。发出 CANCEL3 的活动作业必须在 RELEASE 确认前收到 ACK3 或 ABORT4。START 应答尚未到达时则可依据先到的 ABORT 或作业结束帧确认。219 项相关回归通过，原始取消回执也通过新校验器。[回执校验器](../../../tools/scan_capture_verify.py) · [Pi 复核](../../../toolchain/windows-driver-lab/pi-scan-active-cancel.G8H8Dh/pi-reverify.txt)

## 启动前配置验证

2026-11-26。**完整驱动未完成。** 本轮在 Pi/M1136 上完成一次独立 GET→LOCK→SET→RELEASE，补上此前真实通道仅验证 GET 的缺口。配置为 150dpi Gray8、请求区域 0/0/100/100（百分之一英寸）；SET 后调用既有启动前取消路径，未发送 START、未获取图像。

## 新增可运行入口

[scanner_configure.py](../../../driver_reimplementation/scanner_configure.py)包装既有单页 runner，复用状态机、原生 libusb 适配和私有日志。外层只允许已核对的 GET，或 LOCK/SET头/100字节设置/RELEASE 四个 OUT 分段。任一字节/顺序不符即在原生调用前拒绝；短写或异常不推进，不重试。SET 的全部字节返回后，请求既有 session 取消；收到 SET ACK 后直接生成 RELEASE，START 不被提交。

[普通进程 CLI](../../../tools/scan_configure_once.py)有无设备操作的 plan 模式，执行要求现有维护窗口和匹配设备。正常配置流程的 child wait 为 **130**，表示代码明确返回的启动前取消状态；它不是图像完成，也不是把未知退出当成功。[独立核验](../../../tools/scan_configure_verify.py)复用既有原生计数/帧/资源关闭核验，并额外要求命令与回复严格为 0/7/1，没有 START 或图像文件。

[准备入口](../../../tools/scan_pi_configure_prepare.py)、[包核对](../../../tools/scan_configure_package.py)、[封存维护源码](../../../tools/scan_configure_root.py)及[执行入口](../../../tools/scan_pi_configure_execute.py)构成单独的配置包。原有完整图像捕获入口和已准备包没有被替换；真实原稿状态仍待明确。

## 真实 Pi 结果

[只读预检](preflight/20261126-181035-9ffe79/ssh.stdout)确认固定物理端口、03f0:042a、序列号、地址 1/4 和描述符摘要一致；状态接口报告打印无非终态作业、扫描 Idle。随后执行时再次检查空闲状态，暂停原活跃单元并检查设备持有者。这里没有把一次状态观察扩大为持续空闲证明。

[执行结果](execution/20261126-182039-5f9d65/root-result.json)、[SSH 收据](execution/20261126-182039-5f9d65/ssh-result.json)、[独立评估](execution/20261126-182039-5f9d65/assessment.json)记录：child wait130，root/SSH wait0；14 次原生调用均正常返回。两个自有 USB context 都正常释放接口、关闭 handle、退出 context。四个原 active 单元恢复 active/running。

| 本方命令 | OUT 字节 | IN 字节 | 观察结果 |
|---|---:|---:|---|
| GET6 | 32 | 132 | 32字节头+100字节设置，与已核对模板一致 |
| LOCK0 | 32 | 32 | status0、空 payload 的 ACK |
| SET7 | 32+100 | 32 | status0、空 payload 的 ACK |
| RELEASE1 | 32 | 32 | status0、空 payload 的 ACK |
| 合计 | 228 | 228 | 无 START2 或设备 CANCEL3 |

[原始控制记录](execution/20261126-182039-5f9d65/received/output/events.jsonl)与[维护日志](execution/20261126-182039-5f9d65/received/root/events.jsonl)均保留。[评估脚本](assess.py)将原生 IN 字节与保存的帧逐一比对，将实际 OUT 返回计数与计划分段比对，再检查原资源 ACK 和本地 close；这是原生 API 与协议证据，未声称做了全 USB 总线抓包。

维护日志有19项事件。实际显式停止命令为 cups.socket 和 airsaned.service 两次：CUPS 依赖关系使其余相关单元也转为 inactive；恢复有四次 start 调用。不能把“四个单元都已暂停”误写成“四条 stop 命令”。前后原 active 集一致，配置和触发关系保持。

相对真实 GET 模板，仅五个 DWORD 改变：offset12 的 DPI600→150、offset60 的 layout2→6、offset72 的 bottom1100→100、offset76 的 right850→100、offset96 的 color flag1→0。其余字保留。设置请求 SHA256 `8067d60082846cfa1a22f38b447e4221a390d641085ece65ca73d20f0fda57af`。ACK 证明这次设置命令获设备接受，不证明图像尺寸、物理 ROI、色彩或缩放。

[只读取证收据](collection/20261126-182314-5884c3/ssh-result.json)为 wait0；只取回已核验的控制事务文件、root 日志和本项目库，没有重新打开 USB 或更改服务。20项事务文件均为控制/设置数据，没有原稿图像。没有设置读回或持久配置回滚证明；四服务恢复与设备作业参数的持久性是不同验收项。本方子进程未发送 defaults/reset，也没有固件、安装或打印动作。

## 验证与源码包

[本机检查](validation-20261126-182020/result.json)普通/优化模式各323项通过，包含新配置模式、既有设置/帧/状态机/通道/桥接/捕获和结果核验。[Pi 准备结果](preparation/20261126-181836-b1f24f/ssh.stdout)为36项无跳过合成检查通过及真实 CLI plan 通过；该准备阶段没有加载原生库、root、服务或 USB 操作。首次本地测试的非零状态 fixture 参数写法已修正后重测；首次评估对 stop/start 调用数量的假设则以实际日志纠正，没有重跑设备事务。

[libscan_usb_linux.so](execution/20261126-182039-5f9d65/received/libscan_usb_linux.so)为此前独立 C 实现的同一 ARM32 库，12,476字节，SHA256 `ddb4771ddb1c60ce52b22300eb3a47d5b35d5cca92a9b9a02324596cc353b1d3`。本轮没有更改它或 Windows 原生代码，也未加载 HP 插件/HPMUD。同步 timeout 仍非硬进程截止。

[m1136-scan-config-partial.zip](m1136-scan-config-partial.zip) 为 169,634 字节，SHA256 `2f45a229dcb7f871663c56518bbb38439da9d21dff8a6d077030042151ea985e`；59项文件，其中51项位于source/（49项源码输入，另附BUILD/GPL）。包含对应源码、测试依赖、GPL全文和本方ARM库；不含原厂二进制。[构建与执行边界](BUILD.md)说明固定设备、维护窗口、无START模式和未验收范围。

[仅包内源码的Pi复建](source-only-pi/20261126-182808-f84286/ssh.stdout)已通过：全新普通用户目录从ZIP解出source，使用GCC重建12,476字节库，与实机所用库逐字节一致；36项合成检查再通过。该复建没有root、实际库加载、USB或服务修改。[最终核验](final-check.json)还检查94项前序输入、源码包和当前源摘要、全部收据以及报告链接。

本轮只关闭 S02/S04 中这一个配置/锁定/释放的真实链路子门槛。START、图像/行重组、启动后 CANCEL/ABORT、断连/闲置恢复、更多参数与实际像素仍未验收。未知传输/释放状态不会获得恢复分类；当前入口不是通用失败恢复器。Windows TWAIN/WIA/spooler/安装、其余 SDK/UI 与全包变体继续开放，完整驱动目标不缩减。

## 1200 dpi 实机资格与采集

Pi 以 `20261130-200307-a08107` 执行 1200 dpi Gray8 小选区配置。设备确认完整 SET；入口在 START 前结束并确认协议 RELEASE，完成资格回执，原 CUPS 活跃集已自动恢复。[配置结果](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/builder/analysis/reimplementation/scan-config/execution/20261130-201817-a25877/ssh.stdout)

`20261130-200406-9576e4` 绑定该资格回执、同一开机、USB 连接和同一 SET。设备实际返回 1200 × 1200 图像，独立核验全部 437 项文件，包括原始图像数据、PGM、协议释放和原生关闭。采集入口退出 0，原 CUPS 活跃集自动恢复。独立量测实体选区的物理长度仍待进行。[采集及恢复](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/builder/analysis/reimplementation/scan-usb/capture-execution/20261130-201959-a4a0be/ssh.stdout)
