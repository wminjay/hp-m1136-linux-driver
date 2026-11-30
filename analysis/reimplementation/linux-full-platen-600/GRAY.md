# 600 dpi 整平板灰度和线稿候选

常规 SANE 构建和现有 `--full-platen-600-rgb-candidate` 构建沿用原模式和范围。新开关 `--full-platen-600-gray-candidate` 单独启用 Gray8 和由 Gray8 转换的 Lineart。需要三个模式时可同时传入两个整平板开关，并为候选选择独立的包版本。未启用时，普通像素预算仍适用于 600 dpi 灰度与线稿选区。[打包入口](../../../tools/build_m1136_linux_deb.py) · [现有整平板候选](REPORT.md)

候选仅对精确的 600 dpi 平板请求生效。按上、左、下、右顺序，范围为 `[0,0,1169,850]` 百分之一英寸。C 前端拒绝由裁切或舍入得到的整平板候选边界，并把 `full-platen-600-gray-v1` 交给 Python 工作进程。工作进程仍发送 Gray8，归档设备实报的宽高、原始帧和未处理的 PGM。只有采集完成、RELEASE 和本机关闭确认后，才把像素分块发给 SANE。Gray8 按原规则应用 SANE 色调选项。Lineart 使用已有阈值和每行位填充规则，不改动原始 Gray8 归档。[配置和预算](../../../driver_reimplementation/scanner_capture_profile.py) · [SANE 前端](../../../driver_reimplementation/native/sane_m1136.c) · [工作进程](../../../tools/scan_sane_worker.py)

灰度沿用既有分块整平板的 36 Mi 像素、600 秒采集期限、设备实报 5000–5200 列和 6900–7100 行，以及帧、原生提交、文件和临时磁盘限制。C 前端为 Gray8 或 Lineart 的临时输出文件预留 36 MiB。RGB 候选仍预留 112 MiB。已有 1200 dpi 资格流程和独立实体维护入口的支持范围保持原样。

## 离线验收入口

在已安装 SANE 开发头的 Linux 环境中运行。夹具将真实 C SANE 入口接到 Python 工作进程和模拟的 USB 帧，通过独立核验器验证采集归档。这条指令使用合成图像，不需要实体设备。

```sh
PYTHONPATH=. python3 analysis/reimplementation/linux-full-platen-600/verify.py --sane-include /usr/include
```

Debian Bookworm ARM64 在无网络和设备节点挂载的容器中通过。普通和仅 RGB 候选构建的 SANE 共享库各自与改动前逐字节一致。模型中的 RGB 输出仍为 107,314,200 字节，PPM 摘要为 `28b5d925faa51dc96dbd826535f09452022295312f0982b57217987bf94b6389`。

灰度和线稿均按模拟设备实报的 5100 × 7014 输出，并在 EOF 结束。逐字节核对 35,771,400 个灰度像素字节和 4,474,932 个含行末填充的线稿字节。两份原始 PGM 的 SHA-256 均为 `e051b31886a728d31c41fcf1500a168fce080501828e7fa232849747331546f6`。独立核验确认两次采集均正常结束并释放，逐次核验 2,453 个归档文件、2,324 次采集原生调用和 108,418,181 字节证据，含独立复核在内，每次工作进程峰值 RSS 均低于 30 MiB。普通和仅 RGB 构建拒绝新的整平板模式。新候选在裁切／舍入坐标或磁盘预检失败时停在采集前。54 项采集、工作进程和独立核验回归通过。

实际设备灰度行宽、行数、跨度、耗时和同一张原稿的两模式输出仍需现场核对。实体 Gray8 和线稿结果见下方。

## Pi ARMv6 安装候选

Pi 从该修订对应源码构建 `0.1.0~lab58+fullplaten`，同时启用 RGB 与 Gray 候选开关。安装包 SHA-256 为 `64c4073d7425f8e063448cacd9bb5872fa6f0ea3160a0b3fc6d2b46846c9bfd1`，包内共享库为 `b802344f84853983d14e3587ddf2478a18e257d8f1747779cb97c3ea4991f2e9`，核对了 ARMv6 硬浮点、两个工作进程配置档和完整的包内校验表。构建前后的 USB 计数均为 23164，原打印队列继续接单。[原生构建回执](../../../toolchain/windows-driver-lab/pi-lab58-gray.SFhli2/pi-native-build.txt) · [ARM 安装包](../../../toolchain/windows-driver-lab/pi-lab58-gray.SFhli2/m1136-independent_0.1.0~lab58+fullplaten_armhf.deb)

## 实体 600 dpi 整幅灰度

Pi 临时启用 `lab58+fullplaten` 和 lineart10。一次 Grayscale8 取图经 15 个 HTTP 102，227 秒后以 HTTP 200 交付 14,470,692 字节的 8 位灰度 PNG。设备实报 5072 × 7013，作业为 Completed／1 张。独立核验重组 USB 原始图像与同次 PGM，并逐行复核 PNG 的 35,569,936 个灰度样本完全匹配。3,779 项原始文件和回执均通过，确认协议 RELEASE、原生关闭及空共享租约。窗口退出码为 0，原 lab33／lineart5 与打印队列自动恢复。PNG SHA-256 为 `8907d48423ba688ecbaee81001aee1e10cd52d7103f858749b0cf096c7722c8b`。[一次取图与回退回执](../../../toolchain/windows-driver-lab/pi-lab58-gray.SFhli2/pi-physical-gray-window.txt)

## 实体 600 dpi 整幅线稿

同一套 `lab58+fullplaten` 与 lineart10 在第二个独立窗口完成 BlackAndWhite1。经 10 个 HTTP 102，163 秒后以 HTTP 200 交付 473,908 字节的 1 位灰度 PNG。设备实报 5072 × 7013，每行 634 字节，作业为 Completed／1 张。独立核验检查了全部 3,779 项原始文件和回执。按原始 PGM 大小逐位比较，35,569,936 个样本严格符合阈值 128，低于阈值为黑，其余为白。已核对 RELEASE、原生关闭及空租约，窗口退出码为 0，原 lab33／lineart5 与打印队列自动恢复。PNG SHA-256 为 `92e71df021d07ca2b96d8a49bddb120e4e0c81c07c6d5d843aab2b949d537a49`。[一次取图与回退回执](../../../toolchain/windows-driver-lab/pi-lab58-gray.SFhli2/pi-physical-lineart-window.txt)
