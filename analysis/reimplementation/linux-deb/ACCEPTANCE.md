# HP M1136 Linux 交付：lab82 验收现状与剩余门槛

目标是在 Raspberry Pi Model B Rev2／ARMv6 Bookworm 上，以独立 USB 实现提供 **CUPS 打印、SANE／AirSane 平板扫描、USB／EWS 管理，以及可重建的安装与回退包**。2012 Windows CAB 是行为参考，不要求 Linux 提供 Windows ABI。其他家族机型的传真、ADF、内建网络和未取得的 SDK／固件不计为 M1136 已实现能力。[交付范围](../../../GOAL.md#1-交付范围) · [详细矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)

**2026-12-05 ~ 12-06 实机里程碑进展：**
- **故障恢复已闭合**：M1136 整机重上电为 `001/006`；修复了同开机长期运行下 volatile journal 轮转导致找不到早期断连记录的问题（[scan_recover_reconnect.py](../../../tools/scan_recover_reconnect.py)，51 项单测通过），随后在隔离单元完成受控 GET6 恢复（`restored: true`）、清空原 `scan` 租约（inode `263793`）并恢复旧 CUPS。
- **1200 dpi RGB8 90 秒首帧窗口实机通过**：使用含 `su_read_first_image` 的 ARMv6 原生库重新取得配置资格（`20261205-015304-258ae9`）并完成实机采集（`20261205-015743-b2741a`，142 秒），取得完整 **1200 × 1200 RGB8** PPM（597 份原始帧核验通过、`known-scan-normal`），原服务恢复。[详细记录](../scan-config/RGB-1200.md#1200-dpi-rgb8-90-秒首帧窗口实机通过2026-12-05)
- **开源许可与 `lab81` → `lab82` 可复现构建通过**：按权利人授权以 `GPL-2.0-or-later` 补齐 21 个源码文件 SPDX 标记、规范 3 个 C 头文件 SPDX 行并新增包级 `copyright`。最新 `0.1.0~lab82+roi1200` 在 Pi ARMv6 两次原生构建逐字节一致（`.deb` `8e537555...0ebdcce`，源码包 `41720b8e...6c2ae55`），封存归档 `79781f5d...603260b` 离线审计通过：`has_package_copyright: true`、`code_without_spdx: []`。
- **双栈局域网与免驱 AirPrint 生命周期闭环（`lab82`）**：`cups-prepare` 与 `m1136-network` 按 `lan.conf` 自动同步队列 `Shared Yes/No`、开启 CUPS IPv4/IPv6 双栈监听（`:631` 与 `[::]:631`），并在服务运行期间动态发布免驱 AirPrint Avahi 服务、停止或回退时自动撤回；`m1136-cutover` 自动备份/恢复旧版静态 AirPrint 广播。已从 Mac 实测 CUPS（`:631`）与 AirSane（`:8090`）在 IPv4 与 IPv6 下均返回 HTTP 200，AirPrint 免驱自动识别通过，且线上 `dpkg -V` 零漂移。
- **`lab81+roi1200 / lineart11` 实机切换、管理、扫描、打印交替与回退演练通过**：
  - 安装校验 `dpkg -V` / `dpkg --audit` 为空；
  - 实机只读 EWS 管理查询通过：`--media-details`（`Tray1 / iso_a4_210x297mm / plain`，HTTP 200）、`--product-config`（`CE849A / CNJKMDS2HB`，HTTP 200）、`--product-usage`（`5790` → 打印 8 张后 `5798`，HTTP 200）；
  - 同窗口完成 **eSCL 实扫（150 dpi Gray8 `296×300`）→ A/B 逐份整理（`M1136Independent-7`）→ A/B 非逐份整理（`M1136Independent-8`）→ eSCL 实扫（`296×300`）**交替闭环，每次共享租约均归零；
  - 完成一次实机 `m1136-cutover rollback`（`legacy-restored`）演练，随后按用户要求重新 `activate` 并启用 `enable-on-boot` 投入长期运行。
- **用户纸面实机确认**：用户确认 8 张 A/B 纸的实际出纸时间顺序（`ABAB` / `AABB`）、单面与方向标记均正常，详见 [A4 份数和页序纸面验收](../linux-print-copies-boundary/PHYSICAL.md)。后续长尾项为既有标尺样张量测（可选）、高 dpi 条带/整幅、更多非默认纸型/介质实机出纸、打印写入中取消与长期日常稳定性观察。

| 门槛 | 已有证据及适用范围 | 未闭合的验收 |
| --- | --- | --- |
| 打印编码、完整性和纸面（P01–P04 的 Linux 部分、U01） | [A4 单张](../print-cups-single-sheet/GEOMETRY.md)的实际出纸、标记完整及原始 ZJS／独立 JBIG 解码已核对。lab80 的 [A/B 见证件](../linux-print-copies-boundary/REPORT.md#low-coverage-physical-witness)经真实 CUPS 和模拟 USB 得到 `AB`、`ABAB`、`AABB`；[纸型](../linux-print-paper-sizes/REPORT.md)、[介质](../linux-print-media/REPORT.md)、[质量](../linux-print-quality/REPORT.md)、[布局／多文档](../linux-print-layout/REPORT.md)是隔离或软件级证据。 | 用当前组合记录真实 USB 与纸面。先量既有标尺样张，再观察两种整理的实际出纸时间顺序。按矩阵补非默认纸型、介质、方向／缩放、布局、质量和多文档的纸面验证；不能用页数计数证明方向、像素或整理。保留 Bookworm 的 [PDF 自动旋转差异](../linux-print-layout/REPORT.md)，不宣称原厂半色调或 Windows 旋转全等。 |
| 平板采集与图像（S01–S05、S08） | 已有 75／150／300 dpi 常规实扫，600 dpi [RGB8](../linux-full-platen-600/REPORT.md#实体-600-dpi-rgb8-经-escl-完整交付)、[Gray8／线稿](../linux-full-platen-600/GRAY.md)整幅及 [1200 dpi 固定 Gray8 选区](../linux-airsane-service/FIXED-1200.md#pi-上的-1200-dpi-固定选区实机-escl)的完整图像及原始数据。公开发现最高 600 dpi，1200 dpi 灰度方形是显式可选路径。 | 1200 dpi RGB8 [旧资格通过而采集超时](../scan-config/RGB-1200.md#1200-dpi-rgb8-首次实体采集)，没有图像。原故障帧的[离线重放](../scan-config/RGB-1200.md#用原故障帧验证首帧等待触发点)确认 90 秒等待在 PAGE_START 后启用，但设备是否会返回首帧仍未证实。恢复后用新的资格验证固定彩色方形，之后再逐级验证高 dpi 条带、更大范围和模式。条带模型不替代实机。另补物理位置／比例、色彩及重复性，保留处理和格式差异。 |
| 状态与管理（M01–M05、U01/U02） | [独立查询](../management-usb/REPORT.md)已得到电源 `15/0`、状态、页数、耗材、产品、纸盒／附件等历史 USB 回复，产品配置和总印次均有真实 HTTP 200。新的纸盒详情解析通过历史实机回复回放。 | 在空租约下用当前版本按次执行并归档固定只读查询，特别是 `--media-details` 的实机回执及错误／异步状态语义。设备控制写入单列，必须有授权、原值、读回和恢复记录；不把离线 PJL 生成当作设备写入验收。 |
| 取消、断线、争用（P04、S04、U02） | [活动 eSCL 取消及复扫](../linux-airsane-service/REPORT.md#escl-活动作业取消)、[活动扫描后历史整机重连](../linux-scan-reconnect-retry/REPORT.md#整机断电后的恢复与-75600-dpi-实扫)及部分管理恢复有实体证据。lab72 [待滤镜取消](../linux-print-status/REPORT.md#等待滤镜输出时取消打印)、lab78 [像素交付取消](../linux-sane-backend/REPORT.md#usb-已释放后的交付取消)、lab80 [预检／租约保护](REPORT.md#lab80-的扫描恢复预检)为隔离回归。另见 [lab80 三个入口的共享租约回放](REPORT.md#lab80-共享租约回放)；只验证 USB 前准入，不是并发设备传输。 | 当前故障尚未恢复；需要一次新连接上的 GET6 和正常关闭。真实打印写入中的取消、未结算传输的判别与后续恢复以及更多竞争分支仍待验证。未确认时保留租约与回执，不重传。 |
| 客户端、交替和稳定性（S08、G05） | 历史 Mac 独立 IPP 打印及图像捕捉通过；lab60／lineart10 [同窗口扫描→打印→扫描](../linux-cups-service/REPORT.md#同一-usb-上的扫描打印扫描)原始证据已重新核对。lab44 [真实 Pi 重启](../linux-cutover/REPORT.md#实体-pi-跨重启验收)后独立服务及小选区实扫通过；[五小时自然空闲](../linux-cutover/IDLE.md#五小时回执及首次采集入口)同一连接无新增 URB，随后一次 150 dpi 采集通过且原服务恢复。 | 用当前组合补 Mac 原生发现及客户端验收、较长期间重复和交替作业、维护窗口后稳定性与回退复核。历史一次交替、重启或空闲扫描不证明当前候选长期稳定，也不证明空闲后所有模式。不要为测试该次 USB 恢复而重启 Pi 或加 keepalive。 |
| 构建、安装、配置和回退（G04、G05） | [lab80 对应源码和构建](REPORT.md#lab80-的扫描恢复预检)两次 Pi 原生构建字节一致；配套 AirSane、回退包和源码均在九项验收归档中。Mac/Pi 从 [Git 清单](assembly/lab80/manifest.json)装配一致，隔离成对升级、降级、依赖保护和卸载通过。[操作指南](OPERATOR.md)有配置、启动和回退步骤。 | 在当前候选的实际服务窗口确认队列、PPD、活动服务集、启动配置及回执可恢复，不能用隔离 dpkg 等同生产切换。保留历史可用回退。 |
| 来源、许可和公开发行（G01 的 Linux 管理范围、G02–G04） | [权属待审清单](ATTRIBUTION-REVIEW.md)绑定候选和回退源码到对应 Git 树，记录既有 JBIG／AirSane 声明及独立依赖。当前包仅供私有验收。 | 权利人确认可分发范围、归属和依赖许可，审核并装入新产物的包级声明，然后重新审计／重建。测试和哈希不授予许可。Windows ABI、安装和 UI 对照留作参考，不拿缺失 Windows 可交付件阻塞或替代 Linux 功能判断。 |

## 现场顺序与停止条件

1. **先恢复原故障。** 将 M1136 整机断电再上电，不重启 Pi；按[匹配包恢复入口](PHYSICAL.md#使用候选恢复程序不安装候选包)核对原回执、同一设备的新连接、暂停服务和原租约。只读通过后才进入一次受控 GET6，确认回复、关闭和原服务恢复。任一阶段不确定就保留占用，不继续后面的作业。
2. **随后独立进行高 dpi 检查。** 保留已消费的旧资格；用新连接和复核过的 ARMv6 原生库产生新的配置／采集包。固定彩色选区先于条带。保存参数、原帧、完整 PPM、释放和服务回执。[彩扫步骤](../scan-config/RGB-1200.md#单独封存的配置窗口)
3. **另开候选服务窗口。** 从 [lab80 配对操作指南](OPERATOR.md)留存版本和队列基线；分开执行 A4 纸面、常规打印与扫描、只读管理、取消和稳定性用例，前一项未结算时不启动后一项。已确认屏蔽的风险用例先跑离线，不为凑回归数量故意制造不可恢复实机状态。记录开始／结束连接、原包与候选摘要、作业或配置回执 ID、纸面或像素证据、结果和回退前后状态。未运行填“未执行”，未知填“未确认”，不填“通过”。

本页是门槛盘点，不是完成签收。实体、模型和归档重放三类证据保留各自版本及边界；等开放项有对应证据后再作最终审计。
