# Pi 自然空闲观察

本次实机回退结束后，在 USB 地址 4 记录同一引导、设备目录 inode、设备连接时长和缓存 `urbnum`。Pi `m1136-idle-observation-1796049950.timer` 已确认为 `active / waiting`，在 5 小时 1 分钟后做第二次只读采样。基线计数为 86，样本与观察程序保存在 Pi 的 `/var/tmp/m1136-natural-idle.ev45zH`。[基线和定时器](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/idle-observation.log)

采样读取 sysfs 缓存字段和单调时钟。Pi 的 usbcore 在向 HCD 提交 URB 时增加设备计数，提交被拒绝时撤销增量。比较工具要求保持同一引导、枚举地址和 inode，两次连接时长与主机时钟相符，计数不变且两条时间线都经过至少五小时。数据验证针对主机侧接纳的 USB 请求，设备内部状态和实际唤醒仍需核对。定时器不查询设备、提交作业或阻止正常打印。[计数入口](https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.12.y/drivers/usb/core/hcd.c) · [sysfs 字段](https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.12.y/drivers/usb/core/sysfs.c) · [采样和比较](../../../tools/m1136_idle_observation.py)

计时器完成后，使用 `--compare BEFORE AFTER --check-current` 核对两份回执和当前缓存采样，再从同一连接执行已有实体通过记录的 150 dpi 灰度小选区。该次操作可复用测试页，用于验证空闲后能正常采集和释放。保存的观察结论与观察结束后发生的设备操作可分别核对。计数变化或新枚举会中断该段连续空闲。Pi 上已暂存带实时检查的脚本，单次只读采样的地址仍为 4、传输计数仍为 86。五小时观察及随后的实体操作仍在等待验证。[当前只读采样](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/idle-current-verification.log)

首次扫描为地址 4 的 150 dpi Gray8、原点起始 1 英寸方形区域。新版一次性包以 `--after-idle /var/tmp/m1136-natural-idle.ev45zH` 固定同一观察目录。root 入口在消费一次性包前读取两份样本和当前 USB 缓存，在暂停服务并确认设备节点无持有者后再取样。后一次核对失败时，恢复已暂停的服务，采集子进程不会启动。成功的第二次核对与子进程启动记录存入同一 root 日志。

新版包在 Pi 通过 48 项封存入口模型及 CLI 预览。本机已核对 102,207 字节的实际封存入口与准备摘要。此次准备未打开 USB 或切换服务。[新版准备回执](../../../toolchain/windows-driver-lab/pi-post-idle-sealed.bGRmq6/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-163916-faa6ab/ssh.stdout) · [原准备回执](../../../toolchain/windows-driver-lab/pi-sealed-next-scans.IGUdg1/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-154237-a1f435/ssh.stdout)

## 五小时回执及首次采集入口

定时器结束样本记录连续 `18,062,250` 毫秒，即 5 小时 1 分 2.250 秒。开机、端口 inode 和 USB 地址 4 一致，URB 计数为 86。正式启动前的独立比较再次通过。[静置最终回执](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-idle-final-receipt-watch.txt) · [启动前现场比较](../../../toolchain/windows-driver-lab/pi-post-idle-sealed.bGRmq6/pi-physical-idle-check.txt)

150 dpi 封存包 `20261130-163916-faa6ab` 在根入口登记后停止于 `interface remains bound`。没有采集进程启动或提交扫描请求。Pi 实查打印接口 1.0 绑定 `usblp` 并公开 `lp0`，两个应用协议接口 1.1 和 1.2 均未绑定驱动。原服务自动恢复，`HP_M1136` 空闲，租约为空。同一观察回执再次通过，URB 计数仍为 86。已消费的入口及记录保留，实体空闲后唤醒继续待验收。[根入口回执](../../../toolchain/windows-driver-lab/pi-post-idle-sealed.bGRmq6/builder/analysis/reimplementation/scan-usb/capture-execution/20261130-194729-3f6ffd/ssh.stdout) · [接口与服务复核](../../../toolchain/windows-driver-lab/pi-post-idle-sealed.bGRmq6/pi-post-idle-bound-interface.txt)

修订后的单次包 `20261130-195216-ea541e` 在开始前再次确认同一静置回执，暂停后校对仍为 86。设备随后完成 150 dpi Gray8 原点小选区，实报 144 × 150，子进程退出 0。独立根核验记录 `known-scan-normal`、97 项文件及完整接口释放和关闭。图像 PGM SHA-256 为 `7328628983cc89f15616c94e65ec41ed551372c03493e02540627bb27b407935`。该次采集为静置后的首个实际 USB 事务。[修订包准备](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-195216-ea541e/ssh.stdout) · [采集和根核验](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/pi-corrected-150-recovery-facts.txt)

根入口随后因 usbfs 节点 `ctime` 变化暂停服务恢复。前后设备、节点、接口和 `usblp` 注册身份一致，仅节点时间变化。复核同一开机、地址 4、inode 17661、设备连接时长连续、共享租约同 inode 且空、两个字符节点无持有者后，恢复原三个 CUPS unit。`HP_M1136` 空闲且接收作业，USB 计数为 156。采集回执和单次包均已保留。[服务恢复回执](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/pi-corrected-150-legacy-restore.txt)

Linux 的 usbfs 在成功的控制和批量请求后更新节点 `ctime`。`b08d775` 保留每次持有者检查内部的完整记录，两次检查之间按字符节点、物理端口和接口绑定身份核对连续性。1200 dpi 入口在首个 I/O 前仍精确核对同一配置资格回执，START 前再次核对原回执和设备身份。93 项主机回归通过，后续实体入口使用新的封存包。[内核行为](https://github.com/gregkh/linux/blob/v6.12.109/drivers/usb/core/devio.c#L2477-L2490) · [回归模型](../../../tools/test_scan_device_holders.py)
