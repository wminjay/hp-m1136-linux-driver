# Pi 切换独立打印和扫描服务

## 实体 Pi 跨重启验收

ARMv6 lab44／lineart6 在实机启用独立开机模式，保留本站管理员安装的 `airsaned.service`。lab43 首次尝试在旧服务文件冲突时停止并回退，lab44 保存该文件再设置 mask。重启前后的引导标识不同。重启后四项旧单元仍 masked 且 inactive，启动检查成功，独立 CUPS 和 AirSane 自动启动。Mac 经 `1631/M1136Independent` 核对队列空闲、接收作业及 PDF 支持，经 `18090` 查询到扫描仪 Idle。[首次拒绝及回退](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/boot-before.log) · [开启持久模式](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/boot-reserved-before.log) · [启动状态](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/boot-runtime.log) · [Mac IPP](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/boot-mac-ipp.log)

重启后经独立 AirSane 采集 150 dpi、1 英寸选区，设备返回 144 × 150 的 Gray8 图。eSCL PNG 的全部像素与本次原始 PGM 一致，并确认 USB RELEASE、关闭及占用清理。本轮未提交打印作业。[实扫回执](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/boot-physical-escl.log)

`disable-on-boot` 跨引导恢复原 CUPS 三项单元。本站 `airsaned.service` 的设备号、inode、权限、所有者及 SHA-256 均与测试前相同。lab33／lineart5、原队列配置及 PPD 已恢复，旧队列通过 `631` 接收作业，USB 占用为 0 字节。[回退回执](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/boot-reserved-rollback.log)

## 开机使用独立服务

安装包保留原有开机设置。先在维护窗口运行 `m1136-cutover activate`，验证独立队列和扫描器，再运行 `m1136-cutover enable-on-boot`。切换只适用于专用 printpi，四项旧服务包括系统 CUPS。已有其他队列时，应先确认这些队列没有依赖旧调度器。

开机设置使用 `multi-user.target` 的独立启动链接和四个旧单元的 mask。原有 enable 链接保留。printpi 上由管理员安装的普通文件 `/etc/systemd/system/airsaned.service` 会原子移动到同目录的私有名称，回执绑定原 inode、权限和文件摘要。回滚时原子移回同一个文件。其他同名管理员配置会停止切换并报告。切换回执先持久化，独立启动链接最后写入。两项独立服务均依赖同一个启动检查。启动配置缺失、共享 USB 锁忙或仍有未确认事务时，该检查拒绝启动。旧服务也会检查模式，避免在切换中途激活。LAN 使用现有网络配置，独立启动检查排在 `network-online.target` 之后。

需要恢复旧开机设置时，暂停客户端提交并运行 `m1136-cutover disable-on-boot`。工具停止已空闲的独立服务，移除自己创建的链接并保留原有 enable 设置，然后恢复旧服务。回执支持在不同引导周期执行恢复，也可在删除链接或启动旧服务中途退出后重试。USB 事务未确认时，应先按对应恢复入口处理，再切换或启动服务。卸载或降级前须完成 `disable-on-boot`，避免遗留旧服务的 mask。

离线模型覆盖跨引导恢复、启用和恢复的中断、同名管理员覆盖以及未确认 USB 占用。Lima 的 Linux 暂存根中，真实 systemd 259 确认四项旧单元被 mask，独立启动目标为 enabled，依赖图有效，恢复后启动目标回到 static。真实 Linux 文件锁验证了占用中和残留扫描事务两种情况下的启动拦截，并确认恢复旧模式可用。另用 Linux 文件验证了 `0640` 的本地 AirSane 单元经切换和回滚后保留设备号、inode、权限、所有者及 SHA-256。普通用户无需读取备份内容即可核对运行模式。真实 Pi 上的开机和重启验收仍待执行。

## 临时维护窗口

[`tools.m1136_cutover`](../../../tools/m1136_cutover.py) 将现有旧 CUPS/AirSane 服务切换到独立服务，供一次维护窗口使用。它复用旧服务的 IPP/eSCL 状态核验、独立服务和 SANE 模板检查，以及打印、扫描和管理入口使用的共享 USB 锁。

从新版本 Debian 包安装后，以 root 运行 `m1136-cutover activate` 和 `m1136-cutover rollback`。先暂停客户端提交，确认配置了本站的独立 SANE 模板和 AirSane 程序。LAN 测试还要求已有 `lan.conf`，并在独立 CUPS 队列启用共享。新建队列默认使用私有 Unix socket。工具按现有配置选择 eSCL 端点，提交作业和队列公开设置由维护人员操作。也可以从 root 所有的同版源码副本运行。

```sh
python3 -I -B -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from tools.m1136_cutover import main; raise SystemExit(main())' /root/m1136-power-research activate
python3 -I -B -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from tools.m1136_cutover import main; raise SystemExit(main())' /root/m1136-power-research rollback
```

切换前保存引导标识、旧服务的活动集合和六项单元配置属性。关闭旧服务后，核对原 USB 地址且排除仍持有设备节点的进程，再启动两项独立服务。完成时确认独立队列使用 `m1136usb:/printer`、调度器无未完成作业且 eSCL 报告空闲。工具持有共享锁直到这一检查结束。服务切换和状态取样应在同一个暂停客户端提交的窗口内完成。

启动部分失败时先在共享锁内停止已经启动的独立服务，再让旧启动检查重新取得该锁。回滚前后检查独立 CUPS spool。检测到未完成作业、状态未知或单元配置变化时保留原始回执，便于核对现场后重新运行回滚。成功回滚恢复最初的活动集合并归档回执。现场状态和回执位于 root 私有的 `/var/lib/m1136-independent/cutover`。临时模式回执限于本次开机。

本机通过服务切换、回滚、启动部分失败、队列与扫描错误及回执保留模型。实际 systemd 切换、局域网实体打印和重启后的默认服务恢复仍待独立验收。[离线模型](../../../tools/test_m1136_cutover.py)
