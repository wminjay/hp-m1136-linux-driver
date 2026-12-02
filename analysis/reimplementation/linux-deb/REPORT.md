# Pi 独立驱动 Debian 安装候选

## 当前 Pi 验收组合

当前验收归档为 lab80+roi1200／lineart11，生产及回退仍为 lab33／lineart5。[验收归档](../../../toolchain/windows-driver-lab/linux-armhf-lab80-candidate/m1136-independent-armhf-lab80-lineart11-candidate.tar.gz) · [操作指南](OPERATOR.md)

### lab80 的扫描恢复预检

Pi ARMv6 从 `d1b1153` 两次原生重建，安装包与对应源码归档逐字节一致；90 个包内常规文件中只改变恢复程序的两份副本，归档的 77 个源码文件与该提交一致。与 lineart11 的成对隔离安装、回退、依赖保护和卸载通过。[构建](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/pi-build.log) · [成对验证](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/pi-pair.log) · [载荷](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/payload-audit.txt)

解包的恢复程序在 Pi 通过 67 项无 USB 回归：只读检查与实际恢复共用服务暂停条件，持有者检查期间的同地址重连、服务任务或租约改写均拒绝。另用成套运行环境在现场只运行 `--check`，确认探测器和库存在，但内核仍缺故障后的新重连记录；退出 1，原租约、原回执、六个服务状态及生产包版本不变。[包内回归](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/pi-model.log) · [运行环境演练](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/pi-runtime.log) · [只读现场](../../../toolchain/windows-driver-lab/local-lab80-scan-readiness/pi-readonly-check.txt)

Mac 与 Pi 从同一 Git 清单分开装配，归档与审计输出逐字节一致，九项解包校验通过。归档 SHA-256：`c8833aeaa00cead233098e647ef2508f8e836e51be052967e27eff2b4f0962d1`。未执行实体 GET6、1200 dpi 彩扫复测或生产切换，许可仍待核对。[重建命令](BUILD.md#reassemble-a-sealed-candidate) · [Pi 独立装配](../../../toolchain/windows-driver-lab/linux-armhf-lab80-candidate/pi-assembly.txt)

#### lab80 共享租约回放

[验证入口](../../../tools/verify_m1136_shared_lease.py)从校验过的 lab80 解包树加载 CUPS 后端的 `write_once`、SANE 采集 worker 和 EWS 管理执行入口，用 Pi 上的 `lp`、`saned`、UID 1000 三个账户分别进入同一份临时 root 所有租约。暂存树在独立 systemd 单元中只读映射，隐藏 USB 字符设备与 sysfs，禁用生产网络。空租约对照中，三个入口都持锁走到各自下一步的测试停点；不运行后续原生调用。扫描测试替换机型缓存和现场配置，不运行 AirSane HTTP 层；打印测试输入已知合法的合成 ZJS，不运行 CUPS 调度器。

Pi ARMv6 共通过 21 项入口／状态组合（3 项空租约对照、18 项拒绝），本机另通过 93 项相关回归。活跃持有者与 `print`、`scan`、`scan-query`、`scan-settings`、`management` 五种未清标记分别回放。打印及管理区分内核文件锁忙和遗留标记，扫描 worker 统一返回忙。检查私有租约身份、修改时间和字节不变，无新扫描目录、管理收据或打印尝试。生产租约元数据及摘要、服务状态和安装版本另作前后比较，不用生产租约运行夹具。[Pi 回放](../../../toolchain/windows-driver-lab/local-lab80-shared-lease/pi-final.log)

### lab79 的扫描恢复落盘检查

Pi ARMv6 从 `2ccb73b` 对应源码两次原生构建，安装包与源码归档逐字节一致。90 个常规包内文件中仅恢复脚本的两个安装副本改变，77 个归档源码文件与该提交逐字节一致。与 lineart11 成对隔离升级、回退、依赖保护及卸载均通过。[构建](../../../toolchain/windows-driver-lab/local-lab79-recovery-publication/pi-build.log) · [生命周期](../../../toolchain/windows-driver-lab/local-lab79-recovery-publication/pi-pair.log) · [载荷核对](../../../toolchain/windows-driver-lab/local-lab79-recovery-publication/payload-audit.txt)

从包内提取的实际恢复脚本在 Pi 的无 USB 单元通过 63 项回归，包括探测尝试、探测结算、恢复意图处的四个时序场景。同包运行环境的缺失拒绝、匹配许可及无效租约 FD 在 USB 前拒绝也已复核。以原故障回执只读检查仍未找到新的重连；原租约、回执、服务状态和生产包版本未变。[包内回归](../../../toolchain/windows-driver-lab/local-lab79-recovery-publication/pi-model.log) · [运行环境](../../../toolchain/windows-driver-lab/local-lab79-recovery-publication/pi-runtime.log) · [只读核对](../../../toolchain/windows-driver-lab/local-lab79-recovery-publication/pi-readonly-check.txt)

归档 SHA-256 为 `8fb6e865f56ce9ef73d6f4a8096a9525e18ca9ecb8e46f224e44307607bdd29f`，两次装配一致，九项解包校验通过，Mac 与 Pi 审计结果一致。未执行实体恢复、彩扫复验或生产切换；公开发行许可仍待核对。[归档审计](../../../toolchain/windows-driver-lab/linux-armhf-lab79-candidate/release-audit.json)

lab79 的装配入口、9 项输入清单及外层摘要已纳入 Git。Mac 和 Pi ARMv6 分别从原始安装包、回退包、源码、构建输入及 Git 中的说明和票据重建，结果与封存归档逐字节一致。两平台各通过 9 项装配与审计测试；更改输入、错误外层摘要及已存在的输出都会拒绝发布。[重建命令](BUILD.md#reassemble-the-sealed-lab79-candidate) · [Pi 重建](../../../toolchain/windows-driver-lab/local-lab79-recipe/pi-tests.txt)

### lab78 的扫描交付取消候选

Pi ARMv6 从 `5fe22be` 对应源码两次原生构建，安装包和源码归档逐字节一致。90 个包内文件中仅 SANE 工作进程有变；隔离升级、回退、依赖保护和卸载全部通过。[构建](../../../toolchain/windows-driver-lab/local-lab78-delivery-cancel/pi-build.log) · [生命周期](../../../toolchain/windows-driver-lab/local-lab78-delivery-cancel/pi-pair.log) · [载荷核对](../../../toolchain/windows-driver-lab/local-lab78-delivery-cancel/payload-audit.txt)

Pi 隔离单元使用解包的工作进程通过 9 项测试，包含交付首块像素后注入 SIGTERM；另用解包的 SANE 库及合成工作进程，验证部分帧后退出 130 不发布图像、不留暂存描述符，同句柄可复扫。`scanimage` 的全平板线稿回放仍输出精确的 4,319,400 字节 PBM 像素。均为无 USB 测试。[包内工作进程](../../../toolchain/windows-driver-lab/local-lab78-delivery-cancel/pi-worker.log) · [包内 SANE](../../../toolchain/windows-driver-lab/local-lab78-delivery-cancel/pi-sane.log)

归档 SHA-256 为 `f94df4cbc867a46af47fd13327a3b90aa599caf98513eb1240262557a1fb1476`，两次装配一致，九项解包校验通过，Mac 与 Pi 审计结果一致。原设备地址仍为 5，原租约保留，没有执行实体复验或生产切换；公开发行许可仍待确认。[归档审计](../../../toolchain/windows-driver-lab/linux-armhf-lab78-candidate/release-audit.json) · [生产状态](../../../toolchain/windows-driver-lab/local-lab78-delivery-cancel/pi-readonly-check.txt)

### lab77 的扫描租约结算候选

Pi ARMv6 从 `7985193` 对应源码两次原生构建，安装包与源码归档可逐字节重建。90 个常规包内文件中，仅恢复脚本的两个安装副本有变化。隔离升级、回退和卸载通过；用解包的实际恢复脚本在无 USB 的 Pi 单元通过 70 项回归，包括探测期间租约被替换、改写，以及写恢复意图后重写同一标记。另用包内程序检查缺失和匹配的探测运行目录。生产版本、服务及租约均未改；只读恢复仍没有发现新的设备重连。[构建](../../../toolchain/windows-driver-lab/local-lab77-lease-generation/pi-build.log) · [包内对照](../../../toolchain/windows-driver-lab/local-lab77-lease-generation/payload-audit.txt) · [成对升级和回退](../../../toolchain/windows-driver-lab/local-lab77-lease-generation/pi-pair.log) · [包内回归](../../../toolchain/windows-driver-lab/local-lab77-lease-generation/pi-model.log) · [只读恢复检查](../../../toolchain/windows-driver-lab/local-lab77-lease-generation/pi-readonly-check.txt)

归档 SHA-256 为 `75e39dcb012ad6594d6ddb350c57b94b44846cf84d955180cf1299ca3e74dca5`，两次装配一致，九项解包校验通过，Mac 与 Pi 审计结果逐字节一致。未执行实体恢复或彩扫复验，公开发行许可仍待确认。[归档审计](../../../toolchain/windows-driver-lab/linux-armhf-lab77-candidate/release-audit.json)

### lab76 的扫描恢复前置检查候选

Pi ARMv6 从 `f6243e7` 的对应源码两次原生构建，二进制和源码归档逐字节可重建。90 个常规包内文件中，仅恢复脚本的两个安装副本有变化。隔离 Debian 根的成对升级、回退和卸载通过。无 USB 的 Pi 隔离单元用包内脚本验证缺少探测器时拒绝、成套映射时通过；`saned` 的无效租约测试在 USB 前退出。生产状态与原租约未改，现场只读恢复仍缺新的重连记录。[构建](../../../toolchain/windows-driver-lab/local-lab76-recovery-guard/pi-build.log) · [包内对照](../../../toolchain/windows-driver-lab/local-lab76-recovery-guard/payload-audit.txt) · [隔离升级与回退](../../../toolchain/windows-driver-lab/local-lab76-recovery-guard/pi-pair.log) · [包内检查](../../../toolchain/windows-driver-lab/local-lab76-recovery-guard/pi-guard.log) · [现场只读检查](../../../toolchain/windows-driver-lab/local-lab76-recovery-guard/pi-readonly-check.txt)

归档 SHA-256 为 `c3d8fe1769fa17cf20c7989d60911d873e3008b40c36e6fa64b4629f449b25dd`。两次装配一致，九项解包校验通过，Mac 与 Pi 的只读审计报告逐字节一致。未进行实体恢复、彩扫复验或发行许可确认。[归档审计](../../../toolchain/windows-driver-lab/linux-armhf-lab76-candidate/release-audit.json)

### lab75 的切换依赖候选

旧 AirSane 正在运行时，切换入口用 `/usr/sbin/ip` 核对旧扫描端点的本地路由；Pi 的软件包数据库确认该工具由 `iproute2` 提供。lab74 未声明它，能在没有该依赖记录的隔离根中完成配置。lab75 新增 `Depends: iproute2`：同一隔离根的数据库缺 `iproute2` 时配置被拒，补入提供者记录后才通过。Pi 当前已装 `iproute2`，APT 模拟只升级驱动和 AirSane 两包，未执行安装。整个成对升级、回退、卸载在隔离根通过；生产服务、队列及 USB 租约未变。[依赖验证工具](../../../tools/verify_m1136_cutover_dependencies.sh) · [Pi 依赖报告](../../../toolchain/windows-driver-lab/local-cutover-ip-dependency/pi-dependencies.log) · [成对验收](../../../toolchain/windows-driver-lab/local-cutover-ip-dependency/pi-pair.log)

Pi ARMv6 两次原生构建与对应源码重建逐字节一致，90 个常规 payload 文件与 lab74 完全相同；只有版本、自带回退检查中的版本以及依赖声明变化。lab75 归档 SHA-256 为 `b6987c791dc160259eda0a23293ac518893959a516b54d3b194cb932cff7f8d2`，可复现装配与九项解包校验通过，Mac 和 Pi 的归档审计 JSON 逐字节一致。此变更不涉及 USB 或图像实现。Pi 解包的 lab75／lineart11 另通过隔离 1200 dpi 灰度 eSCL 与真实 `scanimage` 回放，和 lab63 的模拟 PGM 一致；实体复验及公开发行仍待确认。[包内扫描复验](../linux-airsane-service/FIXED-1200.md#lab75-与-lineart11-包内复验)[重建](../../../toolchain/windows-driver-lab/local-cutover-ip-dependency/pi-build.log) · [包内对照](../../../toolchain/windows-driver-lab/local-cutover-ip-dependency/payload-audit.txt) · [归档审计](../../../toolchain/windows-driver-lab/linux-armhf-lab75-candidate/release-audit.json)

### lab74 的 SANE 取消暂存回收候选

[lab74 历史归档](../../../toolchain/windows-driver-lab/linux-armhf-lab74-candidate/m1136-independent-armhf-lab74-lineart11-candidate.tar.gz)

Pi ARMv6 用与 `f3389a1` 一致的 77 个源文件构建 `0.1.0~lab74+roi1200`。两次安装包和源码重建逐字节一致，90 个常规文件通过包内校验；相较 lab73 只有 `libsane-m1136.so.1` 内容变化。包内模块在隔离环境验证取消时退还未读图像暂存、同句柄复扫，以及 `scanimage` 的整幅合成线稿逐字节一致。Pi 隔离升级、回退及卸载通过，未切换生产或操作实体 USB。[原生构建](../../../toolchain/windows-driver-lab/local-sane-cancelled-spool/pi-build.log) · [包内对照](../../../toolchain/windows-driver-lab/local-sane-cancelled-spool/payload-audit.txt) · [包内扫描回放](../../../toolchain/windows-driver-lab/local-sane-cancelled-spool/pi-packaged-sane.log) · [成对验收](../../../toolchain/windows-driver-lab/local-sane-cancelled-spool/pi-pair.log)

归档 SHA-256 为 `c2d0fdf1198483ff366cffd68ce42f0989fb871139b5f5612895ae4d2c8ac657`。两次装配相同，解包九项校验通过。Mac 和 Pi ARMv6 另以同一只读工具核对四个 Debian 包、直接安装的对应源码文件、AirSane 补丁及构建入口，得到相同 JSON。实体复验及公开发行许可仍未完成。[解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab74-candidate/readback.txt) · [归档审计与许可缺口](LICENSES.md#lab74-offline-release-readback)

### lab73 的 SANE 图像暂存回收候选

[lab73 历史归档](../../../toolchain/windows-driver-lab/linux-armhf-lab73-candidate/m1136-independent-armhf-lab73-lineart11-candidate.tar.gz)

Pi ARMv6 从与 `60472aa` 一致的 77 个源文件两次原生构建 `0.1.0~lab73+roi1200`。安装包与对应源码可逐字节重建。与 lab72 相比，90 个常规包内文件中只有 `libsane-m1136.so.1` 内容变化。包内 SANE 模块在隐藏 USB 的 Pi 隔离单元，用合成工作进程验证描述符回收与 4,319,400 字节整幅线稿；系统 `scanimage` 的 PBM 与 ARM64 对照一致。隔离升级和回退通过，未切换生产。[原生构建](../../../toolchain/windows-driver-lab/local-sane-spool-retirement/pi-build.log) · [包内对照](../../../toolchain/windows-driver-lab/local-sane-spool-retirement/payload-audit.txt) · [包内 SANE 回放](../../../toolchain/windows-driver-lab/local-sane-spool-retirement/pi-packaged-sane.log) · [成对验收](../../../toolchain/windows-driver-lab/local-sane-spool-retirement/pi-pair.log)

Pi 解包的 lab73 另通过 25 项非 PDF gzip 回放，与 ARM64 的成功 ZJS 摘要和失败行为完全一致。PNG、纯文本、单份直通 ZJS 及混合文档均使用真实 IPP；无实体 USB。[格式回放](../linux-print-layout/GZIP-IPP.md#png-plain-text-and-explicit-raw-zjs)

归档 SHA-256 为 `386b42cf66b3faeafd9e38b7e7c4a3b7e73910d3c2a80b298ae57b524cd5d2bc`，两次装配一致，解包九项校验通过。实体复验和公开发行许可仍未完成。[解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab73-candidate/readback.txt)

### lab72 的打印输入取消候选

[lab72 历史归档](../../../toolchain/windows-driver-lab/linux-armhf-lab72-candidate/m1136-independent-armhf-lab72-lineart11-candidate.tar.gz)

Pi ARMv6 用与 `30f221c` 一致的 77 个源文件两次原生构建 `0.1.0~lab72+roi1200`，安装包及对应源码重建逐字节相同。90 个包内常规文件的校验通过，与 lab71 相比只有 `print_cups_usb.py` 内容变化。Pi 隔离升级、回退、依赖保护及卸载通过，生产状态一致。包内实际后端在 CUPS 等待滤镜写端关闭时响应 `Cancel-Job`，零 USB 尝试；随后相同 PDF 的 503 字节 ZJS 与 ARM64 对照一致。另在 Pi 通过 24 项后端测试和 16 项普通多文档／直通回放，十份成功输出的完整摘要均与 ARM64 一致。[多文档对照](../../../toolchain/windows-driver-lab/local-cups-cancel-wait/cross-arch-multidoc.txt) · [原生重建](../../../toolchain/windows-driver-lab/local-cups-cancel-wait/pi-build.log) · [包内对照](../../../toolchain/windows-driver-lab/local-cups-cancel-wait/payload-audit.txt) · [Pi 成对测试](../../../toolchain/windows-driver-lab/local-cups-cancel-wait/pi-pair.log) · [取消回放](../linux-print-status/REPORT.md#等待滤镜输出时取消打印)

归档 SHA-256 为 `882b545a68f5765eb8f9cb4d4f3b3b60e57075ba4387609cac1f0349ab26b9b7`，两次装配一致，解包九项校验通过。生产未切换，实体复测仍待完成。[解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab72-candidate/readback.txt)

### lab71 的压缩暂存上限候选

Pi ARMv6 从与 `2847f66` 一致的 77 个源文件原生构建 `0.1.0~lab71+roi1200`。两次安装包逐字节相同；90 个常规包内文件通过校验，与 lab70 相比只有 `gziptoany` 内容变化。源码归档在 Pi 重建一致。lab71／lineart11 已通过隔离升级、回退、依赖保护和卸载，生产仍是 lab33／lineart5。包内滤镜在 Pi 隔离 CUPS 上的 15 项真实 gzip 请求和 32 项页范围用例与 ARM64 一致；超限作业没有 USB 尝试，包括打印文档之后有超限兄弟文档的 1-up 和 2-up。[跨架构页范围回执](../../../toolchain/windows-driver-lab/local-gzip-budget/cross-arch-empty.txt)[原生重建](../../../toolchain/windows-driver-lab/local-gzip-budget/pi-build.log) · [包内对照](../../../toolchain/windows-driver-lab/local-gzip-budget/payload-audit.txt) · [Pi 成对测试](../../../toolchain/windows-driver-lab/local-gzip-budget/pi-pair.log) · [源码与上限](../linux-print-layout/GZIP-IPP.md#gzip-spool-limits-after-lab70)

lab71 归档 SHA-256 为 `84e4cd3ae037bbe457caf2d3feb04d83236c7b75c9ec8397d03c1ba78b2fe2a2`。内含候选、回退、对应源码、AirSane 重建入口和显式灰度扫描票据。归档两次装配一致，新目录解包九项校验通过。没有切换到候选的生产服务，实体未复验。[候选归档](../../../toolchain/windows-driver-lab/linux-armhf-lab71-candidate/m1136-independent-armhf-lab71-lineart11-candidate.tar.gz) · [解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab71-candidate/readback.txt)

### lab70 的压缩 PDF 完整性和空页选择候选

lab70／lineart11 归档保留，SHA-256 为 `7d54a80273707a2ef3df4e6da7007d170c7da4c92df932741d10164f2967ad30`。[历史归档](../../../toolchain/windows-driver-lab/linux-armhf-lab70-candidate/m1136-independent-armhf-lab70-lineart11-candidate.tar.gz) · [解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab70-candidate/readback.txt)

Pi ARMv6 从 `1543a90` 对应的 77 个源文件构建 `0.1.0~lab70+roi1200`。两次原生构建的 207,644 字节安装包逐字节一致，SHA-256 为 `213f6cd621804ebc0677f92cb87c2156e5ab1f0fb06b2f53b53f8cf607735131`。源码归档也在 Pi 重建一致，SHA-256 为 `7435affc89ab1acec41bca1dca4a3d627eb9866652d827b10692acd37e5e3943`。90 个常规包内文件均通过校验，只有 `gziptoany` 和 `pdftopdf` 的内容不同于 lab69。[安装包](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/m1136-independent_0.1.0~lab70+roi1200_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/m1136-independent_0.1.0~lab70+roi1200_source.tar.gz) · [原生重建](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/pi-build.log) · [成员对照](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/payload-audit.txt)

lab70 与 lineart11 通过 Pi 隔离 dpkg 根的升级、回退、再安装、依赖保护和卸载；生产版本、服务调用、USB 缓存计数、队列和租约快照保持一致。ARM64 和 Pi 解包候选的隔离 CUPS 均通过 30 项页范围用例、两组直接滤镜对照和 13 项真实 gzip 请求对照。四份有效压缩提交与未压缩对照的 503 字节 ZJS 完全一致，八份坏压缩提交均无 USB 尝试。Pi 回放隐藏真实 USB，只开放隔离回环；现场预检确认此前 1200 dpi 彩扫的 `scan` 租约仍保留，恢复程序缺少可核验的后续重连记录，未进行实体输出测试。[现场预检](PHYSICAL.md#lab70-候选的现场预检)[Pi 成对测试](../../../toolchain/windows-driver-lab/local-gzip-pdf-selection.20261130/pi-pair.log) · [压缩输入回放](../linux-print-layout/GZIP-IPP.md#verified-empty-selections-in-compressed-pdf-jobs)

### lab69 的 PDF 空页选择候选

原 lab69+roi1200／lineart11 归档保留，SHA-256 为 `578b2a236a707d7e6b78eb8a9738ca7ec35cb4b42224bc11c190c3fe7d9c2da3`。[历史归档](../../../toolchain/windows-driver-lab/linux-armhf-lab69-candidate.bhQnQc/m1136-independent-armhf-lab69-lineart11-candidate.tar.gz) · [解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab69-candidate.bhQnQc/readback.txt)

Pi ARMv6 从 `566e245` 的 76 个源文件原生构建 `0.1.0~lab69+roi1200`。在干净目录重建的源码归档逐字节一致，SHA-256 为 `b03d788562d1fa1aea8756920e9d3cb83e7207f21e5228f1a1a3ee6156a40204`。ARMv6 安装包 SHA-256 为 `16daf703f71e9b780903d836637fe8044fa74cac57db5965e71761a7b17d8deb`。90 个常规包内文件中有五个变化，涉及 PDF、Ghostscript 和光栅滤镜、CUPS 准备入口以及 USB 后端。[对应源码](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/m1136-independent_0.1.0~lab69+roi1200_source.tar.gz) · [ARMv6 包](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/m1136-independent_0.1.0~lab69+roi1200_armhf.deb) · [原生构建](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/pi-native-build.txt) · [包内文件对比](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/lab68-payload-diff.json)

lab69 与 lineart11 在 Pi 隔离 dpkg 根通过成对升级、回退、再安装、依赖保护和卸载。生产包仍为 lab33／lineart5。106 项本地回归及 ARM64 真实 CUPS 的 18 项隔离 IPP 回放通过。[成对测试](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/pi-paired-lifecycle.txt) · [本地回归](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/host-tests.txt) · [空页选择](../linux-print-layout/REPORT.md#verified-empty-pdf-selections)

Pi ARMv6 隔离 CUPS 使用解包后的真实 PDF、Ghostscript 和光栅滤镜，并由包内准备入口提供运行期标记。18 项回放的逐项结果与 ARM64 一致，其中两项 gzip 标签的夹具核对的是过滤管道路径。实际 gzip 字节另由原始 IPP 请求核对。[Pi 回放](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/pi-packaged-empty.txt) · [跨架构比对](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/arm64-pi-empty-comparison.txt) · [gzip 成员边界](../linux-print-layout/GZIP-IPP.md#gzip-member-boundaries)

第二次 Pi ARMv6 构建在独立目录中读取同一对应源码和构建时间戳。两份 206,442 字节安装包逐字节一致。[二进制比对](../../../toolchain/windows-driver-lab/pi-lab69-empty-selection.CYTZBu/rebuild2/comparison.txt)

### lab68 的压缩输入和渲染结算候选

lab68 与 lineart11 的历史归档 SHA-256 为 `79c98592c333c97b5b163d3e724ea4ed18fe7f53713da454c68f2b809c656dba`。[验收归档](../../../toolchain/windows-driver-lab/linux-armhf-lab68-candidate.dSITSf/m1136-independent-armhf-lab68-lineart11-candidate.tar.gz) · [解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab68-candidate.dSITSf/readback.txt)

Pi ARMv6 从 `6b74ea3` 的 76 个源文件原生构建 `0.1.0~lab68+roi1200`。在干净目录重建的源码归档逐字节一致，SHA-256 为 `53ef77d5c1f6a3095bb0f43b7506e3b5c960760b96b60fd0f38819b86997a0ee`。ARMv6 安装包 SHA-256 为 `5484c4def0d9b3d87452ce6bbd912fb2c30faaf452b923de620ea5905e8d2ce0`。与 lab67 比较，仅新增 `gziptoany` 转发脚本，并更新 Ghostscript 启动器与原生光栅滤镜。[对应源码](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/m1136-independent_0.1.0~lab68+roi1200_source.tar.gz) · [原生构建](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/pi-native-build.txt) · [包内文件对比](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/lab67-payload-diff.json)

lab68 与 lineart11 在 Pi 的隔离 dpkg 根通过成对升级、回退、再安装、依赖保护和卸载。生产仍为 lab33／lineart5。106 项本地回归通过。ARM64 隔离 CUPS 通过两种 gzip PDF 入口、同一完整页边界上的旧版与新版对照，以及 16 项多文档和八项混合格式回归。[成对测试](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/pi-paired-lifecycle.txt) · [本地回归](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/host-qualification.txt) · [打印回放](../linux-print-layout/REPORT.md#renderer-exit-after-a-complete-raster-page)

Pi ARMv6 隔离 CUPS 解包使用实际 PDF、光栅滤镜和两个系统滤镜启动器。两种 gzip PDF 入口均与普通 PDF 的光栅和 503 字节 ZJS 一致。复验夹具让转换器实际输出完整 4,098,000 字节光栅后返回失败，后端取消作业且模拟 USB 写入为零。[Pi 包内回放](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/pi-packaged-ipp.txt)

第二次 Pi ARMv6 原生构建从独立目录读取同一对应源码和构建时间戳。两份 202,424 字节安装包逐字节一致。[二进制比对](../../../toolchain/windows-driver-lab/pi-lab68-raster-completion.yeAg3J/rebuild2/comparison.txt)

### lab67 的多文档打印候选

lab67 与 lineart11 的历史归档 SHA-256 为 `7217a64f5624916f46bb0277e3da5441de70b7974c4d25d08fc75f2b11a75eff`。[历史归档](../../../toolchain/windows-driver-lab/linux-armhf-lab67-candidate.74vQtT/m1136-independent-armhf-lab67-lineart11-candidate.tar.gz) · [解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab67-candidate.74vQtT/readback.txt)

Pi ARMv6 从 `2fe2641` 的 75 个源文件原生构建 `0.1.0~lab67+roi1200`。在干净解包目录重建的源码归档逐字节相同，SHA-256 为 `e31758a1008bc0ceb108f3100dd8b9e9020b438131967f77a7d8307d145c7bf3`。ARMv6 安装包 SHA-256 为 `8c392ba881f45fa725f6e4668eed3874e682baac7719cae7a08cd1655b63f891`。相对 lab66，包内新增两个 CUPS 模块，另有六个打印相关文件变化。[对应源码](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/m1136-independent_0.1.0~lab67+roi1200_source.tar.gz) · [ARMv6 包](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/m1136-independent_0.1.0~lab67+roi1200_armhf.deb) · [原生构建](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/pi-native-build.txt) · [包内文件对比](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/lab66-payload-diff.json)

lab67 与 lineart11 在 Pi 隔离 dpkg 根通过成对升级、回退、再安装、依赖保护和卸载。生产仍为 lab33／lineart5。106 项本地回归通过，ARM64 隔离 CUPS 另通过页范围与多页合一的 18 项，并核对 Draft、Normal、省墨和 RET 的精确像素。[成对测试](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/pi-paired-lifecycle.txt) · [本地回归](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/host-qualification.txt) · [布局回放](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/arm64-nup-ranges.txt) · [质量回放](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/arm64-quality.txt)

第二次 Pi ARMv6 原生构建在独立目录中读取同一对应源码和构建时间戳。两份 201,228 字节安装包逐字节一致。[第二次构建](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/rebuild2/pi-native-build.txt) · [二进制比对](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/rebuild2/comparison.txt)

Pi 隔离回放解包使用实际 PPD、PDF 与光栅滤镜及后端模块。包内准备入口生成了 root:lp 的 32 字节运行期标记，权限为 0640。覆盖 16 个 IPP 用例，10 个成功输出的长度和 SHA-256 与 ARM64 完全相同，另外六个用例没有模拟 USB 打开、占用或写入。首次回放缺少系统 `gziptoany` 的夹具链接，补齐后复验滤镜与直通混合作业及两项整理默认值。[Pi 复验](../linux-print-layout/REPORT.md#private-backend-integration) · [跨架构比对](../../../toolchain/windows-driver-lab/pi-lab67-cups-multidoc.JBCrHH/pi-arm64-multidoc-comparison.txt)

### lab66 的整幅线稿候选

lab66 与 lineart11 的历史归档 SHA-256 为 `f68902f71ddfffbc3924ff7810bd6769c8a2bae600fd357dcb98776c7cfe7dc7`。[历史归档](../../../toolchain/windows-driver-lab/linux-armhf-lab66-candidate.ZiGpcc/m1136-independent-armhf-lab66-lineart11-candidate.tar.gz) · [解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab66-candidate.ZiGpcc/readback.txt)

Pi ARMv6 从 `f270b79` 原生构建 `0.1.0~lab66+roi1200`。对应源码归档在干净目录重建后逐字节一致，SHA-256 为 `217c355c99457ca0cfecb2e029a32590961f61eacce48713bc22eea5a4c88821`。ARM 包 SHA-256 为 `156bcfd60d5eda8a5776b5fa6f4283fd2ad2307a22151e390591ca935c92fd71`。与 lab65 对照，87 个常规文件中只有 SANE 共享库内容发生变化。[对应源码](../../../toolchain/windows-driver-lab/pi-lab66-lineart-spool.GzUXdD/m1136-independent_0.1.0~lab66+roi1200_source.tar.gz) · [ARMv6 包](../../../toolchain/windows-driver-lab/pi-lab66-lineart-spool.GzUXdD/m1136-independent_0.1.0~lab66+roi1200_armhf.deb) · [原生构建](../../../toolchain/windows-driver-lab/pi-lab66-lineart-spool.GzUXdD/pi-native-build.txt) · [包内文件对比](../../../toolchain/windows-driver-lab/pi-lab66-lineart-spool.GzUXdD/lab65-payload-diff.json)

Pi 用解包的共享库、合成扫描工作进程和真实 `scanimage` 验证 600 dpi 整幅 Lineart。5001 × 6900 图像的暂存文件长度为 4,319,400 字节，PBM 所有像素及行末填充对照通过。lab66 与 lineart11 通过隔离成对升级、回退及卸载，生产仍为 lab33／lineart5。[包内线稿](../../../toolchain/windows-driver-lab/pi-lab66-lineart-spool.GzUXdD/pi-packaged-lineart.txt) · [成对测试](../../../toolchain/windows-driver-lab/pi-lab66-lineart-spool.GzUXdD/pi-paired-lifecycle.txt)

### lab65 的扫描恢复与作业边界候选

lab65 与 lineart11 的历史归档 SHA-256 为 `3a30a39fce89870a586f6f0da0f370d2214a811e6cf0308d23d3f38fba54511e`。[历史归档](../../../toolchain/windows-driver-lab/linux-armhf-lab65-candidate.bEvS2H/m1136-independent-armhf-lab65-lineart11-candidate.tar.gz)

Pi ARMv6 从 `ac7dd74` 的 73 个源文件原生构建 `0.1.0~lab65+roi1200`。对应源码从干净目录重建后逐字节一致，SHA-256 为 `4aead64adc749a414ad84983382974387cd4b7c0454ce9c7b3ae8748d132f7bb`。本次原生构建的 ARMv6 包 SHA-256 为 `0ebe5c22127d35140d16fff826db27aed5a76645dce72cb69964ca40ff8a6e6c`。与 lab64 相比，87 个常规文件中有五个发生变化，分别来自扫描恢复、AirSane LAN 访问规则及 CUPS USB 后端。[对应源码](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/m1136-independent_0.1.0~lab65+roi1200_source.tar.gz) · [ARMv6 包](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/m1136-independent_0.1.0~lab65+roi1200_armhf.deb) · [原生构建](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/pi-native-build.txt) · [包内文件对比](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/lab64-payload-diff.json)

lab65 与 lineart11 在 Pi 隔离 dpkg 根通过成对升级、回退、再安装、依赖保护和卸载，生产仍为 lab33／lineart5。[成对测试](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/pi-paired-lifecycle.txt)

第二次 Pi ARMv6 构建在另一个目录解包同一对应源码。两份 196,930 字节安装包逐字节一致。[比对回执](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/rebuild2/comparison.txt) · [第二次构建](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/rebuild2/pi-native-build.txt)

Pi 隔离核对实际包内五个文件与对应源码一致。包内 AirSane 规则生成了 Pi 自身地址和所配置客户端的允许条目。两条包内 CUPS 后端入口均在读取不存在的文件之前返回直通份数取消状态。私有调度器使用同一包内后端模块和模拟 USB，验证五种原有暂挂原因、一个原有成功作业，以及两种直通入口的 `copies=2` 取消。[包内测试](../../../toolchain/windows-driver-lab/pi-lab65-recovery-lan-raw.QXjRwE/pi-packaged-fixes.txt)

### lab57、lab61 和 lineart11 历史归档

此历史归档包含常规 lab57、可选高分辨率 lab61、lineart11、对应源码及实测的固定 1200 dpi eSCL 票据。两份驱动分别与 lineart11 通过 Pi ARMv6 隔离升级、回退、再安装、卸载、依赖及开机接管标记核对。实际打印服务、USB 计数、队列摘要、服务调用 ID 和租约经首尾对照。lab61／lineart11 临时启用后完成实体 1200 dpi Gray8 eSCL 取图，随后回退原服务并清除临时标志。

归档两次装配逐字节一致。从新目录解包，八个交付文件均通过校验。归档 SHA-256 为 `8e5627ece0f3f5c745b2cfc12e2bcc4b03aa40bccdc0d3eaad06187779cde202`。[新版验收归档](../../../toolchain/windows-driver-lab/linux-armhf-lab61-candidate.XhmtmU/m1136-independent-armhf-lab57-lab61-lineart11-candidate.tar.gz) · [归档校验](../../../toolchain/windows-driver-lab/linux-armhf-lab61-candidate.XhmtmU/readback.txt) · [Pi 成对验收](../../../toolchain/windows-driver-lab/pi-lineart11-native.7v6zja/pi-paired-lifecycle.txt) · [1200 dpi 实机](../linux-airsane-service/FIXED-1200.md#pi-上的-1200-dpi-固定选区实机-escl)

### lab64 的 CUPS 多份打印候选

lab64 与 lineart11 的历史验收归档包含 lab33／lineart5 回退包及对应源码，归档 SHA-256 为 `7842dcc9a93dc87854f2a9c5ba3b6c772a89e335ef0f421975bc1e49e3a36878`。[历史归档](../../../toolchain/windows-driver-lab/linux-armhf-lab64-candidate.TM0y46/m1136-independent-armhf-lab64-lineart11-candidate.tar.gz) · [解包校验](../../../toolchain/windows-driver-lab/linux-armhf-lab64-candidate.TM0y46/readback.txt)

Pi ARMv6 从 `1da678b` 的 73 个源文件原生构建 `0.1.0~lab64+roi1200`。源码归档在本地从干净解包目录重建后逐字节相同，SHA-256 为 `38fe0081ac3523ace66f4d9c9dfa6da2497aad7d73d3e433d19d46b722680b00`。从 Pi 取回的 ARM 包 SHA-256 为 `d36a59f0f10a06d2cb890fce3b89806ec49a2284338ab5b277c6f0c18a7213a5`。lab63 与 lab64 的 87 个常规文件中只有 `usr/lib/cups/filter/rastertom1136` 内容变化。[对应源码](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/m1136-independent_0.1.0~lab64+roi1200_source.tar.gz) · [ARMv6 包](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/m1136-independent_0.1.0~lab64+roi1200_armhf.deb) · [原生构建](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/pi-native-build.txt) · [包内文件对比](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/lab63-payload-diff.json)

隔离 Pi 的实际包内滤镜对 34 页光栅的文件和管道输入生成相同 ZJS，32 页输出与 lab63 逐字节相同。末行截断和超过 16 MiB 输出预算的输入均产生零字节输出。lab64 与 lineart11 在独立 dpkg 根完成成对升级、回退、再安装、依赖保护和卸载。生产仍为 lab33／lineart5。[包内滤镜](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/pi-packaged-budget.txt) · [成对测试](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/pi-paired-lifecycle.txt)

第二次 Pi ARMv6 原生构建在独立目录从相同源码解包，生成的 196,138 字节安装包与首包逐字节一致。[第二次构建](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/rebuild2/pi-native-build.txt) · [二进制比对](../../../toolchain/windows-driver-lab/pi-lab64-cups-copies.zCAECw/rebuild2/comparison.txt)

解包后的 PPD 和两份滤镜通过 Pi ARMv6 隔离 CUPS 的真实回环 IPP。四项 PDF 生成 17、32、34、34 页，独立核对逐页像素、两种整理顺序及完整 ZJS 摘要。文件端口测试无 USB 访问。[包内 IPP 回放](../linux-print-copies-boundary/REPORT.md#packaged-pi-replay)

### lab63 的纸盒详情候选

Pi ARMv6 从 `d5ce688` 的 73 个源文件构建 `0.1.0~lab63+roi1200`。对应源码归档从干净解包目录重建后逐字节相同，SHA-256 为 `08ebdf886ffa1ae634fb35d86e48eafc5f76ca98dd727bcbb7f9ef4f529e04c6`。ARM 包取回后与 Pi 的 SHA-256 `cc81d4136210700e7fdff54528e037671372a01c9616e60f09b9df2ff96f0d94` 一致。包内原生 SANE 库保留 ARMv6 和 VFP ABI，1200 dpi 首图等待导出仍可用。[对应源码](../../../toolchain/windows-driver-lab/pi-lab63-management.JL3Lfk/m1136-independent_0.1.0~lab63+roi1200_source.tar.gz) · [ARMv6 包](../../../toolchain/windows-driver-lab/pi-lab63-management.JL3Lfk/m1136-independent_0.1.0~lab63+roi1200_armhf.deb) · [原生构建](../../../toolchain/windows-driver-lab/pi-lab63-management.JL3Lfk/pi-native-build.txt)

第二次 ARMv6 构建在另一个目录解包同一源码归档，生成的 Debian 包与第一次逐字节相同。lab62 与 lab63 的 87 个文件清单一致，systemd 单元内容保持一致。[第二次构建](../../../toolchain/windows-driver-lab/pi-lab63-management.JL3Lfk/pi-binary-rebuild.txt) · [包内文件对比](../../../toolchain/windows-driver-lab/pi-lab63-management.JL3Lfk/lab62-payload-diff.json)

解包的 `m1136-management --media-details` 只计划一条 147 字节 GET。包内解析器从 1515 字节历史实机回复重算 Tray1、OutputBin1 与 A4 普通纸，畸形 XML 返回诊断，截断回复保持未完成。默认管理与旧纸盒计划和 lab62 逐字节相同。隔离 `scanimage` 确认默认为 75／150／300／600 dpi，执行 Gray8 方形预设后可选 1200 dpi，两组选项输出与 lab62 一致。[只读包内回放](../../../toolchain/windows-driver-lab/pi-lab63-management.JL3Lfk/pi-packaged-management.txt) · [SANE 选项](../../../toolchain/windows-driver-lab/pi-lab63-management.JL3Lfk/pi-sane-options.txt)

lab63 和 lineart11 在独立 dpkg 根通过升级、回退、再安装及卸载。模拟 USB 租约、打印回执和条带登记及窗口记录的内容、权限及 inode 一致。生产仍为 lab33／lineart5，服务调用、USB 状态、真实租约及队列配置在成对测试前后一致。候选未安装到生产根，实体复测待验收。[成对测试](../../../toolchain/windows-driver-lab/pi-lab63-management.JL3Lfk/pi-paired-lifecycle.txt)

### lab62 的首图等待与断线恢复候选

Pi ARMv6 从 `09e3fed` 的 73 个源文件构建 `0.1.0~lab62+roi1200`。源码归档从干净解包目录重建后逐字节相同，SHA-256 为 `e3b39d7e29e94ee755650ac7f9d52254876eb5f108968c2c3a615e12ece89dac`。ARM 包 SHA-256 为 `63979a6c89acbffc6c635cd10bc7eb0a7b2f29630214f69ac01a467e8aa7dc95`，取回后核对一致。包内共享库导出 `su_read_first_image`，恢复命令与已提交源码一致，依赖探测器包含在包内。包内模块可从隔离解包目录加载。[对应源码](../../../toolchain/windows-driver-lab/pi-lab62-scan-recovery.ZTBut0/m1136-independent_0.1.0~lab62+roi1200_source.tar.gz) · [ARMv6 包](../../../toolchain/windows-driver-lab/pi-lab62-scan-recovery.ZTBut0/m1136-independent_0.1.0~lab62+roi1200_armhf.deb) · [原生构建](../../../toolchain/windows-driver-lab/pi-lab62-scan-recovery.ZTBut0/pi-native-build.txt)

第二次 ARMv6 构建使用另一份解包目录，生成的 Debian 包与第一次逐字节相同。lab62 与 lineart11 在 Pi 的独立 dpkg 根通过成对升级、回退、再安装和卸载。开机标记拦截了降级请求，配套依赖拦截了单独卸载。隔离租约与作业回执的摘要和 inode 一致，生产包、服务调用、USB 连接及传输计数、队列配置和租约快照一致。生产仍为 lab33／lineart5，本候选的彩扫实机复测待恢复设备后继续。[ARMv6 再构建](../../../toolchain/windows-driver-lab/pi-lab62-scan-recovery.ZTBut0/pi-binary-rebuild.txt) · [Pi 成对验收](../../../toolchain/windows-driver-lab/pi-lab62-scan-recovery.ZTBut0/pi-paired-lifecycle.txt) · [彩扫回归](../scan-config/RGB-1200.md#首个图像帧的等待期限)

## 历史 lab60 与 lineart10 组合

当前组合包含常规 lab57、可选 lab60 整平板及 1200 dpi 选区变体、lineart10 和对应源码。lab57 和 lab60 分别在 Pi ARMv6 的两个隔离 dpkg 根与 lineart10 成对通过升级、回退、再安装、卸载和依赖保护。开机接管标记阻止了降级，清除隔离标记后可回退。USB 租约及打印记录在隔离根保留原 inode 和内容。生产软件包、USB 计数、队列摘要和服务调用 ID 前后一致。

lab60 另从对应源码在不同的 Pi 构建目录重编，得到逐字节一致的 Debian 包。[ARMv6 独立重建](../../../toolchain/windows-driver-lab/pi-lab60-gray1200.j4crKa/pi-reproducible-build.txt)

归档按同一构建期和成员顺序装配两次，逐字节一致。新目录解包验证七个交付文件。归档 SHA-256 为 `bcbb36c5d4d08caf2b6cf4c65956e5d5f4dd8228c4429b82e1d1045d542ad52c`。实际 ARMv6 路径包括 lab57 的标准打印质量、lineart10 的长扫描作业状态和 lab60 的 1200 dpi SANE。现场配套配置、回退指令和构建开关见随包说明。[新验收归档](../../../toolchain/windows-driver-lab/linux-armhf-lab60-candidate.LFWg1c/m1136-independent-armhf-lab57-lab60-lineart10-candidate.tar.gz) · [解包回执](../../../toolchain/windows-driver-lab/linux-armhf-lab60-candidate.LFWg1c/readback.txt) · [Pi 成对生命周期](../../../toolchain/windows-driver-lab/pi-lab60-gray1200.j4crKa/pi-paired-lifecycle.txt) · [归档源码归属](LICENSES.md#lab57-lab60-and-lineart10-candidate)

## 历史 lab56 验收组合

lab56 验收包包含常规驱动、可选整平板驱动、两份对应源码及已验收的 lineart9。四个驱动包在 Pi 解包核对，lab56 与各自的 lab55 对应版本仅有两个维护 Python 模块不同，lab56 的两个变体之间仅有 SANE 共享库不同。每个新版包内实际解包的模块各通过八项回归。验收归档装配两次所得字节一致，另在新目录解包校验全部六项。归档 SHA-256 为 `aab745dfd97ec84778d481994b751ede47579df108cdacdbbed6999f3321b2d0`。[lab56 验收包](../../../toolchain/windows-driver-lab/linux-armhf-lab56-candidate.MegLxE/m1136-independent-armhf-lab56-lineart9-candidate.tar.gz) · [解包回执](../../../toolchain/windows-driver-lab/linux-armhf-lab56-candidate.MegLxE/readback.txt) · [Pi 包内容核对](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-payload-and-full-lifecycle.txt)

## lab55 验收归档及依赖

本机验收包包含常规 lab55、lineart9、可选的 lab55 整平板驱动及两个驱动源码归档。常规和整平板驱动分别与 lineart9 通过 Pi ARMv6 隔离升级、回退及卸载。验收包在本机装配两次所得字节一致，另在新目录解包复核每个 SHA-256。归档 SHA-256 为 `a89471d4a48dffd974e1425d9e44f9a0b6ff11b923aa45889d75f6600b542607`。它面向项目现用的已配置 Pi，实体及发布范围仍在验收。[下载验收包](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/m1136-independent-armhf-lab55-lineart9-candidate.tar.gz) · [解包回执](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/readback.txt) · [整平板与 lineart9 联合验证](../../../toolchain/windows-driver-lab/pi-lab55-lineart9-combined.lHzlvX/pi-pair-and-600.txt) · [源码与许可清单](LICENSES.md)

在实际 ARMv6 Pi 上读取三个归档的控制字段，并用现用系统的 APT 索引分别模拟升级两种组合。两次均只计划升级独立驱动和 AirSane，零新增、零移除。记录了包括 libusb `2:1.0.26-1` 和 QPDF `11.3.0-1+deb12u1` 在内的 19 个已装运行依赖或建议包。此项验收覆盖现用 Pi 的依赖解析。[APT 模拟回执](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/pi-apt-runtime-simulation.txt)

Pi 的 `lp` 以及带 `lp`、`scanner` 组的 `saned` 均具备 USB 节点和共享租约的读写权限。以 `saned` 核对扫描模板的 100 字节长度及配置摘要，租约为空，Avahi 为 active。旧 AirSane 单元的配置将监听绑定到 `eth0`，该接口具有唯一的全局 IPv4 地址。检查期间只读取 USB 节点属性，缓存计数均为 86。[服务账号预检](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/pi-candidate-account-preflight-final.txt) · [旧 AirSane 监听配置](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/pi-legacy-airsane-bind-config.txt)

## lab56 的现场配置来源

`b55b376` 将封存采集包的父目录改为从 UID 1000 的系统账号读取，将旧 AirSane 状态地址改为从该进程拥有的 IPv4 监听套接字中选择。现用 Pi 的 `eth0` 配置无需额外设置。多监听地址可由管理员在 root 所有的配置文件中选择，仍需通过本机路由与进程套接字检查。125 项离线测试在普通和优化模式通过，另在隔离 Linux 回环连接核对了监听及接收端文件描述符。实体窗口沿用之前封存的入口。[构建与配置](BUILD.md) · [旧服务配置回执](../../../toolchain/windows-driver-lab/linux-armhf-candidate.90Hgzh/pi-legacy-airsane-bind-config.txt)

lab56 和整平板变体用同一源码在 Pi 暂存。与 lab55 对应源码逐字节比较，70 项中只改了两个维护模块和构建说明。归档在 Pi 通过 SHA-256 校验并开始原生构建。[源码归档对比](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/source-comparison.txt) · [原生构建记录](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-build.txt)

常规 lab56 与 lineart9 已在 Pi 的独立 dpkg 根完成升级、回退、再安装、依赖保护和卸载。测试首尾比对了生产包、队列摘要、USB 缓存计数和服务进程，隔离根内也核对了租约及打印记录跨升级的保存行为。常规包 SHA-256 为 `4efd8c6b72c7e700325cd642d2a0e0a17074f287fa333a370cce6a926fcf6379`。[成对验证](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-standard-lifecycle.txt)

整平板 lab56 与同一 lineart9 在另一个独立 dpkg 根完成相同验收。整平板包 SHA-256 为 `d006e25f34ec8faa451fbcead6f96fbc51394e1ac77adb00e1ee98cf29e48057`。四份驱动包的 ELF 标记均为 ARMv6 硬浮点，包内 `md5sums` 全部核对通过。整个过程中生产 USB 缓存计数均为 86。[整平板成对验证与四包对照](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-payload-and-full-lifecycle.txt)

## lab55 的 PDF 源页选择

从 `708bf02` 对应源码在 Pi ARMv6 原生构建 lab55。私有 CUPS 的 PDF 入口在多页合一前选择指定源页，再交由系统 `pdftopdf` 拼版。包内筛选器的 SHA-256 为 `cd736a0eb6e08f47a7171a9950ae20e4015e641db4e417dc40054136295f12d3`，与已经在 Pi 通过文件和管道输入对照的独立编译结果一致。包内 ELF 为 ARMv6 硬浮点，实际解析的动态库包含 `libqpdf.so.29`。[布局修复](../linux-print-layout/REPORT.md#independent-schedulers-pdf-input-ranges) · [原生构建和依赖](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-build.txt)

- 安装包 SHA-256 为 `870e85ce4964ce1bd49cab26a167db99549690d526409befe70ed95003b0ebb5`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/m1136-independent_0.1.0~lab55_armhf.deb)
- 源码 SHA-256 为 `283005c3a63470c3a3cc897e1f0775b56e4dcb4eec7384011390ff540ac6d4c3`。[对应源码](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/m1136-independent_0.1.0~lab55_source.tar.gz)

从同一源码另在 Pi 的新目录构建，所得 lab55 逐字节一致。lab55／lineart8 在隔离 dpkg 根通过升级、回退、再安装、依赖保护和卸载。生产版本、队列文件、服务调用及 USB 状态的快照保持一致。[独立复建](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-rebuild.txt) · [成对生命周期](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-lifecycle.txt)

在 Pi 私有 CUPS 实际载入 lab55 的两个包内筛选器。21 个布局作业共 26 页，独立 JBIG 解码与输入光栅一致。两种拼版顺序均选到正确源页，其余 19 个作业的整份打印流与旧 PDF 筛选器一致。按权限拒绝、加密可打印文档、下游提前退出和取消也通过。USB 缓存计数保持 86。[包内筛选器验收](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-packaged-layout.txt) · [完整打印流比较](../../../toolchain/windows-driver-lab/pi-pdf-ranges55.IitElk/pi-layout-wire-compare.txt)

[临时实体窗口清单](PHYSICAL.md)记录静置后的封存采集、后续 eSCL 逐像素核验及成对回退。

lab55／lineart9 与 `lab55+fullplaten`／lineart8 均在 Pi 的隔离 dpkg 根通过成对升级、回退及卸载。两条路径的实体采集仍待验收。[lineart9 网络调节](../linux-airsane-service/TONE.md#pi-armv6-安装包与网络后端) · [整平板候选](../linux-full-platen-600/REPORT.md#lab55-的整平板安装候选)

## lab54 扫描对比度候选

`cde92c9` 对应源码在 Pi ARMv6 原生构建为常规 lab54。Pi 原生 `scanimage` 对照六组灰度和彩色交付像素，确认未改动采集进程的请求与原始像素，线稿模式在采集前拒绝对比度。解包后经实际 SANE DLL 加载，公布 `--contrast -100..100% [0]`。验证前后的 USB 传输计数均为 86。[ARMv6 构建及对照](../../../toolchain/windows-driver-lab/pi-sane-contrast54.OpU4iL/pi-contrast.txt) · [SANE 对比度](../linux-sane-backend/REPORT.md#sane-灰度和彩色对比度)

- 安装包 SHA-256 为 `04c9794c5b7b0fa2dae79cb439d7f8e8e5b117d3af0d8f6d0511456f1e7d25eb`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-sane-contrast54.OpU4iL/m1136-independent_0.1.0~lab54_armhf.deb)
- 源码 SHA-256 为 `0d5c37db3b0046825b6a7fa8fc1603d5ab10cca03912e526bb5146fe73b0ab03`。[对应源码](../../../toolchain/windows-driver-lab/pi-sane-contrast54.OpU4iL/m1136-independent_0.1.0~lab54_source.tar.gz)

同一 Pi 的隔离 dpkg 根通过 lab54／lineart8 的成对升级、回退、再安装、依赖保护和卸载。前后生产版本、服务调用、USB 缓存及队列相同，隔离设备占用和防重传回执也逐项相同。[成对生命周期](../../../toolchain/windows-driver-lab/pi-sane-contrast54.OpU4iL/pi-lifecycle-lab54-lineart8.txt)

## lab53 的 CUPS 暂挂诊断

从 `c936a05` 的对应源码归档在 Pi ARMv6 的两个目录原生构建常规 lab53，所得安装包逐字节一致。在私有 CUPS 使用包内后端验证了五种暂挂诊断和一笔成功作业。生产队列、服务调用、共享租约与 USB 缓存计数前后一致。候选已暂存。[构建回执](../../../toolchain/windows-driver-lab/pi-linux-status53.rr8Bqn/pi-build.txt) · [独立复建](../../../toolchain/windows-driver-lab/pi-linux-status53.rr8Bqn/pi-rebuild.txt) · [IPP 验证](../linux-print-status/REPORT.md)

- 安装包 SHA-256 为 `a5040d5be78ef417387ce1ec348064913ea921264b8eb8edfced67651e5dd6fd`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-linux-status53.rr8Bqn/m1136-independent_0.1.0~lab53_armhf.deb)
- 源码 SHA-256 为 `1dd379db326519144eaa103fe7715545e905e0d21bf45190a2933eb6f470def5`。[对应源码](../../../toolchain/windows-driver-lab/pi-linux-status53.rr8Bqn/m1136-independent_0.1.0~lab53_source.tar.gz)

Pi 隔离 dpkg 根验证了当前 lab33／lineart5 到 lab53／lineart8 的成对升级、回退、再升级及卸载。已有开机接管或正在回退时禁止降级，配套包仍安装时禁止单独卸载驱动。模拟 USB 占用和防重传回执的 inode、权限与摘要一致，生产服务调用、安装版本、USB 缓存和原队列文件的前后快照一致。[成对生命周期](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-lifecycle-lab53-lineart8.txt)

## lab51 固定纸型候选

Pi ARMv6 从 `4d08a51` 的同一源码归档在两个私有目录构建，所得 lab51 安装包逐字节相同。全部 18 种固定纸型通过包内滤镜、真实 CUPS 和独立 JBIG 解码。与 lineart7 成对升级、回退和卸载通过隔离 dpkg 复验，已启用开机模式和回退进行中的降级均被拦截。生产服务调用、队列配置和 USB 缓存保持一致。现场继续运行 lab33／lineart5，lab51 留在暂存目录供后续实体窗口。[纸型核验](../linux-print-paper-sizes/REPORT.md) · [复建回执](../../../toolchain/windows-driver-lab/pi-linux-fixed51.NuFVj8/pi-rebuild.txt) · [成对生命周期](../../../toolchain/windows-driver-lab/pi-linux-fixed51.NuFVj8/pi-lifecycle.txt)

- 安装包 SHA-256 为 `f2b655b4f2f10dc418819bad250d1b08d6f5b9ce3ca622af32d2126a01d55fd7`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-linux-fixed51.NuFVj8/m1136-independent_0.1.0~lab51_armhf.deb)
- 源码 SHA-256 为 `df6508f4dad85a65782f7d2538abd22bd7d8850ab6ca229aad0b48e703fa0e71`。[对应源码](../../../toolchain/windows-driver-lab/pi-linux-fixed51.NuFVj8/m1136-independent_0.1.0~lab51_source.tar.gz)

## lab50 组合候选

Pi ARMv6 从 `9ef584d` 的对应源码构建 lab50。解包后真实 `scanimage` 公布预览及 −100% 至 +100% 亮度，管理入口列出产品配置和总印次选项。Pi 隔离 CUPS 对五种信封、Envelope 介质及手动进纸的 ZJS 流逐行核对，A4、Letter 和 Legal 默认作业与 lab49 逐字节一致。候选留在暂存目录，USB 传输计数保持 86。主机的 219 项相关回归通过。[构建和入口](../../../toolchain/windows-driver-lab/pi-linux-combined50.vXK5ic/pi-build.txt) · [信封核验](../../../toolchain/windows-driver-lab/pi-linux-combined50.vXK5ic/pi-envelopes.txt)

- 安装包 SHA-256 为 `460dd2feb2a58eabc058c541413133a7d7294c0c12de45c0784c5e870d5946b7`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-linux-combined50.vXK5ic/m1136-independent_0.1.0~lab50_armhf.deb)
- 源码 SHA-256 为 `e075447b3e5f6fb46cddab7ecb6fa0da7069d3710b1f096879710349600aa1c3`。[对应源码](../../../toolchain/windows-driver-lab/pi-linux-combined50.vXK5ic/m1136-independent_0.1.0~lab50_source.tar.gz)

## lab49 常规候选的成对升级和回退

从 `cb67c0b` 的对应源码分别生成两份相同的归档。Pi ARMv6 用两处独立解包目录各构建一次，两个 lab49 安装包逐字节一致。解包后核对 1200 dpi 的配置和受限 CLI 入口，以及独立 AirSane 的精确文档模式。默认 SANE 模块沿用普通像素预算。

Pi 在隔离 dpkg 根完成 lab33／lineart5 与 lab49／lineart7 的升级、回退、重新升级及成对卸载。模拟已启用开机模式和回退进行中时，降级被拒绝。配套 AirSane 仍安装时，单独卸载驱动因依赖被拒绝。首次脚本将 dpkg 的卸载意向当成了实际安装状态，修订后分别核对安装状态、版本及文件摘要。模拟 USB 占用和打印尝试文件的 inode、权限和摘要全程一致。生产包、服务调用、USB 地址及计数、队列配置和共享占用的前后快照一致。[复验脚本](../../../tools/verify_m1136_paired_lifecycle.sh) · [Pi 成对复验](../../../toolchain/windows-driver-lab/pi-linux-default49.MuXbDr/pi-lifecycle-revised.txt)

- 安装包 SHA-256 为 `587f2cec1d0f459adccb720dbec6b758d1e312ee0984aed942f1aca7b7655149`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-linux-default49.MuXbDr/m1136-independent_0.1.0~lab49_armhf.deb)
- 源码 SHA-256 为 `e64399ec2251c115128047081354b31235cf4e455a906aeaf40d5410b16ba47e`。[对应源码](../../../toolchain/windows-driver-lab/pi-linux-default49.MuXbDr/m1136-independent_0.1.0~lab49_source.tar.gz) · [ARMv6 双构建](../../../toolchain/windows-driver-lab/pi-linux-default49.MuXbDr/pi-build.txt)

## lab45 分块采集候选

Pi ARMv6 从提交 `7789ee9` 的对应源码原生构建 lab45，解包后直接从包内运行同一合成 600 dpi RGB8 选区，PPM 与旧实现逐字节一致。软件包 SHA-256 为 `f27afc8c27a645155d102002ca6008ed15cf48d59b213683efbe2399dc7be373`，源码归档为 `87f5db07194f12edda2530a507d973169cd4fde8494b3813c555fb92292f3b30`。工作在私有构建目录，日常打印服务继续使用原队列。[安装包](../../../toolchain/windows-driver-lab/pi-linux-spool45.ey4uQd/m1136-independent_0.1.0~lab45_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/pi-linux-spool45.ey4uQd/m1136-independent_0.1.0~lab45_source.tar.gz) · [构建和合成运行](../../../toolchain/windows-driver-lab/pi-linux-spool45.ey4uQd/pi-build-benchmark.log)

## lab44 开机模式候选

Pi ARMv6 使用提交 `8e2c933` 的对应源码原生构建 `0.1.0~lab44`。安装包 SHA-256 为 `3cf720e486a2c16f270d421fd9d361469407861a44b73d028bb2c6bf1bf87c7a`，源码归档为 `f045ae919d1321e8d7d2686e5d627eff3a3d6e22779358ef99fad3e43659483c`。包含显式开机接管与回退、自动保护 USB 占用、SANE 可调阈值及校验后的分块交付。[安装包](../../../toolchain/windows-driver-lab/pi-linux-boot44.9ghPAq/m1136-independent_0.1.0~lab44_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/pi-linux-boot44.9ghPAq/m1136-independent_0.1.0~lab44_source.tar.gz) · [构建](../../../toolchain/windows-driver-lab/pi-linux-boot44.9ghPAq/pi-build.log) · [跨重启实机](../linux-cutover/REPORT.md#实体-pi-跨重启验收)

## lab40 安装包与对应源码

用提交 `0ccfa28` 的源文件生成归档，Pi ARMv6 原生构建 `0.1.0~lab40`。安装包显式依赖维护命令使用的 `curl` 和 `psmisc`，解包内容与 lab39 逐字节一致。lab39 相对 lab38 的唯一安装文件变化为切换工具的启动目录处理。安装包 SHA-256 为 `5216a9fd5e297a617471b4a07e6765e1737061acebaa857b6e7ca0fe4120bd5e`，源码归档为 `c4a492a9c8a5bf23216a22b4a3586d1e2a81ee172e4d99f391b8b5e589f75a19`。[驱动安装包](../../../toolchain/windows-driver-lab/pi-linux-lab40.P5LAZy/m1136-independent_0.1.0~lab40_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/pi-linux-lab40.P5LAZy/m1136-independent_0.1.0~lab40_source.tar.gz) · [AirSane 配套包](../../../toolchain/windows-driver-lab/pi-escl-resolution.pyorCm/m1136-independent-airsane-lineart_0.4.16+lineart6_armhf.deb) · [构建记录](../../../toolchain/windows-driver-lab/pi-linux-lab40.P5LAZy/pi-build.log)

首次运行在改动前的预检退出，未留下具体失败项。带命令跟踪复验后，lab40 和 lineart6 安装及文件校验通过，从登录目录运行切换工具成功。独立队列使用 `m1136usb:/printer`，PPD 升级至 0.3，eSCL 返回 `Idle`。工具恢复原 CUPS 三项单元。单次实机查询读到 `10407` 与 `ONLINE=TRUE`，本次无异步通知，USB 接口正常释放。验收结束后恢复 lab33、lineart5 及原 PPD，原打印队列空闲并接收作业，USB 占用为 0 字节。该窗口未提交新打印作业。[安装、切换、查询及回退回执](../../../toolchain/windows-driver-lab/pi-linux-lab40.P5LAZy/pi-verify-live-retry.log)

Pi 隔离 dpkg 根随后完成 lab33／lineart5 到 lab40／lineart6 的成对升级、回退、重新升级和卸载。每组版本核对包文件摘要。只卸载驱动时 dpkg 按配套包声明的依赖拒绝，成对卸载通过。测试中的模拟占用和防重传回执的 inode、权限及摘要保持一致，生产单元调用 ID、已安装版本、设备地址和共享占用的前后快照一致。[隔离包生命周期](../../../toolchain/windows-driver-lab/pi-lab40-lifecycle.Q03PMF/pi-paired-lifecycle.log)

## lab38 原生重建与维护窗口

Pi ARMv6 用同一份对应源码、CUPS 开发头文件、GCC 12.2.0 和构建时间戳 `1796047628` 重建两次，两个 ARMHF 包逐字节一致。二进制 SHA-256 为 `6519b916ee57203368a7ebd8921d0ef90c87f48601d0b23eefc21e604c494e7a`，源码归档为 `b007e37f61ea15c60020cf5d6eeaa01af076a44f56c9c8ba13c5f8a7e4b08559`。解包后验证 `m1136-cutover`、`m1136-print-recover` 入口和单次状态查询计划。[安装包](../../../toolchain/windows-driver-lab/pi-linux-lab38.zQaNJO/m1136-independent_0.1.0~lab38_armhf.deb) · [源码归档](../../../toolchain/windows-driver-lab/pi-linux-lab38.zQaNJO/m1136-independent_0.1.0~lab38_source.tar.gz) · [构建记录](../../../toolchain/windows-driver-lab/pi-linux-lab38.zQaNJO/pi-build.log)

lab38 和 lineart6 安装后，首次执行从登录目录发起，旧队列身份检查要求工作目录为 `/`，切换在改变服务前中止。以根目录重试通过。工具启用两项独立服务，核对 `m1136usb:/printer`、PPD `0.3`、默认普通纸和 eSCL 空闲，再恢复三项原 CUPS 单元。随后新版 `--printer-status` 实体读取了 PJL 状态码 `10407`、`ONLINE=TRUE` 和一条独立设备通知。Windows 参考监视器没有映射该状态码，结果保留原始设备字段。USB 接口已释放，占用归零。首次失败已在源码中修正，命令入口会先切换工作目录。本地 150 项相关回归通过。[首次拒绝](../../../toolchain/windows-driver-lab/pi-linux-lab38.zQaNJO/pi-verify-live.log) · [实机切换与状态记录](../../../toolchain/windows-driver-lab/pi-linux-lab38.zQaNJO/pi-verify-live-root-cwd.log)

## lab32 对应源码重建

Pi ARMv6 从核对过摘要的对应源码归档重建安装包。新目录生成的 ARMHF 安装包与已部署的 lab32 逐字节一致，SHA-256 为 `4a3823e039c042aa810f013aa4b23c9be950a4f96e8e2699d6bf261b1ddaf156`。两次构建使用同一套 CUPS 开发头文件与归档时间戳。[源码归档](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/lab32/m1136-independent_0.1.0~lab32_source.tar.gz) · [重建回执](../../../toolchain/windows-driver-lab/mac-native-physical.yO3ZHG/lab32/rebuild.txt)

## lab31 对应源码重建

在 Pi ARMv6 的新目录解开经摘要核对的 lab31 源码归档，复用记录中的 CUPS 开发头文件及构建时间戳 `1795970587`。重新生成的 ARMHF 安装包与已部署版本的原安装包逐字节相同，SHA-256 为 `a17b56c0aa339abe35e1e06bbf8482a1e231646ee5d42637f6fac02b866ac560`。部署在系统中的 lab31 与 AirSane 线稿包均通过 `dpkg -V`。重建在私有目录完成。[构建回执](../../../toolchain/windows-driver-lab/pi-rgb300.W5HR0G/pi-rebuild.txt) · [lab31 对应源码](../../../toolchain/windows-driver-lab/twain-native-memory.ch0VQA/m1136-independent_0.1.0~lab31_source.tar.gz)

## lab15 对应源码与安装流程

lab15 提供对应源码包。两次在 Mac 上生成的源码归档逐字节一致，含 49 个文件，大小 99824 字节，SHA-256 为 `48ce6ac96cdec73e5d2a8b07ad201667bfedbed6705307b7806910a483e341ce`。归档包含 Python 和 C 源码、头文件、PPD、systemd 单元、构建说明及 JBIG 许可证。Pi 从归档解出的独立目录，使用已记录的编译器和系统依赖，重建出与已验收 lab15 逐字节相同的安装包。Mac 的 36 项扫描与网络回归通过。[构建说明](BUILD.md) · [源码包](../../../toolchain/windows-driver-lab/linux-deb-source.8texB3/m1136-independent_0.1.0~lab15_source.tar.gz) · [Pi 重建记录](../../../toolchain/windows-driver-lab/linux-deb-source.8texB3/pi-rebuild.txt)

基线为 `b325955`。新增 `tools/build_m1136_linux_deb.py`，在 Pi 原生构建 `m1136-independent` 的 armhf 软件包。包内提供 CUPS A4 筛选器、PPD、`m1136usb` 后端、独立 PRINT/EWS 与 SCAN 原生库，以及 `m1136-management`、`m1136-scan-settings` 和 `m1136-scan-capture`。启动器固定已安装库的 SHA-256，并让所有入口使用同一个持久 USB 锁。SCAN 加载器现在也能够以普通服务账户读取 root 所有、0555 的安装库。

安装脚本只通过 tmpfiles 创建状态目录和锁。程序及启动器由 root 所有，打印目录由 `lp` 管理，设备锁由共享群组 `lp` 使用。`f` 规则保留既有内容，重装时不会清空未确认的 USB 操作。包不自动注册队列或启动服务。卸载通过 dpkg 移除程序文件，设备状态留在 `/var/lib/m1136-independent`。[Debian dpkg 手册](https://manpages.debian.org/bookworm/dpkg/dpkg.1.en.html) [tmpfiles 文件语义](https://manpages.debian.org/bookworm/systemd/tmpfiles.d.5.en.html)

## 重建

在目标 armhf Pi 上准备 C 编译器、libcups 光栅开发头文件、libusb 1.0.26 开发包、`pkg-config`、Python 3 和 `dpkg-deb`。标准系统头文件已经就位时可以省略 `--cups-include`。

```sh
python3 tools/build_m1136_linux_deb.py \
  --epoch 1795936796 --version '0.1.0~lab1' \
  --output './m1136-independent_0.1.0~lab1_armhf.deb'
```

相同源、工具及时间戳下，在实际 ARMv6 Pi 的两次构建逐字节一致。最终包为 92136 字节，SHA-256 为 `1e933f4f8a1334408db856f8a1205c0882ea6c6b1fc68aa5ada74869e299acc5`。位置为 `toolchain/windows-driver-lab/m1136-linux-deb.o6QjTW/release/m1136-independent_0.1.0~lab1_armhf.deb`。原生接口要求 libusb 1.0.26，已在构建和包依赖中表达。主机另通过 31 项打印与扫描相关回归。

## Pi 安装验证

在隔离的 dpkg 根目录使用 Pi 已安装的六项依赖元数据，实际安装、重装和卸载最终包。40 个程序和数据文件通过 dpkg 内容核对，CUPS 后端发现及三个维护入口通过。`lp` 实际装载两个原生 USB 库。重装保留同一锁 inode、预置未确认标记和独立作业回执。以包内文件运行的隔离 CUPS 调度器通过 PDF 提交，后端返回 HOLD，调度器将 `PackagedLab-1` 保留为无限期待处理作业。未触发 USB 发送。[安装与卸载记录](../../../toolchain/windows-driver-lab/m1136-linux-deb.o6QjTW/pi-package-lifecycle-final.txt)

卸载确认移除了后端、筛选器和扫描入口，并保留锁文件及测试作业记录。隔离调度器已退出。生产 CUPS 调用 ID 前后一致，四项生产服务保持 active。早期隔离队列测试因未镜像 CUPS 自带的执行辅助程序而失败，补齐测试环境后重跑通过。安装验证在独立根目录进行，生产部署、已安装包的实物出纸及独立图像扫描仍待验证。

## 安装与退出测试配置

使用 `apt install ./m1136-independent_0.1.0~lab1_armhf.deb` 安装程序。需要测试队列时，使用新的队列名和 `/usr/share/ppd/m1136-independent/m1136.ppd`，设备 URI 为 `m1136usb:/printer`，错误策略设为 `abort-job` 并关闭封面。撤离测试配置时，先删除本次创建的测试队列，再用 `apt remove m1136-independent` 移除程序。共享锁状态及发送回执保留。当前设备身份及 USB 位置仍绑定已验证的 Pi 配置。[原生直连测试](../print-cups-direct-usb/REPORT.md) [共享 USB 锁](../usb-shared-lease/REPORT.md)

## lab27 源码重建与安装完整性

在 Pi ARMv6 的新目录中解包对应源码，使用 GCC 12.2.0、libusb 1.0.26、SANE 1.2.1、CUPS 2.4.2-3+deb12u9 头文件和 `dpkg-deb` 1.22.22-6-g7962 重建。生成包与实际部署候选逐字节一致，发行包的文件摘要清单也与已安装清单一致。Pi 对已安装文件执行了 `dpkg -V`，未报告差异。[源码与安装包](../linux-print-held-one-sheet/REPORT.md) · [重建记录](../../../toolchain/windows-driver-lab/pi-cups-usblp.IeiFi5/pi-rebuilt.txt)

将两个 CUPS 开发包解包到私有 SDK 目录后，在对应源码归档的解包根目录执行以下命令。

```sh
python3 tools/build_m1136_linux_deb.py \
  --epoch 1795956000 --version '0.1.0~lab27' \
  --cups-include /path/to/sdk/usr/include \
  --output './m1136-independent_0.1.0~lab27_armhf.deb'
```

在 Pi 的隔离 dpkg 根目录完成 lab26 安装、lab27 升级、lab26 回滚、lab27 再升级以及卸载。每次安装均核对全部 65 个包文件，使用 `lp` 装载独立 USB 库并核对 CUPS 入口是否随版本正确切换。模拟 USB 占用的 inode 与内容、模拟打印回执全程保留。卸载移除了后端和旧服务的保护配置。生产快照核对两项独立服务和四项旧服务的状态及调用 ID、空闲打印队列、共享占用和原实体打印回执。隔离安装过程没有申请 USB 接口。[生命周期记录](../../../toolchain/windows-driver-lab/pi-cups-usblp.IeiFi5/pi-package-lifecycle-lab27.txt)
