# 项目最终目标与完成门槛

当前交付为 HP M1136 的独立 Linux 驱动，以 Raspberry Pi Model B Rev2／ARMv6 为验收平台。原厂 Windows CAB 和既有 Windows 试验用于确定协议及功能行为。最新 `0.1.0~lab82+roi1200` 与 `0.4.16+lineart11` 已补齐 `GPL-2.0-or-later` 许可声明、同开机轮转日志断连恢复、1200 dpi RGB8 90 秒首帧实机采集、A/B 多份整理实机出纸、双栈（IPv4/IPv6）CUPS 与 AirPrint 动态 Avahi 生命周期管理，并在 Pi 启用 `enable-on-boot` 正式服役（`dpkg -V` 零漂移）。历史开发记录保留此前的候选及其测试结果。[当前交付与验收](#1-交付范围) · [最新验收现状](analysis/reimplementation/linux-deb/ACCEPTANCE.md)

Pi 的 lab80／lineart11 验收归档包含候选、lab33／lineart5 回退包、对应的驱动源码、AirSane 重建入口和固定 1200 dpi 灰度 eSCL 票据。lab80 在 Pi ARMv6 两次原生构建逐字节一致，并通过隔离升级及回退，生产仍保持 lab33／lineart5。Git 中的装配入口及 lab80 清单在 Mac 与 Pi ARMv6 从单件重建了逐字节一致的封存归档。[装配方法](analysis/reimplementation/linux-deb/BUILD.md#reassemble-a-sealed-candidate)。lab66 的 600 dpi 整幅线稿修复经包内 SANE 及真实 `scanimage` 核对了 4,319,400 字节的合成 PBM。lab74 的只读审计在 Mac 与 Pi ARMv6 得到相同包、源码与 AirSane 构建材料清单；确认候选驱动缺包级版权文件且 21 个代码文件缺逐文件 SPDX 标记。lab75 补上旧 AirSane 切换检查使用的 `iproute2` 依赖，隔离缺包对照和 Pi 的 APT 模拟通过，驱动常规文件未改。候选的实体复测和公开发行许可仍待验收。lab80 与 lab33 的对应源码已逐文件对照 Git，并整理未标记源码、配置及权属待审清单；此举不授权公开发布。[权属待审清单](analysis/reimplementation/linux-deb/ATTRIBUTION-REVIEW.md) · [发行审计](analysis/reimplementation/linux-deb/LICENSES.md#lab74-offline-release-readback) · [验收归档](analysis/reimplementation/linux-deb/REPORT.md#当前-pi-验收组合) · [操作指南](analysis/reimplementation/linux-deb/OPERATOR.md)

新源码接通了私有 gzip 滤镜与 PDF 页范围滤镜：只在完整 gzip 成员、运行期标记和解压长度均核对后允许确认空选择。ARM64 和 Pi ARMv6 解包候选的 30 项隔离 IPP 提交结果一致，覆盖两种多页合一设置、空选择与可打印文档混排及整份零页；损坏的压缩成员或畸形 PDF 使试验作业零 USB 尝试。这不是实体出纸证明，也不改变已封存的 lab69。[压缩 PDF 空选择](analysis/reimplementation/linux-print-layout/GZIP-IPP.md#verified-empty-selections-in-compressed-pdf-jobs)

lab71 给私有 gzip 滤镜设置单文档 129 MiB 压缩输入、128 MiB 解压数据和 4096 成员上限。Pi ARMv6 包内 15 项原始 IPP 请求和 32 项页范围用例与 ARM64 隔离结果一致，超限不会让同作业内其他页面送印。这不是调度器总磁盘配额。lab73 的隔离回放再覆盖 PNG、纯文本、单份直通 ZJS 和 PNG／文本混合件；25 项结果与 ARM64 一致，13 份有效压缩作业的 ZJS 逐字节匹配未压缩对照，8 份损坏作业没有 USB 尝试。[非 PDF 压缩输入](analysis/reimplementation/linux-print-layout/GZIP-IPP.md#png-plain-text-and-explicit-raw-zjs)[压缩暂存上限](analysis/reimplementation/linux-print-layout/GZIP-IPP.md#gzip-spool-limits-after-lab70)

lab73 的 SANE 在最后一次成功读取像素后立即关闭匿名图像暂存文件，客户端不必关闭句柄才能释放空间。ARM64 和 Pi ARMv6 分别验证描述符回收、实际参数、EOF 和同句柄复扫；实用 `scanimage` 输出的整幅合成线稿逐字节一致。[扫描暂存回收](analysis/reimplementation/linux-sane-backend/REPORT.md#最后像素交付后立即释放暂存)。lab78 包内工作进程在 USB 已释放后的像素核验、交付阶段正确响应 SIGTERM，包内 SANE 通过独立回放验证不发布取消时只收到的部分图像。[交付取消](analysis/reimplementation/linux-sane-backend/REPORT.md#usb-已释放后的交付取消)。lab74 也在客户端取得取消结果时丢弃未读暂存，ARM64 和 Pi ARMv6 验证无像素交付且同句柄可复扫；不改变实体采集中的取消条件。[读取取消回放](analysis/reimplementation/linux-sane-backend/REPORT.md#客户端取消读取时丢弃未读图像)

新打印后端在等滤镜管道时也能响应取消。ARM64 隔离 CUPS 和 Pi ARMv6 解包候选的 `Cancel-Job` 均在写端保持打开时使后端退出，没有进入 USB；随后同一 PDF 正常完成一次模拟写入。此前 lab71 的等待已复现，真实 USB 写入中的取消仍待验收。[取消回放](analysis/reimplementation/linux-print-status/REPORT.md#等待滤镜输出时取消打印)

lab68 接收 IPP gzip PDF 的 Print-Job 与 Send-Document。Ghostscript 启动器只有成功退出时才向下游提交结算标记，防止在已完成一页但转换器失败时发送该页。合成 IPP 验证成功件和错误件后，另核对 PDF、PNG 和文本混合件的页序。lab69 已验证未压缩 PDF 的空选择，多文档可继续输出其余页，整份为空时零写入且正常完成。该封存包上的 gzip 或普通管道 PDF 空选择仍会取消。隔离 IPP 另复现了系统 gzip 滤镜忽略后续成员的问题。[空页选择](analysis/reimplementation/linux-print-layout/REPORT.md#verified-empty-pdf-selections) · [压缩输入](analysis/reimplementation/linux-print-layout/GZIP-IPP.md) · [光栅结算](analysis/reimplementation/linux-print-layout/REPORT.md#renderer-exit-after-a-complete-raster-page)

lab65 为活动扫描恢复记录每次连接的 GET6 尝试与结算，Pi 隔离验证重复恢复、连接地址复用和中断续接。LAN AirSane 允许 Pi 自身地址查询 ScannerStatus，隔离验证原客户端名单的约束。CUPS USB 后端在读取直通 ZJS 前取消额外 IPP 份数请求。[扫描恢复](analysis/reimplementation/linux-scan-reconnect-retry/REPORT.md#活动扫描恢复的设置请求重试) · [LAN 状态](analysis/reimplementation/linux-lan-profile/REPORT.md) · [直通份数](analysis/reimplementation/linux-print-status/REPORT.md#zjs-直通的份数边界)

lab67 的独立 CUPS 后端根据本机调度器的活动作业文档数验证滤镜输出，将完整文档合为一次提交。ARM64 和 Pi ARMv6 隔离 CUPS 覆盖 16 项真实 IPP 回放，10 项成功输出摘要一致，首末文档失败等六项没有模拟 USB 写入。lab67 两次 ARMv6 构建的安装包逐字节一致，候选与 lineart11 已通过 Pi 隔离升级、回退及卸载。[多文档基线与回放](analysis/reimplementation/linux-print-layout/REPORT.md#ipp-jobs-with-more-than-one-document) · [包与重建](analysis/reimplementation/linux-deb/REPORT.md#lab67-的多文档打印候选)

lab62 候选支持 1200 dpi RGB8 首个图像帧的延长等待，并要求中断的扫描在重连后读回设置再恢复服务。Pi ARMv6 两次构建字节一致，与 lineart11 通过隔离升级、回退及卸载。新候选的彩扫实机复测待打印机重新上电后继续。[lab62 验收](analysis/reimplementation/linux-deb/REPORT.md#lab62-的首图等待与断线恢复候选)

lab63 已打包纸盒详情。Pi ARMv6 上两次原生二进制构建逐字节一致。包内管理和 SANE 保持已发布选项兼容，lab63 与 lineart11 通过隔离升级、回退、再安装及卸载。生产仍为 lab33／lineart5，实体复测待恢复设备后进行。[lab63 安装候选](analysis/reimplementation/linux-deb/REPORT.md#lab63-的纸盒详情候选)

Pi 已暂存同包的 lab75 恢复程序、SCAN 探测器和原生库。隔离演练确认生产 lab33 缺新版探测入口，成套挂载可让 `saned` 运行探测器；无效租约在 USB 前被拒。只读恢复仍缺有效重连，不清除原占用。lab76 在记录连接尝试前先核对探测器和配套库；Pi 的包内验证在缺失运行目录时拒绝、匹配时通过，模型同时验证已发送或未确认的探测不会重放。lab77 将 GET6 结算绑定到原租约的 inode 和时间；Pi 包内隔离测试确认在探测或写恢复意图期间替换、改写租约时不清除占用、不启动服务。lab79 的包内恢复程序通过四个落盘边界回归，发现 USB 连接变化或待处理服务任务时保留原占用，不启动服务。lab80 将只读预检与实际恢复的暂停条件统一；Pi 包内回归通过，实体只读复查仍缺新的重连记录。[只读预检](analysis/reimplementation/linux-deb/REPORT.md#lab80-的扫描恢复预检) · [落盘边界检查](analysis/reimplementation/linux-scan-reconnect-retry/REPORT.md#两次落盘后重新核对连接和服务) · [租约结算检查](analysis/reimplementation/linux-scan-reconnect-retry/REPORT.md#探测回执绑定到原扫描租约) · [探测运行环境检查](analysis/reimplementation/linux-scan-reconnect-retry/REPORT.md#尝试记录之前核对探测运行环境) · [现场恢复准备](analysis/reimplementation/linux-deb/PHYSICAL.md#lab75-恢复探测器的暂存与检查)

lab75 与 lineart11 在 Pi 的隔离包内复验确认 1200 dpi 固定灰度的 eSCL PNG 和 `scanimage` PGM 均与模型一致，随后正常完成 150 dpi；30 项无效票据未启动工作进程。[lab75 包内复验](analysis/reimplementation/linux-airsane-service/FIXED-1200.md#lab75-与-lineart11-包内复验)

lab63 与 lineart11 的实际包内 SANE、AirSane 和启动器在 Pi 的无 USB 隔离单元通过方形 Gray8 1200 dpi eSCL 与 `scanimage` 回归。两条交付路径各核对全部 1,440,000 个模拟样本。公开 eSCL 保持 75／150／300／600 dpi，条带票据继续拒绝。候选包尚未在生产运行。[实际包内回归](analysis/reimplementation/linux-airsane-service/FIXED-1200.md#lab63-与-lineart11-包内回归)

lab64 修复 CUPS 展开多份打印后超过 32 个光栅页被拒的问题。隔离 IPP 的 17 页两份作业在两种整理模式下均生成 34 页，逐页核对顺序和像素。Pi ARMv6 包内滤镜核对文件和管道输入，并在光栅截断或超出 16 MiB ZJS 预算时拒绝整份作业。lab64 与 lineart11 已通过 Pi 隔离安装和回退，生产仍为 lab33／lineart5。[打印回放](analysis/reimplementation/linux-print-copies-boundary/REPORT.md) · [lab80 A/B 纸面样张与页序](analysis/reimplementation/linux-print-copies-boundary/PHYSICAL.md) · [lab64 安装候选](analysis/reimplementation/linux-deb/REPORT.md#lab64-的-cups-多份打印候选)

已为现用 Pi 组装 lab56 与 lineart9 验收包，包含驱动对应源码和可选整平板构建，两种组合通过隔离升级、回退和卸载。整平板包的 SANE 模块及 lineart9 程序交付 5100 × 7014 合成彩色 PNG，解码后的 107,314,200 字节与源数据一致。独立 USB 整平板配置又完成实体 600 dpi RGB8，设备实报 5072 × 7013，PPM 与全部原始帧核对通过，原服务自动恢复。整幅 eSCL 实机已交付 5072 × 7013 RGB PNG，全部像素与 USB 原始数据一致。lineart9 提前丢弃活跃作业，缺少 Completed 状态，已回退原服务。lineart10 已在隔离 Bookworm 复现并修复长作业状态丢失，覆盖 HTTP/1.0、HTTP/1.1、晚到取消和慢速取图。lineart10 的 ARMv6 安装包已实体复验。相同作业在 133 秒时仍为 Processing，取图完整后为 Completed／1 张，全部图像字节与原始帧一致，原打印队列已恢复。物理尺寸和发行许可继续验收。[作业状态修复](analysis/reimplementation/linux-airsane-service/JOB-RETENTION.md) · [安装候选](analysis/reimplementation/linux-deb/REPORT.md#当前-pi-验收组合) · [600 dpi 整平板验证](analysis/reimplementation/linux-full-platen-600/REPORT.md) · [源码与许可清单](analysis/reimplementation/linux-deb/LICENSES.md)

600 dpi 整幅新增可选 Gray8 和线稿实现。Bookworm 上实际 C SANE 入口经模拟 USB 帧交付 5100 × 7014 图像，逐字节核对 35,771,400 个灰度字节及 4,474,932 个线稿字节。Pi 已从对应源码构建 ARMv6 lab58 整平板包，包含 RGB 和 Gray 两个开关。Gray8 实机返回 5072 × 7013，全部 35,569,936 个样本经 eSCL 逐行匹配，原队列已恢复。BlackAndWhite1 实机也返回同样的行列，1 位 PNG 的每个像素符合原始灰度的阈值 128。两个窗口均恢复原队列。[灰度及线稿候选](analysis/reimplementation/linux-full-platen-600/GRAY.md)

lab55 的独立 CUPS 修复了 PDF 页码范围与多页合一组合时的源页选择。在 ARMv6 上，文件和管道输入的完整打印数据与独立预选源页一致。新版和 lineart8 的隔离成对升级、回退及卸载通过。Bookworm 的默认 PDF 自动旋转及相关实体布局仍待验收。[PDF 布局](analysis/reimplementation/linux-print-layout/REPORT.md) · [安装候选](analysis/reimplementation/linux-deb/REPORT.md#lab55-的-pdf-源页选择)

lab54 的 SANE 灰度和彩色对比度在 Pi ARMv6 经真实 `scanimage` 验证，六组输出与原厂映射的合成对照逐字节一致。lineart8 的隔离 eSCL 整幅合成彩扫完整交付，600 dpi 整幅及对比度仍待实扫。[对比度](analysis/reimplementation/linux-sane-backend/REPORT.md#sane-灰度和彩色对比度) · [整幅候选](analysis/reimplementation/linux-full-platen-600/REPORT.md#lineart8-原生-armv6-候选)

lineart9 的 eSCL 亮度和对比度已用 Pi ARMv6 实际安装包和系统 SANE 客户端完成六次隔离扫描，另核对了默认值、管理员设置及九种无效请求。常规 lab56 与 lineart9 的实机灰度色调验证完成，296 × 300 图像全部像素与原始数据独立换算一致，接口释放和服务回退已核对。Pi 已从随包源码重建历史安装包，重放原时间后逐字节一致。新打包入口两次独立 ARMv6 构建的整包也逐字节一致。[网络亮度和对比度](analysis/reimplementation/linux-airsane-service/TONE.md) · [实体窗口](analysis/reimplementation/linux-deb/PHYSICAL.md) · [可复现构建](analysis/reimplementation/linux-airsane-service/REPRODUCIBLE.md#pi-原生可复现包)

Pi ARMv6 的 lab53 通过私有 CUPS 验证了 USB 缺失、忙和残留占用等五种暂挂情形。提示存入当次 IPP 作业，成功作业照常完成。候选仍在暂存，生产队列和 USB 缓存计数一致。[打印状态](analysis/reimplementation/linux-print-status/REPORT.md) · [lab53 候选](analysis/reimplementation/linux-deb/REPORT.md#lab53-的-cups-暂挂诊断)

Pi 已在实体 USB 重连后恢复打印，并经独立 eSCL 完成 75 dpi 灰度整幅及 600 dpi 彩色选区。两份 PNG 像素与原始 USB 帧一致，原打印服务已恢复。独立 CUPS 在 Pi 实体端口断开后核对恢复，重连解除测试占用并拦截原作业号。实体活动传输的部分完成仍待验收。[实扫与回滚](analysis/reimplementation/linux-scan-reconnect-retry/REPORT.md#整机断电后的恢复与-75600-dpi-实扫) · [打印恢复](analysis/reimplementation/linux-print-reconnect/REPORT.md)

Mac 经独立 CUPS／USB 提交单面 A4 样张，用户确认一张成品和标记完整。Pi 用 lab56 包内滤镜对该 PDF 和光栅分别重放文件及管道路径，均生成已发送的 3079 字节 ZJS。四种省墨与边缘增强组合正确写入 ZJS 并保留原 JBIG 图像。隔离 Pi CUPS 核对了 PPD 介质选择和 IPP `media-col` 的标签输出。实体介质、纸面量测及打印质量仍待验收。原样张量测工具新增同图独立长度参考，可分别估计横纵的打印和扫描比例；Mac 和 Pi 的合成测试通过，未取得实体读数。[量测方法](analysis/reimplementation/print-cups-single-sheet/GEOMETRY.md#同图独立长度参考) · [网络打印](analysis/reimplementation/linux-lan-profile/REPORT.md#mac-pdf-到实体-usb) · [样张重放](analysis/reimplementation/print-cups-single-sheet/REPORT.md#从-lab56-安装包重放已出纸样张) · [打印质量选项](analysis/reimplementation/linux-print-quality/REPORT.md#lab56-包内选项复核) · [介质投影](analysis/reimplementation/linux-print-media/REPORT.md#pi-armv6-隔离-ipp-验证)

独立 CUPS 的 PPD 0.7 提供标准 IPP Draft 和 Normal，Draft 保持 600 dpi 并启用省墨。隔离 Bookworm 通过 22 项实际 IPP 作业，覆盖 PDF、PNG、PWG Raster 和 Apple Raster，默认输出和显式省墨兼容，RET 独立。旧布局的 21 项回放输出逐字节一致。Pi 原生 lab57 包又经私有 CUPS 完成 10 项 PDF 作业，确认普通、草稿、手动省墨和 RET，USB 计数一致。实体省墨效果继续验收。[打印质量](analysis/reimplementation/linux-print-quality/REPORT.md#标准-ipp-打印质量)

Pi 已在同一个 lab60／lineart10 窗口完成扫描、打印、扫描。两个实体 150 dpi 灰度选区的 PNG 与各次 USB 原始数据一致，中间只提交一个单面 A4 PDF，USB 后端只启动一次。三个作业均结算，原打印队列恢复。用户确认打印作业 6 出纸一张且标记完整，纸面尺寸待量测。[交替实机验收](analysis/reimplementation/linux-cups-service/REPORT.md#同一-usb-上的扫描打印扫描)

Pi ARMv6 的 lab43 用实体 SANE 验证 25% 和 75% 线稿阈值，位图与各次 Gray8 原图逐位一致。SANE 回传已分块校验和输出。600 dpi 整幅与 1200 dpi 的采集内存及实机范围仍需验证。[SANE 实扫与预算](analysis/reimplementation/linux-sane-backend/REPORT.md)

lab44 已在 Pi 实体重启后自动接管独立 CUPS 和 AirSane，Mac 连通新 IPP 队列，重启后实体 eSCL 与原始像素一致。回退恢复原服务及 AirSane 单元文件。自然空闲 5 小时 1 分 2 秒后，首个实际 USB 事务完成 144 × 150 的 150 dpi 灰度实扫，独立核验了图像、释放与关闭。USB 节点时间变化触发恢复保护，经核对原有设备身份与空租约后恢复旧队列。纸面尺寸及高分辨率尚未覆盖的模式继续验收。[跨重启](analysis/reimplementation/linux-cutover/REPORT.md#实体-pi-跨重启验收) · [空闲与实扫](analysis/reimplementation/linux-cutover/IDLE.md)

lab45 将 USB 归档、像素暂存、SANE 交付和独立核验改为分块。Pi ARMv6 用同一份 3600 × 2592 彩色合成输入复验，采集峰值 RSS 从约 121 MiB 降到约 15 MiB，输出图像与原始帧摘要一致。单独启用的 600 dpi RGB 整幅候选在 lab46 的 ARMv6 合成采集达到 180 秒期限后停止。lab48 使用较长的独立会话期限，在 Pi 的完整合成链路核对了 107,314,200 字节和 EOF，采集峰值约 26 MiB。常规版本继续使用默认像素预算，整平板变体已通过实体 RGB8 源像素核验。原厂证据和现有模板已确定首个 1200 dpi 灰度小选区的设置探测参数。[分块链路基准](analysis/reimplementation/linux-sane-backend/REPORT.md#分块采集在-armv6-的验证) · [lab48 构建与合成验收](analysis/reimplementation/linux-full-platen-600/REPORT.md) · [1200 dpi 探测范围](analysis/reimplementation/linux-sane-backend/REPORT.md#1200-dpi-原厂证据与实体探测范围)

按用户要求节省测试用纸。优先使用离线解码、文件端口和现有证据。需观察实物时尽量用同一张测试页覆盖多个检查，只为单张无法验证的项目补印。可将同一张非敏感测试页复用于扫描。

1200 dpi 固定灰度选区的配置入口已接到一次性执行和独立回执核验。配置模型确认 GET、LOCK、SET 和 RELEASE，配置入口禁止 START。独立采集入口须取得同引导、同设备和同设置的一次性配置回执。在合成验证中，1200 dpi Gray8 已核对原始像素、行跨度和释放。独立 CUPS 同时新增省墨和边缘增强选项，四种组合通过 macOS 和 Pi ARMv6 原生 CUPS 离线验收，默认 ZJS 与旧版逐字节一致。1200 dpi 配置和固定选区采集已在实体设备通过，取得 1200 × 1200 PGM。服务工作进程离线验证了在同一 USB 租约内重新确认配置、恢复新采集并核对原始像素。可选 SANE 灰度预设已在真实 Bookworm scanimage 中协商 1200 dpi 并复现全部合成像素。Pi 原生 lab60 通过真机 scanimage，1200 × 1200 灰度全部像素与 USB 原始数据一致，两阶段结算后恢复原打印队列。lineart11 的显式 1200 dpi eSCL 请求已用真实 AirSane／SANE 的离线路径核对全部合成像素，lab61 服务启动器已在 Pi 原生构建。Pi 上的 lab61／lineart11 经显式 eSCL 票据返回 1200 × 1200 灰度 PNG，逐像素匹配原始 USB 数据，原服务恢复且临时开关清理。更多 1200 dpi 区域、模式及打印纸面效果仍待验收。[固定 1200 dpi eSCL](analysis/reimplementation/linux-airsane-service/FIXED-1200.md)[Pi 客户端实机](analysis/reimplementation/linux-sane-backend/1200-ROI.md#pi-armv6-实体-scanimage-验收)[1200 dpi 工作进程](analysis/reimplementation/scan-config/SERVICE-1200.md)[1200 dpi 实机资格与采集](analysis/reimplementation/scan-config/REPORT.md#1200-dpi-实机资格与采集) · [打印质量选项](analysis/reimplementation/linux-print-quality/REPORT.md)

1200 dpi RGB8 固定一英寸选区的仅配置入口已通过 Pi 实机。首次实体采集收到 START 应答、请求设置及页开始事件，随后首个图像等待超时，设备 RELEASE 未确认。保留扫描占用以便恢复，图像验收待继续。[RGB8 实机采集](analysis/reimplementation/scan-config/RGB-1200.md#1200-dpi-rgb8-首次实体采集)

1200 dpi Gray8 右缘纵带的内部模型在 Pi ARMv6 逐行核对 1200 × 14,028 PGM 的全部像素。隔离 `scanimage` 经真实 C SANE 和 Python 分块输出复现同一校验摘要。末行缺失且摘要重算的输出被拒绝。ARM64 和 Pi ARMv6 隔离 eSCL 均核对完整 PNG、像素、1200 dpi 密度、作业状态，以及预留磁盘失败时的终止。纵带实体采集待验收。[灰度纵带模型](analysis/reimplementation/scan-config/GRAY-1200-STRIP.md#隔离-sane-客户端) · [纵带 eSCL](analysis/reimplementation/linux-airsane-service/GRAY-STRIP.md)

1200 dpi RGB8 底缘横带在 ARM64 离线模型中拼接 10,200 × 1,200 三色面。ARM64 和 Pi ARMv6 的隔离 `scanimage` 均复现全部 36,720,000 个 RGB 字节。末尾一个样本被改动并重算摘要的 PPM 仍被拒绝。ARM64 和 Pi ARMv6 的隔离 eSCL 均核对完整 PNG、1200 dpi 密度和全部颜色字节。实体尺寸待验收。[彩色横带模型](analysis/reimplementation/scan-config/RGB-1200-BOTTOM-STRIP.md) · [彩色横带 eSCL](analysis/reimplementation/linux-airsane-service/RGB-BOTTOM-STRIP.md)

两种 1200 dpi 条带在 Pi ARMv6 完成准备并通过受信入口核验，各自通过 22 项模型。Pi 已初始化两个私有记录目录。重连恢复已接入一次 GET6、同一租约 inode 的持久结算和原服务恢复。隔离 ARM64 Linux 通过 141 项测试，包含实际降权启动、继承只读锁和租约同步失败。Pi 已只读核验新入口，实体恢复与采集待验收。[条带维护模型](analysis/reimplementation/scan-config/GRAY-1200-STRIP.md#同一锁内的两阶段维护模型)

USB 地址变化时，两份已验条带包支持用原源码、模板、原生库和两阶段计划生成新封存包。实际执行前复核新连接身份，旧包和所有重新封装的版本共享一次执行登记。隔离 ARM64 Linux 核对了正向封装和拒绝边界，Pi 已拒绝不存在的地址且保留原包。实际重连后换址及采集待验收。[条带换址包](analysis/reimplementation/scan-config/GRAY-1200-STRIP.md#usb-地址变化后的重新封装)

AirSane lineart7 已在 Pi ARMv6 原生构建并通过隔离 eSCL 验收。完整 RGB 和一位线稿 PNG 与源像素一致，五种短、长或无进展输入返回空的 HTTP 503，延迟输入先返回 102 再交付完整图像。另用真实候选 SANE 与 AirSane 校验 600 dpi 整幅合成 PNG，分行解码的 107,314,200 个像素字节与源摘要一致。候选留在暂存目录，实体链路仍待验收。[严格 eSCL 验收](analysis/reimplementation/linux-airsane-service/REPORT.md#平板图像核对后再发送-nextdocument)

lab49 常规版在 Pi ARMv6 两次构建逐字节一致，与 lineart7 在隔离根验证成对升级、回退和卸载。SANE 另新增 75／150 dpi 预览，Pi 的原生前端与真实 scanimage 已通过合成像素验证。管理入口增加产品配置和总印次两个 EWS 只读查询。lab56 在 Pi 上通过实体 USB 验收，两项均返回 HTTP 200，设备总印次为 5789，接口释放及原队列恢复已核对。[安装候选](analysis/reimplementation/linux-deb/REPORT.md#lab49-常规候选的成对升级和回退) · [SANE 预览](analysis/reimplementation/linux-sane-backend/REPORT.md#sane-预览) · [管理查询](analysis/reimplementation/management-usb/REPORT.md)

管理候选增加 EWS 纸盒详情，并逐项从原始回复重算固定查询回执。Pi ARMv6 原生构建通过 50 项 Python 验证和 130 项替身 USB 验证，历史实机介质回复在该候选上重算一致。新入口尚待实体调用。[纸盒详情](analysis/reimplementation/management-usb/REPORT.md#纸盒详情和独立管理回执重放)

Pi ARMv6 的 lab51 用真实 CUPS 和独立 JBIG 解码核对了 18 种固定纸型。对应源码两次构建逐字节一致，与 lineart7 的隔离成对升级和回退通过。八种既有输出与 lab50 逐字节一致，实体进纸、介质及纸面尺寸仍待验证。SANE 的 Gray8／RGB8 亮度与预览已在 Pi 上经真实客户端通过合成验证。两个新增只读 EWS 查询也通过 Pi 回归与入口预览。[纸型验收](analysis/reimplementation/linux-print-paper-sizes/REPORT.md#ppd-06-的其余十种固定纸型) · [亮度验收](analysis/reimplementation/linux-sane-backend/REPORT.md#sane-灰度和彩色亮度)

WIA RAW 线稿和灰度现在以扫描项的位深属性为准。x86 和 x64 WinPE 经 USBSCAN 从虚拟设备核对了 1 位和 8 位 RAW 的头、像素与释放。0.2.0.9 测试签名候选已通过五项原生信任校验、驱动存储回滚及 x86 和 x64 WinPE 的虚拟设备绑定、COM 激活和卸载。完整 Windows WIA 服务和实体扫描仍待验收。[RAW 位深修复](analysis/reimplementation/wia-acquire/REPORT.md#raw-线稿与灰度的位深选择) · [测试签名](analysis/reimplementation/wia-installation/REPORT.md#0209-测试签名与驱动存储回滚)

完整 Windows 的 WIA 应用验收已接入 1 位线稿和 8 位灰度 RAW，支持按请求位深核对 USBSCAN 绑定、回滚和导出图像。两种合成回执及位深错配对照已通过主机验证，实际 WIA 服务仍待验证。[单通道 RAW 验收](analysis/reimplementation/wia-acquire/REPORT.md#从-windows-应用验收单通道-raw)

完整 Windows 合并验收介质已更新至打印 0.1.1.1、WIA 0.2.0.10 和经原生 USBSCAN 验证的新版 TWAIN。主机已读回核对 91 个文件。WIA 新版的五个签名成员及 x86/x64 WinPE 绑定和回滚均通过。[合并验收介质](analysis/reimplementation/windows-lab-external/REPORT.md#加入-wia-02010-和新版-twain-的合并验收介质) · [WIA 签名与绑定](analysis/reimplementation/wia-installation/REPORT.md#02010-测试签名与-usbscan-绑定)

打印 0.1.1.1 已提供对应源码 ZIP。隔离重建得到的 12 个文件与已测试签名包的成员一致。完整组合发行仍待验收。[打印对应源码](analysis/reimplementation/print-installation/REPORT.md#0111-对应源码与隔离重建)

WIA 0.2.0.9 已提供对应源码 ZIP。隔离重建的四个 DLL 和 INF 与已测试签名包一致，四个探针也逐字节复现。[WIA 对应源码](analysis/reimplementation/wia-installation/REPORT.md#0209-对应源码与隔离重建)

Windows 10 x86/x64 组合包已更新到 WIA 0.2.0.10 和配套 TWAIN，继续收录打印 0.1.1.1、EWS 及四组件对应源码。两次打包逐字节一致，验证器拒绝新旧扫描组件混装。完整 Windows 组合安装及正式签名仍待完成。[组合验收包](analysis/reimplementation/windows-candidates/REPORT.md#wia-02010-与配套-twain)

同一 x64 WinPE 虚拟 M1136 已同时绑定打印、EWS 和 WIA。整端口复位后，ZJS 作业、WIA 扫描探针与耗材查询通过，三个包已回滚。完整 Windows 服务及实体仍待验收。[三接口联动](analysis/reimplementation/ews-usb-fixture/REPORT.md#x64-winpe-三接口绑定与复位后作业)

x86/x64 WinPE 已让 WIA 探针和官方 DSM 加载的 TWAIN 数据源交替使用同一 USBSCAN 绑定。每架构 23 次释放确认，三种 TWAIN 传输的像素一致，驱动及数据源已回滚。[交替采集](analysis/reimplementation/twain-production-winpe/REPORT.md#wia-与-twain-交替使用同一-usbscan-绑定)

x86/x64 WinPE 已验证新版 WIA 采集代码和 TWAIN 数据源在竞争时拦截第二次扫描写入。WIA 取消并确认释放后，TWAIN 重试图像与参考逐字节一致。完整 Windows 的 WIA 服务账户、桌面客户端和实体机仍待验收。[扫描占用与恢复](analysis/reimplementation/twain-production-winpe/REPORT.md#拦截-wia-与-twain-的并发扫描)

x86/x64 WinPE 已用实际 LocalService 和 LocalSystem 进程双向核对占用。双方均在竞争时收到忙，释放后重新取得占用，临时服务已清理。完整 Windows 普通桌面账户和 WIA 服务的跨会话验收仍待执行。[服务账户交接](analysis/reimplementation/twain-production-winpe/REPORT.md#localservice-与-localsystem-的占用交接)

普通账户的 x64 WinPE 进程访问共享占用和无关命名互斥体均被拒绝。x86 WinPE 在本地账户登录阶段返回 1355。临时账户与服务均已移除，完整 Windows 上的跨会话验收仍待完成。[普通账户探测](analysis/reimplementation/twain-production-winpe/REPORT.md#普通账户的跨会话探测)

Windows 文件端口验收已接入 RAW 和 IMF 的实际队列能力查询，主机核验打印前后的两版结构及同一签名处理器。替身和回滚模型通过，0.1.1.1 验收介质已重建。完整 Windows 的实际调用仍待执行。[队列能力查询](analysis/reimplementation/print-installation/REPORT.md#从实际队列查询打印处理器能力)

打印候选 0.1.1.1 在 x64 WinPE 通过目录生成、12 项签名成员核验和 SetupAPI 暂存回滚。修改后的处理器 DLL 被拒绝，来宾证书和发布记录已撤销。完整 Windows 的注册、实际队列和实体打印仍待验收。[新版签名与回滚](analysis/reimplementation/print-installation/REPORT.md#0111-测试签名与驱动存储回滚)

Windows 打印处理器现按缓冲区长度返回 RAW 和 IMF 的两版能力结构。x86 和 x64 WinPE 各通过 130 项原生缓冲区检查，Pi ARMv6 通过同版合成回归。完整 Windows 的队列能力查询仍待验收。[能力查询](analysis/reimplementation/print-processor-win32/REPORT.md#raw-和-imf-能力查询)

x86 和 x64 WinPE 补齐系统打印模块后，已用签名包内相同的监视器 DLL 原生验收 MONITOR2 端口打开、双向请求转发和关闭清理。下层端口由探针提供。x64 WinPE 的 Spooler 在列举本地监视器和队列时退出，完整 Windows 上的安装和实际队列仍待验收。[原生端口与 Spooler 诊断](analysis/reimplementation/language-monitor-factory/REPORT.md#winpe-原生端口与-spooler-诊断)

新版 Windows 验收介质提供启用双向支持的文件端口作业。模拟 Spooler 中，生产 MONITOR2 写出了 PJL 启动和结束记录，核验器独立解码并确认六页顺序和像素。验收拒绝缺少监视器数据或两次队列观察不一致的回执。完整 Windows 队列和 USB 双向通信仍待实测。[双向文件端口验收](analysis/reimplementation/print-installation/REPORT.md#启用双向支持的文件端口验收)

打印候选 0.1.1.0 已将语言监视器和状态程序接入双架构 INF 与测试签名目录。原生 InfVerif、Inf2Cat、12 个成员的 WinVerifyTrust 和驱动存储回滚均通过。完整 Windows 的 Spooler 安装、启用双向支持后的作业和实体输出仍待验收。[打印安装候选](analysis/reimplementation/print-installation/REPORT.md#0110-语言监视器与状态程序随包安装)

复刻的打印语言监视器已提供 `InitializePrintMonitor2`，将当前 Windows 的 MONITOR2 回调接到既有作业和端口状态。x86 与 x64 WinPE 均通过入口、实例和缺少 Spooler 依赖时的清理检查。本机完成了模拟端口作业和双向调用。完整 Windows 上的 INF 关联、队列与实物输出仍待验收。[MONITOR2 验收](analysis/reimplementation/language-monitor-factory/REPORT.md#当前-windows-的-monitor2-入口)

x86 WinPE 也已用同一份 0.2.0.8 测试签名包绑定虚拟 `MI_02` 并启动 USBSCAN。微型驱动和滤镜通过 COM 激活，采集探针通过跳过、取消、BMP 和 RAW 验收。卸载后两份 DLL 和类注册均移除，驱动清单恢复。x86 来宾写入测试证书时返回拒绝访问，完整 Windows 的签名信任、WIA 服务及实体采集仍待验收。[x86 WIA 验收](analysis/reimplementation/wia-installation/REPORT.md#测试签名候选在-x86-winpe-的绑定与回滚)

x64 WinPE 已用签名 WIA 0.2.0.8 绑定虚拟 M1136 的 `MI_02`。在补齐隔离来宾缺失组件后，USBSCAN 启动，注册的微型驱动与滤镜均通过 COM 激活。采集探针从该接口取得 BMP 与 RAW，并确认取消和释放。卸载后驱动包、两个类注册及 DLL 均移除。完整 Windows WIA 服务及实体采集仍待验收。[WIA 绑定与回滚](analysis/reimplementation/wia-installation/REPORT.md#签名-wia-候选在-x64-winpe-的实际绑定)

WIA 0.2.0.8 已通过原生 InfVerif 与 Inf2Cat。双架构目录签名的全部五个成员通过 Windows WinVerifyTrust，未信任和 DLL 篡改对照被拒绝。x64 驱动存储暂存与回滚通过。InfVerif 保留空 `Scan.Events` 节警告。完整 Windows 的 WIA 服务、客户端安装与采集仍待验收。[WIA 签名与暂存](analysis/reimplementation/print-signing/REPORT.md#wia-0208-原生目录签名与驱动存储)

打印测试签名包已在 x64 WinPE 通过原生 WinVerifyTrust。证书受信任后八个成员全部通过，未信任证书和篡改 DLL 对照均被拒绝。SetupAPI 驱动存储暂存及回滚也通过。SetupAPI 日志确认 WinPE 会忽略篡改错误，因此签名结果以 WinVerifyTrust 为准。完整 Windows 的注册和队列仍待验收。[Windows 签名信任与驱动存储](analysis/reimplementation/print-signing/REPORT.md#windows-签名信任与驱动存储)

独立打印候选已在 x64 WinPE 通过原生 InfVerif。Inf2Cat 为 Windows 10 21H2 x86/x64 生成目录，无错误或警告。主机使用临时测试证书签名并核对八个目录成员，篡改 DLL 对照被拒绝。完整 Windows 的信任、安装和队列验收仍待完成。[打印目录与签名](analysis/reimplementation/print-signing/REPORT.md#打印候选的原生目录与测试签名)

独立 IMF 打印处理器会核对文档开始、跨页重置和页尾的 DEVMODE。原厂记录中的 46 页均与当时生效的设置逐字节一致。页尾介质与重置设置冲突时，处理器在打开输出端口前拒绝作业。完整 Windows 的应用切换与队列仍待验收。[跨页设置验收](analysis/reimplementation/print-zimf-job/REPORT.md#核对跨页-devmode)

文档 DDI 在跨页切换 PDEV 时，只有文档迁移成功才提交继承的端口地址。页面进行中或内存分配失败时，旧文档仍可继续或重试。配置记录部分写入后失败则禁止续写。完整 Windows 应用的 ResetDC 和队列仍待验收。[PDEV 迁移失败与恢复](analysis/reimplementation/print-ddi-document/REPORT.md#失败后的-pdev-迁移与重试)

独立 IMF 打印处理器现在核对 ZIMF 索引里的页数、记录位置和每页边界。索引与实际记录不符时，在打开输出端口前拒绝作业。原厂记录的 9 份索引和 46 组页边界均符合该规则，x86/x64 Windows 候选已重建。[ZIMF 作业索引](analysis/reimplementation/print-zimf-job/REPORT.md#核对-zimf-文档索引)

Windows 文档 DDI 现在按已确认的写入量续写 ZIMF。零进度、越界计数或写入失败会终止文档，分段间取消也会停止输出。10 个参考文档的 46 页逐字节相符，主机、Pi ARMv6 及 x86/x64 WinPE 均通过文档模型。双架构独立打印候选已重建，完整 Windows 队列仍待验收。[文档短写修复](analysis/reimplementation/print-ddi-document/REPORT.md#windows-文档-ddi-续写已确认的短写)

复刻语言监视器的写入核心已在 x86 和 x64 WinPE 接到实际 USBPRINT。下层短写后只发送剩余字节，完整 ZJS 作业逐字节匹配。虚拟设备拒绝第二段时，核心保留首段 257 字节的确认量，并拒绝继续写入。完整 Windows 的队列注册、作业生命周期和实体出纸仍待验收。[短写与失败验收](analysis/reimplementation/ews-usb-fixture/REPORT.md#winpe-语言监视器短写与-usbprint-失败)

x86 和 x64 WinPE 已加载复刻语言监视器，核对两个原名入口、状态进程启动参数及卸载。两架构缺少 `spoolss.dll`，工厂的连续两次端口打开均返回 126，未调用下层，且无遗留端口或模块引用。完整 Windows 的 Spooler 注册和作业生命周期仍待验收。[语言监视器原生探针](analysis/reimplementation/language-monitor-factory/REPORT.md#winpe-工厂入口与依赖清理)

x86 和 x64 WinPE 中的复刻编码器已生成一页 2,711 字节 ZJS 作业，经系统 USBPRINT 写到虚拟 M1136 的批量端点 `01`。两次写入均完整返回，接收字节与主机生成的参考作业完全一致，JBIG-KIT 解码恢复全部源像素。完整 Windows 的打印队列、语言监视器到端口的接线及实体出纸仍待验收。[USBPRINT 作业验收](analysis/reimplementation/ews-usb-fixture/REPORT.md#winpe-usbprint-作业传输)

x86 和 x64 WinPE 的 WIA 采集层已验收应用跳过与取消。跳过时没有发送 ASP 扫描命令，启动后取消则收到 ABORT 并完成 RELEASE。两个输出流均为空，原 USBSCAN 句柄随后完成 BMP 和 RAW 采集。完整 Windows WIA 服务与实体扫描仍待验收。[WIA 跳过、取消和重试](analysis/reimplementation/wia-acquire/REPORT.md#winpe-wia-跳过取消和重试)

x86 和 x64 WinPE 的 WIA 采集层已通过系统 USBSCAN，将虚拟设备的 BMP 和 RAW 写入 Windows IStream。两种格式逐字节核对像素与行填充，回调达到 100%，同一句柄的两个作业均完成 RELEASE。探针提供测试属性和应用回调，完整 Windows 的 WIA 服务、COM 注册与实体扫描仍待验收。[WIA USB 采集](analysis/reimplementation/wia-acquire/REPORT.md#winpe-经-usbscan-的-wia-bmp-与-raw-流)

x86 和 x64 WinPE 的官方 TWAIN DSM 已通过 FILE、MEMORY 和 NATIVE 三种方式从虚拟 USBSCAN 采集。文件头、像素和行填充通过检查，内存传输的缓冲区边界保持完好。每种方式均完成设备释放和数据源关闭。完整 Windows 安装、WIA 客户端和实体扫描仍待验收。[三种 USB 传输](analysis/reimplementation/twain-production-winpe/REPORT.md#winpe-经-usbscan-的文件和内存传输)

x86 和 x64 WinPE 的官方 TWAIN DSM 2.5.1 已通过复刻数据源、系统 USBSCAN 和虚拟 USB 扫描器完成整条原生传输。应用端取得 150 dpi、3×2 的 24 位 BMP，并核对所有像素和行填充。两架构正常关闭 DSM 及数据源。完整 Windows 安装、WIA 客户端与实体扫描仍待验收。[TWAIN USB 传输](analysis/reimplementation/twain-production-winpe/REPORT.md#winpe-官方-dsm-经-usbscan-采集图像)

x86 和 x64 WinPE 已通过原生 USBSCAN 在图像传输中取消。两架构在解码第一行后发出 CANCEL，处理完下一帧的在途响应，再确认 ABORT 和 RELEASE。未发布残页，同一 USBSCAN 句柄重试后完整图像逐字节匹配。完整 Windows 客户端与实体设备仍待验收。[传输中取消](analysis/reimplementation/scan-win32/REPORT.md#winpe-图像传输中取消与重试)

x86 和 x64 WinPE 已通过收到 START 应答后、读取图像前的取消与重试。复刻采集层确认 ABORT 和 RELEASE 后在原句柄采集一页 3×2 RGB，18 个字节全部匹配。[取消与重试](analysis/reimplementation/scan-win32/REPORT.md#winpe-原生-usbscan-取消和重试)

x86 WinPE 的复刻采集层通过系统 USBSCAN 连续完成两次虚拟图像采集。两次均完成 GET、LOCK、SET、START、图像和 RELEASE，逐字节核对 3×2 的 RGB 输出与无遗留设备占用。[首次原生图像采集](analysis/reimplementation/scan-win32/REPORT.md#x86-winpe-原生-usbscan-图像采集)

x86 WinPE 的复刻扫描传输通过 Microsoft USBSCAN 两次读回虚拟 M1136 的完整 ASP 设置。打印、EWS 和扫描在同一复合设备上绑定后，EWS 整端口复位前后均可读取打印身份、就绪状态和扫描设置。x64 三接口复位及实体恢复仍待验收。[USBSCAN 实测](analysis/reimplementation/scan-win32/REPORT.md#x86-winpe-原生-usbscan-设置读取)

x86 和 x64 WinPE 已验证两台同型号虚拟 M1136 的端口分流。指定 `USB001` 或 `USB002` 分别只查询对应设备。x64 将两个打印节点设为同一端口时返回 183，无 USB 读写，恢复登记后两台均可重新查询。完整 Windows 队列和实体设备仍待验收。[双设备验收](analysis/reimplementation/ews-usb-fixture/REPORT.md#winpe-两台同型号设备的-ews-端口分流)

x86 和 x64 WinPE 的状态通道已通过原生 USB 拓扑匹配验收。探针提供队列端口，生产代码通过系统设备树和注册表将 `USB001` 关联到同机 EWS 接口，成功读回耗材。未匹配的端口不发送 USB 请求。完整 Windows 队列 API 和实体链路仍待验收。[原生拓扑验收](analysis/reimplementation/ews-usb-fixture/REPORT.md#winpe-打印端口到-ews-接口的原生匹配)

x86 和 x64 WinPE 已验收虚拟 M1136 的打印与 EWS 接口联动。Windows USBPRINT 在 EWS 整端口复位前后均读到同一份 IEEE 1284 身份和就绪状态，两次耗材查询均成功。x64 还确认打印子节点登记了 `PortName=USB001`。完整 Windows 打印队列、扫描接口联动及实体设备仍待验收。[打印接口联动](analysis/reimplementation/ews-usb-fixture/REPORT.md#x64-winpe-打印与-ews-端口复位联动)

x86/x64 WinPE 的虚拟 USB 整端口复位均通过。复位结束挂起读取，Windows 重新选择配置并恢复中断接收，原查询句柄随后成功完成两次耗材查询。实体复位及复合设备的其他功能联动待验收。[整端口复位](analysis/reimplementation/ews-usb-fixture/REPORT.md#winpe-整-usb-端口复位)

x86/x64 WinPE 的复刻 EWS 候选均通过批量 IN 中止与复位。中止结束被暂扣的读取，复位在端点 82 触发清除停滞，两次操作之后各通过一次耗材查询。实体管道仍待验收。[管道中止和复位](analysis/reimplementation/ews-usb-fixture/REPORT.md#winpe-批量管道中止与复位)

测试签名的 Windows 10 x64 EWS 候选已在隔离 WinPE 启动，并通过两次虚拟 USB 耗材查询和描述符读取。共用签名脚本已拦截退出为 0 但目录未变的调用。实体 USB 和完整 Windows 仍待验收。[x64 测试签名和加载](analysis/reimplementation/ews-kernel-legacy/REPORT.md#x64-测试签名pnp-启动和传输)

Windows 10 x64 EWS 候选已在带 WMI 和 NetFX 的隔离 WinPE 中用原生 Inf2Cat 生成目录。可签名性检查通过，导出后已核对 INF 和 SYS 成员摘要。后续测试签名与加载结果见上。[原生目录生成](analysis/reimplementation/ews-kernel-legacy/REPORT.md#x64-winpe-目录生成环境)

x86 WinPE 的原厂与复刻 EWS 驱动均返回相同的 USBCCGP 功能描述符和三个 UTF-16 字符串。复刻版通过恰好足够及短一个字节的缓冲区验收。[描述符契约](analysis/reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-描述符返回契约)

原厂 x86/x64 与复刻 x86 的空闲中断对照通过。选择器 2 的 40 ms 和 120 ms 均读回成功，挂起请求在调用方等待 800 ms 后仍可显式取消。已核对默认的队列等待行为。[空闲中断对照](analysis/reimplementation/ews-usb-fixture/REPORT.md#中断超时选择器的原厂对照)

x86 WinPE 的复刻 EWS 驱动以 1000 ms 超时读虚拟 USB，1015 ms 后返回 121，夹具确认收到相同请求 ID 的取消。夹具清除暂扣的回复后，同句柄完成两次新查询并恢复原超时。实体设备的超时恢复仍待验收。[批量读超时验收](analysis/reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-批量读超时)

原厂 EWS 在 x86/x64 WinPE 上使用非零写入超时时，两架构均在发送 USB 请求前返回 121。仅将写入超时设为 0 后，两架构均完成耗材 GET。同一 x86 来宾中的复刻版使用 3000 ms 相对超时也成功完成查询。[原厂对照](analysis/reimplementation/ews-usb-fixture/REPORT.md#原厂双架构与复刻版的超时对照)

x86 WinPE 已通过虚拟 USB 意外拔除与同端口重连。挂起的 EWS 请求收到设备未就绪，通知事件触发，旧接口消失。重连后复用已暂存的驱动，并在新句柄上完成两次耗材 GET。实体与完整 Windows 验收继续开放。[拔除与重连验收](analysis/reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-意外拔除与重连)

x86 WinPE 已经在虚拟 USB 上确认 EWS 中断等待取消、取消后重新等待、8 字节中断交付及一次性事件通知。实体中断和完整 Windows 上的并发与设备移除仍待验收。[中断验收](analysis/reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-中断和取消)

x86 WinPE 通过虚拟 USB EWS 驱动连续完成两次耗材 GET。现有 Windows HTTP/XML 解析器均收到 HTTP 200 并读出合成耗材序列号，三个传输超时也通过设置和恢复回读。实体传输与完整 Windows 的队列发现仍待验收。[批量传输验收](analysis/reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-批量数据传输)

x86 WinPE 在 QEMU xHCI 上枚举 M1136 的三个虚拟 USB 子接口。独立 EWS 候选在 `MI_01` 上显示 `Started`，夹具确认系统登记了中断端点 `83`。实体 USB 仍待验收。[虚拟 USB 验收](analysis/reimplementation/ews-usb-fixture/REPORT.md)

x86 WinPE 已用 `DiInstallDevice` 将独立 EWS 候选绑定到临时根设备并核对发布 INF 与服务。节点和驱动包已卸载，禁用服务带删除标记，探针报告 3010。实体 USB 启动和跨重启服务清理仍待验收。[x86 绑定与卸载](analysis/reimplementation/wdf-native/REPORT.md#x86-winpe-设备绑定与卸载探针)

独立 EWS 候选已在 x86、x64 WinPE 通过设备级 SetupAPI 选择。临时 `MI_01` 实例匹配候选，`MI_00` 无兼容项，版本不符时可清理后重试。实体 USB 绑定和驱动加载仍待验收。[指定设备实例匹配](analysis/reimplementation/wdf-native/REPORT.md#指定设备实例的-ews-匹配)

独立驱动存储探针已在 x86、x64 WinPE 实测原版签名 EWS 包的暂存、逐字节核对及回滚。无 CAT 的独立包在 x86 可暂存并回滚，x64 返回缺少 CAT。签名候选和实体绑定仍待验收。[驱动存储验收](analysis/reimplementation/wdf-native/REPORT.md#驱动存储暂存与回滚)

五套 EWS 构建已分别打包为 Windows 签名验收介质。120 个文件通过 ISO 读回核对，PowerShell 模拟通过目录、签名和成员检查。原生 CAT 生成、签名及实体设备安装仍待完整 Windows 验收。[EWS 签名介质](analysis/reimplementation/ews-kernel-legacy/REPORT.md#ews-签名验收介质)

KMDF 检查已接通 SetupAPI 选中的驱动。x86、x64 WinPE 均通过原版和独立 Windows 10 EWS INF 的选择及版本门槛检查。实体设备绑定、签名安装及卸载待验收。[所选驱动验收](analysis/reimplementation/wdf-native/REPORT.md#检查-setupapi-选中的驱动)

KMDF 安装前检查可以自动判断磁盘和候选版本完全一致时能否复用本机框架。x86、x64 WinPE 通过实际服务查询和版本检查，旧系统卸载登记通过主机模拟。旧系统原生分支与实际安装仍待验收。[同版本复用](analysis/reimplementation/wdf-native/REPORT.md#同版本框架复用条件)

KMDF 安装前检查已通过 SetupAPI 解析原版 EWS INF。x86、x64 WinPE 均读出 `mvusbews` 要求 KMDF 1.9，并判定运行中的 1.31.0 已满足 1.9.7600 候选的框架检查。实体设备安装和回滚仍待验收。[INF 版本验收](analysis/reimplementation/wdf-native/REPORT.md#读取-inf-声明的-kmdf-版本)

KMDF 安装前检查现可读取本机服务状态及运行版本，并独立报告安装和重启判断。x86、x64 WinPE 均读到运行中的 1.31.0，对 1.9.7600 候选判定无需更新框架或因此重启。实际安装和回滚仍待验收。[KMDF 安装前检查](analysis/reimplementation/wdf-native/REPORT.md#安装前的服务和运行版本检查)

KMDF 安装前的磁盘版本读取已接到 Windows 资源 API。x86、x64 WinPE 通过文本、二进制回退、冲突和缺失文件等六种原生检查。运行中框架的状态核对和实际升级仍待验证。[KMDF 版本读取](analysis/reimplementation/wdf-native/REPORT.md#读取磁盘上的-kmdf-版本)

KMDF 1.9 的版本、驱动名和路径已有独立 C 实现。x86、x64 WinPE 均通过实际目录查询和 UTF‑16 容量边界探针。完整 Windows 的框架安装与回滚仍待验证。[KMDF 路径验收](analysis/reimplementation/wdf-native/REPORT.md)

WIA 0.2.0.8 在应用要求跳过单页平板项时正常结束该项。合成测试确认跳过时没有 USB 请求或流写入，同一设备会话可以继续下载。双架构候选已重建，Windows 验收介质已加入跳过与重试探针，完整 Windows 的回调仍待验收。[跳过平板项](analysis/reimplementation/wia-acquire/REPORT.md#wia-跳过平板项)

WIA 0.2.0.7 修复了扫描会话关闭的返回值和资源释放，以及构树失败后重开缺少扫描项的问题。主机通过多客户端关闭、重新打开和同步重试的合成测试，双架构候选已重建。完整 Windows 的关闭和重开待验收。[WIA 会话生命周期](analysis/reimplementation/wia-tree/REPORT.md#wia-会话关闭与重新打开)

WIA 0.2.0.6 会在同一驱动对象忙时拒绝其他线程的调用，并阻止采集回调重入。主机确认原采集完成、后续采集可用，且属性校验仍能同步查询格式。双架构候选已重建，实际 Windows 并发待验收。[WIA 并发调用](analysis/reimplementation/wia-com/REPORT.md#wia-并发调用与采集重入)

Windows 验收介质已包含 WIA 0.2.0.5 的 x86/x64 COM ABI 探针，可在签名安装前单独运行，导出带候选摘要和清理结果的回执。完整 Windows 的原生运行待验收。[独立 WIA COM 验收](analysis/reimplementation/windows-lab-external/REPORT.md#wia-com-独立验收入口)

WIA 0.2.0.5 按 COM 约定在活对象、类工厂锁或未释放资源仍在时拒绝卸载。双架构候选与 ABI 探针已重建，完整 Windows 的加载和卸载待验收。[WIA COM 卸载](analysis/reimplementation/wia-com/REPORT.md#wia-com-卸载判断)

WIA 0.2.0.4 区分已确认取消、设备先行中止和无法确认的端口状态。新版候选与验收介质已重建，实体 Windows 的错误回执及取消恢复待核验。[WIA 取消结果](analysis/reimplementation/wia-acquire/REPORT.md#wia-取消与设备中止的返回值)

WIA 0.2.0.3 在收到设备 START 确认且扫描仍活动时立即向应用报告进度，提供图像帧完成前的取消机会。合成链路确认 CANCEL、ABORT、RELEASE 及同一连接重扫，实体 Windows 取消和恢复待验收。[活动采集取消](analysis/reimplementation/wia-acquire/REPORT.md#wia-活动采集时取消)

WIA 0.2.0.2 验收介质新增客户端取消与重新下载探针。它核对取消回执、空应用流及同一平板对象随后下载的完整 RAW 图像。主机和来宾脚本模型通过，完整 Windows 的实际回调待验收。[WIA 取消与重新下载](analysis/reimplementation/wia-acquire/REPORT.md#wia-客户端取消与重新下载)

WIA 0.2.0.2 修复滤镜预览取消、跳过项及下载中断后再次传输。已重建 x86/x64 候选与验收介质，完整 Windows 的服务回调和实体扫描待验收。[滤镜取消记录](analysis/reimplementation/image-filter-win32/REPORT.md#wia-预览取消与下一次传输)

Windows 打印候选的验收已接通 `M1136Imf` 处理器的注册和撤销，并核对安装 DLL 与签名包的摘要。合成回执可从 ISO 导出并在主机核验，真实 Spooler 的安装和回滚待验证。[打印处理器生命周期](analysis/reimplementation/windows-lab-external/REPORT.md#m1136imf-打印处理器的注册与回滚)

Windows GDI 文件端口验收已核对驱动存储签名目录，以及打印前后的 Spooler 队列、驱动和 IMF 路由。合成回执和六页打印流通过主机验证，完整 Windows 安装及实际打印待验收。[打印绑定回执](analysis/reimplementation/windows-lab-external/REPORT.md#gdi-打印队列与驱动存储回执)

WIA 验收可在卸载候选后对未恢复的扫描接口执行一次定向 PnP 重新枚举，并核对是否恢复原驱动。主机将该操作的退出结果与导出日志一并验证。完整 Windows 的原生回滚待验收。[WIA 回滚记录](analysis/reimplementation/windows-lab-external/REPORT.md#wia-卸载后的定向重新枚举)

WIA 实机验收入口现在核对应用探测前后的 `usbscan` 服务、USB 父设备和已发布 INF，并确认原服务和绑定已恢复。新版 ISO 的 82 个文件和 28 个 PowerShell 模型通过验证。完整 Windows 的驱动安装和实体扫描待验收。[WIA USBScan 回执](analysis/reimplementation/windows-lab-external/REPORT.md#wia-usbscan-绑定与恢复)

WIA 0.2.0.1 新增未签名目录生成入口。现有 WinPE 实测缺少 Inf2Cat 所需的 .NET 运行库，完整 Windows 的目录生成及签名待验收。[目录生成记录](analysis/reimplementation/print-signing/REPORT.md)

WIA 0.2.0.1 验收 ISO 已加入单次 RAW 下载的滤镜色调探针。主机和来宾脚本模型通过，核对滤镜摘要、RAW 像素和流结束字节。x64 WinPE 已用系统 GDI+ 核对近中灰数值范围。完整 Windows 的滤镜加载和实体扫描待验收。[下载验收](analysis/reimplementation/wia-acquire/REPORT.md)

WIA 安装候选 0.2.0.1 已为 x86 和 x64 打包独立图像滤镜。新版 INF 经 WinPE 原生 InfVerif 校验通过。新版签名、完整 Windows 的 WIA 扩展加载和实体扫描待验收。[安装候选](analysis/reimplementation/wia-installation/REPORT.md)

独立 WIA 滤镜可在 BMP 和 RAW 下载中保留彩色、8 位灰度和 1 位线稿。BMP 保留调色板、行序和两轴密度，预览旋转会更新轴向密度。现有采集器的 28 份 BMP 与滤镜头部契约一致，Pi ARMv6 回归和双架构 WinPE 的系统 GDI+ 像素验收通过。完整 Windows 的 WIA 扩展加载和实体扫描仍待验收。[滤镜验收](analysis/reimplementation/image-filter-win32/REPORT.md)

图像滤镜核心在 x86 和 x64 WinPE 调用系统 GDI+，对合成 BMP 的原样输出、亮度、对比度、裁剪和旋转逐像素验收通过。完整 Windows 的 WIA 滤镜加载、处理链和实扫仍待验收。[GDI+ 原生验收](analysis/reimplementation/image-filter-core/REPORT.md)

Windows 验收介质新增 WIA 2 RAW BGR 应用探针。它从应用侧检查 BMP／RAW 枚举、格式切换、属性读回和交给 `IStream` 的图像。ISO 读回、脚本模型和主机证据核验通过，完整 Windows 和实体 USB 验收待执行。[RAW 应用探针](analysis/reimplementation/wia-acquire/REPORT.md)

Windows WIA 平板项可枚举并选择 RAW。BMP 与 RAW 切换会更新可选数据类型、通道位深和每行字节数，合成 COM 采集已核对 RAW 输出。双架构候选和通用验收 ISO 已更新，完整 Windows 的应用枚举、属性写入和实扫待验收。[WIA RAW 验收](analysis/reimplementation/wia-acquire/REPORT.md)

Windows WIA 候选接通非对称 DPI。BMP、RAW 和旋转后的两轴密度通过合成采集与独立解码，x86 和 x64 候选及通用验收 ISO 已重建。完整 Windows 的实际属性联动与实扫待验收。[WIA 验收](analysis/reimplementation/wia-acquire/REPORT.md)

eSCL 候选已修复 600 dpi 省略宽高时静默变为半幅的问题。Pi 隔离测试验证了各分辨率的选区和合成图像，超预算整幅请求在采集前中止。实体扫描待验收。[eSCL 验收](analysis/reimplementation/linux-airsane-service/REPORT.md)

Linux 扫描候选新增 75 dpi A4 和预算内 600 dpi 选区，原生 SANE 和独立像素核验通过合成验证。新分辨率的实体采集待验收。[SANE 验收](analysis/reimplementation/linux-sane-backend/REPORT.md)

Windows TWAIN 实扫验收已加入 USBScan 绑定前后核对。合成图像和回执经新版 ISO 读回、导出和主机核验。完整 Windows 的实际设备扫描待验收。[验收介质](analysis/reimplementation/windows-lab-external/REPORT.md)

Pi 已复现活动扫描时的 USB 断开。相同打印机重新枚举后，扫描设置 GET 仍收到 I/O 错误。lab35 候选已区分只读 GET 阶段和活动扫描占用，Pi 通过 ARMv6 恢复回归。现有 lab33 故障仍保留占用和证据，打印机整机断电后的恢复和新扫描待验收。[实机断连记录](analysis/reimplementation/linux-scan-reconnect-retry/REPORT.md)

Pi 已核验同一进程中彩色 JPEG、偏移灰度 PNG、一位线稿 PNG 和再次彩色 JPEG 的连续实扫。并发取图实测发现错误的 Idle 状态，补齐 SANE 句柄登记后，竞争请求收到 503，原作业和扫描仪均保持 Processing。[并发与连续扫描](analysis/reimplementation/linux-airsane-service/REPORT.md)

Pi 已完成 150 dpi 一位线稿 PDF 实扫，核对了 USB 源像素、内嵌图像、页尺寸和实渲染。Mac 图像捕捉的连接记录确认，点击取消后仍等到最终 200 才发送 DELETE。提前发送响应头、部分 JPEG 和短暂 503 均未触发提前取消。[PDF 实扫](analysis/reimplementation/linux-airsane-service/REPORT.md) · [Mac 取消时序](analysis/reimplementation/mac-native-graphics/REPORT.md)

Pi 的独立 eSCL 已确认活动作业取消。HTTP DELETE 接到 USB CANCEL，设备返回 ABORT 并确认 RELEASE，活动取图返回 404。随后同一服务进程完成新扫描并通过原始像素对照。隔离测试另验证 I/O 失败返回 503。[eSCL 取消验收](analysis/reimplementation/linux-airsane-service/REPORT.md)

Pi 已完成 300 dpi A4 灰度整页实扫，2480 × 3506 的 PGM 和 eSCL PNG 均与 USB 源像素一致。另一次 150 dpi 采集在 START 后收到 CANCEL 的 ABORT 回执和 RELEASE 确认，下一次 eSCL 选区作业完成并通过像素校验。[灰度整页](analysis/reimplementation/linux-scan-300/REPORT.md) · [取消与恢复](analysis/reimplementation/scan-config/REPORT.md)

Mac 图像捕捉通过 Bonjour 和 Pi 独立 AirSane 保存 150 dpi 和 300 dpi A4 实扫彩色 JPEG，尺寸分别为 1248 × 1753 和 2480 × 3506。300 dpi 取图以 HTTP 102 保持连接，待采集及归档完成后返回最终图像。更多客户端、格式和长期运行待验收。[Mac 实体验收](analysis/reimplementation/mac-native-graphics/REPORT.md)

独立 x86 SDK 加载器在 WinPE 以 38 个合成 DLL 通过装载、报告与释放测试。缺少向量测试 DLL 时按预期失败，恢复后复跑通过。实际 SDK 算法、x64 和完整安装仍待验收。[原生加载器验收](analysis/reimplementation/loader-native/REPORT.md)

Pi 已安装 AirSane `0.4.16+lineart2`，修正 eSCL 定点毫米选区的舍入。相同的 300 dpi 灰度偏移请求现取得四条边均匹配的 1200 × 1500 图像，PNG 与 100 个 USB 图像帧逐像素一致，设备释放和原服务恢复均已确认。[偏移选区实体验收](analysis/reimplementation/linux-airsane-service/REPORT.md)

Pi lab31 复用测试页通过 300 dpi A4 彩色及 150 dpi A4 线稿实扫。彩色输出为 2480 × 3506，逐字节复核原始 USB 帧、PPM 和 PNG。线稿输出为 1240 × 1760 的 1 位 PNG，逐像素复核阈值转换。两次均确认设备释放、占用归零和原打印服务恢复。[300 dpi 实扫](analysis/reimplementation/linux-scan-300/REPORT.md) · [线稿实扫](analysis/reimplementation/linux-airsane-service/REPORT.md)

Pi 独立 SANE／AirSane 已完成 150 dpi A4 灰度和彩色实扫。旧 GET 设置中的 DPI、格式和区域可变化，复算的完整 SET 必须与已核对的作业一致。灰度 PNG 为 1240 × 1760，安装 lab31 后复用测试页获得 1248 × 1753 的彩色 PNG。两次输出均与原始图像帧逐像素一致，设备释放及原服务恢复已确认。[实体扫描验收](analysis/reimplementation/linux-print-held-one-sheet/REPORT.md)

官方 TWAIN DSM 2.5.1 在 x86 和 x64 WinPE 分别通过 20 页合成图像的句柄容量检查。超出实际容量时拒绝并解锁，按实际容量重试后像素正确。完整 Windows 与 USBSCAN 实扫仍待验收。[TWAIN 原生句柄验收](analysis/reimplementation/twain-export-staging/REPORT.md)

WIA 的 75 和 150 dpi 选区起点现对齐到整像素设备坐标。合成传输验证 BMP 和 RAW 的贴边像素以及覆盖不足时的清理。x86 和 x64 候选已重新打包，实体扫描仍待验收。[WIA 选区验收](analysis/reimplementation/wia-acquire/REPORT.md)

WIA 验收支持全新 Windows 中尚未绑定驱动的扫描接口。脚本与主机验收器核对安装前和候选卸载后的接口状态，16 项 PowerShell 模型和 9 项 Python 回归通过。完整 Windows 的实际安装和回滚待验收。[WIA 首次绑定](analysis/reimplementation/wia-client-probe/REPORT.md)

原生 x86 和 x64 WinPE 的官方 TWAIN DSM 2.5.1 已通过新版单页探针验收。两种架构的 300 × 300 合成 BMP 均通过逐字节比较，数据源和 DSM 正常关闭。完整 Windows 安装与真实 USB 采集仍待验收。[x86 验收](analysis/reimplementation/windows-x86-driver-lab/REPORT.md) · [x64 验收](analysis/reimplementation/twain-production-winpe/REPORT.md)

Pi 系统已安装 lab26 和独立 AirSane 线稿包。旧 CUPS 和 AirSane 单元已通过未确认 USB 占用时的实际启动拦截。lab25 的 EWS 资源发现和 AirSane 的 `BlackAndWhite1` 已通过软件验收。实体 USB 与完整 Windows 验收待完成。[启动检查](analysis/reimplementation/linux-scan-reconnect-retry/REPORT.md) · [EWS 管理验收](analysis/reimplementation/management-usb/REPORT.md) · [AirSane 线稿验收](analysis/reimplementation/linux-airsane-service/REPORT.md)

lab20 的独立 CUPS 纯文本路径通过 ASCII 和选定简体中文的文件端口及字形核验。安装包推荐提供汉字映射所需的字体。[Pi 纯文本验收](analysis/reimplementation/linux-cups-service/REPORT.md)

lab18 在转换 PWG Raster 和 Apple Raster 前检查图像行及已声明的页数。Pi 文件端口确认截断输入产生零字节，完整输入仍经独立解码核对。[Pi 光栅预检验收](analysis/reimplementation/linux-cups-service/REPORT.md)

lab17 在 Pi 的独立 CUPS 文件端口完成 JPEG 和 PNG 输入，两份输出经独立解码核对。[Pi 图像输入验收](analysis/reimplementation/linux-cups-service/REPORT.md)

lab16 可计划 300 dpi 整页彩色扫描，SANE 采集进程的取消信号修复通过 Pi 原生回归。原扫描占用和服务状态均通过升级前后核对。Mac“预览”列出独立打印队列，“图像捕捉”通过临时服务保存了 2550×3294 的合成彩色图像。[Pi SANE 回归与升级](analysis/reimplementation/linux-sane-backend/REPORT.md) · [Mac 图形应用验收](analysis/reimplementation/mac-native-graphics/REPORT.md)

lab16 安装后的实际独立 CUPS 和 AirSane 已在 Pi 通过本地服务验收。原样张 PDF 暂挂后取消，eSCL 返回扫描能力。独立 CUPS 队列已初始化，扫描模板已就位，原扫描占用保留，两个独立服务现已停止。[Pi 服务验收](analysis/reimplementation/linux-deb-deploy/REPORT.md)

Pi 的 lab14 候选加入可选 LAN 配置。Mac 通过 Bonjour 发现独立打印和扫描服务，IPP 暂挂 PDF 与 Apple Raster 作业，eSCL 合成图像逐字节核验通过。实体 USB 与完整 Windows 验收仍开放。[Mac 网络验收](analysis/reimplementation/linux-lan-profile/REPORT.md)

Pi 的 lab13 候选提供独立 CUPS 服务和本地队列。与独立 AirSane 在实际 systemd 进程中联合演练，扫描持锁时 CUPS 暂挂真实 PDF 作业，重启后继续暂挂。打印持锁时 AirSane 返回 HTTP 503。生产仍为 lab9，实机和 Mac 发现待验收。[独立 CUPS 服务验收](analysis/reimplementation/linux-cups-service/REPORT.md)

Pi 的 lab12 候选提供独立 AirSane systemd 服务，以 `saned` 共享打印后端的 USB 锁。Pi 的真实 UID/cgroup、CUPS HOLD 和 eSCL HTTP 503 忙态演练通过。生产仍运行 lab9，实机和网络发现仍待验收。[独立服务协调](analysis/reimplementation/linux-airsane-service/REPORT.md)

Pi 的 lab11 候选加入独立 SANE 后端。ARMv6 的 `scanimage` 和隔离 AirSane eSCL 通过合成输入、参数与像素核验。生产仍运行 lab9，实机扫描和常驻 AirSane 协调待验收。[SANE 接口验收](analysis/reimplementation/linux-sane-backend/REPORT.md)

Pi 使用 lab9 的独立 CUPS 队列演练了同一张低覆盖率 A4 样张。手工暂挂期间未启动筛选器或后端。显式恢复后只生成一份已核对的样张流，模拟扫描占用使后端返回 HOLD，随后确认取消。生产默认队列仍处于原 HPLIP 路径，实际独立打印待重连。[单页暂挂演练](analysis/reimplementation/linux-print-held-one-sheet/REPORT.md)

Pi 扫描候选新增 300 dpi，覆盖 A4 灰度和预算内的彩色选区。软件流程已将设置、设备回报、原始源行和无损 PGM/PPM 绑定至同一计划。150 dpi 默认值保留。300 dpi 实机待验证。[扫描验收](analysis/reimplementation/linux-scan-300/REPORT.md)

Pi 已安装 `0.1.0~lab9`。扫描 GET 解析完成后，如已收到额外字节就保留原始数据，在 LOCK 前停止。再次核对上次实扫，GET 无额外字节，图像第三块依然确认少 3,072 字节。设备重连后仍需验证完整实扫。[扫描设置答复验收](analysis/reimplementation/linux-scan-settings-tail/REPORT.md)

此前 lab8 的 Letter 和 Legal 在隔离队列、独立 JBIG 解码及混合纸型页序中通过，lab9 包中这三份打印组件与 lab8 逐字节一致。实体出纸和几何待设备重连。[纸型验收](analysis/reimplementation/linux-print-paper-sizes/REPORT.md)

Pi 的 lab7 首次部署了 CUPS USB 预占用。取得接口的结果不明确时会保留占用并暂挂作业，有明确清理证据时才解除占用。每个作业的防重发标记仍在传输前建立。[CUPS 接口占用验收](analysis/reimplementation/linux-print-claim-lease/REPORT.md)

Pi 此前部署了 `0.1.0~lab6`，Gray8 和 RGB8 计划入口通过验证。设备重新枚举后才可恢复实际打印与扫描。[lab6 部署](analysis/reimplementation/linux-scan-lab6-deploy/REPORT.md) · [设置读取后的取消](analysis/reimplementation/linux-scan-cancel-after-settings/REPORT.md)

官方 DSM 2.5.1 的 x86 WinPE 验收覆盖 36 个 TWAIN 图像传输流程、60 页合成图像和 3 个采集中取消流程。预览、隐藏队列和旧 worker 回退均通过，数据源退役完成。真实 USB 和完整系统仍待验收。[x86 图像传输](analysis/reimplementation/twain-dsm-transfer-x86/REPORT.md)

已在原生 x86 WinPE 装载当前打印候选的设备 DLL。系统 GDI 验证 80 个 PDEV、480 个图案位图、560 次句柄退休和一次 ResetPDEV，另通过 160 份设备及 46 页文档模型。真实队列、主表面像素和纸面仍待验收。[x86 打印 DDI 验收](analysis/reimplementation/print-ddi-x86/REPORT.md)

Windows x64 打印处理器的同步 API 已在 WinPE 原生通过。探针验证 `KERNEL32` 静态导入和 `l1-2-0` 动态加载，相关系统库及 API set 表与完整安装镜像逐字节相同。Spooler 加载和队列仍待完整系统验收。[同步 API 验收](analysis/reimplementation/print-sync-winpe/REPORT.md)

已核对 Windows LTSC 2021 安装镜像中的 x64 和 x86 WIA 及打印候选依赖。两种架构的完整系统映像分别具备 113 和 114 条直接导入对应的导出。WinPE 缺少 `wiaservc.dll` 和 `spoolss.dll`，实际服务加载和安装仍待验收。[x64 依赖核对](analysis/reimplementation/windows-system-imports/REPORT.md) · [x86 依赖核对](analysis/reimplementation/windows-x86-driver-lab/REPORT.md)

Pi 的扫描异常重连恢复支持安全重试。已完成的恢复可按原收据复核，部分完成时仅重启尚未恢复的服务，并拒绝沿用旧收据清除新扫描的锁。实机仍等待设备重新枚举。[重连重试验收](analysis/reimplementation/linux-scan-reconnect-retry/REPORT.md)

Pi 的 `0.1.0~lab5` 通过单页 A4 PDF 的隔离 CUPS 文件端口验收。作业为单面一页一份，独立 JBIG 解码与 Pi 的光栅逐字节相同。实体打印等待 USB 重连和服务恢复。[单页验收报告](analysis/reimplementation/print-cups-single-sheet/REPORT.md)

Windows TWAIN x64 和 x86 绑定数据源均已在同架构 WinPE 通过官方 DSM 的枚举、打开、`CAP_XFERCOUNT` 读取和关闭验收。完整 Windows 安装、USBSCAN 绑定及物理扫描仍待验收。[x64 验收](analysis/reimplementation/twain-production-winpe/REPORT.md) · [x86 验收](analysis/reimplementation/windows-x86-driver-lab/REPORT.md)

Pi 扫描的远程入口现在保留实际验收结果。成功退出要求完整图像通过独立检查并恢复服务，取消、图像拒绝与设置变化各自保有原退出状态。实机重连仍待完成。[扫描退出状态验收](analysis/reimplementation/linux-scan-exit-status/REPORT.md)

Pi 扫描入口在取得完整帧但发现扫描参数或图像数据不符时，可按同一会话的确认状态执行取消和释放。ACK 或 ABORT 与 RELEASE 均得到确认时才报告资源已清理。上次设备仍待重连。[扫描拒绝后的清理](analysis/reimplementation/linux-scan-reject-cleanup/REPORT.md)

Windows 打印签名介质新增文件端口验收流程，绑定签名候选和 GDI 作业 ID，收集捕获文件并回滚本次创建的资源。主机模型和 ISO 读回通过，原生 Spooler 与实际捕获待验证。[打印队列验收报告](analysis/reimplementation/print-gdi-queue/REPORT.md)

Windows WIA 验收介质新增应用端探针，可检查扫描接口绑定、已安装 DLL 摘要及 WIA 平板属性。ISO 读回和主机模型通过。Windows 原生运行和扫描传输仍待验收。[WIA 应用验收报告](analysis/reimplementation/wia-client-probe/REPORT.md)

Pi 已离线回放首次彩色实扫的 USB 记录。lab4 用 16 KiB 请求逐字节恢复前八个完整帧，并拒绝已损坏的尾部。独立验收现核对设备回报的分辨率、模式和区域。实机仍待重连。[扫描回放报告](analysis/reimplementation/linux-scan-replay/REPORT.md)

Pi 扫描窗口现在能在采集子进程启动前遇到服务停止或设备占用检查失败时恢复原有服务。已发起采集的故障仍需依据进程及设备证据恢复。当前实机待重连。[扫描启动失败恢复](analysis/reimplementation/linux-scan-prelaunch/REPORT.md)

已准备 Pi 扫描中断后的重连恢复入口。Pi 实测确认打印机仍在故障前的 USB 地址，服务和共享锁保持待恢复状态。恢复入口需要核对故障后重新枚举的内核记录，再恢复原来的服务。[重连恢复报告](analysis/reimplementation/linux-scan-reconnect/REPORT.md)

Pi 首次独立彩色实扫已收到格式 10 的图像数据。USB 中断令第三块缺 3072 字节，未取得完整 PPM 或设备 RELEASE。已部署 lab4 单次 16 KiB USB 读取和失败处理修订，等待确认设备重新初始化、恢复服务及实机验证。[实扫与恢复报告](analysis/reimplementation/linux-scan-rgb-live/REPORT.md)

Pi 已升级到 `m1136-independent 0.1.0~lab3`，独立扫描入口支持 150 dpi Gray8 和 RGB8。彩色完整源行和 PPM 像素通过全尺寸合成验证，两种模式的已安装计划入口均通过。USB 已重新识别，实机扫描、SANE 和网络客户端验收待完成。[彩色扫描报告](analysis/reimplementation/linux-scan-rgb/REPORT.md)

已准备 Windows WIA 双架构目录签名介质。真实候选的 INF、x86/x64 DLL 和微软工具通过 ISO 读回核对。主机通过签名脚本的双包及失败路径验证。完整 Windows 中的 CAT 生成、PnP 安装和扫描仍待验收。[WIA 介质报告](analysis/reimplementation/wia-signing/REPORT.md)

Pi 已完成 armhf 软件部署，安装版本为 `m1136-independent 0.1.0~lab2`。PPD 验证通过，CUPS 隐藏离线的独立设备，原队列和四项服务的启动标识保持一致。Pi 当前未枚举打印机，独立队列的实物出纸和图像扫描待验收。[部署报告](analysis/reimplementation/linux-deb-deploy/REPORT.md)

**Pi armhf 安装候选：** 独立打印、扫描及管理入口已组装为可重复构建的 `.deb`。隔离安装、重装保留未确认状态、实际 CUPS 作业保留及卸载通过。生产部署、物理纸面、独立图像扫描和 Windows 原生验收待完成。[安装报告](analysis/reimplementation/linux-deb/REPORT.md)

**Linux USB 跨入口协调：** 独立 CUPS、扫描和管理入口可使用共享设备锁及持久意图。Pi 实际服务用户进程双向互斥和退出后继续阻断均通过。生产部署及独立图像扫描待验收。[验证报告](analysis/reimplementation/usb-shared-lease/REPORT.md)

**CUPS 直接使用独立 USB：** Pi 隔离队列从 PDF 提交到新后端，再经独立 libusb 一次完整写入 503 字节，CUPS 报告完成，生产服务恢复。持久发送记录防止未知结果自动重发。生产部署、跨服务协调及纸面待验收。[实机报告](analysis/reimplementation/print-cups-direct-usb/REPORT.md)

**CUPS PDF 到独立 USB 实机交接：** Pi 隔离队列的原始文件端口作业经独立 libusb 一次完整发送，设备页数从 5773 增至 5779，四项服务恢复。常规队列直接连接和纸面顺序待验收。[实机报告](analysis/reimplementation/print-cups-usb/REPORT.md)

**CUPS PDF 打印链：** 独立 A4 筛选器和 PPD 已通过 Pi 实际调度器。三页 PDF 以两份提交，文件端口可解码为 1、2、3、1、2、3。CUPS 到独立 USB 的常规部署和纸面验收继续开放。[验收报告](analysis/reimplementation/print-cups-filter/REPORT.md)

**PGM 逐份整理导出：** 独立命令行支持 `--copies` 与 `--collate` 组合。全尺寸 A4 三页两份导出的字节与 Pi 已实机使用的固定作业一致。完整打印队列和纸面页序仍待验收。[导出报告](analysis/reimplementation/print-collate-export/REPORT.md)

**Pi 打印维护恢复：** USB 子进程启动前遇到进程清单变化，现会恢复原有服务并报告窗口失败。Pi 实际暂停与恢复四项服务通过，测试未启动 USB 子进程。[验收报告](analysis/reimplementation/print-copies-recovery/REPORT.md)

**Pi 独立多页逐份整理：** 三页两份的 A4 合成作业一次通过独立 USB 发送全部 2483 字节，设备页计数增加 6，四项服务恢复。作业字节的标记和页序已独立解码，实物页序、Windows 原生链路与独立实扫仍待验收。[实机报告](analysis/reimplementation/print-collate-pi/REPORT.md)

**Windows 打印目录签名：** 已准备当前候选的 Inf2Cat、SignTool 和验收介质。签名脚本对八个目录成员的核验和失败路径通过主机流程测试。正式来宾 CAT、信任验证和安装回滚待完成。[签名介质](analysis/reimplementation/print-signing/REPORT.md)

**Windows Spooler 逐份整理验收：** 已构建双架构 GDI 探针和文件端口输出核验器。全尺寸合成输出经独立 JBIG 解码逐像素通过，新 ISO 已读回核对。完整来宾签名安装、GDI 作业、设备出纸和独立实扫仍待验收。[验证报告](analysis/reimplementation/print-spooler-gdi/REPORT.md)

**Windows 多页逐份整理：** 打印首选项与 DEVMODE 接通整理请求。三页两份作业的顺序及容量边界通过处理器模型，x86/x64 候选已更新。真实队列及设备页序待验收。[验证报告](analysis/reimplementation/print-collate/REPORT.md)

**Windows 打印 RET：** 首选项与非交互模式合并保留边缘增强设置。IMF 根据每页私有模式添加或省略 ZJS 条目 22。原指令对照和混合开关作业通过，实际 Windows 和纸面仍待验收。[验证报告](analysis/reimplementation/print-ret/REPORT.md)

**Windows 打印介质类型：** 独立配置和 IMF 处理器接通 12 种介质。11 种新增介质通过逐页 ZJS 对照，已有普通纸输出通过 A4 回归。完整 Windows 与各种介质的实机验收仍开放。[验证报告](analysis/reimplementation/print-media/REPORT.md)

**Windows 横向打印：** 首选项、W DEVMODE 和 PDEV 几何接通横向。单作业纵横混排及两种横向旋转通过点阵对照，x86/x64 候选已重建。真实 Windows 应用、队列及纸面方向待实测。[验证报告](analysis/reimplementation/print-landscape/REPORT.md)

**打印 INF 原生验证：** 在外置测试机的 WinPE x64 中修订打印候选，微软 InfVerif 常规和签名要求检查均返回 0，无诊断。x86/x64 候选已重建，CAT 签名、完整 Windows 队列安装和卸载回滚仍待验收。[验证报告](analysis/reimplementation/print-infverif/REPORT.md)

**完整 Windows 验收机：** 已将隔离测试机导出为外置盘上的独立副本，官方 LTSC x64 安装程序已到许可页。已准备并读回核对打印 INF 与服务探测介质。系统安装与原生队列验证仍开放。[环境记录](analysis/reimplementation/windows-lab-external/REPORT.md)

**Windows IMF 灰阶和彩色光栅：** 打印处理器现可将整页 BGR24 的灰阶、彩色和抗锯齿像素转换为单色点阵。正负行距和分块读取模型、三张原尺寸 A4 回归与候选包复建通过。真实 Windows 队列、纸面和原厂半色调对照待验收。[验证报告](analysis/reimplementation/print-imf-halftone/REPORT.md)

**Windows 交互式打印首选项：** 配置 DLL 已将纸型、纸盒、份数和省墨接入 CPSUI。模型验证确认后经过 DEVMODE 校验进入打印链，并覆盖取消、只读和失败。x86/x64 ABI 与候选包已核对，完整 Windows 属性页、队列安装和物理设备仍待验收。[验证报告](analysis/reimplementation/print-document-ui/REPORT.md)

**Windows DEVMODE 版本转换：** 配置 DLL 已支持当前默认值、旧公开 W 模式迁移及 NT 3.51 回退，保留可识别的省墨与 RET 选项，修复默认名称槽尾字节。完整配置界面、真实 Windows 和纸面仍待验收。[验证报告](analysis/reimplementation/print-devmode-convert/REPORT.md)

**Windows 打印设备能力：** 配置 DLL 导出纸型、尺寸、名称、纸盒、介质、分辨率和模式信息。六个列表与原 GC 输出逐字节一致，独立安装候选已更新。Windows 应用、属性页与设备继续待验收。[验证报告](analysis/reimplementation/print-device-capabilities/REPORT.md)

**Windows 打印安装候选：** 独立 v3 INF 与自有 SDD 已装配 x86/x64 打印 DDI、配置与 IMF 处理器。两次打包一致，独立数据文件通过 624 项几何对照与 A4 作业模型。WDK 验证、目录签名、队列安装和回滚仍开放。[验证报告](analysis/reimplementation/print-installation/REPORT.md)

**Windows IMF 全尺寸多页：** 实际 SDD 生成的三张 A4 光栅通过独立转换。接收一页即压缩并释放其光栅，作业完整后发布。真实 Windows、半色调和设备验收继续开放。[验证报告](analysis/reimplementation/print-imf-multipage/REPORT.md)

**Windows 独立打印处理器：** RAW 和 IMF 已接入 Windows 打印处理器入口。独立 DDI 构建核对队列后使用标准 Winspool，IMF 完整转换后再开启输出端口。合成 spooler 模型通过，x86/x64 DLL 已交叉构建，队列注册、真实 Windows 作业和纸面验收继续开放。[验证报告](analysis/reimplementation/print-processor-win32/REPORT.md)

**M1136 Windows 光栅作业参数：** ZIMF 到 PJL/ZJS 的纯黑白转换已能从每页 W DEVMODE 得到纸型、进纸、省墨和份数，实际 SDD 的两条默认模式入口通过 A4 合成作业验证。打印处理器、原渲染、Windows 运行和纸面验收仍开放。[验证报告](analysis/reimplementation/print-zimf-job/MODE.md)

**独立 ZIMF 光栅输出：** 新增每页一幅纯黑白整页位图的 ZIMF→PJL/ZJS 转换。生产文档核心的两页合成作业与直接编码逐字节一致，本机和 Pi 已运行，Windows 双架构 DLL 已交叉链接。默认打印入口、原半色调、真实队列与纸面验收仍开放。[验证报告](analysis/reimplementation/print-zimf-job/REPORT.md)

**Windows 非交互式打印属性合并：** 已接通 `DM_IN_BUFFER | DM_OUT_BUFFER`，应用选择的受支持公开字段经过现有 GC/SD 校验后以带校验的 W 模式输出。本机确认短输入失败时保留输出、输入输出同址可用，x86/x64 DLL 均重新链接。仍待完整 Windows 队列验收。[合并验证](analysis/reimplementation/print-queue-win32/MERGE.md)

**Windows 打印队列配置 DLL：** 新增从 Windows 打印队列读取驱动 DataFile、默认模式及四项设备设置的代码，接入 `DrvDocumentEvent` 和非交互式 `DrvDocumentProperties`。x86/x64 DLL 已链接，WinPE x64 实际确认装载和导出。真实队列回调、安装和回滚仍需在含完整 spooler 的 Windows 验证。[报告](analysis/reimplementation/print-queue-win32/REPORT.md)

**M1136 SDD 配置与默认模式：** 已从实际 HPM1130SD.SDD 构造独立 GC/SD 配置，并生成带校验的 W DEVMODE。六个列表和三组区域设置的 ANSI 默认模式匹配原 GC，已有模式与现场生成默认模式两条路径均通过本机 SU→PDEV。Windows 队列 DataFile 发现、队列覆盖和正式导出仍开放。[验证报告](analysis/reimplementation/print-sdd/PROFILE.md)

**M1136 纸张配置已接入计算链：** 解析安装清单实际选用的 HPM1130SD.SDD，使用其纸张尺寸、边距、单位与模式覆盖。两次运行原 GC 得到相同的 624 组几何结果，本机独立实现逐项匹配。真实 SDD 几何已通过标准默认值、SU 包装和 PDEV 的组合测试，其余配置输入仍由测试显式提供。[验证报告](analysis/reimplementation/print-sdd/REPORT.md)

**Win32 打印事件适配：** 已将原生 CreateDC 和 ResetDC 四种事件的参数与输出所有权接入独立 SU 包装，使用真实 Windows ACP 和内存分配 API。WinPE x64 通过一组 CreateDC 和一组 ResetDC 的前后事件，x86 对象交叉编译通过。设备配置和 DocumentProperties 提供器、驱动 DLL 导出与 spooler 接线仍开放。[验证报告](analysis/reimplementation/print-mode-win32/REPORT.md)

**WinPE x64 打印模式复核：** 封存的 SU→GC→PDEV 合成对照已在隔离 WinPE x64 实际运行，480 组对照、495 次后置事件、240 次 A/W 转换、2016 个长度或容量边界通过，160 份完整 W 模式匹配 PDEV 字段，5 份触及生产解析器限制并按预期拒绝。当前仍使用配置、DocumentProperties 和 CP1252 测试替身。后续为 Win32 入口和系统服务接线、完整渲染链及安装验收。[运行报告](analysis/reimplementation/print-mode-winpe/REPORT.md)

**最新SU模式包装增量：** [A/W转换、四事件所有权与完整W输出](analysis/reimplementation/print-mode-packaging/REPORT.md)新增独立C，直接组合既有GC校验与上下文构造，再交给原样生产PDEV解析器。480份原SU/GC/SD用例两次独立对照一致，新实现匹配475份原返回，另5份原版除零用例返回失败并释放临时区。160份完整W输出匹配PDEV能力字段，5份触及生产解析器限制而被正确拒绝。本机、Pi和隔离源码包通过。配置/DocumentProperties/ACP为显式服务，原对象ABI与Win32入口接线、原渲染/FED、spooler/安装和全驱动仍开放。

**最新GC标准默认值增量：** [完整默认流程与155条上下文连续调用](analysis/reimplementation/print-defaults/REPORT.md)新增独立C公开尺寸选择和标准默认值计算，512份完整原GC对照含880次真实SD默认调用，四种ANSI结构尺寸及配置节覆盖/纸型/颜色/字段/超时规则一致。本机优化/ASan+UBSan、Pi32位O0/O2与隔离源码包状态由阶段审计确认；每版另512份非对齐、1024次尺寸操作及979项边界。155份原默认输出继续经原GetDDMInfo/校验/SD参数，独立组合逐字节一致。原配置后端/对象ABI、W包装/Win32入口、原渲染/FED、spooler/安装和全驱动仍开放。

**最新GC上下文增量：** [完整GetDDMInfo计算与五种页面变换](analysis/reimplementation/print-context/REPORT.md)新增独立C构造核心，640份完整原GC入口实际走过原GC/SD校验、SD参数及几何辅助分支，五种模式各128份；独立重跑完全一致。本机O2/ASan+UBSan、Pi32位O0/O2与隔离源码包通过，另640份非对齐输入和1723项边界检查；596份计算结果经合成W封装进入生产PDEV解析器，44份正确容量拒绝。上下文地址为引用标记，配置服务、原GC ABI/标准默认/完整W包装、原渲染/FED、spooler/安装和全驱动仍开放。

**最新GC模式增量：** [公开/私有模式校验、长度与加和校验及标签接线](analysis/reimplementation/print-mode-validation/REPORT.md)新增独立C规则，960份原GC对照含303次真实SD子调用及303次失败子替身；新实现在本机O2/ASan+UBSan、Pi32位O0/O2和隔离源码包通过。保留子失败仍改写/计算校验值的行为和原尺寸/版本门槛，960份合成3号标签经生产读取器接到新校验。原配置服务、完整GetDDMInfo扩展/方向缩放、原ABI/渲染/FED、最终打印/安装及全驱动仍开放。

**最新SD参数流程增量：** [DevParams计算核心及完整原入口对照](analysis/reimplementation/print-devparams/REPORT.md)将校验、正常/替代/自定义纸张几何及复制/双面/私有标志串起。656份原SD完整入口实际调用重定位GC尺寸函数，独立C在本机O2/ASan+UBSan、Pi32位O0/O2通过A/W布局及602份PDEV解析接线；配置服务和PDEV扩展载体为合成，未复刻GC完整私有DEVMODE构造或原模块ABI。GC配置/元数据重建、方向/缩放、原渲染/FED、最终打印链/Windows安装及整个驱动仍开放。

**最新打印参数增量：** [SD私有默认/校验叶函数与GC页面尺寸计算](analysis/reimplementation/print-parameters/REPORT.md)取得160份默认、1000份校验和722份几何原指令观察，独立C在本机O2/ASan+UBSan与Pi32位O0/O2通过；573份几何写入完整DEVMODE后由原样生产PDEV解析器核对。Unicode为字段布局转换后对照，配置/Locale/MulDiv为显式替身，未执行Windows原生参数入口。完整GC默认/配置来源、DevParams、原渲染/FED、最终编码/spooler/安装及整个驱动仍开放。

**最新独立打印接收增量：** [ZIMF分帧、标签/源位图读取及生产文档核心接线](analysis/reimplementation/print-zimf-receiver/REPORT.md)新增无原厂依赖的C接收库。原GC32分帧入口在显式分派替身下取得10份文档/235记录、20次分块对照，46组原标签访问通过；没有执行原渲染器。新库在本机优化/ASan+UBSan、Pi32位O0/O2和WinPE x64实际通过48组分块、927项拒绝/截断与20项契约检查；7份/29页生产文档核心经接收回调得到相同元数据/像素摘要。12个pz导出不是原Imf ABI；原绘图/字体/FED、DEVMODE参数解析、ZJS接线、真实spooler/注册安装及整个驱动仍开放。

**最新打印文档DDI增量：** [原ZIMF文档/24bpp位图记录与作业迁移](analysis/reimplementation/print-ddi-document/REPORT.md)已接StartDoc/StartPage/SendPage/EndDoc，设备表扩为10项。10份原SD32+GC32标签指令生成的完整文档流、共46页/3次Reset，在本机优化/ASan+UBSan、Pi32位O0/O2和WinPE x64资源/输出模型逐字节通过；34项I/O/取消故障、6项分配失败、21项无效状态及原160/113设备回归通过。原生80个PDEV/480个位图/560次退休句柄复测通过。文档模型没有调用真实GC输出或spooler；生产输出入口仍依赖原GC及对应处理链路，独立GC/ZIMF解释、原渲染/完整DDI、系统注册和整个驱动仍开放。

**最新打印设备DDI增量：** [私有DEVMODE、能力表及PDEV/位图生命周期](analysis/reimplementation/print-ddi-device/REPORT.md)新增独立C实现和六项设备/表面DDI。160份原SD32指令观察在本机优化/ASan+UBSan、Pi32位O0/O2和WinPE x64的资源模型通过，另有113项边界/失败场景；双架构各198项SDK布局断言通过。WinPE实际完成80个PDEV、480个真实图案位图及560次已退休句柄检查，像素读回不可用，不能算原生像素验证。仅设备基础，尚未接StartDoc/SendPage、原渲染或spooler；主表面关联只通过模型，完整DDI/DEVMODE/Windows安装和整个驱动仍开放。

**最新GC差异定位：** [原厂RBX改写、初次算术分支与条带边界](analysis/reimplementation/print-jbig-row-context/REPORT.md)已取得WinPE26场景、52次RBX改写及19份完整流摘要对应。调用保护已修复；9个摘要对应原流解码失败或像素不同，另7个原生流无解码依据。无TP宽64/128/256仅清除首像素的三个配对项实际通过；七个小宽/窄TX原指令样本随合成分配初值改变输出。当前正确候选26幅均解码还原，生产代码未改；不把原厂故障定位说成驱动已修完。SD/DDI/DEVMODE/原渲染及完整驱动继续开放。

**最新原厂原生对照：** [GC x64在WinPE的22场景调查](analysis/reimplementation/print-jbig-native-reference/REPORT.md)已完成标准加载器直接调用：7项字节/回调一致，15项仍不同，22项均返回End并卸载。差异包含当前受限接口接受的无典型预测和32像素宽度，不能只归为已拒绝的三行/窄TX；生产实现未改、缺口未关闭。22个候选经公开解码还原，15个不同原流尚未独立解码；r1/r2退出255根因仍开放。Git已本地管理，未设置远端。整个驱动未完成。

**最新打印流式边界：** [受限GC四JBIG导出与条带回调](analysis/reimplementation/print-jbig-abi/REPORT.md)已实现，75场景在本机优化/ASan+UBSan、Pi32位O0/O2及WinPE x64实际通过，原362整作业场景回归通过。MX16不等于自动移动；原窄宽度非零TX、三行/部分优化观察仍有差异，受限接口明确拒绝相应范围。完整GC、SD/DDI/DEVMODE/原厂渲染及spooler/完整Windows和真实设备范围继续开放，整个驱动未完成。

**最新原生打印增量：** [C 三种JBIG与完整单色作业核心](analysis/reimplementation/print-native-job/REPORT.md)已实现，支持有界多页、设备份数和64KiB分块；362场景在本机优化/ASan+UBSan、Pi32位O0/O2及WinPE x64实际通过，306幅公开参考编码/解码核对。x86仅交叉构建；Windows渲染DDI、原厂半色调/自适应策略、spooler/完整安装与更多设备/纸面验收继续开放，整个驱动未完成。

**最新真实DSM增量：** [官方DSM 2.5.1发现/打开/传输与通知修复](analysis/reimplementation/windows-real-dsm/REPORT.md)在WinPE x64通过36个流程/60页和3个取消流程，修复按保存的DF_DSM2标志选择通知管理器；USB仍为合成对端。x86原生、全部DSM/应用兼容、完整Windows、真实USB/实扫、WIA/安装签名回滚及全驱动仍开放。

**最新原生异步增量：** [生产TWAIN调用链、流/旧worker与取消](analysis/reimplementation/windows-native-pipeline/REPORT.md)在WinPE x64实际通过36个传输流程/60页和3个采集中取消流程，使用未修改生产入口、协议、worker和DSM通知加载路径；USB和DSM实现为测试替身。真实DSM/USB/实扫、x86原生、完整Windows及安装回滚、全驱动继续开放。

**最新安装文件增量：** [原生WDK InfVerif检查](analysis/reimplementation/windows-infverif/REPORT.md)在WinPE x64中实际通过当前WIA INF及五个EWS目标INF，坏ClassGUID对照正确失败；修复WIA COM注册路径的1258错误，保留一条空Events节警告。CAT/签名、完整Windows安装/回滚、STI服务绑定及整个驱动仍未验收。

**最新原生 Windows 增量：** [新隔离测试机与WinPE x64实测](analysis/reimplementation/windows-lab-fresh/REPORT.md)已实际通过TWAIN合成界面的12个流程/36页，并修复生产WM_DRAWITEM对话框结果值。新机未安装完整Windows；WIA服务依赖缺失、x86原生、生产异步/DSM、非敏感实扫、安装/回滚及整个驱动继续开放。原暂停测试机未修改。

**最新 WIA 安装接线：** [独立扫描器安装候选](analysis/reimplementation/wia-installation/REPORT.md)新增USB扫描接口的桌面INF、双架构生产WIA模块打包与独立COM类标识。后续InfVerif修复见上述最新记录；签名/CAT、Windows安装/卸载和回滚尚未验收；TWAIN、打印、EWS与其余完整驱动门槛继续开放。

**最新导出增量：** [INFO只读查询、参数验证与导出暂存](analysis/reimplementation/twain-export-staging/REPORT.md)分开队首信息与实际取页，修正无效MEMORY头和state6清理顺序；独立Source区分预取与已导出计数。完整原导出/SDK/异常、Windows原生、非敏感实扫及整个驱动仍未完成。

**最新 pending 增量：** [原状态/Count 分支与 RESET 保留所有权](analysis/reimplementation/twain-pending-compat/REPORT.md)接入两个 TWAIN 前端，修正异常 END 的退休、RESET 后保留图像与模块寿命。完整导出/SDK/活跃异常、Windows原生、非敏感实扫及整个驱动仍未完成。

**最新共享设置流程：** [格式/分辨率提示、面板编辑重置与保留页Accept](analysis/reimplementation/twain-setting-transitions/REPORT.md)已接入实际窗口，支持取消回退、确认后清空、共享上下文300dpi预览及逐页格式转换。M1136平板上下文不宣称ADF，仍150dpi预览并在Accept重扫；完整SDK/UI、共享ADF硬件来源、Windows原生、非敏感实扫及整个驱动仍未完成。

**最新预览传输接线：** [保留预览图像到 pending 与逐页传输的桥接](analysis/reimplementation/twain-preview-transfer/REPORT.md)将每页编辑/ROI交给实际最终转换，并处理 ENDXFER、RESET 和取消时的已知所有权。平板正常 Accept 继续重扫；完整原共享ADF、异常/SDK/UI、Windows原生、非敏感实扫与整个驱动仍未完成。

**2026-11-28 有界多图预览接线：** [逐页原图/编辑/物理ROI、切页和默认记录分离](analysis/reimplementation/twain-multi-preview/REPORT.md)已接绑定Win32 Preview，支持已结算的8幅/64MiB批次。原空编辑构造/控件读数、事件编辑顺序和最新切页目标已核对；本机、Pi及145方法源码隔离/18 PE重建通过。平板Accept仍重扫；原共享图像向量、预览pending/export、共享ADF已编辑传输、完整UI/SDK、Windows原生/非敏感实扫及整个驱动继续开放。

**2026-11-28 每图编辑记录与滚动选择组件：** [逐页/默认标量记录路由和原OnHScroll契约](analysis/reimplementation/scan-image-edits/REPORT.md)已实现独立组件，取得1512组原读写、144组选择和连续切页证据，本机、Pi O0/O2、双架构指令及组件源码重建通过。新组件尚未接入Win32设置窗口；完整多图接收/每页ROI/控件恢复/编辑传输及整个驱动仍未完成。

**2026-11-28 Win32活跃多页采集接线：** [实体采集生产代码、NoUI/Accept异步页发布及模块所有权](analysis/reimplementation/scan-live-provider/REPORT.md)已接线，包含独立每页像素/色表、活跃缓存、背压、取消和线程/页分别退休；Preview保留旧路径。验证使用合成设备/API，当前结果见报告；完整多图UI/每图编辑、原SDK/异常ABI、Windows/非敏感实扫及整个驱动继续开放。

**2026-11-28 TWAIN活跃页发布核心：** [独立页lease、同步发布通道与工作线程存活期间的逐页传输](analysis/reimplementation/twain-live-publication/REPORT.md)已接入可注册的核心接口；取消、EndJob与线程结算分别保留。当前验证见报告。实体Win32采集器/异步后端/前端尚未注册该通道，仍使用单页路径；每页生产转换、多图UI/编辑、Windows/非敏感实扫及整个驱动继续开放。

**2026-11-28 扫描流整页接收：** [原页/纸循环、NewPage及整页交付](analysis/reimplementation/scan-stream-receiver/REPORT.md)已实现，绑定采集器保留命令之间的帧尾；当前原参考、本机、双架构、Pi与源码隔离状态见报告。实体TWAIN仍单页，活跃发布通道、独立每页lease、多图UI/编辑及整个驱动继续开放。

**2026-11-28 有限多页待传队列：** [逐页传输、EOJ保留及批次所有权](analysis/reimplementation/scan-pending-transfers/REPORT.md)已接入核心，Preview到Accept保留未知页数。当前普通有限状态原版对照、本机与双架构结果见报告；Pi最终验证与完整发行状态以报告为准。活跃接收、多图界面/每图编辑、原异常状态、Windows/实扫及整个驱动继续开放。

**2026-11-28 扫描图像列表与预览所有权：** [原追加/查询/弹出/清空及New Scan重置](analysis/reimplementation/scan-image-list/REPORT.md)已取得3070步原指令对照，独立列表核心已接当前平板预览的保存、读取和释放。原New Scan先清空旧列表，未把连续平板预览改成累积多页；共享多图UI/传输/每图编辑、原分配器/ABI、Windows/实扫与整个驱动继续开放。当前验证及源码包见报告。

**2026-11-28 选中图像区域生命周期：** [原首次归一化、选中区域查询与独立默认选区](analysis/reimplementation/selected-image-region/REPORT.md)已接入当前源对象、工作线程和预览窗口。保留EndPage的物理mils，不再从裁剪后像素反推；关闭预览恢复独立全局默认选区。144份原首次/重复选择和672份原Layout参考、当前验证及源码包见报告。完整多图/原界面、全部SDK异常与ABI、Windows原生、实扫、WIA/内核/打印剩余模式和安装恢复继续开放，整个驱动未完成。

**2026-11-28 像素裁剪与预览接线：** [原SDK行拷贝、EndPage裁剪及零尺寸fit回退](analysis/reimplementation/scan-crop/REPORT.md)已实现独立四格式裁剪，并在预览采集后接入。2240组像素、360组物理坐标、1750组接收几何及64份新预览原组件参考已取得；隐藏平板最终传输按原线程分支保留未裁剪图像。当前阶段验证及源码包见报告。选中图像的完整坐标生命周期、多图、完整SDK/界面、Windows原生、真实扫描、WIA/内核/打印剩余模式和安装恢复仍开放，整个驱动未完成。

**2026-11-28 原始选区与扫描端点：** [有符号Size选区发布、原Layout GET和端点换算](analysis/reimplementation/twain-layout-roi/REPORT.md)已接入当前源接口和窗口；不再以最后床界内ROI代替越界数字结果。9360组原Layout、2340组扫描端点和648组裁剪坐标已取得；原SDK包装层与内核裁边另有实际指令证据。轻微越界可经截断/限幅进入合成最终传输，超出适配域的负端点仍拒绝。当前验证及源码包见报告；完整原裁剪/多图/界面、Windows/真实扫描和整个驱动继续开放。

**2026-11-28 Size宽高接线：** [54控件宽高输入、原数字tracker/物理缓存与比例生命周期](analysis/reimplementation/twain-size-ui/REPORT.md)已接入当前窗口。22624份原提交、2300份tracker、336份比例、512份新界面参考，本机21+2方法/每构建2364场景及172476次PE调用通过；Pi930命令/9 ELF/899界面流程、265文件源码包117方法/18 PE重建通过。越界逻辑结果独立保留，源接口仍为最后有效ROI；原后续裁剪/越界语义、完整Size/UI、多图、Windows/实扫与整个驱动仍未完成。

**2026-11-28 原Size文本解析：** [默认C UTF16数字前缀、指数与原扩展精度转换](analysis/reimplementation/twain-size-parser/REPORT.md)已独立实现。9202份原CRT值、本机优化/检测、36748次PE调用、Pi O0/O2及251文件源码包的2方法/4新PE逐字节重建通过；既有110方法/18 PE按未变源码复用，本轮未重跑。新文本/尺寸核心尚未接入窗口；tracker、扫描边界、完整Size/UI、Windows/实扫及整个驱动仍未完成。

**2026-11-28 尺寸绑定修正与独立输入核心：** [实际DDX/SetRotation、只读Output与原Selection失焦数学](analysis/reimplementation/twain-size-edit/REPORT.md)修正上轮points方向误判，新增独立输入核心。14848组绑定尺寸、13408组原失焦结果、19712组读数，本机14方法/每构建1837场景及169730次PE调用通过；Pi的387条命令/5 ELF/372个界面流程及242文件源码包110方法/18 PE逐字节重建通过。新核心尚未接入窗口/采集；文本解析、完整Size/UI、多图、Windows/GDI/实扫与整个驱动仍未完成。以下旧阶段数字及描述保留当时状态，本段和新报告给出当前纠正。

**2026-11-28 四单位尺寸显示：** [原英寸/cm/points/pixels、17位小数规则与52控件窗口](analysis/reimplementation/twain-output-dimensions/REPORT.md)已接只读Selection/Output显示。4096组原尺寸、6013组原CRT字符串、19712组读数、本地12方法/每构建1837绑定场景及56888次当前私有/绑定PE调用通过；Pi 的381条命令/372个界面流程/240份预览参考、232文件源码包108方法/18 PE逐字节重建通过。完整Size编辑、原完整界面/本地化、多图、Windows/GDI/实扫及整个驱动仍未完成。

**2026-11-28 最终输出合并缩放：** [百分比与 DPI 合成一次重采样、46 控件及预览跳过](analysis/reimplementation/twain-output-scale/REPORT.md)已接采集与设置窗口。5,828 组原始维度、336 份最终参考、本地29方法/每构建1,829绑定场景及11,678次私有PE调用通过；Pi 的703条命令、672份参考，以及222文件源码包105方法/18 PE逐字节重建通过。原完整输出尺寸显示/界面、多图、原生 Windows/GDI/实扫、SDK/WIA/内核/打印/安装及整个驱动仍未完成。

**2026-11-28 原预览顺序与锐化补偿：** [先生成未编辑缓存、逐条高度补偿和窗口绘制矩形](analysis/reimplementation/twain-preview-sharpen/REPORT.md)已接当前窗口；修正先编辑完整原图再缩放的旧顺序。37,710 组参数、1,920 组 master 预览、240 组像素/绘制参数和 1,500 组 viewport 对照、本地 21 方法与每构建 1,485 绑定场景、111,892 次当前私有 PE 调用已通过。Pi 的 809 条命令、356 个界面场景和 432 份参考通过；215 文件源码包经 102 个隔离方法及 18 PE 字节一致重建通过。输出缩放、原完整 UI/多图、原生 Windows/GDI/实扫及整个驱动仍未完成。

**2026-11-28 有序空间/颜色编辑接线（验证中）：** [逐条镜像、旋转、锐化、对比度和饱和度](analysis/reimplementation/twain-edit-pipeline/REPORT.md)已接预览与最终采集，窗口增加锐化输入。1,944 组原组件顺序向量、768 组保留原图预览、96 组最终传输和 16 张预览图、本地 27 方法及每构建 1,469 个绑定场景通过；双架构候选与私有 PE ABI 结果见报告。新确认原版预览存在高度比平方根的锐化补偿，当前尚未接入，完整预览等价性保持开放。Pi 的 1,855 条命令、1,469 个绑定场景和 288 份参考图像已通过；源码隔离发行、输出缩放、原完整 UI/多图、Windows/实扫及整个驱动均未完成。

**2026-11-27 饱和度与有序颜色编辑：** [整数饱和度、42 控件窗口及对比度/饱和度按记录执行](analysis/reimplementation/twain-saturation/REPORT.md)已接预览和最终采集，保留显式零值的原整数往返行为。4,020 组原版对照、630 组顺序向量、本地 1,354 场景优化/检测及双架构候选编译通过；Pi、当前 PE 指令和源码隔离结果见报告。锐化、输出缩放、完整原界面/多图、Windows 原生/真实扫描、完整 SDK/WIA/内核/打印/安装及整个驱动仍未完成。

**2026-11-27 灰度亮度色表修正：** [Native/FILE 保留索引、按色表缩放及完整传输字节](analysis/reimplementation/twain-edit-order/GRAY-CHECKPOINT.md)已通过原版 SDK 分支、本地和 Pi 核对，修正 16 项旧高 DPI 参考。反相/RGB 及记录流程继续保留。完整有序编辑、锐化/饱和度/缩放、原完整界面/多图、Windows 原生、真实扫描及整个驱动仍未完成。

**2026-11-27 反相/RGB 接线（阶段验收进行中）：** [拥有记录、40 控件窗口、原图重算及最终颜色处理](analysis/reimplementation/twain-edit-order/COLOR-CHECKPOINT.md)已通过本地、原版组件/图像、双架构预览指令和 Pi 检查。灰度色表后续修正见上。锐化、饱和度和输出缩放继续不支持；Windows 原生、真实扫描及整个驱动仍未完成。

**2026-11-27 未编辑预览与实时参数：** [保留未编辑 Gray8/RGB24、参数重算及原预览格式分支](analysis/reimplementation/twain-live-preview/REPORT.md)已接当前设置窗口。预览 worker 不应用亮度/对比度/方向，窗口每次从独立原图重算；亮度、对比度、显示类型和现有方向可连续调整，不累积失真，也不额外扫描。黑白保留灰度索引和阈值色表，256色预览保留RGB；最终采集格式继续独立处理。**完整有序编辑列表、颜色/反相/锐化/饱和度、输出尺寸/缩放、原全部界面/本地化、多图、Windows/实扫、完整SDK/WIA/内核/打印其余模式与安装回滚及整个驱动仍未完成。**

**2026-11-27 方向与固定比例增量：** [四格式旋转/镜像、选区映射、比例手柄及预览/最终输出](analysis/reimplementation/twain-orientation/REPORT.md)已接当前独立设置窗口。按编辑顺序合成八种方向，保持扫描床坐标独立；固定比例沿用原手柄裁边、取整与最小尺寸规则。原代码/SDK、三种传输、双架构回调、Pi 和源码证据见报告。**原完整编辑列表、保留未编辑原图的实时编辑、输出缩放/尺寸、全部界面/本地化、多图、Windows/真实扫描、完整 SDK/WIA/内核/安装及整个驱动仍未完成。**


**2026-11-27 扫描选区与尺寸增量：** [预览拖动/缩放/平移、物理尺寸及最终请求](analysis/reimplementation/twain-selection/REPORT.md)已接独立设置窗口。未旋转、未镜像、自由比例的选区采用原坐标换算、一像素边框和移动保宽高规则；左/上/宽/高可输入三位小数英寸，应用线程提交后用于最终扫描。原版端点除十取整已修正。原完整编辑/比例约束/旋转镜像、多图、Windows 实窗与非敏感实扫、SDK/WIA/安装和整个驱动仍未完成。


**2026-11-27 主设置与预览接线增量：** [独立 modeless 主窗口、低 DPI 整床预览、独立图像及 Accept/Cancel](analysis/reimplementation/twain-settings-ui/REPORT.md)已接绑定 DS。ShowUI 进入状态5；预览独立保存并释放采集页，Accept 再采集选定区域并通知应用。原尺寸/按钮约定与常用参数已有独立界面；当前原指令/双架构回调、真实线程、Pi 与源码证据见报告。**原完整编辑页/区域选择/布局本地化、多图和错误恢复、Windows 实窗/实扫、SDK/WIA/安装及整个驱动仍未完成。**


**2026-11-27 预览图像准备增量：** [原版尺寸取整、四格式缩小/放大/复制](analysis/reimplementation/scan-shrink-preview/REPORT.md)已新增独立组件，补齐主预览需要的缩小路径，保留横纵 Q10 差异、32 位累加溢出及色表/抖动规则。原指令、双架构 PE、Pi 与源码证据见报告。**尚未接入设置主窗口、原生预览显示或预览采集/接受流程；Windows/实扫、完整 SDK/WIA/安装及整个驱动仍未完成。**


**2026-11-27 原生扫描进度窗口：** [独立 modeless 窗口、CAP_INDICATORS、合作取消与窗口引用](analysis/reimplementation/twain-progress-window/REPORT.md)已接绑定 DS；35 个窗口/资源场景、454 个绑定场景、原进度/指示器指令、当前双架构回调、Pi 与源码证据见报告。**设置主窗口、预览、居中与本地化、完整 SDK/Windows 实窗/实扫、发行及整个驱动仍未完成。**

**2026-11-27 异步模块生命周期：** [计数自引用、页面释放与未知资源保留](analysis/reimplementation/twain-module-lifetime/REPORT.md)已接绑定前端，在创建线程前取得本模块引用，直到 worker/结果/页面和采集/GDI 资源确认结束后才归还。32 个真实线程场景、450绑定回归、双架构引用计数/ABI、Pi与源码证据见报告。**这不是原生卸载验收；真实 UI、完整 SDK/Windows/实扫和发行仍未完成，完整驱动目标保持开放。**

**2026-11-27 异步扫描接线：** [独立 worker 快照、合作取消及应用线程发布](analysis/reimplementation/twain-async-capture/REPORT.md)已接绑定前端，EnableDS 启动线程后进入state6；只有确认线程结束才转交页面/色表，超时保留已知活线程，未知所有权不重试。22 个真实线程场景、450绑定场景、当前两架构回调 ABI 与 Pi/源码证据见报告。**真实 UI/预览、完整 SDK/多图/Windows/模块卸载、非敏感实扫与发行验收仍未完成，整个驱动目标不变。**

**2026-11-27 DSM 与事件接线：** [原 DSM 通知、事件返回值、身份快照与同步重入](analysis/reimplementation/twain-dsm-events/REPORT.md)已接两个前端，替换私有 ready 消息语义，修正 DisableDS 的5..7状态范围。620 组原 x86 事件/通知及80组原 x64通知、两架构当前 PE 调用、绑定回归、Pi 和源码证据见报告。**采集仍同步，真实 UI/异步线程、完整 SDK/WIA、Windows/非敏感实扫及安装卸载回滚仍未完成；整个驱动目标保持开放。**

**2026-11-27 TWAIN 内存传输修正：** [四字节行宽、调用方填充、HGLOBAL 及逐行取消](analysis/reimplementation/twain-memory-transfer/REPORT.md)已进入共享核心与两个前端。192 组/215 次原传输指令对照、18 组 C 检查及 56 次独立解码、450 绑定场景和 204 次完整传输字节核对通过；Pi 与源码重建证据见报告。回调入口为后续 UI 准备，尚无真实界面。**整个驱动仍未完成：原生 Windows/非敏感实扫、完整 SDK/UI/WIA/内核及安装卸载回滚继续开放。**

**2026-11-27 索引采集与三传输接线：** [Palette8 采集、原编辑顺序、独立缓存及内存/Native/文件传输](analysis/reimplementation/twain-indexed-capture/REPORT.md)已接通，恢复原四种像素类型。51 组原组件图像、147 组无 palette 投影的原能力、64 组原 DIB 构造对照，396 个绑定场景与完整传输字节/独立解码、Pi和源码证据见报告。**整个驱动未完成：真实 UI/预览、完整 SDK/ABI/CRT、Windows 原生与非敏感实扫、WIA/内核/打印其余模式及安装卸载回滚继续开放。**

**2026-11-27 索引图像帧处理增量：** [整帧 BGR→索引转换及按色表还原/缩放/重新量化](analysis/reimplementation/indexed-frame/REPORT.md)已实现，保留 exact/抖动选择、标准灰阶分支、首行复制和跨行误差。48 组组合原指令转换、192 组完整原索引缩放及 Pi/CPU/源码证据见报告。当前接线状态见最新报告。

**此前自适应色表基础：** [独立 exact/RGB555/identity 色表与匹配表构造](analysis/reimplementation/adaptive-palette/REPORT.md)已实现原小颜色集合排序、加权分箱、频数缩减、主色剥离及系统保留色合并。112 组合成输入的完整色表/标志/32K 表与原指令一致；Pi、两架构 CPU 和源码重建证据见报告。当前接线状态见最新报告。

**此前 256 色量化基础：** [固定/web/任意色表的 mode1 量化与可选匹配表](analysis/reimplementation/palette-quantize/REPORT.md)已加入独立 C 组件，保留原最近色端点/并列规则、5 位桶预种、reserved 筛选和 RGB 跨行误差；自适应量化的外部匹配表入口已备。2,500 组最近色、120 图/1,191 行及全部误差数组与实际原指令一致；Pi/两架构 CPU/源码证据见报告。当前接线状态见最新报告。

**2026-11-27 调色板初始化接线增量：** [网页/默认/系统表生成与 GDI 保留色](analysis/reimplementation/twain-palette-init/REPORT.md)已接两个前端，每次 owner EnableDS 在状态校验前更新表。保留原黑底临时图的 identity 缩表、GetColors 部分覆盖后沿用 fixed 尾部、Index 不写等行为；259 组原初始化/SDK 分支对照（对象、黑行、分配/TLS/GDI 等明确替身）、15 组合成组及 Pi/构建结果见报告。当前接线状态见最新报告。

**2026-11-27 TW_PALETTE8 查询增量：** [独立缓存、预览优先和原消息/状态规则](analysis/reimplementation/twain-palette-query/REPORT.md)已进入共享核心及两种前端；新增 1028 字节公开结构，保留 Index 字节、GET 在状态校验前更新预览缓存、不支持消息 failure/CC0 及外部 owner 无副作用。659 组原 DS_Entry/转换指令对照通过（MFC、日志、完整预览元数据采用替身）；15 合成案例、Pi 与构建结果见报告。当前接线状态见最新报告。

**2026-11-27 对比度采集与调色板所有权增量：** [缩放后编辑、源持有调色板与三传输](analysis/reimplementation/twain-edit-palette/REPORT.md)已接内部归一化编辑入口和绑定采集器；BW/Gray 保留索引、NATIVE/BMP 保留色阶，RGB 映射分量。240 场景（99 新对比度）、12 所有权案例、99 原 SDK 位图分支、60 解码与 Pi/源码构建见报告。公开 tw_page/TWAIN 布局保持，私有请求48字节。当前接线状态见最新报告。

**2026-11-27 SDK 对比度/调色板增量：** [非线性对比度 LUT、带符号映射与 BGR 调色板处理](analysis/reimplementation/scan-contrast/REPORT.md)已新增独立纯整数组件；保留原非对称分段曲线、低域退化、索引与值同时移位、保留调色板 reserved 字节。2,169 份受限原流程 LUT、168 组原调色板指令和两架构代码对照结果见报告，CRT log/pow 与 bitmap remap 明确采用替身边界。原 TWAIN ICAP_CONTRAST 返回不支持的行为保留。**UI/采集编辑接线、原 SDK 位图/ABI/CRT/回调、Windows/实扫、安装及整个驱动仍未完成。**

**2026-11-27 高 DPI 采集接线增量：** [11 档 DPI、物理请求/输出分离与观测尺寸放大](analysis/reimplementation/twain-high-dpi/REPORT.md)已接当前绑定采集器；物理请求最高 1200 DPI，2400/4800/9600/19200 按设备实际行列数放大，复用三块缓冲并保留既有编辑顺序。修复超过 65535 坐标单位后的原 low32 舍入异常；990 次原能力操作、47,009 个高 DPI 坐标及三格式/三传输合成验证见报告，Pi/构建/源码交付结果同列。**仍受行宽/内存/区域预算限制；不等轴、palette/缩小/其他编辑、Windows/DSM/真实图像、完整 SDK/UI/安装及整个驱动未完成。**

**2026-11-27 SDK 灰度/黑白插值增量：** [BGR 转换、mode1 跨行抖动及三格式整图放大](analysis/reimplementation/twain-resample-color/REPORT.md)已进入独立纯 C 组件；保留整数灰度权重、通道顺序、首行复制不推进抖动和原样条异常。144 份原转换向量/288 次独立调用、275 行状态抖动及 180 图对照通过；Pi、两架构纯数学 CPU 和源码交付结果见报告。**尚未接入物理采集或开放高 DPI；请求/预算/观测尺寸接线、缩小/palette/其他编辑、Windows/实扫、完整 SDK/UI/安装及整个驱动仍未完成。**

**2026-11-27 SDK 插值内核增量：** [横向样条、纵向系数和 RGB 放大](analysis/reimplementation/twain-resample/REPORT.md)新增独立 C 内核；394 行/系数、1,008 纵向和 60 份原 SDK RGB 图像已对照，边界与原异常回代顺序保留。Pi、两架构纯数学 CPU 和源码交付结果见报告。**尚未接入物理采集；Gray/BW 转换/抖动、缩小、11 档 DPI 输出规划/接线、Windows/实扫、完整 SDK/UI/安装及整个驱动仍未完成。**

**2026-11-27 TWAIN 参数协商修正：** [枚举读取、独立 RESET、SET 解码和物理尺寸缓存](analysis/reimplementation/twain-cap-negotiation/REPORT.md)已接共享核心与两个前端，取消原包未实现的 QuerySupport 扩展，区分 TWAIN 像素类型与 UI 位深联动。26 项本机检查、153 会话/4,284 次受限原代码对照和六 PE 源码复建通过；Pi 结果见报告。525 份容器仅对照当前支持投影。**palette/高 DPI 插值、不等 X/Y 采集、完整能力/图像编辑、Windows/实扫、SDK/UI/安装及整个驱动仍未完成。**

**2026-11-27 TWAIN 单位容器修正：** [类型、当前默认值、应用进程路由与尺寸 RESET](analysis/reimplementation/twain-units-compat/REPORT.md)已按原指令接入两个前端；显式容器优先，普通进程默认 ONEVALUE、原七种 Office 前缀默认枚举。24 项本机检查、1,000 路径/8,640 描述对照及六 PE 源码复建通过，Pi 与隔离结果见报告。**其余能力容器/默认值、分辨率/尺寸缓存、Windows/真实图像、UI/SDK/安装及整个驱动仍未完成。**

**2026-11-27 TWAIN 亮度增量：** [三模式亮度协商、不可变请求及图像处理](analysis/reimplementation/twain-brightness/REPORT.md)已接当前采集链路，保留 Gray MEMORY 的 ±128 映射、SDK 有符号舍入和 BW 阈值差异。24 项本机/源码隔离方法、84 份新增亮度图像解码、2,561,280 个受限原代码像素对照与六 PE 源码复建通过，Pi 数值/绑定结果见报告。**仍未验收真实图像、Windows/DSM/UI、其余图像编辑、完整 SDK/安装及整个驱动。**

**2026-11-27 TWAIN 黑白增量：** [Gray6 采集到 BW1 与三种传输](analysis/reimplementation/twain-bw/REPORT.md)已接共享核心和绑定前端，默认保留原阈值 127、MSB-first/四字节行及独立 bit-depth 状态。20 项本机/隔离检查、264 份独立解码及六 PE 纯源码复建通过，Pi 合成结果见报告。**亮度完整接线、palette/全部图像编辑、Windows/真实扫描成图、SDK/安装与整个驱动仍未完成。**

**2026-11-27 TWAIN 单位增量：** [六单位协商、物理尺寸和原始区域换算](analysis/reimplementation/twain-units/REPORT.md)已进入共享核心与两种前端；保留 picas/points 映射、points 设置缩小十倍及 twips/pixels 区域不支持等原包行为。13 项本机和纯源码隔离检查通过，六 PE 从 47 文件源码包复建一致；Pi 合成验证结果见报告。**没有新增 Windows 执行或真实图像；完整能力/UI/DSM、安装、独立扫描成图及整个驱动继续开放。**

**2026-11-27 打印数值/gamma 增量：** [独立幂内核与显式 Gray8 曲线](analysis/reimplementation/print-pow/REPORT.md)已接现有渲染和离线作业；明确适配 fdlibm，保留旧路径特殊值选择。8,120 组高精度对照、本机 32 方法与 Pi 实际 `.so` 加载/27 方法通过，四 PE 从纯源码复建一致。**模拟器存在降精度，不能据其差分证明物理 x87；原 ST0 ABI/FPU/CRT 异常、P03/完整渲染及整个驱动继续开放。**

**2026-11-27 状态程序启动增量：** [NT 监视器固定同目录启动链路](analysis/reimplementation/language-monitor-launch/REPORT.md)已接普通双向作业，包含调用者/本进程/控制台选择、参数、环境及线程/端口所有权；已知启动失败不直接中断打印。212 本机、206 当前 Pi32 位模型通过，十个 PE 从 68 项纯源码包复建一致。**Windows 未经运行验收；原控制总线/C++ ABI、完整界面与跨作业联调、扫描成图、SDK/旧平台/安装及整个驱动继续开放。**

**2026-11-27 状态上下文增量：** [NT监视器身份消息与晚连接重放](analysis/reimplementation/language-monitor-context/REPORT.md)已接到工厂，补齐端口/打印机名进入状态控制器的初始链路，并修复重放停止竞态及描述符释放失败返回。217本机场景、当前Pi32位212模型场景通过，四组八PE从纯源码包复建一致；私有IPC接口改为配套ABI2文件名。**Windows未执行；自动状态程序启动器、原C++ ABI、真实spooler/跨作业UI、SDK/安装与完整驱动继续开放。**

**2026-11-26 EWS内核平台增量（未验收）：** [Windows 7/10 x86/x64候选](analysis/reimplementation/ews-kernel-legacy/REPORT.md)已编译、静态分析并核对ABI/PE/框架表，生成各目标INF；五项从纯源码包独立复建，SYS与INF逐字节相同，原Win10 x64默认SYS保持不变。Win7候选绑定1.9.7600/396，Win10绑定1.15/444；原二进制仍是1.5.6000/387。**没有签名、安装、加载或USB运行；XP/Vista、Windows/物理恢复、独立扫描、SDK/UI/安装及整个驱动继续开放。**

**2026-11-26 原生Linux EWS实机与Windows准备：** [当前原生EWS所有者的一次正常固定GET](analysis/reimplementation/status-ews-live/REPORT.md)已在Pi/M1136完成：bulk OUT 114字节、IN 3121字节HTTP 200，原生清理及四单元恢复正常，独立Python HTTP/XML解析一致。[Windows环境](analysis/reimplementation/windows-lab/REPORT.md)已运行安装器并备齐37项探针，安装停留空白画面，现暂停保存；强制停止恢复待确认，首批探针执行尚未确认。**仍未关闭错误/取消/争用、Windows内核/联调、独立扫描成图、旧平台、SDK/UI/安装及完整驱动目标。**

**2026-11-26 EWS内核候选（未验收）：** [独立KMDF源码、x64系统驱动构建与结构检查](analysis/reimplementation/ews-kernel/REPORT.md)已加入，11个IOCTL、读写/取消及中断通知有候选实现。目标暂为Windows 10 x64/KMDF 1.15；原二进制实际绑定1.5.6000，原INF/协同安装器为1.9。**尚未加载Windows、签名安装、接真实USB或完成内核验收；旧系统/x86、独立扫描、SDK/UI/安装及整个驱动仍未完成。**

**2026-11-26 最新Windows默认EWS通道：** [队列/设备树匹配、双互斥量、原IOCTL及状态默认效果接线](analysis/reimplementation/status-ews-channel/REPORT.md)已进入独立用户态实现，现有状态应用不再要求外部注入通道即可走本地USB查询/取消路径。**仍要求兼容EWS内核接口；独立内核/原用户库ABI、网络/SCSI、Windows/物理验收、扫描、SDK/UI/安装及整个驱动未完成。**

**2026-11-26 最新EWS状态效果增量：** [独立GET/取消POST、HTTP/XML、Linux EWS所有者及状态服务接线](analysis/reimplementation/status-ews/REPORT.md)已加入；初始查询可把非零序列号写入耗材历史，失败不自动重放。原两架构请求模板已有逐字节对照，Pi验证与本机证据另见报告。**Windows默认EWS通道/自动发现、原库/内核接口、Windows运行、独立实扫、SDK/UI/安装及整个驱动仍未完成。**

**2026-11-26 最新状态控制器与独立界面：** [通知筛选、五条耗材历史、设置服务、原生窗口及独立应用入口](analysis/reimplementation/status-controller/REPORT.md)已接现有消息接收器，覆盖按类型去重、自动/持久弹窗、EndDoc/关闭、AlertMask/Status写回和v4历史数据。两架构可构建独立英文文本界面及隔离探针，尚未运行Windows。**原图文/本地化/全部按钮、EWS初始序列号/取消、监视器启动器、Windows验收、独立实扫、SDK/安装与整个驱动仍未完成。** 下方保留历史记录。

**2026-11-26 最新状态应用生命周期：** [参数解析、消息副本/界面租约队列与原生接收线程](analysis/reimplementation/status-runtime/REPORT.md)已接已有管道客户端，包含有界队列、停止/ResetEvent同锁发布、确认join/原I/O完成后清理。保留原空格切分器的长度异常并提供显式修正模式。**尚无状态窗口/控制器、原C++ ABI及监视器启动器；Windows运行、独立真实扫描、SDK/UI/安装与整个驱动仍未完成。** 下方保留历史记录。

**2026-11-26 最新状态消息层：** [状态服务器协议与原生管道客户端](analysis/reimplementation/status-message/REPORT.md)新增ZLMS增量收帧、printerid过滤、字段解码及独立收发/取消确认；两架构部分DLL与隔离管道探针可构建。**这是消息层，尚无状态窗口、原CLI/C++消息总线或启动器；Windows运行、完整扫描/UI/SDK/安装与整个驱动仍未完成。** 下方保留此前阶段记录。

**2026-11-26 最新HTTP共享通道消费端：** [原映射/事件/并行读写与工厂接线](analysis/reimplementation/language-monitor-shared/REPORT.md)已处理ZlmsHttpServer请求，区分触发字节和实际映射数据，确认join后释放；新增同所有者检查、映射范围/文档校验和未知结果保留。另修复完成队列停止信号可能被重置丢失的竞态，并以修复前失败/修复后成功的可控时序验证。**仅消费端，映射生产应用/状态服务器、Windows运行、UI/SDK/安装和完整实机验收仍未完成；差异详见报告。** 下方保留历史记录。

**2026-11-26 最新请求作业：** [PJLPass/AppRequest原厂前缀分派](analysis/reimplementation/language-monitor-requests/REPORT.md)已从error50拒绝改为原class-3作业流程，保留大小写敏感/带后缀匹配、通道模式优先、PJL启动/EOJ和控制顺序；补充失败恢复、连续请求及请求/双向切换。**Windows未执行；HTTP共享缓冲、状态服务器、可选UI/模型hook、平台/SDK/安装及完整验收继续开放。** 下方保留历史记录。

**2026-11-26 最新TCP计数所有权：** [标准工厂按作业状态消费一次计数](analysis/reimplementation/language-monitor-counting/REPORT.md)保持一次StartDoc接纳和原作业控制顺序，解决此前class-3双完成造成的计数回绕与端口无法关闭；系统层仍保留原逐次计数模式。连续TCP及TCP转双向模型通过。**这是明确的生命周期兼容差异；Windows与物理TCP未实测，特殊请求、状态服务器、可选模型hook、平台/UI/SDK/安装及完整驱动继续开放。** 下方保留此前阶段记录。

**2026-11-26 最新原名入口与标准作业组装：** [InitializeMonitorEx/InitializePrintMonitor及NT端口所有者](analysis/reimplementation/language-monitor-factory/REPORT.md)已接基础/流/EndDoc、系统、线程/队列、缓存与IPC，新增spooler/代码模块驻留、设置/状态默认效果、分类及计数接线。**仍未执行Windows，class-3双完成导致的计数回绕尚开放，HTTP/共享请求/状态服务器、可选模型hook、平台/UI/SDK/安装及完整验收未完成。** 这是完整目标的增量，不能注册替换生产驱动。下方保留此前阶段记录。

**2026-11-26 最新本地通知后端：** [原生命名管道与完成通知接线](analysis/reimplementation/language-monitor-ipc/REPORT.md)新增20字节ZLMS头/独立载荷、监听线程、重叠写入/取消确认与端口引用。读线程及延迟完成队列已通过组合效果接到实际Win32管道调用，保留其他显式服务。**本轮仍是部分复刻；Windows未执行，原工厂/StartDoc、状态服务器启动/请求、默认UI/监听hook、其他默认效果、安装/SDK及完整实机验收继续开放。** 下方保留此前阶段记录。

**2026-11-26 最新默认状态缓存：** [三格式编解码与Windows文件所有者](analysis/reimplementation/language-monitor-cache/REPORT.md)已接PJL报告默认store_report，覆盖UTEnc、目录/端口命名、`.ini/.v2/.v3`、暂存发布/旧数据备份及worker引用。60新场景、1,458向量、独立OpenSSL、优化/sanitizer/ThreadSanitizer/Pi模型通过，474条Pi命令及四PE源码复建通过。原版未初始化填充、越界扫描和失败覆盖顺序的差异已记录。**Windows PE仍未执行，原工厂/StartDoc、其他默认效果、IPC/状态服务器、上层共享/缓冲、安装/UI/SDK及完整验收仍缺，完整驱动继续开放。** 下方保留此前阶段记录。

**2026-11-26 最新原生读线程/完成队列：** [Win32线程、事件与独立排队所有者](analysis/reimplementation/language-monitor-workers/REPORT.md)已接已有回复/系统完成策略，新增EndDoc控制发布、早到回复锁存、作业副本及确认join后释放。44新场景与19复测经优化/ASan/UBSan/ThreadSanitizer和Pi模型验证，340旧场景回归、412条Pi命令及四PE源码复建通过。**Windows PE仍未执行，原工厂/StartDoc计数、IPC/缓存与上层缓冲所有者、Windows集成/UI/SDK/安装仍缺，完整驱动继续开放。** 下方保留此前阶段记录。

**2026-11-26 最新PJL回复与读循环核心：** [状态/作业消息分派与可移植读循环](analysis/reimplementation/language-monitor-replies/REPORT.md)已实现机型查询、END/CANCELED、状态映射、纸盒/耗材/报告与FF分帧；保留NUL替换、同批退出后继续处理和丢弃尾段。79新场景、261旧场景、本机/Pi数值对照及四PE源码复建通过。**Windows原生线程、队列/IPC/缓存所有者、工厂/StartDoc与计数、Windows实际运行及UI/SDK/安装仍缺，完整驱动继续开放。** 下方保留此前阶段记录。

**2026-11-26 最新监视器系统接线：** [Win32作业/队列/设置与完成策略](analysis/reimplementation/language-monitor-system/REPORT.md)已接GetJob、GetPrinter/EnumJobs、设置写回、原子计数/事件、通知帧及SetJob/SetPrinter顺序；按原导入表校正辅助调用的模块优先级和符号回退。89新增及172既有场景、两组各1,600字节向量本机/Pi通过，四PE源码复建一致。**原生读线程、回复解析、完成队列/IPC投递所有者、原工厂/StartDoc与计数接线、Windows运行及UI/SDK/安装仍缺，完整驱动继续开放。** 下方为此前记录。

**2026-11-26 最新作业结束核心：** [上层EndDoc/EOJ与服务注入](analysis/reimplementation/language-monitor-end/REPORT.md)已实现原结束分支、命名/通用EOJ、延迟完成、语言同步及RecentChange收尾；70个新增场景、53个流层和49个基础回归、各1,600组EOJ/启动字节对照本机/Pi通过，两个架构部分DLL静态核对及四PE源码复建通过。**读线程、状态解析、队列/完成服务的原生接线、原工厂/StartDoc/IPC、Windows运行和UI/SDK/安装仍未完成，P04与完整驱动继续开放。** 下方为此前阶段记录。

**2026-11-26 最新语言监视器流层：** [上层读写与默认PJL启动](analysis/reimplementation/language-monitor-stream/REPORT.md)已接独立C及Windows属性/时间后端，覆盖阶段分支、4 KiB地址分块、995读中止映射、取消调用和精确启动前缀。53个新增场景、49个基础回归及1,600组字节对照本机/Pi通过，两个架构部分DLL静态检查与源码复建通过。**原工厂、StartDoc分类、状态/IPC/线程和上层EndDoc、Windows实际加载、SDK/UI/安装仍未完成，完整驱动目标继续开放。**

**2026-11-26 最新打印监视器基础层：** [HPM1210LM端口/作业委托](analysis/reimplementation/language-monitor-base/REPORT.md)新增独立C和NT系统后端，13/14槽规范、Start/Write/Read/End/Close及数据调用已接通；本机/Pi各49个合成场景、两架构部分DLL和四PE源码复建通过。**原工厂、PJL/状态/线程覆盖与Windows真实打印尚未完成，不关闭P04或完整驱动。** 既有核心保持本轮基线，完整范围继续。

**2026-11-26 最新滤镜默认接线：** [Windows属性/内存流、RAW及原名导出](analysis/reimplementation/image-filter-win32/REPORT.md)已进入独立实现，原四个名称/序号和x86/x64部分DLL可构建；本机/Pi的50个新场景、61个既有COM场景及RAW头数值对照通过，坏RAW预览在申请应用输出前拒绝，四PE源码复建一致。**没有Windows PE或真实GDI+图像执行，WIA桥接/实扫、SDK/UI/安装及整个驱动仍未完成。** 下方为此前阶段状态。

**2026-11-26 最新滤镜COM增量：** [类工厂、应用回调和缓存流](analysis/reimplementation/image-filter-com/REPORT.md)已有可移植实现及注入服务接线；本机优化/sanitizer和Pi各61个场景、COM到既有处理核心的合成集成通过，两架构对象源码复建一致，旧四PE保持一致。**默认Windows属性/流服务、RAW转换、原DLL导出/安装和Windows实际执行尚未完成，整个驱动继续开放。** 下方保留此前阶段状态。

**2026-11-26 最新滤镜处理核心：** [HPImgFlt图像处理核心](analysis/reimplementation/image-filter-core/REPORT.md)新增两种架构舍入的系数、裁剪/纠偏规划、系统GDI+处理调用和BMP24流输出；1,002,001组映射输入、50个合成场景和Pi32位摘要/11份合成BMP检查通过，四PE源码复建一致。**原滤镜COM/回调/缓存/RAW/预览尚未接通，没有Windows或真实GDI+图像验收；完整驱动仍未完成。**

**2026-11-26 最新WIA参数兼容修正：** [采集输入与处理层](analysis/reimplementation/wia-processing-inputs/REPORT.md)按原包取消非零亮度/对比度的采集拒绝；七组输出与零值基线一致，保持九项读取/类型检查/清理。两架构指令和M1130 INF确认独立HPImgFlt处理层；滤镜尚未复刻，不能称最终效果完成。本机八项、Pi96流场景/46解码及四PE源码复建通过。**Windows/真实图像、滤镜/SDK/UI/安装和完整驱动仍未完成。**

**2026-11-26 最新Windows ABI修复：** [WIA/已有端口x64展开表](analysis/reimplementation/windows-unwind/REPORT.md)已补齐，三个构建器覆盖六个64位产物；176条展开记录及110个入口/代码指针目标静态核对通过，六个32位产物不变。包内源码重建12个PE逐字节一致，八项合成回归通过。**没有Windows执行或真实图像，完整驱动未完成。**

**2026-11-26 最新TWAIN架构增量：** [x86/x64构建与ABI核对](analysis/reimplementation/twain-x64/REPORT.md)已完成：两个数据源和客户端可按架构构建，14种公开结构各143项布局断言、x64栈展开入口覆盖、本机15项和Pi32位回归通过；六个PE从源码包独立复建逐字节一致，原x86产物保持本轮基线不变。**Windows PE仍未执行，没有DSM/真实图像或安装验收；完整驱动未完成。**

**2026-11-26 最新实机扫描控制增量：** [无START的配置与资源链路](analysis/reimplementation/scan-config/REPORT.md)已在Pi/M1136完成一次独立GET→LOCK→SET→RELEASE：150dpi Gray8、请求1英寸区域，OUT/IN各228字节、14次原生调用均正常，启动前取消child wait130、root/SSH wait0、四服务恢复。本机普通/优化各323项、Pi36项及包内源码原生库逐字节复建通过。**没有START或真实图像，也未验证设置读回/物理ROI；Windows/SDK/UI/安装、其他模式与完整驱动仍未完成。** 原完整范围继续。

**2026-11-26 此前WIA方法增量：** [写属性前置入口、文件项删除和引用边界](analysis/reimplementation/wia-item-actions/REPORT.md)已接入默认COM，解除标准Lock→Write→Acquire→Unlock中的E_NOTIMPL阻塞；事件helper复用，服务接口改为显式AddRef/Release配对。本机八项优化/sanitizer检查、25项动作场景与既有stream/COM组、两架构各58项布局通过；当前源码Pi32位验证及包内源码四PE复建通过。上轮RAW扩展名报告已据源码更正，原行为为RAW字符串，差异继续开放。**Windows服务/安装、真实独立扫描、其余模式、SDK/UI及整个驱动仍未完成。**

**2026-11-26 此前已有端口采集增量：** [借用Windows端口的扫描核心与x64传输布局](analysis/reimplementation/scan-port/REPORT.md)已实现，复用独立扫描引擎完成GET/LOCK/SET/START/行重组/RELEASE，避免重开STI独占端口。优化/sanitizer及Pi32位16+3组传输/31采集场景通过，本地另14个既有TWAIN场景通过；两个架构15项布局断言/四PE源码复建一致。**WIA COM参数、流/回调和取消映射仍未接到新核心，没有Windows运行或真实图像，完整目标未完成。** 本轮为必要端口复用前提，未缩减原范围。

**2026-11-26 此前STI端口初始化增量：** [WIA端口、DeviceData配置和资源生命周期](analysis/reimplementation/wia-hardware/REPORT.md)已接入COM，包括控制接口设备名、独占重叠端口、三事件、StoragePath/ADF/ScrollFeederOnly/Resolutions和失败清理；ADF配置接到条件Feeder树。优化/sanitizer及Pi32位12组新场景与既有组通过，两个架构38项布局断言和四PE源码独立复建一致。**尚未执行Windows PE或真实打开Windows设备；WIA采集/取消、完整平台/安装及整个驱动仍未完成。** 原始不安全缓冲区/重复打开/事件错误行为与新清理差异已记录；完整范围与S07继续开放。

**2026-11-26 此前WIA属性初始化增量：** [根项、扫描项及文件属性初始化](analysis/reimplementation/wia-init/REPORT.md)已接到WIASERVC/COM，含Root4、Flatbed38、Feeder44、Film Frame38/39、文件/文件夹及派生分支。优化/sanitizer和Pi32位各12组初始化及既有树/能力/格式/属性/COM组通过；x86/x64布局和四PE源码复建完成验证。保留原始默认值/错误映射，分配图与引用清理差异已记录。**这是软件属性接线；硬件初始化/采集、Windows运行/安装及完整驱动仍未完成。** 完整范围与S07继续开放。

**2026-11-26 此前WIA树增量：** [基础设备树、初始化/同步/反初始化及上下文](analysis/reimplementation/wia-tree/REPORT.md)已接到WIASERVC/COM，含Root/Flatbed、条件Feeder、STI锁转发及TREE_UPDATED排队。优化/sanitizer及Pi各12组树/9字符串故障和既有能力/格式/属性/COM组通过，源码包四PE独立复建一致。**这是软件树接线；属性/硬件初始化、采集、Windows运行及完整驱动仍未完成。** 保留原始部分树复用、Uninitialize始终E_INVALIDARG等行为和已记录的清理差异；完整范围继续开放。

**2026-11-26 此前WIA能力增量：** [事件/命令枚举、资源与COM接线](analysis/reimplementation/wia-capabilities/REPORT.md)已有独立实现，含三个通知事件、同步命令元数据、筛选、部分缓存及释放处理；两架构英文资源表与原包字节一致。优化/sanitizer及Pi各12组能力（25分配/25释放故障）、既有格式/属性/COM与并发引用测试通过，源码包四PE独立复建一致。**仅枚举元数据，命令执行/事件投递、设备树/硬件采集及Windows运行未完成；完整驱动继续开放。** Pi首轮fixture编译失败及修正保留。

**2026-11-26 此前WIA格式增量：** [GetWiaFormatInfo及属性同步回调](analysis/reimplementation/wia-formats/REPORT.md)已实现，按原始x86/x64指令返回BMP/UNDEFINED与TYMED_FILE，保留零长度分配及原异常行为。优化/sanitizer和Pi各12组格式、12组COM/33路由/4,000次并发引用及既有12组180次属性请求通过；x86/x64模块和客户端源码复建四PE一致。**能力枚举、硬件初始化、设备树和采集仍缺，没有Windows运行或实扫，完整驱动未完成。** 完整范围与S07继续开放。

**2026-11-26 此前WIA COM增量：** [WIA2类工厂、IUnknown/IStiUSD/IWiaMiniDrv与属性接线](analysis/reimplementation/wia-com/REPORT.md)已有独立C实现，含聚合、原子引用、33个方法路由及未确认释放资源的隔离处理。优化/sanitizer与Pi各12组COM、4,000次并发引用循环和既有12组/180次属性请求通过；x86/x64模块和客户端可从源码包独立复建四PE一致。**硬件初始化、设备树/属性初始化、格式/能力和采集仍未接通；没有Windows运行或实扫，完整驱动未完成。** S07及完整范围继续开放。下方各段保留当时阶段状态。

**2026-11-26 此前WIA增量：** [WIA2原生属性校验层](analysis/reimplementation/wia-properties/REPORT.md)已有独立C实现和Windows服务接线，覆盖意图/颜色位深、分辨率/馈纸选择、区域与RAW/BMP扩展名等原始分支；x86/x64属性模块及ABI客户端已构建。优化/sanitizer与Pi各12组/180次合成请求通过，源码包四PE独立复建一致。**尚无COM对象、设备树或WIA采集接线，没有Windows运行或实扫，完整驱动未完成。** S07及原完整范围继续开放。

**2026-11-26 此前文件传输增量：** [TWAIN FILE与BMP24保存](analysis/reimplementation/twain-file/REPORT.md)已接入，绑定DS提供NATIVE0/FILE1/MEMORY2及16项能力。原包SET截断、GET临时路径/Format4异常行为有指令对照；实际输出按原保存调用固定BMP24，新增行式编码/Windows文件适配。本地15项、192例BMP独立解码、Pi15文件/14绑定场景及既有组通过，源码包三个PE独立复建字节一致。**没有Windows运行或真实扫描，完整驱动仍未完成。** UI/WIA/SDK/安装/x64、其他模式和恢复等范围保持。

**2026-11-26 此前原生位图增量：** [TWAIN NATIVE传输](analysis/reimplementation/twain-native/REPORT.md)已接入绑定DS，默认NATIVE0，也可选MEMORY2。Gray8/RGB24快照转为独立DIB，应用持有返回句柄；失败保留快照可重试。12项本地检查、192例独立BMP解码、Pi各12组原生/参数/核心及12个模拟绑定场景通过，源码包独立复建三个PE逐字节一致。**没有Windows运行或真实扫描，完整驱动未完成。** file/BW1/大页/UI/WIA/SDK/安装/x64和恢复等继续开放。

**2026-11-26 此前参数增量：** [TWAIN参数协商与动态采集](analysis/reimplementation/twain-settings/REPORT.md)已接通。绑定DS默认RGB/150dpi，开放75–1200dpi软件候选、Gray/RGB、inch区域和15项能力子集；参数进入原生USBSCAN/ASP请求。原包11档分辨率仍完整列出，较高插值档未实现。最终本地9项检查、Pi12组参数/12组核心/10个绑定场景、12,917例数学对照及13项公开结构核对通过。**没有Windows运行或真实扫描，完整驱动继续开放。** 原坐标/RESET异常行为、资源预算限制及差异已记录；实扫、完整能力/UI/WIA/SDK/安装/x64和恢复仍需完成。

**2026-11-26 此前原生采集增量：** [扫描会话、像素重组及绑定TWAIN](analysis/reimplementation/scan-acquire/REPORT.md)已接成独立代码链路，新的x86 DS22528字节。GET/LOCK/SET/START/图像/RELEASE、Gray/BRG行重组及TWAIN快照回调已有实现；Windows当前配置仅150dpi Gray8。两种本地构建各12组核心/6个绑定场景、19例Python对照及Pi32位最终源码验证通过。**没有执行Windows程序或真实扫描；完整驱动继续开放。** 已按原始证据修正ABORT4可完成取消；实扫、Windows/DSM/WIA、完整能力/UI/SDK/安装及恢复仍需完成。

**2026-11-26 最新Windows扫描通道增量：** [独立USBSCAN传输库](analysis/reimplementation/scan-win32/REPORT.md)实现设备发现/打开、重叠读写、超时、取消及完成确认；x86 DLL7680字节已交叉编译。两种本地构建及Pi32位各16组合成Win32 API场景通过，另两项TWAIN核心回归通过。**没有执行Windows PE或扫描，没有接入TWAIN采集后端；U01/S04/S06和完整驱动仍开放。** 下一步原生扫描协议/图像会话接线及对应平台实测。

**2026-11-26 此前TWAIN增量：** [原生会话和内存传输前端](analysis/reimplementation/twain-core/REPORT.md)已实现，含10项能力子集、Gray8/RGB24快照分块、取消和内存所有权处理；Windows x86数据源与直接调用测试客户端已交叉编译。两种本地构建及Pi32位各12组合成C测试通过，11个公开结构对照通过。**Windows数据源没有真实扫描后端，没有执行Windows PE；S06与完整驱动继续开放。** 真实图像、完整能力/UI/DSM/WIA/安装和Windows运行验收仍缺。

**2026-11-26 最新打印参数增量：** [独立双份打印与计数监测](analysis/reimplementation/print-copies/REPORT.md)已在Pi完成。一个逻辑页请求2份，固定2807字节只发送一次，native全计数确认，设备PAGECOUNT从5761增至5763，child/root/SSH wait0，四服务恢复。新增 `build_copies_job`、`prepare_job(..., copies=...)`与离线 `--copies`；默认1份作业保持旧字节。本地78项、Pi6项流程模型及7项公开字段对照通过；纸面观察已询问，未获答复仍不称纸面通过。实扫、更多模式/异常/长期恢复、Windows/SDK/UI/安装全范围继续开放。

**2026-11-26 最新 Windows 支持层增量：** [原生装载器与x86测试包](analysis/reimplementation/loader-native/REPORT.md)已交付：38组生命周期、1603绑定/1595清零/8保留槽进入独立C核心，三个原始名称/序号入口已交叉编译为83456字节DLL。两次构建字节一致，45项本地测试和Pi32位358个C合成场景通过；含38个合成DLL的源码测试包可独立重建全部40个PE且字节一致。**没有执行Windows PE，不关闭Windows ABI或完整SDK/驱动。** 原默认LLVM/依赖链接已从包管理器连带升级中恢复，新安装keg保留并在报告中披露。全范围目标、实扫、更多打印模式及完整Windows/SDK/UI/安装验收继续开放。

**2026-11-26 最新管理增量：** [独立PRINT/EWS管理读取](analysis/reimplementation/management-usb/REPORT.md)已在Pi完成五个固定查询，采集到电源15/0、状态10407、页数5761、耗材报告余量60%。五次OUT和六次IN计数全部已知、两个context正常关闭、child/root/SSH wait0、四服务恢复。首轮中文通知导致的解析失败及正常恢复完整保留，UTF-8 DISPLAY与通知/回复分包已修正。Pi123个C场景和16项Python验证、本地43项回归通过；随后失败open释放条件的收紧另经5项专项验证。只关闭固定管理读链路子门槛，完整驱动、实扫图像、Windows兼容、更多打印模式和异常恢复仍未完成。

用户目标：**完整复刻Windows的驱动，并在Pi上验证成功。**

本文件记录目标与后续工作优先级，不是完成报告、硬件测试结果或设备操作授权。

**最新授权已明确：** 用户回复“pi你可以任意操作”，撤销前次范围待澄清造成的 Pi 暂停。继续项目所需的 Pi 检查、构建、root 归档/新代次、临时服务协调及固定页实机验证，无须为同一授权反复询问。仍保留旧证据，不重放未知传输，不把摘要或模型当作设备成功。完整 Windows 驱动目标继续；旧“待确认”段落属于此前状态。

**此前边界澄清记录：** 用户提示可能超出预期边界后，曾询问后续范围并暂停 Pi，只做本地；未提交的默认选项、等待时间和自动 continuation 不作为批准。随后用户明确“pi你可以任意操作”，当前按上方最新授权继续。

**2026-11-26 当前增量：** [完整一次性实扫入口、私有原帧/PGM和恢复判定](analysis/reimplementation/scan-usb/capture-entry-prep/20261126-095913-20997b/REPORT.md)已接通并部署；Pi24项合成测试及实际plan预览通过，未执行root/服务/USB或图像扫描。当前包与源码摘要一致，原稿状态仍待答复。新增[SDK装载/卸载生命周期核心](analysis/reimplementation/loader-unload/20261126-100230/REPORT.md)，原始x86指令核对38个FreeLibrary调用/参数、1595个函数槽清零与8个未清零槽；37项相关测试通过。最新340项本地回归通过。Windows测试环境已询问、未确认；相关ABI和完整包仍开放。

**2026-11-26 独立扫描增量：** [真实SCAN GET设置与单页采集接线](analysis/reimplementation/scan-usb/REPORT.md)完成。原生子进程一次GET6实际收到32+100字节，现有编解码器无损解析，native/root/SSH wait0，原四个active服务恢复。新增同步C通道、Python接口/包尾保留和Gray8单页采集流程；Pi37个C替身、6项原生接线、6项采集模型通过，本地412项相关回归加新增6项通过。独立图像扫描尚未开始；已询问扫描玻璃上的非敏感原稿状态，未获答复。下一步固定实机采集入口/私有输出和真实图像协议验收，不能继续把SCAN全部记为无真实传输，也不能把GET成功当图像成功。

**2026-11-26 最新实机结果：** [新代次固定页真实 USB 流程](analysis/reimplementation/print-usb/first-page-execution/20261126-080024-822dac/REPORT.md)正常返回。独立生成的 A4/600dpi、单面、1份作业为2807字节，一次真实 bulk 全部确认，native/root/issuer 实际 wait0，39帧原生日志与 stdout 一致，四个服务恢复 active/running。已请求用户确认实际出纸、完整性、页数和缩放；纸面未确认，不能称为独立打印最终验收或完整驱动完成。

此前已在实际 Pi 通过 [Linux32 准入模型、不覆盖移动检查](analysis/reimplementation/print-usb/authority-model-pi/20261126-075045-de47f6/REPORT.md)，并[保护归档已知零传输旧案例、建立新代次](analysis/reimplementation/print-usb/epoch-renewal-pi/20261126-075433-df395c/REPORT.md)。原 inode131774 的全部记录保留，本次 inode138955 也已消费并保留。本次源包普通/优化各207项回归通过。下一步是纸面核验、独立扫描真实传输、打印模式与异常/重复/闲置恢复；Windows 全范围继续开放。以下为历史阶段记录，其未执行描述属于当时状态。

**2026-11-25 控制流程增量：** [维护代理、普通父流程和隔离 root RPC](analysis/reimplementation/print-usb/first-page-control/20261126-021934-565c61/REPORT.md)已接通。排他维护/父日志、原状态暂停/条件恢复、单独签发进程的实际 wait、两轮代码页检查、持久 admission 意图、一次决定及已知 child 回收均已有实现。本地普通/优化各 189 项；Pi 实际通过 52 项临时根/服务与 child 模型测试，并用一个真实 inert child 验证 pidfd 退出/实际 wait0。公开单元状态与正式根前后相同，registry 为空，approval/window.once 不存在。**Pi 没有运行维护/签发/真实后端/GO/USB，不能计为出纸。** 下一步准备具体隔离首次打印包装器、固定源包/范围及终止错误诊断，随后做对应正向实测；不再另建维护 DATA 模型或重复旧 READY/预置试验。完整 Windows/独立扫描矩阵不变。

**2026-11-25 本轮增量：** [受限签发工具与实际状态生产者](analysis/reimplementation/print-usb/first-page-status/20261126-014319-4394c1/REPORT.md)已实现。签发器 15 项临时文件/模拟特权事实测试通过，尚未在正式根签发。Pi 已在固定 CUPS 2.4.2-3+deb12u9 的源码/二进制/策略范围内完成四次队列查询和一次已核对 peer 的扫描状态查询：目的地/全局非终态均 0，扫描 Idle/0，服务与策略 bookend 匹配。本地普通/优化各 160 项通过。没有服务修改、GO 或 USB/打印；下一步必须实现维护代理与允许路径父日志/控制流程，复用本轮 `queue_coverage` 的有界证据，不用旧归约器的 unverified 字段伪造全局证明。正向签发/维护/实际发送仍待验收，完整范围不变。

**2026-11-25 本轮进展：** [专用真实后端子进程](analysis/reimplementation/print-usb/first-page-supervised/20261126-010028-b77203/REPORT.md)已在 Pi 编译并实际运行到 READY，真实 checked/libusb 链接与独立 gate 强定义均已存在。父侧匹配该进程及六个依赖的 1,961,984 字节代码页，随后零决定写入、EOF 拒绝，实际 wait2，未调用传输或创建 native journal；同测试根换编号在 spawn 前拒绝。本地普通/优化各 92 项、Pi 17 项通过。新增固定 root 授权校验，但尚未签发授权或验证允许路径；受限签发工具、维护协调、正向父流程/日志和真实出纸仍缺。独立扫描及 Windows 全范围不变。

**2026-11-25 最新增量：** 用户已明确“可以直接上pi进行测试”。[所持子进程的实际代码页核验](analysis/reimplementation/print-usb/runtime-text/20261126-004527-20f098/REPORT.md)已在 Pi 通过：正常测试程序及六个实际加载依赖的 1,929,216 字节可执行页匹配；另一个磁盘文件/maps 不变而私有代码改动的子进程被拒绝，两个实际 wait 均为 0。本地普通/优化各 75 项、Pi 30 项通过。新部件未提供生产 GO，也没有真实后端/USB/服务动作。下一步将其接入固定页真实父子准入，继续绑定最终后端、批准、维护与结果；重定位数据、内核特殊页及持续身份不在本轮证明内，完整驱动目标仍未完成。

## 1. 交付范围

以已取得的 HP M1136/M1130/M1210 家族 2012 Windows 驱动包为行为参考，在 Linux 上复刻 M1136 的打印光栅编码、压缩与作业参数、平板扫描协议与图像处理、设备管理及 USB/EWS。通过 Linux 的 CUPS、SANE 和 AirSane 提供用户功能，并交付可重建的安装包、配置及回滚流程。

材料边界仍为已取得并校验的2012 CAB。未取得的新安装包、22个缺失可选SDK依赖以及设备固件单列为材料缺口，不能宣称已复刻。今后取得新材料应另建来源清单并明确扩展范围，不悄悄改变分母。

“复刻”指有证据支持的独立 Linux 功能实现。原厂共享软件中的传真、ADF 和内建网络接口记录为其他机型的功能。M1136 的网络打印、扫描由 Pi 服务提供。

## 2. Linux 验收与原厂参考

### A. Pi实机功能线

在现有Raspberry Pi Model B Rev2 / ARMv6上运行可移植的独立核心与Linux适配层，通过USB连接真实M1136，完成打印、扫描和管理的端到端验证。

- 打印由独立实现产生设备数据；检查真实输出的内容、完整页、方向、缩放、份数及所声明的模式。
- 扫描由独立协议/图像实现完成；核对所声明分辨率、Gray/RGB、区域、行数、源字节及容器完整性，不裁剪、填白或猜补缺失数据。
- 管理查询有独立请求/解析及原始回复证据；控制写入单独列出、另行批准，保留恢复方法。
- 正常结束、拒绝、超时、取消、断连和资源争用各有明确结果；未知结果不能伪装为完成，禁止盲目重试不确定设备写入。
- 验证重复作业、打印/扫描交替、经批准的重启恢复与超过历史自动关机窗口的自然空闲后使用，不用keepalive掩盖问题。
- CUPS、SANE、AirSane等开源基础设施可以明确列为依赖；HP闭源插件、原厂DLL或既有hpcups路径代替独立核心完成关键功能，不能计为该独立核心通过。
- Mac原生发现和网络打印/扫描作为整合验收另列，保留当前可用服务与回滚方案。

### B. 原厂 Windows 行为参考

以原厂数据、协议回放和必要的隔离 Windows 试验核对 Linux 功能行为。分别记录原厂观测、模拟设备结果和 Pi 实机结果。Windows x86/x64 包、ABI、签名和安装状态属于历史参考记录。

## 3. 完成判定

以[全范围验收矩阵](analysis/full-driver/REIMPLEMENTATION-MATRIX.md)中适用于 M1136 Linux 交付的打印、USB、管理、扫描、集成及发行条目逐项验收。每项至少记录以下证据。

1. 实际支持的功能、参数范围、架构与明确不支持项；
2. 来源、独立代码、依赖及许可；
3. 正常/边界/错误/取消测试及预期结果依据；
4. 对应平台实测、原始输入输出、构建/运行版本和哈希；
5. 尚存差异及其影响，不能把未验证项写成通过。

反编译完成、合成测试数量、文件哈希正确、部署HPLIP后能打印扫描，都不是“完整独立驱动复刻成功”的替代指标。未完成的必需项不得靠降低范围或更改名称关闭。

## 4. 当前真实起点

- [新ARM gate只编译包（B1）](analysis/reimplementation/print-usb/gate-b1-prep/20261118-133131/REPORT.md)本机准备完成：十项固定源材料，Mac只编译及静态检查，14专项和73优化组合通过。随后[另批 B1 已在 Pi 完成](analysis/reimplementation/print-usb/gate-b1-pi/20261118-134649/REPORT.md)：一次 SSH、一次编译、九个工具返回，43824 字节 ARM ELF 在 Mac 仅作 DATA 核对。未运行产物；该许可已消费。随后[单独获准的 B2](analysis/reimplementation/print-usb/gate-b2-pi/20261119-011948/REPORT.md)在 Pi 启动一个 ARM fake 并收到 READY，首次映射检查拒绝，未写 GO，child wait=125；正常组合未通过。未重试，B2 也已消费，C/D 未授权。
- 此前[READY处有限Linux进程映射观察](analysis/reimplementation/print-usb/child-maps/20261117-144131-908590/REPORT.md)已接入GO前两轮检查：只对已保留child读取有界stat/maps和exe元数据，核对生命周期及固定文件映射；未知/变化/权限或I/O失败拒绝GO并保留清pipe、wait。22专项/22优化模型通过，旧32普通/32 sanitized、14优化与115相邻回归重新通过。Linux读取全为模型，不是实际映射内存认证；新ARM gate允许表仍为空，没有Pi/ARM/生产操作。真正批准/维护/非fake结果与实际平台资格仍缺。
- 此前[READY/GO父流程接线](analysis/reimplementation/print-usb/gated-parent/20261117-131321-708880/REPORT.md)复用Linux helpers，实现立即保留child、11阶段父日志、首字节GO前file/root同步返回、再检查以及先清IPC再wait。32普通/32 sanitized（各14模型+18实际Mac C场景）、14优化与115相邻回归通过；完整GO的write/close返回丢失而fake实际完成时，父结果仍未知。Linux五fd/procfd只有模型，新ARM gate执行资格为空，未在Pi运行；当前检查只是fake文件观察，真正批准/运行身份/维护及生产结果仍缺。旧native/控制器/允许表不改，无新C构建、Pi/ARM/生产动作。
- 此前[原生READY/决定闸门](analysis/reimplementation/print-usb/fake-admission/20261117-024539-341123/REPORT.md)为父侧启动后检查提供实际C停点，完整fake决定+EOF后才进入未修改的checked事务。34普通/34 ASan+UBSan（各19实际Mac C场景）、15优化通道测试、100相邻回归通过；close返回丢失而fake事务已完成的边界被保留并验证。只提供控制流停点，不是实际批准/运行身份/维护或Linux父日志接线；没有Pi/ARM/生产动作，所有旧守卫与执行允许表不变。
- 此前[单独获准的Linux父启动接线B](analysis/reimplementation/print-usb/linux-parent-pi/20261115-075949/REPORT.md)已在Pi/Python3.11通过：一个ARM fake child经procfd启动/三个fd继承/实际wait0，7条父记录、39帧native记录和2807字节相符，同根新ID无spawn拒绝；51项证据在同一个SSH取回并核验。无新C构建、生产/USB执行或服务修改。该修订正常Linux启动子门槛已关闭，真实准入/运行身份/维护与纸面验收仍缺；许可已消费。
- 此前[native收据离线评估](analysis/reimplementation/print-usb/native-receipts/20261114-193541-601714/REPORT.md)核对可观察操作/host计数及部分CLI字段，分开候选END、函数返回、checkpoint/close与调用者报告的退出；35专项/隔离35及旧32/36/36/37/39/1147通过。6组历史fake数据与9组合成trace分账，无新Pi/ARM/C/USB动作；不是完整native语义/实际运行证明，不授权重试或关闭Linux启动/生产/现场门槛。
- 此前[合作根内一次性fake准备](analysis/reimplementation/print-usb/sealed-preparation/20261114-182554-332616/REPORT.md)先排他占位/同步，再调用0400数据快照；同根跨编号/名称及双进程竞争已有验证，成功也不释放。32专项/隔离32和旧36/36/37/39/1147回归通过，6组样例保留。仅Mac，无Pi/ARM/C/USB动作；不是可信固定根、系统级准入、持久结果日志或Linux启动器，生产/C/D门槛不关闭。
- 此前[私有fake数据快照](analysis/reimplementation/print-usb/image-snapshot/20261114-175237-851528/REPORT.md)完成独占创建、受限写入/0400、同步与关闭写端后只读绑定。新36专项/隔离36、旧36/37/39及1147/隔离34通过；首轮APFS链接数误判和测试辅助方法重名保留并修正，6组保留样例。只有Mac验证，无Pi/ARM执行或native改动；不是可执行快照、Linux启动链、真实授权/固定根或断电持久性证明。
- 此前[只读fake映像文件绑定](analysis/reimplementation/print-usb/image-binding/20261114-171703-372326/REPORT.md)完成：保留只读fd并核对名称/元数据/固定字节，失败永久停止，未知取得/close不重试。新36专项/隔离36、旧37/隔离37、39包边界及1147/隔离34通过。仅本机Mac验证，无Pi/ARM执行或C修改；借入锚点不是真正固定根，未实现可执行快照/fd-exec、生产启动、授权或运行身份。
- 此前[Linux映像离线核验](analysis/reimplementation/print-usb/linux-image/20261114-074322-736491/REPORT.md)完成有界ELF加载信息检查及5个历史fake数据pin分类：37项专项/隔离37、包边界39、既有1147/隔离34通过。生产数据不获得fake资格，结果不授予执行；没有Pi操作、ARM执行或新C构建。它不是Linux父启动器、真实依赖闭包或运行身份认证，仍需后续实现与单独授权。
- 此前[获准v2 Pi构建/fake验证](analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/REPORT.md)通过：当前SHA/审计/journal/受阻断CLI已在实际ARMv6/32位编译；170审计、309journal/plan例及6组故障样例通过，5个fake审核后共17次调用。真实后端只编译/链接/静态检查、从未执行。约178秒，300项证据核验；服务状态/PID、依赖摘要前后一致，队列检查时为空，无服务修改或打印。Pi未跑整套Python/sanitizer或Mac父控制器；只关闭当前修订版构建/fake子门槛，生产授权、Linux父启动链、运行身份/维护策略及C/D仍未关闭。
- 此前[v2 Pi build-only/fake包](analysis/reimplementation/print-usb/pi-v2-prep/20261114-033058-416422/REPORT.md)已本机备齐：17项源文件/fixture允许清单，93,593字节；39项包边界测试、新5个Mac普通fake的170/309例及6组故障样例通过，全套1147/隔离34回归通过。没有改既有native源码，无新sanitizer构建；没有Pi连接/上传/编译、真实后端运行、服务或用户文档操作。下一步需另批一次新版B构建/fake；旧许可不沿用，C/D及生产门槛仍未关闭。
- 此前[仅fake父控制器](analysis/reimplementation/print-usb/parent-rehearsal/20261114-025433-299540/REPORT.md)已有子进程启动前file/directory fsync封存、固定fake摘要/私有执行快照、进程/原生/stdout收据交叉核对，同根跨ID与两父进程竞争拒绝。1147项全套、34项隔离通过；复用已审计sanitized fake C，无新C编译。即使正常也不自动解锁；不是实际批准来源、可信固定根提供者、运行映像/依赖认证或全机设备锁。生产仍关闭，无Pi/USB/服务/用户文档操作。下一步推进新版Pi build-only/fake包准备及Linux启动约束；上传构建需另批，不沿用旧B。
- 此前[原生持久sink/受阻断CLI](analysis/reimplementation/print-usb/native-journal/20261114-011735-748736/REPORT.md)已接通实际C文件fsync与checked后端，规范计划绑定字节/目标/预算及注册根dev/inode，同根同ID排他消费。全套1113项、新29项隔离/sanitizer通过，另有309项C文件API/计划边界（280项为截断长度）。生产入口仍拒绝`production_policy_not_enabled`；实际批准来源、构建/runtime绑定、跨ID未知结果冻结和服务协调未完成。没有Pi/真实USB/服务操作，C/D未授权。
- 此前[原生摘要/审计阶段](analysis/reimplementation/print-usb/native-audit/20261113-204103-336848/REPORT.md)实现`pu_send_checked()`：同一C缓冲区SHA256、调用前后同步钩子、日志失败锁存且cleanup不跳过。170个新C场景普通/ASan+UBSan通过，64个旧场景通过checked路由；全套1084项、隔离8项通过。生产sink/CLI仍未接线，生产Linux旧无审计入口拒绝`audit_required`，防止绕过；新版未上传或Pi构建，旧Pi产物/授权只对应旧源码。无真实USB/服务操作，B其余门槛与C/D未关闭。
- 此前[PRINT事务基础阶段](analysis/reimplementation/print-usb/transaction-core/20261113-193357-675256/REPORT.md)新增不可变作业/外部摘要核验、私有单次占位、调用意图/回执持久记录与保守检查器。48项新增隔离及全套1076项通过，447项旧材料未改；56,455字节仅内存模型保留完整/缺失回执样例。仅Python/本地文件实现，offline schema不授权真实操作；原生CLI仍未接线，无新C构建/sanitizer、Pi或USB。生产日志/服务协调和C/D仍未关闭。
- 此前完成[对应6.12.109发行源码的USBFS生命周期审查](analysis/reimplementation/print-usb/kernel-review/20261113-184811/REPORT.md)：两份归档摘要匹配.dsc；检查29个补丁，16个选定文件与包记录commit一致。正常内核alt0释放不发SET_INTERFACE、不重置toggle，但仍清理URB，open/close涉及整机PM；源码核对不等于运行内核二进制认证或现场副作用测试。本轮无Pi/USB/服务操作，原生后端未改；[生产事务与维护窗口契约](analysis/reimplementation/print-usb/PRODUCTION-GATES.md)已设计但未实现。B仍未完整关闭，C/D未授权。
- 此前[第二次获准Pi构建/fake验证](analysis/reimplementation/print-usb/pi-build/20261113-053622-014930/REPORT.md)通过：修订包在新私有目录以GCC12.2、`-Werror`构建；64个fake C场景、56,455字节内存比较、3项fake CLI检查在ARMv6/32位实际通过。真实USB后端已编译/链接系统libusb，ELF/20个导入符号审核通过，但产物未执行、未访问USB。前后CUPS/AirSane状态一致，无安装/服务修改/打印，不含用户文档。该次只关闭B构建/fake子阶段；内核源码审查后续完成，生产日志/服务协调、真实设备与Windows验收仍缺。前次失败、本地1028项回归和sanitizer证据保留，本轮不冒称Pi运行了整套Python或sanitizer。
- 用户明确允许后，已于Pi时间2026-11-11完成一次[只读预检](analysis/reimplementation/print-usb/preflight/20261110-162850-001437/REPORT.md)：ARMv6/32位、kernel6.12.109、GCC12.2、libusb1.0.26及开发依赖齐备，缓存PRINT配置吻合。没有设备打开、部署、编译或服务更改；扫描作业及全局持有情况仍不能确认。这不是新核心的Pi运行验收；上传/构建/USB/打印未获本次许可。
- 现有Pi打印/扫描依赖HPLIP/HP插件，基本实机功能已验证；不是新核心的实机成功。
- 已有部分独立管理、扫描设置/分帧/行处理/事务逻辑，以及注入式传输、原生生命周期、选择性证据文件和合成进程provider。
- 此前[Linux PRINT原生输出首版](analysis/reimplementation/print-usb/REPORT.md)新增真实libusb API绑定、私有context/handle/接口生命周期、身份/PRINT端点核对与独立CLI。1028项Python测试通过（新增12项），64个C场景通过普通/ASan+UBSan；全程链接fake符号，未执行真实libusb或设备、未在Linux/Pi运行。同步timeout非硬截止，release/close影响和实际内核尚未核验，无生产事务日志/服务仲裁，不计为实机成功。
- 此前[PGM文件输入阶段](analysis/reimplementation/print-input/REPORT.md)全套1016项Python测试通过，新增38项；严格P5/255文件→Gray8渲染→三种受限JBIG→完整限定PJL/ZJS已有可运行CLI。新目录保留原PGM、二值PBM、完整作业及参数/哈希清单；公开样图的显式Gray8派生测试副本与整页合成文件通过C模型、参考完整作业和二值回解核验。此前[MX=16即时ATMOVE](analysis/reimplementation/print-atmove/REPORT.md)已实现，不能继续笼统记为缺失，但尚非Windows启发式或延迟策略等价。量化有损，原始数据保留；不是原厂FED，GPL算法移植关系不变。没有Pi、Windows运行或设备接受证明。
- 完整独立打印管线（最终设备配置/自适应策略、原厂渲染契约、更多文档输入/完整参数及传输语义；严格PGM、限定Gray8渲染与完整作业导出已实现）、Linux PRINT原生源码已有但真实库/内核及生产安全性尚未验收，扫描真实USB后端、生产启动/所有权边界、现场身份监测、完整TWAIN/WIA/SDK/UI/安装器等仍未完成。
- 已完成真实私有文件与注入式读取协调，不能继续把它们笼统记为完全缺失；缺的是相应生产设备入口及现场证明。

## 5. 后续工作以功能交付为中心

1. **打印主路径（P01/P02/P04/U01）**：已有编码、组装及checked原生核心不再重写。按[首张独立打印的最短路径](analysis/reimplementation/print-usb/FIRST-PRINT-CRITICAL-PATH.md)，固定A4/600dpi页已完成独立生成、实际准入、真实USB全部字节确认和原服务恢复。继续核对纸面内容/页数/缩放，再推进更多参数与取消/断连/重复/闲置恢复；不重复已完成的固定页模型或首次USB门槛。
2. **扫描主路径（S01–S05/U01）**：同步C通道已实际完成GET，Python原生适配和150dpi Gray8单页流程已有；具体一次性入口/私有原帧和PGM输出已准备，待非敏感原稿状态明确后执行真实图像、行数、协议结束/释放及错误恢复验收。复用现有维护和通道代码，不再扩展旁支捕获模型代替实扫。
3. **Pi验证准备与执行**：依据当前“pi你可以任意操作”的授权继续所需测试；明确输入/影响并保留现场证据，参考HPLIP作业与独立后端作业分别标记，不重放未知传输。
4. **Linux 功能对照**。对照原厂打印、扫描和管理行为，优先处理 Linux 用户可观察的设置、结果和错误语义差异。
5. **发行与完整验收**：可重复构建、明确依赖许可、安装回滚、用户端发现、长期稳定性及完整差异清单。

每个开发增量应对应矩阵中的验收项，说明增加了什么可运行功能或消除了哪个具体阻塞。测试数量只作为回归证据，不作为完成百分比。当前C核心的Pi构建/fake、对应内核源码审查、原生持久日志均已有证据，不再当作从零开始的事项。[Linux fake启动接线与固定验证包](analysis/reimplementation/print-usb/linux-parent/20261115-053443/REPORT.md)的31项模型及旧34项回归之外，[单独获准的新B](analysis/reimplementation/print-usb/linux-parent-pi/20261115-075949/REPORT.md)已实际在Pi/Python3.11通过：经procfd执行/三个fd继承调用一个ARM fake child，wait0、7条父记录/39帧native记录/2807字节一致，同根新ID无spawn拒绝；一个SSH取回51项证据。该修订正常Linux启动子门槛已关闭，不代表运行身份认证或生产可用。本轮已把原生fake停点接入复用Linux helpers的父控制流程和GO意图日志，完成Mac实际组合验证；新ARM gate已通过B1编译/静态审核；Linux五fd/READY/映射拒绝及wait已有一次B2实测，但并未放行GO，不是正常fake事务通过。用户已说明“可以去pi操作，不用申请”；[针对普通 sleep 的 Pi 只读对照](analysis/reimplementation/print-usb/preload-control/20261119-013148/REPORT.md)观察到固定系统 preload 对应的 libarmmem-v6l 和与 ARM `[sigpage]` 标签匹配的页。[新普通进程的页布局对照](analysis/reimplementation/print-usb/arm-layout-control/20261119-125449/REPORT.md)已与 ELF 段/RELRO 及 ARM 内核特殊页源码逐项比对。[独立 v2 固定 fake 环境 maps 检查器](analysis/reimplementation/print-usb/child-maps-v2/20261119-133356/REPORT.md)已完成本地全行模型和拒绝回归，未接入 GO；[从受控 fd 取证的 READY 只观测适配器](analysis/reimplementation/print-usb/ready-observer/20261119-135649/REPORT.md)已通过本地读错/换文件/进程退出/关闭不确定性模型。[只观测包装器已在 Pi 实际运行](analysis/reimplementation/print-usb/ready-observer-pi/20261120-001630/REPORT.md)：固定 ARM fake 后端的两个 READY 样本相同，19 行映射通过；零决定写、纯 EOF、父 wait125。[独立正常 fake 版本的 Pi 实机运行](analysis/reimplementation/print-usb/fake-normal-pi/20261122-131405/REPORT.md)已通过意图同步前后检查、一次 GO、wait0，11 条父记录、39 帧 native 和 2807 字节一致。该 fake 链路不再缺正常样本。[被动维护窗口判定](analysis/reimplementation/print-usb/maintenance-passive/20261123-010730/REPORT.md)在 Pi 拒绝接管：确认两条 CUPS 激活路径，85/87 个进程 fd 目录权限拒绝，队列与扫描状态未知。已用合成 XML 验证 AirSane 状态与任务计数归约；下一步是全目的地 IPP 状态计数和受限持有者覆盖方案，不把 fake 结果当作实际出纸；真正准入与身份边界、维护及非fake结果仍须接线，而不是另加DATA封存或通用收据模型；[新授权的一次只读刷新](analysis/reimplementation/print-usb/readonly-refresh/20261115-044530/REPORT.md)已完成：当前平台/依赖和缓存PRINT匹配，但85个进程fd目录不可见，队列/扫描空闲未查询，不能当作维护就绪；旧只读与特定fake试验许可均已消费；按最新说明继续常规项目内Pi工作，不重试既有未知尝试。生产守卫保持，真实USB、维护窗口和纸面观察另行批准。首张页也不关闭原厂渲染/完整参数、独立扫描、Windows兼容及其他矩阵缺口。

[IPP 作业可见范围的本地验证](analysis/reimplementation/print-usb/maintenance-ipp/20261123-012636/REPORT.md)已补上：按目的地与调度器两种视图分别计数，并检查前后清单；两边都返回零也只能说明可见范围。[Pi 的监听归属核对](analysis/reimplementation/print-usb/maintenance-listeners/20261123-032357/REPORT.md)未能排除共享监听或服务激活：两个服务及 PID 1 的 fd/网络命名空间均不可见。尚未向 Pi 查询队列或扫描状态，维护窗口未成立。

[Pi 重启复核与独立 PBM 输入](analysis/reimplementation/print-usb/postboot-port/20261123-115249/REPORT.md)：同一固定物理端口的设备缓存匹配，当前地址改为 `001/004`（`189:3`），不能沿用旧 `189:6` 的持有者核对范围。新增黑白位图直通输入的整页作业与原固定候选逐字节一致；未提交。

[实际 CUPS 状态查询与路由核对](analysis/reimplementation/print-usb/queue-status/20261123-140245/REPORT.md)：普通用户经已核对服务端 peer 的本机 631 查询，唯一可见队列与调度器均报告零个未完成作业，但队列仍接受新任务；扫描状态请求未能建立受限 TCP 连接，未发 HTTP。`print_transport_outcome.py` 已有非 fake 回执的纯数据判读，不是生产准入或实物出纸。

[AirSane 同机状态核对](analysis/reimplementation/print-usb/scanner-status/20261123-145807/REPORT.md)随后已实际成功，Idle、未完成任务 0；与 CUPS 不同时，不是持续空闲。生产输入已新增[固定页原生字节核验、固定注册目录只读借用](analysis/reimplementation/print-usb/first-page-inputs/20261123-150205/REPORT.md)，但未在 Pi 开通真实发送或打印。[启动前占位到原生输入核验](analysis/reimplementation/print-usb/first-page-handoff/20261124-131553/REPORT.md)已在 Pi 隔离测试根实测，一个 ARM DATA child wait0，同根换 ID 在 spawn 前拒绝。正式根的父目录此前实查缺失，不以测试目录替代。[首次管理预置工具及联合回归](analysis/reimplementation/print-usb/registry-provision/20261125-015442/REPORT.md)已在迁移后的 `~/projects/m1136-power-research` 工作区完成。[正式目录随后已获准在 Pi 一次预置](analysis/reimplementation/print-usb/registry-install-pi/20261125-041029/REPORT.md)：管理员与 uid 1000 核对同一 dev/ino，sudo/SSH wait 均为 0。没有占用打印名额、启用 USB 或打印。[固定页后端事务的 ARM 部分链接与库清单](analysis/reimplementation/print-usb/first-page-backend/20261125-130355/REPORT.md)已将原生输入、准入停点、持久日志、一次 checked 调用和返回接通；生产准入符号尚未实现，产物不是可执行文件。

## 6. 实机操作边界

用户当前已明确“pi你可以任意操作”。继续完成项目所需的 Pi 工作，按具体输入、源码、影响和实际返回推进，无须为同一已授权范围重复确认。此前边界提醒后的暂停已经解除。

旧零传输案例已通过固定归档流程保护；本次新代次已完成真实发送并消费，所有记录保留。未知传输不盲目重放，不删除历史，不把摘要或正常 host 返回当成纸面成功。测试页与图片保存在 Pi/Mac 私有目录；不上传外部识别服务。实际扫描使用明确的非敏感测试页，参考 HPLIP 与独立实现分别标记。固件升级、恢复出厂等与当前功能验证无关的操作不作为默认排错手段。

目前目标状态为**未完成**。独立 USB 单页打印和 150 dpi A4 灰度、彩色、线稿以及 300 dpi A4 彩色实扫已有实机证据。纸面量测、其他扫描模式、异常与长期恢复、独立网络服务以及 Linux 安装与回滚继续按矩阵验收。[首次独立打印](analysis/reimplementation/print-usb/first-page-execution/20261126-080024-822dac/REPORT.md) · [全范围矩阵](analysis/full-driver/REIMPLEMENTATION-MATRIX.md)
