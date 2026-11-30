# 独立 CUPS 的 USB 暂挂原因

当次作业发现配置的 USB 位置缺失，或一次已确认清理的原生打开返回 `LIBUSB_ERROR_NO_DEVICE` 时，暂挂提示用户检查电源与 USB 连接。共享锁竞争、本地打印锁竞争或已确认清理的 `LIBUSB_ERROR_BUSY` 提示等待其他 USB 操作结束。未解决的占用、已记录的同一作业、未确认的打开清理和写入错误仍沿用原处置。后端使用当次现有的 sysfs、锁和原生打开结果，不增加 USB 调用。[后端](../../../driver_reimplementation/print_cups_usb.py) · [原生状态值](https://libusb.sourceforge.io/api-1.0/group__libusb__misc.html)

后端以 CUPS `ERROR:` 提供过去时的作业诊断。Bookworm 调度器把它保存在 `job-printer-state-message`，同时保留原有 `job-hold-until-specified`。该版本调度器在作业结束后会保留 URI 含 `usb:` 的 `offline-report`，因此这里不发布持续的打印机离线状态。空闲时的设备状态不由历史作业推断。[CUPS 状态消息文档](https://openprinting.github.io/cups/doc/api-filter.html#communicating-with-the-scheduler) · [CUPS 2.4.2 调度器](https://github.com/OpenPrinting/cups/blob/v2.4.2/scheduler/job.c)

在无外部网络的 Linux aarch64 Bookworm 容器中，私有 CUPS 通过实际后端进程接收固定的合成作业。五种故障均保持暂挂并返回相应的 IPP 作业消息，涵盖缺失的 sysfs 路径、真实共享锁竞争、残留扫描占用，以及两个原生打开错误替身。后续成功作业仅记录一次合成写入，早先作业的消息仍可查，队列的 `printer-state-reasons` 在每次作业后均为 `none`。另有 34 项相关回归，包含对原生 C/Python 边界的失败清理对照。Pi 和实体设备未参与。[隔离验证](verify.py)

从仓库根目录在已装 CUPS、`ipptool` 和 Python 3 的一次性 Linux 容器内运行。可用 `--module-root` 指定候选包解包后包含 `driver_reimplementation` 的目录。

```sh
python3 -u analysis/reimplementation/linux-print-status/verify.py
```
