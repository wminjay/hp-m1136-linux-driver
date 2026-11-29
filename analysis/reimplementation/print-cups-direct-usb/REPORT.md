# CUPS 直接调用独立 USB 后端

基线为 `d5c06b3`。CUPS 2.x 的 `m1136usb:/printer` 后端接收 `rastertom1136` 生成的 A4 PJL/ZJS，使用当前 Pi 的独立 libusb PRINT 通道。后端按 A4、600 dpi、普通纸、单面及已知 JBIG 格式检查完整作业，在本地输入通过检查之后才打开 USB。设备份数已在 ZJS 中表达，后端逐块传送原始字节。[CUPS 后端接口及状态码](https://www.cups.org/doc/api-filter.html) [独立 CUPS 筛选器](../print-cups-filter/REPORT.md)

后端使用服务用户的私有持久目录，对同一设备的提交加锁。首次写入前同步保存队列、作业 ID、长度和摘要对应的发送记录，并建立设备待核对标记。写入和接口清理均确认后才解除设备标记。短写、未知返回或发送后取消会保留该标记并返回 CUPS HOLD，其他作业随后也被阻止。即使完整发送，同一队列作业 ID 的记录也会保留。长驻配置须给每台调度器分配持久状态目录，重建队列和清理旧作业记录需保留作业状态的对应关系。

## 实机结果

隔离 CUPS 调度器仅监听私有 Unix socket。生产 CUPS 队列与 AirSane 空闲检查通过后，暂停原四项相关服务。隔离队列设置 `m1136usb:/printer`，提交合成 PDF 的第一页作为 `M1136Lab-1`。隔离队列直接调用以 `lp` 身份运行的后端，从 USB 完整发送 503 字节。CUPS 将该作业标为完成，后端确认 USB 释放，待核对标记已解除。

状态文件记录的作业 SHA-256 为 `6da49de74de2babc18a7f09e2f7c9b12e0aed2f81acf1cb98de479ff34161498`，与从早期已独立解码的 CUPS 三页作业中抽取首张并重组后的 503 字节一致。隔离调度器正常停止，四项生产服务恢复 active，生产打印队列空闲。本轮实机检查覆盖完整 USB 返回及 CUPS 作业状态，物理出纸待观察。[此前 CUPS 到 USB 交接验收](../print-cups-usb/REPORT.md)

主机 19 项后端、份数及维护模型通过。专门覆盖完整写入后同一作业拒绝重发、短写阻止另一作业、USB 释放失败、分块传输中的取消、打开接口前取消和损坏作业。此前模式 `0500` 的私有本地库继续受原检查约束，新后端以 `lp` 身份实测加载 root 所有、`0555` 且摘要固定的安装库。

## 部署边界

以 root 安装筛选器、后端启动器及 Python 模块，以 `lp` 运行后端。启动器调用 `python3 -m driver_reimplementation.print_cups_usb --library /absolute/libdevice_usb_linux.so --sha256 DIGEST --state /absolute/backend-state -- "$@"`，使用已安装、普通用户不可修改的包路径。状态目录归 `lp` 所有，权限为 `0700`。队列使用独立 PPD、`m1136usb:/printer`、错误策略 `abort-job` 和关闭封面。此次实机仍使用固定 Pi USB 位置和设备身份。生产 CUPS 和独立扫描同时使用设备的协调、发行安装器、Windows 原生安装及纸面验收仍开放。
