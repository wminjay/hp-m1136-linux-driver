# 独立 CUPS 信封纸型和手动进纸

PPD 0.5 增加 Monarch、DL、#10、C5 和 B5 五种信封纸型、Envelope 介质和 Manual 进纸。纸张、可打印区和进纸编号来自 SHA-256 为 `30ebe9d9e2d9edc4e7b4af229be81613982065da1d85e3edf02004acef0ab3cb` 的 M1136 HPLIP PPD。Windows SDD 及现有 ZJS 映射核对纸型号和介质编号 267。自动与手动进纸分别写入 ZJS 7 和 2，旧 PPD 留空的光栅进纸字段仍解析为自动。纸型、介质与纸源逐页独立传递。[M1136 原厂 PPD](../../reference-source/hplip-3.22.10+dfsg0/ppd/hpcups/hp-laserjet_professional_m1136_mfp.ppd) · [Windows 字段映射](../print-zimf-job/MODE.md) · [独立 PPD](../../../driver_reimplementation/native/m1136-cups.ppd)

| 纸型 | ZJS 编号 | Bookworm 和 macOS 光栅 | Ubuntu 光栅 | 对齐后 JBIG 宽度 |
| --- | ---: | --- | --- | ---: |
| Monarch | 96 | 2025 × 4242 | 2025 × 4242 | 2048 |
| DL | 27 | 2298 × 4938 | 2298 × 4938 | 2304 |
| #10 | 81 | 2275 × 5500 | 2275 × 5500 | 2304 |
| C5 | 91 | 3625 × 5208 | 3627 × 5210 | 3648 |
| B5 | 100 | 3958 × 5708 | 3958 × 5706 | 3968 |

滤镜精确核对纸张整数点值与光栅宽高。DL 的点值在 Bookworm 和 Ubuntu 为 312 × 624，在 macOS CUPS 为 311 × 623。后端将 ZJS 纸型和对齐后尺寸一起核对，再比较 JBIG 头。Monarch 与 JB5 共用 96，当前编号 96 仅接受已验证的 Monarch 几何。[滤镜](../../../driver_reimplementation/native/print_cups_filter.c) · [后端](../../../driver_reimplementation/print_cups_usb.py)

本地 Linux aarch64 在私有目录分别运行 Bookworm CUPS 2.4.2／cups-filters 1.28.17／Ghostscript 10.00 和 Ubuntu CUPS 2.4.16／cups-filters 2.0.1／Ghostscript 10.06，另在 macOS 使用系统 CUPS。三套实际 CUPS 分别生成光栅，原生滤镜编码并经 USB 后端校验，JBIG-KIT 再逐行核对像素、无效末位和填充。A4、Letter、Legal 的默认输出与 0.4 版滤镜和 PPD 逐字节一致，分别为 503、503、535 字节。混合作业保留各页配置。错误纸张尺寸、源编号、手动进纸标志与介质使整个作业零输出。65 项相关回归、12 种介质和原有省墨／RET 组合验证通过。[验证脚本](validate.py)

从 `6ece81a` 提取基线 PPD 和滤镜 C 文件。基线滤镜与候选使用同一份 `print_job.c` 和 `driver_reimplementation/native` 下的头文件。独立 JBIG 解码器输出无文件头的像素行。

```sh
PYTHONPATH=. python3 analysis/reimplementation/linux-print-envelopes/validate.py \
  --filter /path/to/rastertom1136 --decoder /path/to/raw-jbig-decoder \
  --baseline-ppd /path/to/m1136-0.4.ppd --baseline-filter /path/to/rastertom1136-0.4
```

私有目录运行实际队列准备脚本，确认全新队列、原样 0.2／0.3／0.4 模板的升级、重复运行、管理员改版及符号链接。Linux `cupstestppd` 在跳过系统滤镜路径检查后通过，并提示 B5 的原厂选项名 `EnvB5` 与 Adobe 标准名 `EnvISOB5` 的差异。实体进纸、纸面几何与各介质组合仍待验证。[队列准备脚本](../../../tools/m1136_cups_prepare.sh)

Pi ARMv6 用真实 CUPS 及 lab50 包内滤镜通过同一验证。五种信封均保留预期的光栅、行填充、ZJS 纸型、手动进纸编号 2 和介质 267。三种旧纸型默认作业与 lab49 逐字节一致。混合作业和坏页原子拒绝通过，USB 传输计数仍为 86。[ARMv6 离线回执](../../../toolchain/windows-driver-lab/pi-linux-combined50.vXK5ic/pi-envelopes.txt)

私有 Bookworm CUPS 调度器接受了由 IPP `media-col` 提交的 DL 标称尺寸 11000 × 22000、Envelope 和 Manual。IPP 与 PPD 路径给出同一光栅页头和 ZJS 纸型、进纸及介质。在开关 `ipp-attribute-fidelity` 的对照中，设为 false 或设为 true 并指定 `print-scaling=none` 时，像素和 ZJS 与 PPD 路径逐字节一致。严格请求省略缩放或指定 `auto` 时，该夹具的 `pdftopdf` 选用 `fit`，差异出现在 JBIG 图像数据。能力查询分别公布信封、纸源和标准 DL 名称，`media-col-database` 回报 PPD 换算后的尺寸 10998 × 21996，并省略介质和纸源的组合。[IPP 复验](../../../toolchain/windows-driver-lab/local-ipp-envelope.20261130/replay-receipt.txt) · [ZJS 字段及数据比对](../../../toolchain/windows-driver-lab/local-ipp-envelope.20261130/compare.txt)
