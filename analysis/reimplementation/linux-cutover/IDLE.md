# Pi 自然空闲观察

本次实机回退结束后，在 USB 地址 4 记录同一引导、设备目录 inode、设备连接时长和缓存 `urbnum`。Pi `m1136-idle-observation-1796049950.timer` 已确认为 `active / waiting`，在 5 小时 1 分钟后做第二次只读采样。基线计数为 86，样本与观察程序保存在 Pi 的 `/var/tmp/m1136-natural-idle.ev45zH`。[基线和定时器](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/idle-observation.log)

采样读取 sysfs 缓存字段和单调时钟。Pi 的 usbcore 在向 HCD 提交 URB 时增加设备计数，提交被拒绝时撤销增量。比较工具要求保持同一引导、枚举地址和 inode，两次连接时长与主机时钟相符，计数不变且两条时间线都经过至少五小时。数据验证针对主机侧接纳的 USB 请求，设备内部状态和实际唤醒仍需核对。定时器不查询设备、提交作业或阻止正常打印。[计数入口](https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.12.y/drivers/usb/core/hcd.c) · [sysfs 字段](https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.12.y/drivers/usb/core/sysfs.c) · [采样和比较](../../../tools/m1136_idle_observation.py)

计时器完成后，使用 `--compare BEFORE AFTER --check-current` 核对两份回执和当前缓存采样，再从同一连接执行已有实体通过记录的 150 dpi 灰度小选区。该次操作可复用测试页，用于验证空闲后能正常采集和释放。保存的观察结论与观察结束后发生的设备操作可分别核对。计数变化或新枚举会中断该段连续空闲。Pi 上已暂存带实时检查的脚本，单次只读采样的地址仍为 4、传输计数仍为 86。五小时观察及随后的实体操作仍在等待验证。[当前只读采样](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/idle-current-verification.log)

首次扫描为地址 4 的 150 dpi Gray8、原点起始 1 英寸方形区域。新版一次性包以 `--after-idle /var/tmp/m1136-natural-idle.ev45zH` 固定同一观察目录。root 入口在消费一次性包前读取两份样本和当前 USB 缓存，在暂停服务并确认设备节点无持有者后再取样。后一次核对失败时，恢复已暂停的服务，采集子进程不会启动。成功的第二次核对与子进程启动记录存入同一 root 日志。

新版包在 Pi 通过 48 项封存入口模型及 CLI 预览。本机已核对 102,207 字节的实际封存入口与准备摘要，验证执行尚未消费。此次准备未打开 USB 或切换服务。[新版准备回执](../../../toolchain/windows-driver-lab/pi-post-idle-sealed.bGRmq6/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-163916-faa6ab/ssh.stdout) · [原准备回执](../../../toolchain/windows-driver-lab/pi-sealed-next-scans.IGUdg1/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-154237-a1f435/ssh.stdout)
