# HP LaserJet Professional M1136 MFP 独立开源 Linux 驱动

[![License: GPL v2+](https://img.shields.io/badge/License-GPLv2%2B-blue.svg)](LICENSE)

面向 **Raspberry Pi（ARMv6 / Debian Bookworm armhf）** 的独立开源 Linux 驱动，完全脱离 HP 闭源插件、原厂 DLL 与 HPLIP/hpcups 路径，通过独立 USB 核心为 **HP LaserJet Professional M1136 MFP**（USB `03f0:042a`）提供 **CUPS 打印、SANE / AirSane（eSCL）平板扫描、USB / EWS 设备管理** 以及可复现的 Debian 打包与切换回退方案。

> **当前状态**：最新正式服役版本 **`m1136-independent 0.1.0~lab82+roi1200`** + **`m1136-independent-airsane-lineart 0.4.16+lineart11`** 已在 Raspberry Pi Model B Rev 2 上通过两次原生可复现构建、实机打印/扫描/管理/交替/回退验收、双栈（IPv4/IPv6）AirPrint 免驱发现与 AirScan 联调，并启用开机自动接管正式运行（`dpkg -V` 零漂移）。详见 [验收现状](analysis/reimplementation/linux-deb/ACCEPTANCE.md)。

---

## 核心特性

| 模块 | 独立实现能力 | 实机验收状态 |
| --- | --- | --- |
| **CUPS 打印** | 独立光栅处理、JBIG/ZJS 编码（含 MX=16 即时 ATMOVE）、18 种固定纸型、省墨/Draft/RET、多文档合并、gzip 压缩 IPP（含大小与成员上限、空页选择）、多份逐份/非逐份整理、等待滤镜取消 | 单页 A4 实机出纸与 A/B 多份整理顺序（`ABAB` / `AABB`）已纸面确认，总印次核对一致 |
| **SANE / AirSane 扫描** | 独立 USB 扫描协议（32 字节大端帧）与分块图像处理，支持 75 / 150 / 300 / 600 dpi、亮度/对比度调节、最后像素交付后立即回收暂存、读取/交付阶段取消清理 | 75/150/300 dpi、600 dpi 整平板（RGB8 / Gray8 / 线稿）及 1200 dpi 固定选区（Gray8 与 RGB8 90 秒首帧窗口）均已实机像素级核验通过 |
| **USB / EWS 管理** | 独立只读查询电源设置（`POWERSAVETIME` / `INACTIVEOFFTIME`）、设备状态、累计印次、耗材余量、产品配置与纸盒详情（`--media-details`） | 全部固定只读查询均已实机返回 HTTP 200 并核验释放 |
| **并发与恢复保护** | 打印/扫描/管理共享 USB 租约（`usb.lease`）；断线后基于内核日志与 `dmesg` 轮转回退的受控单次 GET6 恢复；未知结果不盲目重放 | 同窗口 **扫描 → 打印 → 扫描** 交替与断电重连恢复均已实机通过 |
| **打包与运维** | ARMv6 原生可复现 `.deb` 构建（两次构建逐字节一致）、`m1136-cutover` 一键切换/开机自启/回退、全量 `GPL-2.0-or-later` SPDX 与 Debian `copyright` | 离线归档审计通过（`has_package_copyright: true`、`code_without_spdx: []`），实机切换与回退演练通过 |

---

## 仓库结构

```text
.
├── driver_reimplementation/     # 独立驱动核心（Python + 原生 C/C++：JBIG/ZJS、CUPS 滤镜/后端、SANE 后端、libusb 适配、systemd 单元）
│   ├── native/                  # C/C++ 原生组件与 PPD（rastertom1136、pdftopdf、libsane-m1136、libdevice_usb_linux、libscan_usb_linux）
│   ├── systemd/                 # 独立 CUPS / AirSane 服务与 USB 守护单元
│   └── licenses/                # 包级 Debian copyright 与 JBIG-KIT GPL v2 文本
├── tools/                       # 打包构建（build_m1136_linux_deb.py）、发布装配/审计、切换（m1136_cutover.py）、断连恢复、实机验证工具
├── analysis/                    # 协议分析、验收矩阵、各阶段实机报告、操作与构建指南
├── device_protocol.py           # 独立离线协议解析器（状态/页数/耗材/扫描帧）
├── m1136_power_protocol.py      # 电源 PJL 命令生成与回复解析离线原型
├── test_*.py / test_*.c         # 单元测试、离线回归与协议对照测试
└── LICENSE                      # GNU GPL v2（GPL-2.0-or-later）
```

---

## 快速开始

### 1. 在目标 Raspberry Pi（Bookworm armhf）上构建 `.deb`

需要 Python 3.10+、GCC/G++（C++17）、`pkg-config`、`dpkg-deb`、CUPS/SANE/qpdf 与 `libusb-1.0`（1.0.26）开发头文件。详见 [BUILD.md](analysis/reimplementation/linux-deb/BUILD.md)。

```sh
python3 -B tools/build_m1136_linux_deb.py \
  --epoch 1796520000 \
  --version '0.1.0~lab82+roi1200' \
  --full-platen-600-rgb-candidate \
  --full-platen-600-gray-candidate \
  --gray-1200-roi-candidate \
  --output ./m1136-independent_0.1.0~lab82+roi1200_armhf.deb
```

### 2. 安装、切换服务与回退

完整维护步骤、校验和前置条件见 [OPERATOR.md](analysis/reimplementation/linux-deb/OPERATOR.md)。

```sh
# 1) 成对安装独立驱动与 AirSane 伴随包
sudo dpkg -i ./m1136-independent_0.1.0~lab82+roi1200_armhf.deb \
             ./m1136-independent-airsane-lineart_0.4.16+lineart11_armhf.deb
sudo dpkg -V m1136-independent m1136-independent-airsane-lineart

# 2) 切换到独立 CUPS 与 AirSane 服务（默认本机套接字）
sudo /usr/sbin/m1136-cutover activate

# 3) （可选）启用开机自动接管
sudo /usr/sbin/m1136-cutover enable-on-boot

# 检查独立打印队列与 eSCL 扫描状态
CUPS_SERVER=/run/m1136-independent-cups/cups.sock lpstat -p M1136Independent -v
sudo curl --fail --silent --unix-socket /run/m1136-independent-airsane/eSCL.sock \
  http://localhost/eSCL/ScannerStatus
```

如需回退到原有 HPLIP/CUPS 服务：

```sh
sudo /usr/sbin/m1136-cutover disable-on-boot   # 若此前启用过开机接管
sudo /usr/sbin/m1136-cutover rollback
```

### 3. 本地运行离线测试

建议使用 Python 虚拟环境：

```sh
python3 -m venv .venv
.venv/bin/python -m unittest -q \
  test_protocol test_device_protocol test_usb_http \
  tools/test_scan_recover_reconnect.py \
  tools/test_audit_m1136_release.py \
  tools/test_assemble_m1136_release.py
```

### 4. 配置局域网免驱 AirPrint 打印与 AirScan 扫描（可选）

默认仅绑定树莓派本机私有 Unix 套接字。如需在局域网供 macOS / iOS 免驱发现和使用，创建 root 所有、权限 `0644` 的 `/etc/m1136-independent/lan.conf`（建议同时放行 IPv4 子网与 `fe80::/10` IPv6 链路本地地址，以兼容 Apple Bonjour 默认优先走 IPv6 的行为）：

```ini
address = 192.168.100.30
clients = 192.168.100.0/24, fe80::/10
interface = eth0
hostname = printpi.local
ipp_port = 631
escl_port = 8090
```

随后重启独立服务：`sudo systemctl restart m1136-cupsd.service m1136-airsaned.service`。服务启动时会自动将队列设为共享、监听 IPv4/IPv6 并动态向 Avahi 发布免驱 AirPrint 服务（`HP LaserJet M1136 Independent @ printpi`），停止或回退时自动撤回。

- **macOS「图像捕捉」扫描小贴士**：
  - M1136 扫描头光学起点比塑料基准边略偏左约 3–5 mm；扫描**右侧带骑缝章**的 A4 协议时，建议勾选 **`Use Custom Size`**（使用自定尺寸）并将虚线框右边缘拉满至白色区域最右侧（215.9 mm），避免漏扫最右边缘印章。
  - A4 高度（297 mm）已顶满玻璃台物理高度（296.9 mm），选择 `Size: A4` 时请勿将虚线框整体向下拖动超出底边（超界会触发 `InvalidScanTicket`）。

---

## 电源设置协议参考

本项目最早起源于研究 HP M1136 的 EcoSMART 电源管理行为，已从协议层面核实并在 20140317 固件上实机只读验证：

| 功能 | PJL 变量 | 单位 / 常见值 |
| --- | --- | --- |
| Sleep after（休眠延迟） | `POWERSAVETIME` | 分钟：`1 / 5 / 15 / 30 / 60` |
| Auto Off after（自动关机） | `INACTIVEOFFTIME` | 分钟：`0`（Never）、`30 / 60 / 120 / 240 / 480 / 1440` |

离线命令预览与回复解析原型：

```sh
.venv/bin/python m1136_power_protocol.py query-preview
.venv/bin/python m1136_power_protocol.py set-preview --sleep-minutes 15 --auto-off never
```

---

## 范围边界与已知限制

- **目标机型**：仅针对 **HP LaserJet Professional M1136 MFP**（USB 平板一体机）。同家族其他机型的传真、ADF、内建网络接口不在本驱动支持范围内；M1136 的局域网打印与扫描由树莓派上的 CUPS / AirSane 服务提供。
- **高分辨率扩展**：公开 eSCL 发现最高 600 dpi；1200 dpi 固定一英寸选区（Gray8 / RGB8）已完成实机验证，1200 dpi 条带与整平板实机采集、更多非默认纸型/介质实机出纸以及写入中取消等作为后续增量继续跟踪。
- **目标主机与机身安全绑定**：为防止开发验证期间误操作其他 USB 设备，源码中的 USB 适配层与切换/恢复工具默认校验目标树莓派主机名（`printpi`）、USB 拓扑路径（`1-1.3`）及目标机身序列号，运行时扫描模板存放于 `/etc/m1136-independent/sane-template.bin`。若需移植到其他树莓派或另一台 M1136，请在源码中将对应主机名、USB 端口和序列号常量替换为实际设备信息并采集本机 100 字节扫描设置模板后再构建 `.deb`。
- **原厂参考边界**：分析阶段使用的 2012 年原厂 Windows 驱动 CAB（Microsoft Update Catalog `65a29c51-cb7f-4fc7-86f5-d618770875d3`）仅作为本地离线协议与行为参考，**本仓库不包含也不分发任何原厂二进制文件、DLL、CAB 或固件**。

---

## 关键文档

- [GOAL.md](GOAL.md) — 最终目标、交付范围与完成判定标准
- [analysis/reimplementation/linux-deb/ACCEPTANCE.md](analysis/reimplementation/linux-deb/ACCEPTANCE.md) — `lab81` 最新实机验收现状与剩余长尾项
- [analysis/reimplementation/linux-deb/OPERATOR.md](analysis/reimplementation/linux-deb/OPERATOR.md) — Pi 安装、切换与回退操作指南
- [analysis/reimplementation/linux-deb/BUILD.md](analysis/reimplementation/linux-deb/BUILD.md) — ARMv6 原生构建与封存归档装配说明
- [analysis/reimplementation/scan-config/RGB-1200.md](analysis/reimplementation/scan-config/RGB-1200.md) — 1200 dpi RGB8 90 秒首帧窗口分析与实机记录
- [analysis/reimplementation/linux-print-copies-boundary/PHYSICAL.md](analysis/reimplementation/linux-print-copies-boundary/PHYSICAL.md) — A4 多份整理顺序（`ABAB` / `AABB`）实机纸面验收
- [analysis/full-driver/REIMPLEMENTATION-MATRIX.md](analysis/full-driver/REIMPLEMENTATION-MATRIX.md) — 全范围功能验收矩阵
- [DEVELOPMENT.md](DEVELOPMENT.md) / [GIT-WORKFLOW.md](GIT-WORKFLOW.md) — 开发与协作说明

---

## 开源协议

本项目独立驱动代码采用 **GNU General Public License v2.0 or later (`GPL-2.0-or-later`)** 协议开源，详见根目录 [LICENSE](LICENSE) 与包级声明 [driver_reimplementation/licenses/PACKAGE-COPYRIGHT](driver_reimplementation/licenses/PACKAGE-COPYRIGHT)。

- JBIG 编码部分改编自 Markus Kuhn 的 JBIG-KIT 2.2，遵循 GNU GPL v2+，原文见 [driver_reimplementation/licenses/JBIG-GPL-2.0.txt](driver_reimplementation/licenses/JBIG-GPL-2.0.txt)。
- CUPS、SANE、AirSane、libusb、qpdf 等运行时与构建依赖保留各自上游开源协议。
