# 独立 CUPS 的 USB 暂挂原因

当次作业发现配置的 USB 位置缺失，或一次已确认清理的原生打开返回 `LIBUSB_ERROR_NO_DEVICE` 时，暂挂提示用户检查电源与 USB 连接。共享锁竞争、本地打印锁竞争或已确认清理的 `LIBUSB_ERROR_BUSY` 提示等待其他 USB 操作结束。未解决的占用、已记录的同一作业、未确认的打开清理和写入错误仍沿用原处置。后端使用当次现有的 sysfs、锁和原生打开结果，不增加 USB 调用。[后端](../../../driver_reimplementation/print_cups_usb.py) · [原生状态值](https://libusb.sourceforge.io/api-1.0/group__libusb__misc.html)

后端以 CUPS `ERROR:` 提供过去时的作业诊断。Bookworm 调度器把它保存在 `job-printer-state-message`，同时保留原有 `job-hold-until-specified`。该版本调度器在作业结束后会保留 URI 含 `usb:` 的 `offline-report`，因此这里不发布持续的打印机离线状态。空闲时的设备状态不由历史作业推断。[CUPS 状态消息文档](https://openprinting.github.io/cups/doc/api-filter.html#communicating-with-the-scheduler) · [CUPS 2.4.2 调度器](https://github.com/OpenPrinting/cups/blob/v2.4.2/scheduler/job.c)

在 Linux aarch64 Bookworm 容器和 Pi ARMv6 的私有 CUPS 中，实际后端进程接收固定的合成作业。五种故障均保持暂挂并返回相应的 IPP 作业消息，涵盖缺失的 sysfs 路径、真实共享锁竞争、残留扫描占用，以及两个原生打开错误替身。后续成功作业仅记录一次合成写入，早先作业的消息仍可查，队列的 `printer-state-reasons` 在每次作业后均为 `none`。另有 94 项相关本地回归通过。[隔离验证](verify.py) · [Pi ARMv6 复验](../../../toolchain/windows-driver-lab/pi-linux-status53.rr8Bqn/pi-cups-status-armv6-clean.txt)

Pi 复验从 lab53 解包加载后端，保持生产队列、服务调用、共享租约及缓存 USB 地址和计数一致。首次运行遇到 CUPS 暂态 `resources-are-not-ready`，验证器现等待作业原因和消息一并落定。私有调度器以 `lp` 运行后端，验证时允许该账号读取夹具目录。

从仓库根目录在已装 CUPS、`ipptool` 和 Python 3 的一次性 Linux 容器内运行。可用 `--module-root` 指定候选包解包后包含 `driver_reimplementation` 的目录。

```sh
(umask 022; python3 -u analysis/reimplementation/linux-print-status/verify.py)
```

## ZJS 直通的份数边界

Bookworm CUPS 可将显式 `application/vnd.cups-raw` 或自动识别为 raw 的 `application/octet-stream` 直接交给后端。基线中两种 IPP 提交均传入 `copies=2`，后端实际收到的仍是原始 519 字节单份 ZJS。驱动现在在读取数据前取消这类作业并提示用 `copies=1` 提交。直通作业的设备份数由 ZJS 自带字段决定。隔离 IPP 验证两种路径均为 `canceled`，无新增作业回执，USB 模拟租约仍为空。已有单份直通诊断及普通 PDF 多份渲染验证通过。[基线](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/raw-copy-baseline.txt) · [回放入口](verify.py)

Pi ARMv6 在隔离 CUPS 中加载 lab65 实际 Debian 包内的后端模块，再次验证两种 `copies=2` 取消及原有故障暂挂和成功分支。直接执行两条包内后端入口也在打开作业文件前返回取消。[Pi 包内回放](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/pi-packaged-fixes.txt)

```sh
(umask 022; python3 -u analysis/reimplementation/linux-print-status/verify.py --raw-copy-boundary)
```

## 等待滤镜输出时取消打印

lab71 的后端用缓冲读取等待滤镜管道 EOF。若上游仍持有写端，CUPS 的取消信号只设置标记，读取本身继续等待。独立后端改为在有界轮询中分块读取，并检查取消标记；EOF、挂断时的剩余字节和现有作业大小上限仍区分处理。等待阶段取消直接返回 CUPS `CANCEL`，不查询作业票据、不取得 USB 租约，也不创建打印回执。已开始 USB 写入的保守暂挂机制不变。

ARM64 Bookworm 隔离 CUPS 在驱动滤镜生成完整输出后，刻意保持写端打开。本地 IPP `Cancel-Job` 在 lab71 上重现等待；修正版在写端仍打开时返回 5，调度器报告 `canceled`，模拟 USB 没有打开、写入或残留占用。释放测试滤镜后，下一份相同 PDF 按正常路径完成一次模拟 USB 传输。进程测试另外分别在无输入和部分输入时发送 TERM 与 INT，保持输入管道打开，并确认取消不会进入票据查询或 USB 准入。

```sh
sh analysis/reimplementation/linux-print-layout/replay.sh --cancel-waiting-backend
```

Pi ARMv6 用 lab72 包内实际过滤器和后端，得到相同的 `canceled`、零 USB 尝试及下一份成功作业。后者完整 503 字节 ZJS 与 ARM64 对照同 SHA-256。24 项 Pi 后端测试通过。第一次进程测试在并行编译时未能于 5 秒内启动解释器；把启动等待和收到信号后的退出等待分开，后端未改，重新验证通过。

[lab71 基线](../../../toolchain/windows-driver-lab/local-cups-cancel-wait/lab71-before.txt) · [ARM64 回放](../../../toolchain/windows-driver-lab/local-cups-cancel-wait/cancel.txt) · [Pi 包内回放](../../../toolchain/windows-driver-lab/local-cups-cancel-wait/pi-cancel.log) · [Pi 24 项回归](../../../toolchain/windows-driver-lab/local-cups-cancel-wait/pi-unit2.log)
