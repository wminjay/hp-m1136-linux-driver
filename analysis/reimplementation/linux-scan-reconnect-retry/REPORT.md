# Pi 扫描异常重连的恢复重试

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
