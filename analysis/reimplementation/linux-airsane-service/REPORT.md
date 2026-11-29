# Pi 独立 AirSane 服务协调

## 系统安装件与实际未确认占用

Pi 系统安装的 lab18 独立 CUPS 和 AirSane 同时运行在本地 Unix socket。保留首次实扫失败留下的实际 `scan` 占用，并在试验期间持有原扫描窗口恢复锁。对隔离打印队列的单页 A4 PDF 暂挂后恢复一次，独立后端报告上次 USB 操作尚待核对并返回 HOLD，CUPS 将同一作业无限期暂挂。在该作业保持暂挂时，本地 eSCL 提交灰度扫描请求返回 201，取图返回 HTTP 503、响应体为零字节。没有创建扫描采集目录或新的打印传输记录。[系统服务验收](../../../toolchain/windows-driver-lab/pi-lab18-live-lease.C4PobU/pi-smoke-v2.txt)

首轮脚本选择了 Pi journalctl 拒绝的时间格式。核对该轮打印已被 HOLD，清理后用接受的时间格式复验。复验中取消了打印与 eSCL 作业，停止两项独立服务，核对原服务状态、监听、队列配置、扫描占用和打印记录均一致。Mac 通过 33 项打印、扫描、重连和网络回归。设备仍使用故障时的 USB 地址 6，本轮用纸 0 张，真实重连与作业仍待验收。[首轮记录](../../../toolchain/windows-driver-lab/pi-lab18-live-lease.C4PobU/pi-smoke.txt)

基线为 `de59ab9`。lab12 提供单独的 `m1136-airsaned.service` 和仅加载 `m1136` 的私有 SANE 配置。独立服务由 `saned` 运行，附加 `lp` 组用于现有共享 USB 锁，图像存放在该服务独占的状态目录。包内服务入口绑定私有 Unix socket。旧 AirSane 和三个旧 CUPS 单元与独立服务有冲突及顺序关系，从而协调这些服务的切换。采集程序取得同一个 USB 锁后，再核对旧服务都已停止及当前 USB 身份。独立服务本身不在暂停集合内。[服务文件](../../../driver_reimplementation/systemd/m1136-airsaned.service) · [采集进程](../../../tools/scan_sane_worker.py) · [systemd 单元语义](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit)

新扫描入口检查固定 Pi、普通服务账号及专用 systemd cgroup。脱离专用服务的 `saned` 会被拒绝，原 uid 1000 的维护扫描入口仍按既有协调路径执行。设备忙、未确认的旧操作及活跃的旧服务阻止进入采集。每次捕获使用单独的叶目录，启动前的拒绝不会留下空目录。

Mac 通过 80 项相关回归，Pi ARMv6 通过 42 项。Pi 的 `systemd-analyze verify` 接受了包内服务文件。实际 systemd 临时进程以 `saned` 进入相同名称的 cgroup，验证专用账号和旧服务空闲。使用有效模板与模拟未确认扫描时，包内采集进程返回 BUSY，保留模拟占用且未创建采集目录。在进程持有另一份私有扫描锁时，以 `lp` 调用包内 CUPS 后端提交已核对的单页字节流，后端返回 HOLD。两端均未触及原生 USB 库。第一次演练等待时间不足并退出，调整等待后完整通过。[Pi 联合验收](../../../toolchain/windows-driver-lab/linux-airsane-service.mAfiTl/pi-role-check-v2.txt)

同一临时 systemd 服务随后运行 AirSane，通过私有 Unix socket 提交 eSCL 灰度作业。实际 SANE 装载器调用包内采集进程，模拟未确认扫描使采集进程返回 3，AirSane 返回 HTTP 503 且响应体为空。私有占用仍为 `scan`，没有创建捕获目录。联合演练与 eSCL 演练分别核对了生产 USB 地址、包版本、服务启动标识及配置摘要。[eSCL 忙态验收](../../../toolchain/windows-driver-lab/linux-airsane-service.mAfiTl/pi-escl-busy.txt)

Pi 两次编译得到逐字节相同的 102,584 字节 ARMHF `0.1.0~lab12`，SHA-256 为 `2cf731844060c1897236890c007ab64bca70d23aa6718b096f96dcf61a43a5f1`。生产仍运行 lab9，USB 仍为故障前地址 6。本阶段没有切换生产服务、实际扫描或使用纸张。实体扫描、共享锁下的实际独立打印、Mac 发现及完整 Windows 验收继续开放。换回旧服务前仍需核对遗留的 USB 占用，旧 HPLIP 路径本身不使用独立锁。[安装包](../../../toolchain/windows-driver-lab/linux-airsane-service.mAfiTl/m1136-independent_0.1.0~lab12_armhf.deb) · [构建记录](../../../toolchain/windows-driver-lab/linux-airsane-service.mAfiTl/pi-build.txt)
