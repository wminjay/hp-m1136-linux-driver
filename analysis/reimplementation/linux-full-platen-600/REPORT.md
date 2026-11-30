# 600 dpi 整平板 RGB8 候选

候选配置 `full-platen-600-rgb-v1` 只接受 600 dpi、RGB8 和 `0 0 1169 850` 的完整平板请求。按设备选区单位推算，期望尺寸为 5100 × 7014，共 35,771,400 像素和 107,314,200 个 RGB 字节。现有高 DPI 默认上限仍为 9 Mi 像素。设备实际报告的尺寸和纸面覆盖范围仍待实扫。[候选预算](../../../driver_reimplementation/scanner_capture_profile.py)

- SANE 候选在启动 worker 前给匿名临时文件分配 112 MiB，并传固定的候选配置。仅启用构建选项的 SANE 支持这个请求。当 C 前端确认 worker 正常退出、完整交付且无尾随字节后，才发布图像。两个进程均核对设备报告宽度 5000–5200、行数 6900–7100，源平面行跨度最多 5632，像素最多 36 Mi。[SANE 前端](../../../driver_reimplementation/native/sane_m1136.c) · [worker](../../../tools/scan_sane_worker.py)
- 采集目录在记入设备占用和打开 USB 库前需至少还有 576 MiB 和 34,000 个 inode。SANE 由 C 进程先分配其 112 MiB 文件，随后 worker 检查采集盘的剩余空间。透过同一文件系统时，两项空间相加。采集盘预算覆盖 400 MiB 的持久回执、112 MiB 私有像素文件和余量。[采集入口](../../../tools/scan_capture_once.py)
- 采集通道在原生读取前按实际申请容量预留，合计 256 MiB、16,896 次原生调用。已同步并释放的历史不会返还预算。原生单次读取仍最多 16 KiB。完整协议帧合计最多 128 MiB、8192 帧，单帧载荷最多 1 MiB，沿用 180 秒采集总期限。候选最多保存 32,768 个文件或事件，事件日志最多 16 MiB，清单最多 8 MiB，最终图像最多 112 MiB。核验器使用同一候选预算，核对实际原生读取与帧、释放和像素。[原生读取](../../../driver_reimplementation/scanner_linux.py) · [独立核验](../../../tools/scan_capture_verify.py)

## 对应源码构建与合成测试

使用带此增量的新包版本以区分先前的 lab45。可在 ARMv6 构建目录使用以下 lab46 调用。缺少系统 CUPS 开发头文件时，增加 `--cups-include`，传入此前已缓存的开发头文件目录。对应源码归档使用相同版本及时间戳。

```sh
python3 tools/build_m1136_linux_deb.py --version '0.1.0~lab46' \
  --epoch 1796047628 --full-platen-600-rgb-candidate \
  --output m1136-independent_0.1.0~lab46_armhf.deb
python3 tools/build_m1136_linux_deb.py --version '0.1.0~lab46' \
  --epoch 1796047628 --source-output m1136-independent_0.1.0~lab46_source.tar.gz
```

从该提交的工作树在 Linux 上运行以下离线烟测。所需的 `sane/sane.h` 位于 `--sane-include` 指定的目录下。脚本启动实际 C 前端和 Python worker，以替身提供设备输入、权限和 USB 占用。

```sh
PYTHONPATH=. python3 analysis/reimplementation/linux-full-platen-600/verify.py \
  --sane-include /usr/include
```

本地 Linux aarch64 虚拟机的实际 C 前端通过上述测试，核对 107,314,200 个交付字节及 EOF。独立核验器返回 `known-scan-normal`，清单与原始输入共 7285 个文件，持久证据为 325,229,440 字节。模拟原生层预留了 107,941,604 字节，共 6936 次调用。完整采集和核验的 worker 峰值为 38,056 KiB。默认前端、错误模式和过大非整幅选区均未启动采集。模拟磁盘不足在记录 USB 占用前失败。普通和优化模式各通过 77 项相关回归，密封采集与配置加载入口分别核对 44 和 57 项，未访问实体 Pi。

## Pi ARMv6 构建

对应 `b751c30` 从源归档在 Pi 原生构建 lab46。包版本为 `0.1.0~lab46`、架构为 `armhf`。解包后核对 SANE ELF 属性为 ARMv6、VFPv2 和硬浮点调用约定。构建在私有目录完成。候选未安装，五小时实体空闲观察继续运行。

- 安装包 SHA-256 为 `897fb8f484251c50975bf64ae443cc16b48c7466ad67faa846900b96062432d9`。[ARM 安装候选](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/m1136-independent_0.1.0~lab46_armhf.deb)
- 对应源码 SHA-256 为 `e4c709d11959be5ac8d43145f30b23003c7811a11bad5396abd73546b106fe9c`。[对应源码](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/m1136-independent_0.1.0~lab46_source.tar.gz) · [Pi 构建记录](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/pi-build.txt)
