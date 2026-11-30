# Pi 临时切换独立打印和扫描服务

[`tools.m1136_cutover`](../../../tools/m1136_cutover.py) 将现有旧 CUPS/AirSane 服务切换到独立服务，供一次维护窗口使用。它复用旧服务的 IPP/eSCL 状态核验、独立服务和 SANE 模板检查，以及打印、扫描和管理入口使用的共享 USB 锁。

从新版本 Debian 包安装后，以 root 运行 `m1136-cutover activate` 和 `m1136-cutover rollback`。先暂停客户端提交，确认配置了本站的独立 SANE 模板和 AirSane 程序。LAN 测试还要求已有 `lan.conf`，并在独立 CUPS 队列启用共享。新建队列默认使用私有 Unix socket。工具按现有配置选择 eSCL 端点，提交作业和队列公开设置由维护人员操作。也可以从 root 所有的同版源码副本运行。

```sh
python3 -I -B -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from tools.m1136_cutover import main; raise SystemExit(main())' /root/m1136-power-research activate
python3 -I -B -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from tools.m1136_cutover import main; raise SystemExit(main())' /root/m1136-power-research rollback
```

切换前保存引导标识、旧服务的活动集合和六项单元配置属性。关闭旧服务后，核对原 USB 地址且排除仍持有设备节点的进程，再启动两项独立服务。完成时确认独立队列使用 `m1136usb:/printer`、调度器无未完成作业且 eSCL 报告空闲。工具持有共享锁直到这一检查结束。服务切换和状态取样应在同一个暂停客户端提交的窗口内完成。

启动部分失败时先在共享锁内停止已经启动的独立服务，再让旧启动检查重新取得该锁。回滚前后检查独立 CUPS spool；检测到未完成作业、状态未知或单元配置变化时保留原始回执，便于核对现场后重新运行回滚。成功回滚恢复最初的活动集合并归档回执。现场状态和回执位于 root 私有的 `/var/lib/m1136-independent/cutover`。两项独立单元仍按临时模式运行，跨主机重启需要重新核对服务状态。

本机通过服务切换、回滚、启动部分失败、队列与扫描错误及回执保留模型。实际 systemd 切换、局域网实体打印和重启后的默认服务恢复仍待独立验收。[离线模型](../../../tools/test_m1136_cutover.py)
