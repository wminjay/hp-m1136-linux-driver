# 独立 CUPS 的打印页数计数

`M1136Independent-5` 经 Mac IPP 提交，Pi 独立 CUPS 报告 `completed`，`job-impressions-completed` 和 `job-media-sheets-completed` 均为 0。该次 USB 作业有 3079 字节的发送记录，现场确认一张完整样张。现有后端成功退出前验证每次 bulk OUT 的返回字节数和 USB 释放，然后记录输送字节数，CUPS 没有收到实体页完成记录。[原作业 IPP 回执](../../../toolchain/windows-driver-lab/pi-ipp-physical.iL4qp3/job.log) · [实体作业报告](../linux-lan-profile/REPORT.md) · [独立 CUPS 后端](../../../driver_reimplementation/print_cups_usb.py)

CUPS 2.4.2 的作业初始完成页数为 0。`PAGE: total N` 到达时，调度器把较大的总数写入已完成印面数，单面队列的已完成纸张数取同一值。若配置了页配额，增加的数值会立即计入配额。作业退出成功本身不会更新这两个计数。RFC 8011 对这两个属性的定义要求设备已经完成印面或纸张上的标记与输出堆叠。接收了完整 USB 字节流的事实仍缺少这一层设备证据。[CUPS 计数初始化](https://github.com/OpenPrinting/cups/blob/v2.4.2/scheduler/job.c#L1734-L1740) · [CUPS 处理 PAGE 消息](https://github.com/OpenPrinting/cups/blob/v2.4.2/scheduler/job.c#L4794-L4854) · [IPP 完成属性](https://www.rfc-editor.org/rfc/rfc8011.html#section-5.3.18)

ZJS 页首份数可以用于计算请求的印面数。逐份整理把逻辑页重复编码，设备份数为 1。设备自行逐页输出多份时，同一页首记录大于 1 的份数。离线核对了 2483 字节逐份整理作业的六个页首，份数均为 1。已归档的独立单页双份实验观测到整机 `PAGECOUNT` 增加 2。整机计数不带作业 ID，设备还具有面板复印路径。单用请求份数、整机计数或 OUT 字节数，无法给暂挂、异常中断或释放失败的作业归属已堆叠的纸张。[逐份整理记录](../print-collate-pi/REPORT.md) · [实机整机计数](../print-copies/REPORT.md) · [作业组装](../../../driver_reimplementation/native/print_cups_filter.c)

原 Windows 双向监视器有命名 PJL 作业及 JOB、PAGE 两类异步通知。现有复刻的 PAGE 回调只传递事件，JOB END 识别名称和结果。Linux CUPS 仍使用已验证的单向 PJL/ZJS 流。这些证据尚不足以把一次 PAGE 或 JOB END 对应为某个 Linux 作业已堆叠的纸张数。后续需要核对同一台 M1136 的原始设备回执，验证作业归属、份数、重复通知和中断后的部分输出。[双向 PJL 请求](../../../driver_reimplementation/native/language_monitor_pjl.c) · [回执处理](../../../driver_reimplementation/native/language_monitor_reply.c)

此次保留 CUPS 现有完成页数行为。40 项本地回归通过，覆盖完整写入、短写、取消、释放失败、拒绝重放和份数。实机记录复核使用已保存的日志和作业流，本轮用纸 0 张。
