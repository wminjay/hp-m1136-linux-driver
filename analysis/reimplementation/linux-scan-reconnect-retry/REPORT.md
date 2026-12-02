# Pi 扫描异常重连的恢复重试

## 扫描超时后的恢复探测

首次 1200 dpi RGB8 实扫在 START 后读取超时，设备 RELEASE 未确认。Pi 仅重新连接 USB 端口后，同一打印机由地址 4 枚举为 5，设置 GET 仍未通过。恢复入口现对所有仍持有 `scan` 标记的活动扫描故障，在同一文件锁下先确认重连，再验证完整 GET 和本机接口关闭。等待中的打印扫描服务仍暂停。只读预检和完成回执复核无需发送 GET。35 项本地恢复回归通过，覆盖超时后重新枚举但 GET 失败时保留标记和恢复前服务状态。[彩扫实机记录](../scan-config/RGB-1200.md#1200-dpi-rgb8-首次实体采集) · [恢复入口](../../../tools/scan_recover_reconnect.py)

## 整机断电后的恢复与 75／600 dpi 实扫

基线为 `5c504cf`。打印机整机重新上电后，Pi 内核记录同一端口的地址 6 断开、地址 7 枚举，设备标识和描述符一致。旧枚举已从 journal 轮转，内核缓冲区仍保留。现场恢复在原占用锁内验证 GET 和接口关闭，清除 5 字节占用并恢复 CUPS。先前排队的两页作业在 Mac 和 Pi 均报告完成，使用的是现有打印队列。

恢复入口现在按内核源单调时间及完整消息核对 journal 与内核缓冲区的重叠记录。缓冲区只提供较早的 USB 身份上下文，重连时间仍由当前启动周期的 journal 验证。本地 64 项相关回归通过。Pi 只读复核补回 20 条 USB 记录并找到地址 7 的连接。已覆盖旧序列号不符、缺少近期断开、新断开已到达缓冲区、时间不符及事件早于故障的拒绝情形。[恢复入口](../../../tools/scan_recover_reconnect.py) · [回归测试](../../../tools/test_scan_recover_reconnect.py)

使用已校验的 lab36／lineart6 候选在同一张非敏感原稿上做两次本地 eSCL 实扫。两次均完成协议 RELEASE、USB 接口关闭及请求清理，PNG 解码像素与 USB 原始帧逐字节一致。

| 模式 | 像素 | USB 图像帧 | 原始像素字节 | PNG SHA-256 |
| --- | ---: | ---: | ---: | --- |
| 75 dpi 整幅 Gray8 | 632 × 880 | 176 | 556160 | `1bac801e96a4a9000b857913c8277938eae7b53be151c4b9d17cb30f20c04e5a` |
| 600 dpi RGB8 选区 | 1200 × 1200 | 80 | 4320000 | `c783e9b6b9b92021aa455a8d344146067c17a9d9b436b811215f143e51d1647c` |

扫描窗口和外层恢复均退出 0。原有 lab33／lineart5 包已恢复且文件校验通过，原 CUPS 单元运行，队列空闲并接收作业，USB 占用文件为空。实扫窗口的独立 CUPS 队列查询曾报调度器尚未就绪，这次窗口的验收结果仅覆盖扫描。原图和源数据保留在 Pi 私有目录。[实扫和回滚记录](../../../toolchain/windows-driver-lab/pi-live-scan.07kWuV/run.log)

## 75 与 600 dpi 实扫的现场预检

已在 Pi 的私有 root 目录核对并暂存一次性恢复脚本、75 dpi 整幅灰度和 600 dpi 彩色选区脚本。两项实扫复用同一张测试页。Pi 上的候选 lab36 和 lineart6 软件包摘要均匹配。最新只读预检仍看到故障时的地址 6，原扫描占用仍为 inode 263793、5 字节。现场预检拒绝恢复，待打印机整机断电并接回，核对新地址与设置回复后继续。[原生预检](../../../toolchain/windows-driver-lab/pi-escl-live-dpi.vkv9vv_x/pi-acceptance-latest.txt) · [候选摘要](../../../toolchain/windows-driver-lab/pi-escl-live-dpi.vkv9vv_x/pi-acceptance-preflight.txt)

## 设置探测的错误阶段与超时

重连后的设置探测现在区分初始化、USB 接口占用、GET 写入、回读、回复校验、接口释放及结束时的设备身份复核。父进程只采用约定的错误阶段，扫描设置和 USB 回复字节保留在探测进程内。探测超过 45 秒由父进程终止。失败、超时和接口释放未确认都保留原扫描占用。[探测入口](../../../tools/scan_reconnect_probe.py) · [恢复入口](../../../tools/scan_recover_reconnect.py)

Mac 通过 192 项相关回归，Pi ARMv6 上用 lab37 对应源码通过 33 项恢复测试。模型覆盖读失败后正常关闭、关闭失败优先报告、短写后停止、未确认写入时跳过关闭、父进程超时和意外子进程输出。[回归测试](../../../tools/test_scan_recover_reconnect.py)

lab37 已在 Pi 原生构建并解包，armhf 软件包 SHA-256 为 `11c2e0b054192f10ea526ed248d54702caa77a56192c7206a5e9b2918823aa84`。用关闭的文件描述符调用新探测入口，返回退出码 2 和 `setup` 阶段，未触碰 USB。Pi 仍安装 lab33，打印机仍使用故障后的 USB 地址 6，占用文件仍为 inode 263793、5 字节。真实 USB 重连、设置回读及后续扫描待验收。[构建和解包回执](../../../toolchain/windows-driver-lab/pi-scan-probe-diagnostics.H4JJau/pi-build.txt) · [对应源码](../../../toolchain/windows-driver-lab/pi-scan-probe-diagnostics.H4JJau/m1136-independent_0.1.0~lab37_source.tar.gz)

## 设置 GET 与扫描占用分开记录

基线为 `ddd0316`。采集入口先持久化 `scan-query`，执行读取设置。完成设置响应和本地接口关闭后，入口在访问扫描通道前持久化 `scan`。刻意在设置阶段取消仍按原逻辑清除占用。进程若在任何转换点退出，无法核对的占用会继续拦截服务。[采集入口](../../../tools/scan_capture_once.py) · [共享占用](../../../driver_reimplementation/usb_lease.py)

`m1136-usb-recover --check-scan-query` 核对标记、同一打印机在事件之后的断开与接回，以及无运行中的打印扫描服务。恢复模式 `--restore-scan-query` 在原文件锁内重新读取一次设备设置，响应完整且关闭成功后再复查连接并清除标记。之后由操作者选择启动原服务或独立服务。活动扫描保留既有的根进程回执要求。[恢复工具](../../../tools/scan_recover_reconnect.py)

Mac 的 129 项回归和 Pi ARMv6 的 31 项恢复测试通过。lab35 已在 Pi 构建并暂存，软件包 SHA-256 为 `74eb89ef705b664e8a6feb2029c2e00796e4a67e923e5054f3350961ecf33a6b`。实际运行候选包的两个新入口时，均拒绝将现有 lab33 的 `scan` 占用认成 `scan-query`。原占用仍为 5 字节，当前系统仍运行 lab33。[构建回执](../../../toolchain/windows-driver-lab/pi-scan-query-recovery.hLgrJb/pi-build.txt) · [候选包核验](../../../toolchain/windows-driver-lab/pi-scan-query-recovery.hLgrJb/pi-package-check.txt)

现有 lab33 故障的原始记录已单独核对，完整 GET 之后只有本地关闭。一次性恢复预检将该记录绑定至当前占用和打印机身份。打印机仍在地址 6，当前 Pi 内核没有新的断开和接回。整机断电后的设置响应、解除占用和新扫描仍待实机验证。[现场记录摘要](../../../toolchain/windows-driver-lab/pi-scan-query-recovery.hLgrJb/pi-pending-query-evidence.txt) · [一次性预检](../../../toolchain/windows-driver-lab/pi-scan-query-recovery.hLgrJb/pi-legacy-query-check.txt)

## 采集中 USB 断开与重新枚举

基线为 `fe38356`。第一次维护预检在接触设备前退出，因为它要求旧 AirSane 运行。扫描入口现在对已经停止、没有主进程的旧 AirSane 核对前后状态，并继续检查 CUPS 无待处理作业和 USB 无其他占用。打印入口仍要求旧 AirSane 正常运行。Pi 上的 41 项封装采集模型通过。[预检回执](../scan-usb/capture-execution/20261129-191448-b52789/ssh.stdout) · [采集准备回执](../scan-usb/capture-entry-prep/20261129-191708-d9a37d/ssh.stdout)

Pi 复用一张非敏感测试页。150 dpi 灰度采集发出 START 后，通过 Linux 的单端口控制断开打印机所在的 USB 端口。Pi 网卡持续连接。采集退出码为 2，libusb 返回 `-4`，设备 RELEASE 未确认，扫描占用保留为 5 字节。打印机缺席时，恢复检查拒绝操作。采集终止后恢复端口，同一序列号和描述符的打印机从 USB 地址 5 重新枚举为 6。用纸 0 张。[端口与采集记录](../../../toolchain/windows-driver-lab/pi-usb-detach.yTZyuA/detach.txt) · [根进程回执](../scan-usb/capture-execution/20261129-191939-c071eb/ssh.stdout) · [Linux 单端口控制实现](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/usb/core/port.c#L93-L153)

安装中的 lab33 拒绝此回执，因为断开早于终止记录。暂存版使用核对过的设备消失错误及单调时钟边界认可了采集期间的断开，并再次核对终止后的重新枚举。它清除了旧占用，启动独立 CUPS 和 AirSane，两次恢复核对结果一致。随后一项新 eSCL 作业返回 HTTP 503。USB 设置 GET 完整写入 32 字节，读取时返回 libusb I/O 错误，没有发出 LOCK、SET 或 START 命令。清理关闭了本地接口，并保留新占用。Pi 六个打印、扫描单元现均停止，USB 端口已启用，安装版本仍是 lab33 和 lineart5。[恢复和新作业记录](../../../toolchain/windows-driver-lab/pi-usb-detach.yTZyuA/restore-and-scan.txt) · [新作业原生回执](../../../toolchain/windows-driver-lab/pi-usb-detach.yTZyuA/new-scan-result.txt) · [最终状态](../../../toolchain/windows-driver-lab/pi-usb-detach.yTZyuA/pi-safe-final.txt)

候选恢复工具在认可活动采集断开后，继续持有原扫描占用，由普通扫描账户执行一次设置 GET。只有收到完整响应且本地接口确认关闭，才允许清除占用。只读恢复检查仍不触碰 USB。Mac 的 36 项相关测试覆盖探测失败时保留占用、拒绝意外尾部以及拒绝不明的本地关闭。打印机整机断电后的恢复和后续完整扫描仍待验收。[恢复实现](../../../tools/scan_recover_reconnect.py) · [设置 GET 探测](../../../tools/scan_reconnect_probe.py) · [回归测试](../../../tools/test_scan_recover_reconnect.py)

ARMv6 构建生成 lab34 候选包，SHA-256 为 `aed0c7526b469f548955777327fd3583edd8276ea02985275aed7862a381d4ed`。与现装 lab33 比较，包内变动限于恢复工具和两份探测文件。Pi 上以扫描服务账户运行候选包中的探测，实际取得并释放 USB 接口。设置读取未完成，退出码为 2，占用的 inode、修改时间和长度均未变化。候选包留在暂存目录，等待打印机整机断电后的验收。[Pi 探测记录](../../../toolchain/windows-driver-lab/pi-usb-detach.yTZyuA/candidate/pi-probe.txt) · [构建回执](../../../toolchain/windows-driver-lab/pi-usb-detach.yTZyuA/candidate/pi-build.txt) · [对应源码](../../../toolchain/windows-driver-lab/pi-usb-detach.yTZyuA/candidate/m1136-independent_0.1.0~lab34_source.tar.gz)

## 跨 Pi 主机重启核对打印机重连

新扫描窗口在进程启动回执中记录内核启动 ID。旧回执兼容，根据主机的已记录启动时间选择核验路径。同一启动周期继续核对故障地址的断开和最新连接。Pi 重启后，恢复程序要求当前内核日志先记录匹配 VID、PID 和序列号的打印机，再记录该设备断开及同一打印机的最新连接。现场 sysfs 仍验证序列号、端口、地址及描述符。[恢复工具](../../../tools/scan_recover_reconnect.py) · [Linux USB 通知实现](https://github.com/torvalds/linux/blob/master/drivers/usb/core/hub.c)

Mac 通过 45 项扫描、恢复、打印和网络回归，Pi 通过 17 项恢复模型。测试覆盖只有开机枚举、同址复用、不同序列号、无后续序列号以及故障前的断开。[Pi 测试](../../../toolchain/windows-driver-lab/pi-reboot-recovery.ARv5U3/pi-tests.txt)

lab26 在真实 Pi 重启后到达 `multi-user.target`。打印机由 USB 地址 6 重新枚举为 4，内核记录匹配当前设备身份。四个旧单元受启动依赖拦截，独立 CUPS 和 AirSane 保持停用，原扫描占用和两份原始回执的摘要一致。真实预检拒绝了仅有开机枚举的序列，未创建重连恢复回执。用纸 0 张，打印机独立断开并接回的验收仍待进行。[重启后系统回执](../../../toolchain/windows-driver-lab/pi-reboot-recovery.ARv5U3/pi-after.txt) · [设备身份记录](../../../toolchain/windows-driver-lab/pi-reboot-recovery.ARv5U3/pi-device-identity.txt)

## 开机期间保留未确认的 USB 占用

Pi 的四个旧 CUPS、AirSane 单元仍设置为开机启用。lab26 为 `cups.service`、`cups.socket`、`cups.path` 和 `airsaned.service` 加入同一项有序 systemd 依赖。启动这些单元前，单次检查复用独立驱动的 USB 占用文件验证。文件中仍有未确认事务、文件正在被占用或无法核对时，启动依赖返回失败。检查成功后退出，下一次启动会重新验证。包安装或移除时重载单元定义，既有启用设置不变。[启动检查](../../../tools/m1136_legacy_guard.py) · [systemd 依赖规则](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html)

Pi 用实际 systemd 派发隔离服务、套接字和路径单元。写入合成 `scan` 时三种单元均被拒绝，锁住空文件时套接字也被拒绝，清空合成标记并释放文件锁后同一批单元通过。Mac 通过 39 项恢复、网络、打印和扫描回归。[Pi 隔离日志](../../../toolchain/windows-driver-lab/pi-legacy-boot-guard.gjFfuT/pi-isolated.txt)

首次部署在四个旧单元被成功拦截后自动回滚。systemd 重载改变了两个 CUPS 触发器的显示顺序，触发集合一致。部署快照和重连恢复已按触发器成员比较，并继续拒绝实际成员变化。[首轮安装回执](../../../toolchain/windows-driver-lab/pi-legacy-boot-guard.gjFfuT/pi-first-install.txt) · [恢复测试](../../../toolchain/windows-driver-lab/pi-legacy-boot-guard.gjFfuT/pi-recovery-test.txt)

Pi 已安装 lab26。实际启动请求因原 `scan` 占用被 systemd 拒绝，四个旧单元保持停用。依赖、设备身份、占用文件、队列数据及配置均核对一致。Pi 的 15 项恢复模型通过。完整重启、实体重连以及后续打印和扫描仍待验证，用纸 0 张。[系统安装及启动检查](../../../toolchain/windows-driver-lab/pi-legacy-boot-guard.gjFfuT/pi-install.txt) · [对应源码](../../../toolchain/windows-driver-lab/pi-legacy-boot-guard.gjFfuT/m1136-independent_0.1.0~lab26_source.tar.gz)

## 重连后直接启用独立服务

恢复工具新增 `--check-independent` 和 `--restore-independent`。核对原实扫回执和新连接后，验证包内的独立 systemd 单元、扫描模板及其摘要，并检查独立 CUPS spool 中没有作业数据文件。已取消作业的历史可保留。恢复时保留设备文件锁直到两个独立服务的启动核对结束，旧 CUPS 和 AirSane 继续暂停，原配置保持原样。恢复意图记录独立服务目标。若第一次启动只有部分成功，停止本次启动的单元，保留意图以便同一连接重试。原有 `--restore` 仍可用于选择恢复旧服务的窗口。[恢复工具](../../../tools/scan_recover_reconnect.py)

Mac 通过 37 项扫描恢复和打印相关回归。Pi ARMv6 通过 14 项恢复模型，覆盖启动期间的设备锁、部分启动清理、拒绝带作业数据的 spool 以及目标一致性。Pi 上实查已安装的 lab22 单元、模板和 spool 均通过只读检查。用原实扫收据进行完整预检时，工具仍拒绝故障时的地址 6。生产服务、队列和扫描占用的快照一致，本轮用纸 0 张。[Pi 验收](../../../toolchain/windows-driver-lab/pi-independent-recovery.6be10L/pi-test.txt)

在同一台 Pi 上进一步用模拟重连、私有扫描回执和占用文件演练恢复。实际 systemd 启动了已安装的 lab22 CUPS 和 AirSane 独立单元，两者均达到 `active`。启动期间另一个独立打开的句柄无法取得私有占用文件锁，恢复完成回执通过重复校验。通过实际 Unix 套接字查询到 `M1136Independent` 队列无待处理作业，eSCL 能力接口返回 M1136 型号。演练后六个单元均恢复停用状态，原扫描占用、实扫恢复回执、配置和 spool 文件的快照一致。USB 仍为地址 6，本轮用纸 0 张。[Pi 服务启动记录](../../../toolchain/windows-driver-lab/pi-native-independent-recovery.cIvdKB/pi-test.txt)

恢复现在核对固定 USB 端口的最后一次连接事件。后续断开会使较早的连接失效。新收据同时记录系统启动 ID 和该次连接的单调时钟时间，设备地址被复用时也能识别另一条连接。清除扫描占用前重新核对设备和连接事件。已有旧格式收据仍可读取。[恢复实现](../../../tools/scan_recover_reconnect.py)

Mac 通过 14 项扫描窗口与重连测试，Pi ARMv6 通过 10 项重连模型。Pi 上的只读实测用原故障收据核对连接，再次拒绝故障时的 USB 地址 6。`scan` 占用保持原样。实体重连后的恢复、打印与扫描仍待验收，本轮用纸 0 张。[Pi 回归和实机预检](../../../toolchain/windows-driver-lab/pi-reconnect-continuity.z5OBLu/pi-regression.txt)

基线为 `d1c4b13`。恢复工具以原扫描窗口目录上的文件锁串行化同一轮恢复。清除设备占用前写入恢复意图，在服务启动前释放设备锁。收据先写入完整私有文件并同步，再排他发布目标文件名并同步目录，避免留下已发布但内容未写全的收据。[原重连恢复](../linux-scan-reconnect/REPORT.md)

如果服务已恢复并发布完成收据，重复执行会核对设备、占用文件、服务状态和收据，再返回已恢复。服务启动中断时可以重试，只启动此前应运行、当前仍停止的服务。检测到新的占用时拒绝沿用原完成收据，不清理新占用。[恢复实现](../../../tools/scan_recover_reconnect.py)

Mac 通过九项重连及扫描窗口测试。Pi ARMv6 上的 Python 3.11 通过五项新回归，覆盖完成后重试、处于新扫描时重试、中途启动失败、竞争同一窗口和收据的排他发布。对实际根收据进行只读检查时，打印机依然使用故障前地址 6，恢复因此未运行，仍待实体重连验证。[回归测试](../../../tools/test_scan_recover_reconnect.py)

## 活动扫描恢复的设置请求重试

活动扫描恢复在发送 GET6 前写入该次 USB 连接的私有尝试记录。记录绑定开机 ID、连接事件单调时间、USB 地址、原扫描回执及租约 inode。同一连接的结果未确认时，重试保留扫描占用并等待下一次连接。GET6 应答和本地关闭已确认、且服务状态核对一致时，写入结算记录。若进程随后在发布恢复意图前退出，再执行可读取结算记录继续恢复原服务。USB 地址复用时以连接事件区分。

Pi ARMv6 在无 USB 的隔离单元运行 67 项恢复测试。测试覆盖失败后重复执行、同一地址的新连接、GET6 完成后发布恢复意图失败，以及探测期间打印服务变为活动。软件回归在模型上完成，实体重连恢复仍待验证。[Pi 回归](../../../toolchain/windows-driver-lab/pi-scan-recovery-probe-once.ZMKYlT/pi-tests.txt) · [恢复实现](../../../tools/scan_recover_reconnect.py)

### 探测回执绑定到原扫描租约

活动扫描恢复仅在持锁文件仍与现场租约路径指向同一 inode、原修改时间和状态变更时间未变、内容仍为 `scan` 时结算。尝试和结算回执记录这两个时间；在探测后、写入恢复意图前后重新检查。若外部动作替换租约、改成另一类占用或原 inode 上重写同一标记，保留现有内容，不启动服务，也不把旧 GET6 结算用于被重写的租约。这是对协作文件锁的补充，不应在恢复时并行手工操作锁文件。

未清除占用的旧格式结算没有对应的租约时间，不能再作为清除依据。不要删除历史回执或重放同一连接上的不明探测。正常未改写的租约仍可使用同次已结算结果续接；已完成的恢复回执维持原有读取规则。

三种用例均复现 lab76 基线未拒绝：探测期间替换文件、探测期间改成 `print`，以及写恢复意图时同 inode 重写 `scan`。修订在本地通过 73 项回归，在 Pi ARMv6 无 USB 隔离单元通过 70 项。修订已进入 lab77，解包的实际恢复脚本在 Pi 隔离单元重新通过这 70 项测试。仍未执行实体恢复。[lab77 包内回归](../../../toolchain/windows-driver-lab/local-lab77-lease-generation/pi-model.log)。[基线](../../../toolchain/windows-driver-lab/local-scan-lease-generation/lab76-baseline.txt) · [Pi 回归](../../../toolchain/windows-driver-lab/local-scan-lease-generation/pi-tests.txt)

### 两次落盘后重新核对连接和服务

lab78 中，GET6 尝试记录落盘后到发请求前、恢复意图落盘后到清除租约前，没有重新核对完整的连接与服务状态。新源码在写完尝试记录后、确认 GET6 返回并关闭后、准备写恢复意图时以及写完意图后，重新核对 USB 地址、内核连接事件、暂停服务及原 `scan` 租约。任一不匹配时中止，不清租约、不拉起服务。连接身份包括启动 ID 和内核连接事件时刻，单凭同一 USB 地址不算同一次连接。

基线上的四个失败用例覆盖写尝试记录时同地址重连、探测过程中同地址重连、写恢复意图时同地址重连、写恢复意图时出现服务启动任务。修复后，写尝试记录时发现换连接则不发 GET6；已发请求但连接变化时不写结算。若意图已经写出则保留，之后仍按证据匹配规则处置，不删除或覆盖意图来绕过检查。服务任务撤销且所有证据仍匹配时，可用既有结算继续，不重发 GET6。这些检查不使外部设备或 systemd 操作原子化。

本机和 Pi ARMv6 隔离单元各通过 63 项恢复及采集窗口回归。修订已打进 lab79，Pi 再次用包内恢复程序通过 63 项无 USB 回归；lab79 以实体故障回执做只读复查仍没有新的重连，也没有发送任何 USB 请求。[包验收](../linux-deb/REPORT.md#lab79-的扫描恢复落盘检查) · [lab79 只读复查](../../../toolchain/windows-driver-lab/local-lab79-recovery-publication/pi-readonly-check.txt)。[基线](../../../toolchain/windows-driver-lab/local-scan-recovery-publication/lab78-baseline.txt) · [Pi 回归](../../../toolchain/windows-driver-lab/local-scan-recovery-publication/pi-tests.txt) · [只读检查](../../../toolchain/windows-driver-lab/local-scan-recovery-publication/pi-lab78-readonly.txt)

### 只读预检与实体恢复使用同一暂停条件

lab79 只读预检可能在旧服务有待处理任务、独立服务仍活动，或未取得独立服务清单时返回通过；这些状态实际恢复会拒绝。并且 `fuser` 检查期间换连接、改写租约或出现服务任务时，只读结果仍可能反映检查前的状态。

新源码在两种模式下都要求六个服务齐全、均暂停且无 systemd 任务，并在 USB 持有者和独立配置检查完成后再次核对服务、连接及原租约。只读模式不启动探测器、不写恢复记录；通过仍不等于设备设置可读，也不代表之后的状态不会变。现场不需要用手工清占用来排除错误。

四项新模型覆盖初始服务不满足、检查持有者期间同地址重连、写入其他租约标记、出现服务任务。lab79 基线复现七处断言失败；修订后本机和 Pi ARMv6 各通过 67 项回归。修订已纳入 lab80，Pi 使用解包的实际恢复程序再次通过 67 项无 USB 回归。旧 lab79 归档和生产均未变。[包验收](../linux-deb/REPORT.md#lab80-的扫描恢复预检)。[基线](../../../toolchain/windows-driver-lab/local-scan-readiness-parity/lab79-baseline.txt) · [Pi 回归](../../../toolchain/windows-driver-lab/local-scan-readiness-parity/pi-tests.txt)

### 尝试记录之前核对探测运行环境

生产 lab33 未安装新版探测器。原流程若拿新版恢复脚本直接尝试，可在子进程尚未启动时就消耗该次连接的尝试记录。现在活动扫描恢复先核对探测器和配套原生库是 root 所有、不可由组或其他账户写入的常规文件，并检查探测器的执行和读取位、库的读取位。缺文件或元数据不符时，保留原租约、不启动探测器、不写尝试记录，也不启动服务；补齐环境后同一已核验连接可尝试一次。已有尝试仍禁止重复，已有结算可按既有规则续接。配置查询恢复的 `scan-query` 也在启动探测前检查运行环境。只读恢复模式不要求安装探测器。本检查不代替子进程的库摘要、设备身份、GET6 和释放检查。

本地 67 项扫描、切换及打印恢复测试通过；Pi ARMv6 的隔离单元通过 57 项扫描恢复及切换测试。另在不暴露 USB 的实际单元中，原 lab33 文件树被拒绝，只读映射配套 lab75 运行目录后通过元数据检查。此修订进入 lab76（lab75 封存包不变），在 Pi 隔离单元用实际包重放缺失目录和匹配目录两种情况，均符合预期。未进行实体恢复。[lab76 包内对照](../../../toolchain/windows-driver-lab/local-lab76-recovery-guard/pi-guard.log)。[Pi 模型](../../../toolchain/windows-driver-lab/local-scan-recovery-runtime-guard/pi-tests.txt) · [运行目录对照](../../../toolchain/windows-driver-lab/local-scan-recovery-runtime-guard/pi-runtime-control.txt)
