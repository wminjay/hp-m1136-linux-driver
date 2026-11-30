# Pi 自然空闲观察

本次实机回退结束后，在 USB 地址 4 记录同一引导、设备目录 inode、设备连接时长和缓存 `urbnum`。Pi `m1136-idle-observation-1796049950.timer` 已确认为 `active / waiting`，在 5 小时 1 分钟后做第二次只读采样。基线计数为 86，样本与观察程序保存在 Pi 的 `/var/tmp/m1136-natural-idle.ev45zH`。[基线和定时器](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/idle-observation.log)

采样读取 sysfs 缓存字段和单调时钟。Pi 的 usbcore 在向 HCD 提交 URB 时增加设备计数，提交被拒绝时撤销增量。比较工具要求保持同一引导、枚举地址和 inode，两次连接时长与主机时钟相符，计数不变且两条时间线都经过至少五小时。数据验证针对主机侧接纳的 USB 请求，设备内部状态和实际唤醒仍需核对。定时器不查询设备、提交作业或阻止正常打印。[计数入口](https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.12.y/drivers/usb/core/hcd.c) · [sysfs 字段](https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.12.y/drivers/usb/core/sysfs.c) · [采样和比较](../../../tools/m1136_idle_observation.py)

计时器完成后比较 `before.json` 与 `after.json`，从同一 USB 连接取得首个独立打印或扫描结果。计数变化或新枚举会使该段观察失效，应从新的空闲基线开始。当前只有基线与定时任务，五小时观察和随后的独立操作仍在等待验证。
