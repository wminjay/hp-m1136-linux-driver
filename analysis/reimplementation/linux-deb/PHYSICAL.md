# Pi 实机验收与恢复记录

## 当前阻塞：1200 dpi RGB8 中断后的 USB 恢复

只将 **M1136 整机断电再上电**，保持 USB 连接，不需要重启 Pi。保留已暂停的服务、原 `scan` 租约和原 [RGB8 故障回执](../scan-config/RGB-1200.md#1200-dpi-rgb8-首次实体采集)。不能用 USB 地址变化代替同一台设备的新连接证据，也不要手工清空占用。

恢复前，用候选包解出的恢复脚本执行只读检查：参数为原 `root-control` 路径和原 `child.stdout` 的 SHA-256，**不加** `--restore`。须确认设备身份、故障后的连接记录和原租约，再确认旧服务与独立服务均暂停且无待处理的启动任务。只读成功不证明设备已能返回设置。需要实体恢复时，先核对同包的探测器及配套库，然后在该连接上做一次受控 GET6；若返回、身份或关闭未能确认，保留租约且不重放本连接的探测。成功后核对恢复回执、租约和服务，再重新签发 RGB8 配置与采集资格，不沿用失败采集已消费的资格。

lab80 的匹配运行环境已在 Pi 暂存为 `/var/tmp/m1136-recovery-runtime.CSaxwX/unpacked`。无 USB 演练通过，包内脚本以原回执执行只读检查仍未找到新的连接；租约、回执文件、服务和生产版本保持不变。[运行环境](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/pi-runtime.log) · [只读检查](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/pi-readonly-check.txt)

### 使用候选恢复程序，不安装候选包

生产 lab33 不含新版探测器。使用从 Git 复核并暂存到 root 控制目录的 [现场入口](../../../tools/run_m1136_staged_scan_recovery.sh)。它按独立摘要核对 `.deb`，只解包、不调用安装脚本，并在临时 systemd 单元里只读映射候选运行目录。这样恢复脚本启动的探测器和库来自同一包，退出后生产运行目录不变。以下是当前故障的只读调用（从 Pi 执行）：

```sh
sudo -n /bin/sh "$reviewed_launcher" --check \
  "$lab80_deb" 68e7eb15598c3d593e11bdef47048b2ef6aa74ab1ace79cc46a3b58535d32a09 \
  /home/jamie/m1136-driver-builds/scan-capture-package-20261130-223149-26f61e/root-control \
  531e95a0b332f496e894cf35129f835e3d57b40b937c8a9fad1e7672e90337d0
```

只读调用已在 Pi 实机验证，未打开 USB 设备：匹配运行目录检查通过，在没有新连接证据时退出 1，租约 inode、内容、回执、六个服务及安装版本均未变。它仍读取现场 USB 缓存和内核日志，不等同于模拟重连。没有调用 GET6 或发起恢复。[Pi lab80 现场检查](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/pi-readonly-check.txt)

只有打印机重新上电、`--check` 核对通过并确认进入恢复窗口后，才将模式换成 `--restore-legacy`。该模式在同一临时单元内先做只读检查，失败就不执行 `--restore`；通过后由包内恢复程序验证、探测、结算，并且只恢复原 legacy 活跃集，不切换独立服务。此模式尚未实机运行。若 SSH 中断，先检查入口输出中的单元和原 `root-control` 记录，不认为单元已退出，不盲目重启；暂存目录不会自动删除。

## 恢复后的 A4 份数与顺序检查

先完成回执绑定的设备恢复，再进入候选打印窗口。[A/B 纸面样张](../linux-print-copies-boundary/PHYSICAL.md)分别核对两份逐份整理和非逐份整理，不能以 CUPS 完成或页数计数代替逐张观察。[已打印标尺样张](../print-cups-single-sheet/GEOMETRY.md)用于另行测量横纵缩放和纸边定位，无需为测量重新出纸。

## lab55 和 lineart8 临时实机验收

保留已准备的封存 150 dpi 灰度采集作为静置后的首个 USB 事务。它验收并释放资源后，另开窗口，用 lab55 和 lineart8 验证一份已知原稿的 eSCL 灰度图。eSCL 回退后可另开全停服务的暂停窗口，做两次只读 EWS 查询。

## 静置结束和窗口预检

本轮静置最终回执已通过。下方记录的 `20261130-163916-faa6ab` 已在启动扫描进程前消费，根入口因打印接口 1.0 仍绑定 `usblp` 停止。修订后的 `20261130-195216-ea541e` 使用同一静置回执完成实体 150 dpi 扫描，独立核验器得到 144 × 150 灰度图和已确认的接口释放。原队列在重新核对 USB 身份及占用后恢复。两个静置入口均已消费，后续采集使用各自的新窗口。[静置、扫描和服务恢复回执](../linux-cutover/IDLE.md#五小时回执及首次采集入口)

1. 等 `m1136-idle-observation-1796049950.timer` 写完结束样本。在首个封存采集前，用下方比较工具复核样本和当前缓存。通过后执行 [绑定同一静置回执的 150 dpi 封存采集包](../../../toolchain/windows-driver-lab/pi-post-idle-sealed.bGRmq6/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-163916-faa6ab/ssh.stdout)。确认报告记录 `post-idle-confirmed`、完整图像、已核验 RELEASE、原生关闭和旧服务恢复。[静置观察](../linux-cutover/IDLE.md) · [封存采集入口](../../../tools/scan_pi_capture_execute.py)

   ```sh
   idle=/var/tmp/m1136-natural-idle.ev45zH
   check=/var/tmp/m1136-idle-check-8e91869.py
   printf '%s  %s\n' def7133eea803160d14e086273b4613a8fc3eb22b992426a75805d55430315d2 "$check" |
     sha256sum -c - &&
   sudo -n /usr/bin/python3 -I -B "$check" \
     --compare "$idle/before.json" "$idle/after.json" --check-current
   ```

   Pi 比较通过后，从本机仓库根目录启动已复核的包，原稿使用已经确认的非敏感来源。

   ```sh
   (
     cd toolchain/windows-driver-lab/pi-post-idle-sealed.bGRmq6/builder
     PYTHONPATH=. python3 -B -m tools.scan_pi_capture_execute \
       --prepared analysis/reimplementation/scan-usb/capture-entry-prep/20261130-163916-faa6ab \
       --source-kind non-sensitive
   )
   ```

   已用与 Pi 暂存脚本 SHA-256 一致的观察器运行命令行边界对照。恰好五小时通过。传输计数、连接、开机改变，早一毫秒及缺结束回执均未产生通过结果。[观察器命令行回执](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/post-idle-check-cli-validation.txt)

2. 为候选窗口重新运行同一观察工具，不传比较参数。开机、端口 inode 和 USB 地址应一致，允许既有封存扫描产生的 URB 增量。记录新值并确认整个候选窗口使用同一连接。历史基线为开机 `df164355-ad65-47a6-82a0-f043ba28e8c0`、inode 17661、地址 4、86 次 URB。固定端口 `1-1.3` 应为 VID:PID `03f0:042a`、序列号 `000000000QHDAGR6PR1a`，描述符 SHA-256 为 `e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20`。此处 eSCL 是后续采集。 [缓存观察器](../../../tools/m1136_idle_observation.py)
3. 暂停客户端提交。旧 `cups.socket`、`cups.path`、`cups.service` 应为 active，旧 `airsaned.service` 和两个独立服务应为 inactive，六个 unit 无待处理作业。核对 `HP_M1136` 空闲并接收作业、无未完成作业，独立 CUPS spool 无输入文档。核对 `/var/lib/m1136-independent/usb.lease` 为常规文件、持有独占 `flock -n` 时为空，随即释放锁。USB 字符节点的 `fuser` 应退出 1 且无输出。确认 print 状态无 `device.pending`，cutover 无 `current.json`、`boot.json`、`boot-restoring.json`，且没有独立 `lan.conf`。
4. 核对当前安装 lab33 和 lineart5，且 `dpkg --audit` 与 `dpkg -V m1136-independent m1136-independent-airsane-lineart` 均为空。保存旧队列、unit 活跃集和静态配置、USB 与租约 inode、打印尝试清单及摘要。以 `cp -p` 在 root 私有目录备份 `/var/lib/m1136-independent-cups/config/printers.conf` 和同目录的 `ppd/M1136Independent.ppd`。预先核对两份回滚包、两个候选包、已知非敏感原稿或空玻璃台，以及原始帧核验所需的 Pillow 和脚本。 [实测临时切换与回退](../../../toolchain/windows-driver-lab/pi-linux-lab40.P5LAZy/pi-verify-live-retry.log)

## 安装并切换

静置期间的只读预检已核对四个包、已安装的 `libqpdf29`、旧软件包完整性、服务活跃集、队列、空租约和无 USB 持有者。地址仍为 4，URB 计数仍为 86。切换前按同样检查取得窗口时点的新快照。[Pi 预检回执](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-physical-readiness-root.txt)

常规 lab56 和 lineart9 的额外现场预检同样通过。它使用这组候选和原有两份回退包，生产队列为空闲，空租约及 USB 连接复核通过。该结果为另行安排的实际 eSCL 亮度与对比度窗口确认包及现场准备。[lab56／lineart9 预检回执](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-physical-readiness-new-pair.txt)

Pi 的 root 私有回退快照保存了独立队列配置和 PPD，以及旧服务、软件包、打印尝试和租约信息。将两份配置复制到另一私有目录作回退演练，逐字节比对，并核对文件模式、所有权和修改时间。另以普通用户载入从 lab56 解出的实际切换和状态模块，18 项离线切换模型通过。现场运行前仍需重新记录实时活跃集和 USB 缓存。[回退文件演练](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-rollback-copy-rehearsal.txt) · [Pi 包内切换模块模型](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-lab56-cutover-model.txt)

```sh
old_driver=/var/tmp/m1136-airsane-cancel.PUjhVa/m1136-independent_0.1.0~lab33_armhf.deb
old_escl=/var/tmp/m1136-airsane-session.dWRtKh/m1136-independent-airsane-lineart_0.4.16+lineart5_armhf.deb
new_driver=/var/tmp/m1136-lab55.i2bu1G/m1136-independent_0.1.0~lab55_armhf.deb
new_escl=/var/tmp/m1136-escl-regions.jNe7Op/m1136-independent-airsane-lineart_0.4.16+lineart8_armhf.deb
printf '%s  %s\n' \
  4ac47b13c750c81be8b4b205ff89e7319de474c40e045161dced38eb92299de9 "$old_driver" \
  b0f002e2bb4ae3671ad6ef077bc2230476a9b0558287d755d1260474a5d14c2f "$old_escl" \
  870e85ce4964ce1bd49cab26a167db99549690d526409befe70ed95003b0ebb5 "$new_driver" \
  9643d7d45db75761525bb57ef04175f7aa2108753705540c42d498dccc52d340 "$new_escl" |
  sha256sum -c -
```

四项匹配后以 root 执行 `dpkg -i "$new_driver" "$new_escl"`。核对版本 `0.1.0~lab55` 和 `0.4.16+lineart8`，以及空的 `dpkg -V m1136-independent m1136-independent-airsane-lineart` 与 `dpkg --audit`。运行 `/usr/sbin/m1136-cutover activate`。核对仅两个独立服务 active，私有 CUPS 套接字 `/run/m1136-independent-cups/cups.sock` 上的 `M1136Independent` 使用 `m1136usb:/printer` 且无未完成作业，私有 eSCL 套接字 `/run/m1136-independent-airsane/eSCL.sock` 的 `ScannerStatus` 为 Idle 且无非终态作业。重新核对相同开机、USB 连接和空租约。[成对安装与降级回执](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-lifecycle.txt)

## 一次 eSCL 作业

lab55／lineart8 切换完成后，从 Pi 执行暂存的单次入口。入口检查包版本、AirSane 摘要、服务、同一 USB 连接、空闲队列及空租约，再向私有套接字提交 150 dpi 灰度选区 `[100,100,300,300]` 和一次 `NextDocument`。以前该选区设备实报 296 × 300，本次以回报的几何为准。[历史灰度选区](../linux-airsane-service/REPORT.md) · [root 暂存回执](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/physical-escl/pi-root-stage.txt)

```sh
sudo -n /bin/sh -eu -c '
  cd "$1"
  printf "%s  %s\n" 38f80557ce76f77a82d3ecafe3af1288d96cae2a4e3e3eed0af6164747a5061a SHA256SUMS |
    sha256sum -c -
  sha256sum -c SHA256SUMS
  /bin/sh "$1/scan-once.sh" "$1" "$2"
' sh /var/tmp/m1136-live55-escl.tQCuPa non-sensitive
```

入口核对最终 HTTP 200、PNG 长度、作业 Completed／1 张及重新空闲。唯一新建的 `capture-*` 中，核验器重组原始帧，逐像素对照 PGM 和 PNG，并核对 GET、LOCK、SET、START、RELEASE 及原生关闭。现场文件保留在 Pi 私有目录。Pi 的私有套接字演练已用历史原帧复验一个 POST、一个 NextDocument 及前后状态，并核对了 102 后的完整响应。[单次入口](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/physical-escl/scan-once.sh) · [私有套接字演练](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/physical-escl/pi-http-rehearsal.txt)

## 回退 eSCL 服务

先确认同一开机、USB 租约为空且无未完成打印或扫描作业。在候选工具仍安装时执行 `/usr/sbin/m1136-cutover rollback`，核对 `legacy-restored`、原有活跃集和归档回执。若切换失败后已自动恢复，核对同样的证据。如守护条件阻止回退，保留占用、候选包和现场回执。

## 可选 EWS 暂停窗口

保留 lab55／lineart8，确认 eSCL 已回退，两个独立服务均为 inactive。复用已在 lab40 实测的管理暂停顺序。保持客户端停止提交，确认旧队列无未完成作业、旧 AirSane 已停止、USB 仍为同一连接且租约为空。执行 `systemctl stop cups.socket cups.path cups.service` 后，核对全部六个相关 unit 均为 inactive、无待处理作业，USB 节点无持有者。管理入口自身还会检查四项旧服务、设备身份和共享租约。[实测暂停、查询与恢复](../../../toolchain/windows-driver-lab/pi-linux-lab40.P5LAZy/pi-verify-live-retry.log) · [管理入口](../../../tools/management_once.py)

以 uid 1000 的 `jamie` 各执行一次 `m1136-management --product-config --address "$address" --output "$ews_config" --execute` 和 `m1136-management --product-usage --address "$address" --output "$ews_usage" --execute`。两个输出路径分别使用私有父目录下尚不存在的子路径。每次核对退出码、计划中的一条固定 GET、私有原始 HTTP 回包、重算值和接口释放。完整 404 或 XML 诊断按设备结果记录。第一条查询结算且共享租约再次确认为空后才执行第二条。查询结束且已提交的请求均结算后，用 `systemctl start cups.socket cups.path cups.service` 恢复原活跃集并核对队列空闲。如出现未结算占用，保留现场并暂停后续查询和服务恢复。 [回执校验](../../../tools/management_verify.py) · [两条固定 GET](../../../driver_reimplementation/management_protocol.py)

lab56 已按此顺序从隔离解包目录完成两项查询，窗口无需安装或替换现用软件包。以 root 解包保留原生库的安装态属主及权限，普通用户执行包内 Python 管理入口并显式使用系统共享租约。两次取得 HTTP 200，原 CUPS 状态复原。[实体查询及恢复](../management-usb/REPORT.md#lab56-产品配置和总印次的实体-usb-验收)

## 恢复旧软件包

待独立服务停止、控制回执归档、原活跃集已恢复且 USB 已结算后，还原备份的独立队列与 PPD，执行 `dpkg -i "$old_driver" "$old_escl"`。

最后核对 lab33、lineart5、`dpkg -V`、`dpkg --audit`、原始活跃集、unit 配置和队列摘要。旧 CUPS `HP_M1136` 应空闲、接收作业，打印尝试清单和摘要应与窗口前一致。检查相同 USB 连接和原 lease inode，长度为零。 [切换与回滚语义](../linux-cutover/REPORT.md)

## lab56 与 lineart9 的实体色调窗口

在静置后首次采集结算、原服务恢复并核对同一 USB 连接后，使用常规 lab56 和 lineart9 开独立窗口。沿用本页的包核对、队列备份、切换和回退顺序，并使用 lab56 的两份候选摘要和原有回退包。Pi 上的 root 私有暂存目录为 `/var/tmp/m1136-live56-tone.SHmoKC`。已核对四份暂存文件、Shell 与 Python 语法及 Pillow，入口尚未消费。[候选和回退包摘要](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-physical-readiness-new-pair.txt) · [root 暂存回执](../../../toolchain/windows-driver-lab/pi-lab56-escl-tone-physical.aqKPdv/pi-root-stage.txt)

单次入口使用同一非敏感原稿，提交 150 dpi 两英寸 Gray8 选区。亮度和对比分别为 eSCL 500 和 317。它核对实际服务和包内程序，随后只取一次文档。核验器先取得完整 USB 采集、RELEASE 和原生关闭证据，再用原始 PGM 和独立参考表逐像素复核 PNG。`passed` 证明两个调节项，`inconclusive-insufficient-tone-witnesses` 表示像素符合预期且样本不足以区分两项。后者保留正常完成回执。`mismatch` 仍保留私有核验文件供诊断。离线重复调用未产生 HTTP 请求。[预置入口](../../../toolchain/windows-driver-lab/pi-lab56-escl-tone-physical.aqKPdv/README.md) · [八个离线场景](../../../toolchain/windows-driver-lab/pi-lab56-escl-tone-physical.aqKPdv/local-http-rehearsal.txt)

该入口已在实际 lab56／lineart9 窗口使用一次并通过，后续回退恢复 lab33／lineart5 及原 CUPS 活跃集。[实体色调与释放](../linux-airsane-service/TONE.md#lab56-和-lineart9-的实体灰度色调) · [回退回执](../../../toolchain/windows-driver-lab/pi-lab56-escl-tone-physical.aqKPdv/pi-physical-window.txt)

## 高分辨率独立采集

静置后的采集释放 USB 并恢复原服务后，重新封存了 600 dpi 整平板、1200 dpi 配置和 1200 dpi 采集。三个入口采用 `b08d775` 的扫描接口及跨传输身份检查。Pi 对准备程序运行 48、66 和 48 项模型。执行前核对同一开机、设备地址 4、原打印服务及空租约。600 dpi 输出目录须有至少 576 MiB 和 34,000 个空闲 inode。[工作区和 USB 状态](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/pi-before-highres-captures.txt)

600 dpi RGB8 使用 `20261130-200052-87890b`。已完成一次实体整平板采集，输出 5072 × 7013 RGB8 PPM，独立核验了全部原始档案，协议释放及原生关闭均获确认，原 CUPS 活跃集已自动恢复。[600 dpi 准备回执](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-200052-87890b/ssh.stdout) · [实体扫描](../linux-full-platen-600/REPORT.md#实体-600-dpi-rgb8-整平板)

1200 dpi 配置包为 `20261130-200307-a08107`，采集包为 `20261130-200406-9576e4`。两包的原生库及完整 SET 摘要相同，采集包通过 `qualified_by` 精确绑定配置包。配置先验证 GET、LOCK、SET 和 RELEASE，恢复旧服务后复核资格回执和设备，再运行采集。[配置准备](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/builder/analysis/reimplementation/scan-config/preparation/20261130-200307-a08107/ssh.stdout) · [采集准备](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-200406-9576e4/ssh.stdout) · [配对和程序摘要](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/local-1200-new-pair-review.txt)

配置及采集均已各执行一次并通过，实际得到 1200 × 1200 的灰度 PGM，原 CUPS 自动恢复。[设备回执](../scan-config/REPORT.md#1200-dpi-实机资格与采集)

以下命令保留为操作记录。

```sh
PYTHONPATH=. python3 -B -m tools.scan_pi_configure_execute \
  --prepared analysis/reimplementation/scan-config/preparation/20261130-200307-a08107
```

配置成功且服务恢复后执行采集入口。

```sh
PYTHONPATH=. python3 -B -m tools.scan_pi_capture_execute \
  --prepared analysis/reimplementation/scan-usb/capture-entry-prep/20261130-200406-9576e4 \
  --source-kind non-sensitive
```

## 600 dpi 彩色整平板 eSCL 窗口

`lab56+fullplaten` 与 lineart9 从实际安装包临时启用。以零偏移、宽 2550、高 3507、双轴 600 dpi 的 RGB24 票据获取一次 PNG。HTTP 200 交付后，作业已不在 ScannerStatus 列表，流程退出 1。随后核对空租约，自动回退 lab33／lineart5 和原打印队列。回退后独立读取既有证据，复核全部图像字节和 USB 释放。修正版 lineart10 复验核对了 133 秒时的 Processing／0 张和完整取图后的 Completed／1 张，以及 5072 × 7013 的实际像素。独立的只读状态观察器补齐了首个脚本的 XML 命名空间错误。两轮均已恢复原队列。[修正版实体复验](../linux-airsane-service/JOB-RETENTION.md#600-dpi-整幅实体复验)[取图、失效及回退](../linux-full-platen-600/REPORT.md#实体-600-dpi-rgb8-经-escl-完整交付)

## lab70 候选的现场预检

已在 Pi 核对 lab70／lineart11 候选、lab33／lineart5 回退包和已安装版本。六个打印／扫描单元仍处于停用状态，USB 租约保留 `scan` 标记。使用从 lab70 解包的恢复程序和原 1200 dpi RGB8 故障回执进行只读检查；内核日志没有可核验的后续断开、重连记录，程序退出 1，原租约摘要一致。没有清除租约、发送 GET、启动服务或打印。现场验收须等打印机整机重新上电、Pi 记录新连接，并在原回执下确认一次设置读取与关闭后再继续。不要重用已消费的彩扫资格。[包版本和摘要](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/pi-physical-preflight.txt) · [当前服务和租约](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/pi-physical-preflight-diagnostics.txt) · [只读恢复检查](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/pi-scan-recovery-check.txt) · [原故障回执](../scan-config/RGB-1200.md#1200-dpi-rgb8-首次实体采集)

用 lab71、lab72 的包内恢复程序复查同一现场回执，仍未找到可核对的后续 USB 重连。两次均退出 1，租约摘要和生产包版本未变。无需为这个操作重启 Pi；先把打印机整机断电再上电。[lab71 只读复查](../../../toolchain/windows-driver-lab/local-gzip-budget/pi-scan-recovery-check.txt) · [lab72 只读复查](../../../toolchain/windows-driver-lab/local-cups-cancel-wait/pi-scan-recovery-check.txt)

## lab75 恢复探测器的暂存与检查

生产 `lab33` 没有新版恢复程序会调用的 `/usr/lib/m1136-independent/scan-reconnect-probe`。只读预检不调用这个入口，因此只读成功也不能证明恢复运行环境齐备；不要仅从候选解包目录取 Python 恢复程序后直接加 `--restore`。一次不确定的探测会消耗当前连接的尝试记录，不能以反复运行探测排错。

[暂存与演练工具](../../../tools/verify_m1136_scan_recovery_runtime.sh) 用已核验的 lab75 包在 Pi 创建了 root 所有的 `/var/tmp/m1136-recovery-runtime.7n8I1o/unpacked`。隔离单元只读映射包内运行目录到探测器使用的绝对位置，隐藏 USB 设备和缓存目录。核对了映射后的探测器与原生库、恢复程序的命令行，以及 `saned` 账号下无效租约 fd 返回 `setup`／退出 2。前后的生产包版本、服务状态及调用 ID、租约摘要一致。没有发送设置 GET，也没有解除占用。[Pi 演练](../../../toolchain/windows-driver-lab/local-lab75-recovery-runtime/pi-rehearsal.txt)

恢复前须先把打印机整机断电再上电，确认有可验证的新连接。之后使用同一包的恢复程序做只读检查，再复核探测器、原生库及原回执；实体恢复必须使用成套的新版运行环境，不能把隐藏 USB 的演练当作恢复。此轮只读检查仍报告缺少新重连，原占用保留。后续源码已在写入尝试记录前检查探测器及其配套库，这项保护未打入封存 lab75。[运行环境检查](../linux-scan-reconnect-retry/REPORT.md#尝试记录之前核对探测运行环境) · [只读检查](../../../toolchain/windows-driver-lab/local-lab75-recovery-runtime/pi-readonly-check.txt) · [恢复结算规则](../linux-scan-reconnect-retry/REPORT.md#活动扫描恢复的设置请求重试)

lab76 已将这项保护打包。包内探测器、原生库和恢复脚本成套暂存在 Pi 的 `/var/tmp/m1136-recovery-runtime.u8MK6B/unpacked`；无 USB 的隔离对照核验了缺失运行目录拒绝、匹配运行目录通过。生产仍在 lab33／lineart5；lab76 只读复查也没有找到新的 USB 重连记录，租约未清除。实际恢复仍须在打印机重新上电后核对同一设备与原故障回执。[lab76 包内对照](../../../toolchain/windows-driver-lab/local-lab76-recovery-guard/pi-guard.log) · [只读复查](../../../toolchain/windows-driver-lab/local-lab76-recovery-guard/pi-readonly-check.txt)

lab77 的更新环境成套暂存在 Pi 的 `/var/tmp/m1136-recovery-runtime.FQeUON/unpacked`。包内恢复脚本也通过租约替换、改写和恢复意图边界的无 USB 回归。现场只读复查仍无新的 USB 重连，原占用保留；不得直接用旧探测结算清除占用。[lab77 包内回归](../../../toolchain/windows-driver-lab/local-lab77-lease-generation/pi-model.log) · [只读复查](../../../toolchain/windows-driver-lab/local-lab77-lease-generation/pi-readonly-check.txt)

lab78 的同包恢复程序、探测器及原生库已由 root 暂存在 `/var/tmp/m1136-recovery-runtime.QrMGCY/unpacked`。无 USB 演练验证缺失运行目录时拒绝、匹配时通过，`saned` 的无效租约 FD 在访问 USB 前被拒；生产状态和原租约均未变。暂存目录只供后续核对，演练脚本不是实体恢复入口。[lab78 演练](../../../toolchain/windows-driver-lab/local-lab78-delivery-cancel/pi-runtime.log)

## 采集结果不确定时

本机 SSH 结束后，如未收到完整回执，先从 Pi 只读核对相应准备包的 `root-control/events.jsonl`、现有采集进程及服务状态。已有 `root-control` 的包记录了一次消费，保留控制目录和该次输出。事件为 `pre-spawn-services-restored` 时，复核原有服务活跃集及设备身份。事件为 `window-finished` 时，按 `known-scan-normal`、已确认 RELEASE、原生关闭及服务恢复判断能否进入下一个窗口。[一次性入口及事件](../../../tools/scan_capture_root.py) · [独立回执校验](../../../tools/scan_capture_verify.py)

看到 `child-spawn-intent` 后，如采集仍在运行就等待原进程结算。若已结束但缺少完整验证，保持窗口暂停并保留原 USB 租约及回执。子进程退出码为 0 仍须取得所需证据。发生真实断连时，按已有恢复流程核对同一设备的事件及原扫描阶段。[断连恢复流程](../linux-scan-reconnect-retry/REPORT.md) · [缺回执与重复执行回归](../../../tools/test_scan_capture_root.py)
