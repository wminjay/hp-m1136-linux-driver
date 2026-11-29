# Pi 独立驱动系统部署

## lab16 已安装服务冒烟验收

Pi 系统实际安装的 `m1136-cupsd.service` 和 `m1136-airsaned.service` 同时启动。已将原实扫核对过的模板和摘要安装到 `/etc/m1136-independent`，由 root 所有。CUPS 和 AirSane 使用各自的 Unix socket，LAN 文件尚未配置。eSCL 返回独立设备名、Gray8、RGB24、150/300 dpi 及 `Idle` 状态。没有发送扫描请求，也没有出现采集目录。[服务测试记录](../../../toolchain/windows-driver-lab/pi-lab16-services.wqNpTo/pi-smoke.txt)

CUPS 的 `M1136Independent` 接收一份单页、单面 A4 PDF。原始 IPP 状态为 `pending-held`，暂挂期限为 `indefinite`。该作业随后取消，队列无待处理作业，匹配的 CUPS 日志无筛选器或后端启动记录。共享 USB 占用在整个测试期间处于锁定状态。两服务在测试后停止，原服务、监听、队列配置及扫描占用的快照一致。初始化的独立队列和扫描模板保留。设备仍为故障时的 USB 地址 6，实物验收待重连，本轮用纸 0 张。[最终状态和 CUPS 日志](../../../toolchain/windows-driver-lab/pi-lab16-services.wqNpTo/pi-final.txt)

独立 CUPS 启动日志显示私有筛选器目录缺少盲文、部分矢量转换和 `rastertopwg` 的入口。该次验收覆盖 PDF 的暂挂与取消，实际转换及其他格式需按各自入口验证。

## lab15 系统升级

在 Pi 上将系统安装从 lab9 升级到 `m1136-independent 0.1.0~lab15`。候选来自对应源码包的 ARMv6 重建，SHA-256 为 `00f1f235fe01e01700fb0f571f2f0a68c6796aa9f0cc5af6deca9e49317e8484`。升级前验证两个版本的软件包摘要，并在 Pi 的私有部署记录中保留两者。`dpkg -V` 和 `cupstestppd` 均通过。普通用户用已安装入口生成了 A4 整页 300 dpi 彩色计划和五项管理读取计划，两次均未加载原生库、打开 USB 或创建采集目录。[部署记录](../../../toolchain/windows-driver-lab/linux-deb-production.ibRTTm/pi-production-install.txt) · [对应源码](../linux-deb/REPORT.md)

升级期间持有共享文件锁。升级前后，待恢复的 `scan` 标记、锁文件 inode 和权限、独立打印持久记录、原 CUPS 队列配置和四项原服务的状态及调用 ID 均一致。两个新服务单元已安装，尚未启动。未配置 LAN 共享。安装后以原始实扫收据运行只读重连检查，设备仍为故障时的地址 6，恢复未执行。本轮用纸 0 张。[重连检查](../../../toolchain/windows-driver-lab/linux-deb-production.ibRTTm/pi-reconnect-preflight.txt)

## 早期 lab2 部署

基线为 `f032620`。独立 CUPS 后端发现现在读取 sysfs，并按总线、端口、产品 ID、序列号和设备地址确认配置的 M1136。两次设备地址读取必须一致。离线时发现入口正常退出且不发布 URI。已配置队列的作业若遇到设备离线则进入 HOLD，发生在装载原生库及写入尝试记录之前。原生库在打开接口时仍检查设备身份。

## 构建和隔离验收

Pi 实际 ARMv6 上使用相同源码、编译依赖和时间戳 `1795937285` 构建两次。包 `m1136-independent_0.1.0~lab2_armhf.deb` 为 92432 字节，两次产物逐字节一致。本机副本也通过 SHA-256 校验。54 项打印、扫描及相关维护入口回归通过，其中覆盖设备身份不符、离线发现、离线作业 HOLD 及发送记录检查。[安装包](../../../toolchain/windows-driver-lab/m1136-linux-deb-lab2.c5OC3T/m1136-independent_0.1.0~lab2_armhf.deb)

```text
SHA-256  1aa8b039b5150a67f5838371e677a18cb84dabbb9087f660eaab56ccd4492ec7
```

在 Pi 的隔离 dpkg 根目录验证安装、重装和卸载，并以服务账户装载两个 USB 原生库。离线发现输出为空。重装保留既有持久记录，独立 CUPS 调度器将 PDF 测试作业 `PackagedLab-1` 无限期保留，后端给出的具体原因是预置的共享锁未确认标记。未进行 USB 传输。卸载移除程序并保留状态文件。[隔离验收记录](../../../toolchain/windows-driver-lab/m1136-linux-deb-lab2.c5OC3T/pi-isolated-lab2.txt)

## Pi 系统验收

已在 Pi 系统安装 `m1136-independent 0.1.0~lab2 armhf`。dpkg 文件核对无输出，PPD 通过 `cupstestppd`，共享 USB 锁和打印状态目录的所有权及权限符合预期。以 `lp` 调用后端及通过当前 CUPS 调度器发现设备，两个入口都未列出离线设备。三个维护入口可启动，管理入口的默认计划模式通过。[系统安装记录](../../../toolchain/windows-driver-lab/m1136-linux-deb-lab2.c5OC3T/pi-production-install.txt)

现有 `HP_M1136` 队列保持原 `hp:/usb/` 路由并处于空闲状态。CUPS 的 service、path、socket 和 AirSane 前后启动标识与状态一致，四项均为 active。

Pi 当时未枚举目标 USB 设备。已安装版本的独立队列、纸面和扫描图像验收需要设备重新连通。外置 Windows LTSC 测试副本仍停在许可页，完整系统的打印和扫描验收继续开放。[Windows 环境记录](../windows-lab-external/REPORT.md)
