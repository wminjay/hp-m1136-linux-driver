# HP M1136 独立 Linux 驱动

交付目标是在 Raspberry Pi ARMv6 上用独立 USB 核心提供打印、平板扫描、设备管理及 CUPS／SANE／AirSane 集成。原厂 Windows 驱动及既有 Windows 试验是协议和行为参考。[当前验收范围](GOAL.md#1-交付范围)

**Linux 候选使用说明**　lab73+roi1200 与 lineart11 的包、对应源码、校验和切换回退步骤见 [Pi 候选操作指南](analysis/reimplementation/linux-deb/OPERATOR.md)。lab73 已在 Pi 重建并通过隔离升降级；尚未切换生产，实体复验待完成。下方保留开发阶段记录。

**最新导出增量：** [INFO只读查询、参数验证与导出暂存](analysis/reimplementation/twain-export-staging/REPORT.md)分开队首信息与实际取页，修正无效MEMORY头和state6清理顺序；独立Source区分预取与已导出计数。完整原导出/SDK/异常、Windows原生、非敏感实扫及整个驱动仍未完成。

**最新 pending 增量：** [原状态/Count 分支与 RESET 保留所有权](analysis/reimplementation/twain-pending-compat/REPORT.md)接入两个 TWAIN 前端，修正异常 END 的退休、RESET 后保留图像与模块寿命。完整导出/SDK/活跃异常、Windows原生、非敏感实扫及整个驱动仍未完成。

**最新共享设置流程：** [格式/分辨率提示、面板编辑重置与保留页Accept](analysis/reimplementation/twain-setting-transitions/REPORT.md)已接入实际窗口，支持取消回退、确认后清空、共享上下文300dpi预览及逐页格式转换。M1136平板上下文不宣称ADF，仍150dpi预览并在Accept重扫；完整SDK/UI、共享ADF硬件来源、Windows原生、非敏感实扫及整个驱动仍未完成。

**最新预览传输接线：** [保留预览图像到 pending 与逐页传输的桥接](analysis/reimplementation/twain-preview-transfer/REPORT.md)将每页编辑/ROI交给实际最终转换，并处理 ENDXFER、RESET 和取消时的已知所有权。平板正常 Accept 继续重扫；完整原共享ADF、异常/SDK/UI、Windows原生、非敏感实扫与整个驱动仍未完成。

**最新授权：** 用户已明确“pi你可以任意操作”，继续项目所需 Pi 工作，无须为已授权范围重复询问；旧证据和未知传输保护仍保留。

**最新增量：** [独立实扫入口](analysis/reimplementation/scan-usb/capture-entry-prep/20261126-095913-20997b/REPORT.md)已在Pi准备好，24项合成入口/文件/恢复测试及CLI预览通过；尚未启动图像采集，原稿信息仍待答复。新增[Windows支持层卸载控制核心](analysis/reimplementation/loader-unload/20261126-100230/REPORT.md)，37项装载/卸载相关测试通过，Windows ABI仍未实测。本轮340项相关回归通过。整个驱动目标继续，未标为完成。

## 历史实现进度（11 月 26 日的独立作业与扫描入口）

[固定测试页实机流程](analysis/reimplementation/print-usb/first-page-execution/20261126-080024-822dac/REPORT.md)已通过：独立生成的 2807 字节 A4/600dpi 作业经真实 libusb 的一次 bulk 全部确认，native/root/issuer 实际 wait 均为 0，39 帧原生日志与 stdout 一致，四个服务恢复 active/running。已询问用户实际出纸、页数和完整性，纸面尚未确认；完整驱动仍未完成。

[独立扫描通道与单页采集](analysis/reimplementation/scan-usb/REPORT.md)也已有进展：真实 SCAN 接口一次 GET6 读回完整100字节设置，原生/root实际wait0，四服务恢复；Python原生通道和单页Gray8采集流程已接通。Pi通过37个C替身场景、6项Python原生接线及6项采集模型测试；本地412项相关回归和新增6项通过。尚未启动独立图像扫描，正在等待扫描玻璃上的非敏感原稿信息。

此前已在 Pi 通过 [Linux32 准入模型与不覆盖移动检查](analysis/reimplementation/print-usb/authority-model-pi/20261126-075045-de47f6/REPORT.md)，并实际[归档已知零传输旧记录、建立新代次](analysis/reimplementation/print-usb/epoch-renewal-pi/20261126-075433-df395c/REPORT.md)。本次新代次已消费，历史完整保留。下一步核对纸面效果，推进独立扫描真实传输、更多打印模式与恢复；Windows ABI/安装等继续按完整矩阵验收。以下为此前各阶段记录。

**本轮：维护代理与专用发送父流程已接通。** [报告](analysis/reimplementation/print-usb/first-page-control/20261126-021934-565c61/REPORT.md)。固定服务的原状态暂停/条件恢复、独立签发的实际 wait、两轮运行代码页检查、持久父日志/准入意图、单次决定及已知子进程回收已有实现。本地普通/优化各 189 项，Pi 52 项模型通过，真实 inert child 的 pidfd/实际 wait0 通过。Pi 服务/正式根前后相同，未执行维护、正式签发、真实后端或 USB。下一步准备具体首次打印的隔离包装器/固定范围与终止诊断，并做正向实测；完整驱动仍未完成。

**本轮：签发实现和维护前实际状态生产者已补齐。** [报告](analysis/reimplementation/print-usb/first-page-status/20261126-014319-4394c1/REPORT.md)。签发器独立检查正式根、当前父子/程序/会话、策略与已暂停状态，排他发布固定授权，15 项临时文件/模拟特权事实专项通过，未实际签发。已取得对应 CUPS 发行源码并核对当前程序/隐私策略；Pi 四次队列状态和一次 ScannerStatus 请求得到 0/0、Idle/0，服务/策略 bookend 匹配。本地普通/优化各 160 项通过。只是本次固定调度器活动任务范围的状态，不是连续空闲或暂停许可；没有服务修改或 USB/打印。下一步接维护代理和允许父流程，不重写已有发送核心。

**本轮：专用子进程入口、独立授权核验与真实后端已链接并在 Pi 实测。** [报告](analysis/reimplementation/print-usb/first-page-supervised/20261126-010028-b77203/REPORT.md)。50,080 字节 ARM 程序含真实 checked 核心、系统 libusb 与专用 gate 强定义；父侧在 READY 核对它和六个库的 1,961,984 字节实际代码页，然后零决定写入、EOF 拒绝、实际 wait2，没有传输或 native journal。同测试根换编号在 spawn 前拒绝。本地普通/优化各 92 项、Pi 17 项通过。新增固定 root 授权的校验代码但未签发或正向启用；受限签发、维护协调、正向父日志/结果与真实出纸仍缺。旧 CLI 守卫与通用允许表不变。

**2026-11-25 本轮新增：实际加载的代码页已在 Pi 核验。** [报告](analysis/reimplementation/print-usb/runtime-text/20261126-004527-20f098/REPORT.md)。新增只读运行时部件，对另外固定的文件摘要、ELF LOAD、实际映射和所持子进程内存做比对。正常测试程序和六个依赖库共 1,929,216 字节可执行页匹配；另一进程的私有代码改动在磁盘文件/maps 不变时被拒绝，两者实际 wait0。本地普通/优化各 75 项、Pi 30 项通过。仅独立无设备测试程序执行，没有项目真实后端、USB、服务修改或出纸；重定位数据、特殊内核页、持续身份、真实批准/维护及生产接线仍缺。以下保留各历史阶段记录。

**最新：native可观察操作/计数与部分收据评估完成。** [报告](analysis/reimplementation/print-usb/native-receipts/20261114-193541-601714/REPORT.md)。核对调用配对、块偏移/计数、历史资源/清理义务，分开END候选、函数返回帧、最终确认、日志close与调用者报告的进程退出。35专项/隔离35及旧32/36/36/37/39/1147回归通过；6组已取回Pi fake证据只读分析，另保留9组合成trace。无Pi/ARM执行、新C/USB动作；不是完整native语义/运行或纸面证明，不授予重试，也不替代固定fake成功核对器或Linux启动门槛。

**此前：合作根内一次性fake数据准备完成。** [报告](analysis/reimplementation/print-usb/sealed-preparation/20261114-182554-332616/REPORT.md)。先排他写入并同步永久`parent.once`意向，再调用既有0400快照；成功或失败都不释放同根，换编号/快照名仍拒绝。新32项专项/隔离32项，双Python进程竞争只一方进入准备，旧36/36/37/39/1147及隔离34回归通过，6组样例保留。仅Mac验证，无Pi/ARM执行或新C/USB动作；意向不是结果日志，不是可信固定根、全局设备锁、真实授权或Linux启动器。

**此前：私有fake数据快照落盘与只读绑定完成。** [报告](analysis/reimplementation/print-usb/image-snapshot/20261114-175237-851528/REPORT.md)。独占创建新目录/文件，有界写入、设为0400、观察文件/目录同步及关闭写端返回，再交给既有绑定器核验；失败保留现场，不覆盖、删除或重试。新36项专项/隔离36项，旧绑定36、ELF37、包39及1147/隔离34回归通过。首轮APFS目录链接数误判及测试方法重名已保留并修正，6组成功/未知样例保留。本轮无Pi/ARM执行、新C构建或USB；快照不可执行，不是Linux启动器、真实授权或断电持久性证明。

**此前：只读fake映像文件绑定部件完成。** [报告](analysis/reimplementation/print-usb/image-binding/20261114-171703-372326/REPORT.md)。在借入私有目录fd下核对具名子目录与固定非可执行数据文件，保留只读fd、复核名称/身份/字节，失败永久停止；取得结果丢失不猜fd，关闭不确定不重试，其他已知清理仍尝试。新36项专项/隔离优化36项、旧ELF37/隔离37、包39及1147/隔离34回归通过。仅Mac验证，无Pi/ARM执行或新C构建；不提供执行/fd转移、可信固定根、全局锁或运行身份认证，生产/C/D仍关闭。

**此前：Linux ELF加载信息离线核验层完成。** [报告](analysis/reimplementation/print-usb/linux-image/20261114-074322-736491/REPORT.md)。仅从已取回ARM数据解析有界加载信息，以5个精确历史fake摘要分类；生产数据不获得fake资格，所有结果均不授予执行。37项专项/隔离优化模式37项、包边界39项和既有1147/隔离34回归通过；首次证据封存误纳入正在写入stdout的记录已保留，修正后退出再核验全部摘要通过。没有Pi联系、ARM执行或新C编译，不是Linux启动器/依赖闭包/运行身份认证，生产与C/D仍关闭。

**此前：单独获准的v2 Pi构建/fake验证通过。** [报告](analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/REPORT.md)。当前SHA/checked核心、持久journal及受阻断CLI已在Linux ARMv6/32位、GCC12.2保持`-Werror`编译；170个审计场景、309个journal/plan例及6组故障样例通过。5个fake审核后调用17次，runner共56条命令，约178秒。真实libusb链接程序只编译/静态检查，连`--help`也未执行。服务状态/PID与依赖摘要前后一致、队列检查时为空，无服务修改、打印或用户文档操作。300项证据取回并核验；本地长文件名PAX拒绝与离线修正记录保留，没有重跑Pi。本轮没有Pi整套Python/sanitizer或Mac父控制器验证；生产启动/授权/维护窗口及C/D仍未完成。

**此前：v2 build-only/fake包准备完成，等待新的Pi授权。** [报告](analysis/reimplementation/print-usb/pi-v2-prep/20261114-033058-416422/REPORT.md)。17项允许清单加manifest的93,593字节包，包含当前SHA/审计/journal/受阻断CLI；无二进制、Mac专用父控制器或用户文档。39项包边界测试通过；包内源码新编译5个Mac普通fake，170个审计场景、309个journal/plan例及6组故障样例通过；全套1147项、34项隔离回归通过。旧v1工具与既有native源码不改，无新sanitizer构建。没有联系/上传Pi、编译或运行真实后端、改服务或打印；新版Linux/ARMv6仍未验证。下一步仅申请[一次新版B构建/fake](analysis/reimplementation/print-usb/pi-v2-prep/20261114-033058-416422/PERMISSION-REQUEST.md)，不包含C/D。

**此前：仅fake父控制器已有启动前封存与未知结果冻结。** [报告](analysis/reimplementation/print-usb/parent-rehearsal/20261114-025433-299540/REPORT.md)。在子进程启动前同步固定根内的单次标记与启动意图，核验并执行私有fake程序快照；记录坏仍等待已知子进程，构造/wait/close/stdout收据丢失保持unknown。不同计划ID及两个父进程不能绕过同根封存，即使fake正常完成也不自动解锁。**1147项全套、34项聚焦及34项隔离测试通过**；隔离测试复用已审计ASan+UBSan fake C，无新C编译。只允许四个固定fake摘要，不是生产授权、运行映像认证或系统级独占；未联系Pi、USB、服务或用户文档，生产阻断未变。

**此前：原生持久sink与专用CLI已接通测试路径。** [报告](analysis/reimplementation/print-usb/native-journal/20261114-011735-748736/REPORT.md)。规范计划绑定manifest/job实际字节、目标、预算和注册目录dev/inode；C在排他占位并fsync后才进入后端，每个调用边界写入记录链。覆盖80个fsync、40个write故障边界、跨进程重复、换目录拒绝和stdout丢失；**1113项全套、29项隔离/新C sanitizer组合通过**，C文件API/计划309例分别通过普通/ASan+UBSan。新入口仍拒绝`production_policy_not_enabled`：真实授权、构建/runtime绑定及服务策略未完成，不能直接启用硬件。本轮无Pi、真实USB、服务或用户文档操作。

**此前：原生核心增加 `pu_send_checked()`。** [报告](analysis/reimplementation/print-usb/native-audit/20261113-204103-336848/REPORT.md)。对实际bulk缓冲区做C SHA256核验，在原生调用前后同步调用审计sink；日志失败停止新工作但不跳过cleanup。170个新C场景分别通过普通/ASan+UBSan，64个旧场景也通过checked路径；1084项Python回归、8项隔离通过。测试文件sink覆盖完整记录与回执checkpoint丢失。**生产sink/manifest授权与CLI接线尚未完成，Linux生产旧无审计入口已主动拒绝为 `audit_required`**。C源码已变，旧Pi构建结果不冒充新版验证；本轮无Pi/真实USB/服务/用户文档操作。

**此前：PRINT字节核验与持久记录已有离线实现。** [报告](analysis/reimplementation/print-usb/transaction-core/20261113-193357-675256/REPORT.md)。新增 `driver_reimplementation/print_transaction.py`：绑定外部manifest/job摘要与实际不可变缓冲区；私有排他占位、调用前后fsync日志、故障永久停止和保守读回。48项新增隔离测试、全套1076项通过；56,455字节合成作业留下完整/缺失回执两份纯内存模型样例。447项旧材料摘要未变，无新C构建或sanitizer。**尚未接入原生CLI/pu_send，不能计为生产保护生效**；无Pi、USB、服务或用户文档操作。

**此前：完成对应6.12.109发行源码的USBFS生命周期静态审查。** [报告](analysis/reimplementation/print-usb/kernel-review/20261113-184811/REPORT.md)：核对源码归档摘要、29个补丁的覆盖，16个选定文件与包changelog指定commit一致；排除版本错误的日期标签。正常内核alt0释放跳过SET_INTERFACE且不重置toggle，但仍清理端点请求；open/close涉及整机运行时PM，不能保证无设备副作用或硬截止。未SSH、未运行USB、未改服务/后端。生产manifest/持久日志与维护窗口要求已写成[待实现契约](analysis/reimplementation/print-usb/PRODUCTION-GATES.md)，不是已上线保护或C/D授权。

**此前：第二次单独获准的B构建/fake子阶段通过。** [报告](analysis/reimplementation/print-usb/pi-build/20261113-053622-014930/REPORT.md)。修订包77,892字节已在另一个全新Pi私有目录构建；GCC12.2保留`-Werror`，64个fake C场景、56,455字节内存比较和3项fake CLI检查在ARMv6/32位实际通过。真实后端也已编译/链接系统libusb并通过ELF/符号审核，但从未执行，连`--help`也未运行。只执行了fake程序，现有CUPS/AirSane状态一致，无USB、安装、打印或服务修改。上次32位类型比较失败及Mac修复回归记录均保留；本轮未在Pi运行完整Python套件或sanitizer。**该次只完成构建/fake子阶段**；后续内核源码审查见上，生产日志、服务协调及C/D实机门槛仍未完成/授权。未使用证件或银行卡数据，既有HPLIP复印不计为独立核心验收。

**此前A阶段已授权只读预检（Pi时间2026-11-11）**：[报告](analysis/reimplementation/print-usb/preflight/20261110-162850-001437/REPORT.md)。确认Pi仍为ARMv6/32位，当前kernel为6.12.109+rpt-rpi-v6，GCC12.2、libusb1.0.26及开发依赖已存在；头文件与本地参考完全一致，所需20个函数均在库符号表中。缓存PRINT接口0/OUT01配置吻合，CUPS队列当时空闲、无待处理任务。没有打开USB、执行真实libusb、上传部署、编译或改服务；进程fd可见性不完整，不能证明独占，扫描作业状态未知。该A许可本身不包含上传/构建或USB/打印；之后两次单独获准的B构建，首次失败、修复后构建/fake通过，见上文；真实USB/打印仍未授权。

此前最新代码增量[Linux PRINT原生输出阶段](analysis/reimplementation/print-usb/REPORT.md)：新增真实libusb API绑定的C后端和独立进程入口，核对设备位置/序列号/接口后只向PRINT OUT01提交；不误用SCAN OUT05，不detach、补发短尾、重试或主动reset/clear-halt。**1028项Python测试（1016+12）通过**，新64个C场景分别通过普通/ASan+UBSan；已有56,455字节作业在fake bulk中逐字节核验。所有测试仅链接fake符号，未链接/运行真实libusb、未联系Pi或访问设备。

这不是可直接部署的完成声明：同步timeout不是硬截止，claim不是全机独占，对应版本release/close源码已审查，但运行时状态/设备影响没有实测；原生持久日志已有fake集成，真实授权/构建/runtime及服务策略未完成，生产启动关闭。旧版和当前v2原生摘要、持久sink及受阻断CLI均已有Linux/ARMv6构建及fake运行记录；Mac专用父控制器仍未移植部署，真实USB运行与出纸仍未验证。后续按[打印实机计划](analysis/reimplementation/print-usb/PRINT-VALIDATION-PLAN.md)另行授权，不能把`--execute`标志当成操作许可。当前包含native收据、根内一次性准备、私有快照、只读绑定、ELF离线专项、v2包边界及既有全套的本机回归入口：`.venv/bin/python -B tools/validate_print_native_receipts.py`（旧阶段工具保留历史源码pin/固定计数，不作为当前全套入口）。

此前[PGM文件输入与离线导出阶段](analysis/reimplementation/print-input/REPORT.md)：严格P5/maxval=255文件→Gray8渲染→三种JBIG→完整多页PJL/ZJS已接通。新增命令行`python -m driver_reimplementation.print_export --help`，只写新建私有目录，保留原PGM、渲染PBM、完整作业和哈希清单，不提交打印。**全套1016项测试（978+38）通过**；38项隔离通过，其中37项无原生依赖。公开样图的显式Gray8测试副本、4961×7016既有合成文件均经过CLI、C渲染模型、参考完整作业和二值回解核验。验证入口为`.venv/bin/python tools/validate_print_input.py`。

此前[ATMOVE阶段](analysis/reimplementation/print-atmove/REPORT.md)已实现MX=16即时自适应模板移动并接入渲染/作业，978项通过；不再把ATMOVE笼统列为缺失，但Windows启发式/延迟策略仍未等价验证。参考JBIG-KIT的已知越界修正和原失败证据均保留。PGM输入阶段复用哈希核验的原生产物、没有新sanitizer构建；最新PRINT原生阶段已另作新C的ASan+UBSan验证。Gray8量化有损，不是原厂FED；Linux真实库/内核运行、生产输出与独立Pi实机打印和Windows兼容仍未完成。完整目标与许可边界见[GOAL.md](GOAL.md)。

已有支持逻辑、扫描字节/像素行、事务、传输桥接、完成确认及Python→ctypes→自有C内存后端。此前USB契约阶段进一步核对libusb 1.0.26源码，新增C异步完成屏障和包安全IN暂存层，处理512字节包与32字节协议头的差异、取消后完成以及提前缓冲ACK。新C核心现已通过固定宽度ABI、保留注册表和ctypes接到Python包接收层，并通过精确CallTicket接入既有BoundedChannel/ScanBridge，跑通合成单页及失败收尾；原生回调/缓冲区真实执行，USB函数仍全部为测试替身。该扫描路径仍没有真实USB后端、新设备操作或Pi服务接管。已把选择性读取、私有文件checkpoint和显式flush接成注入式协调层。匿名映射生命周期实验之后，进程阶段已把独立进程的合成provider接回读取协调层：父进程不持有源映射，只接收有界副本。仍没有Linux设备provider、安全生产launcher或实机捕获。

- 新代码与运行说明：[driver_reimplementation/](driver_reimplementation/README.md)
- 第一批支持逻辑：[FIRST-CORES-20261104.md](analysis/reimplementation/FIRST-CORES-20261104.md)
- 扫描字节层：[设置/分帧报告](analysis/reimplementation/scan-core-20261104/REPORT.md)
- 像素行核心：[灰度/彩色行重组报告](analysis/reimplementation/scan-rows/REPORT.md)
- 事务核心：[扫描会话与资源确认报告](analysis/reimplementation/scan-session/REPORT.md)，该阶段新增76项合成测试。
- 抽象传输：[短读写、在途I/O与本地租约报告](analysis/reimplementation/scan-transport/REPORT.md)，该阶段新增73项合成测试。
- 同步桥接：[发送前校验、期限与失败传播报告](analysis/reimplementation/scan-bridge/REPORT.md)，该阶段新增67项合成测试。
- 主机完成确认：[在途传输与受限收尾报告](analysis/reimplementation/scan-completion/REPORT.md)，该阶段新增57项合成测试。
- 原生所有权：[C资源树、线程及缓冲区生命周期报告](analysis/reimplementation/native-owner/REPORT.md)，该阶段22个原生场景。
- 跨语言阶段：[Python桥接→ctypes→C内存后端](analysis/reimplementation/native-adapter/REPORT.md)，新增39项Python集成测试及15个C ABI场景，无设备I/O。
- USB契约阶段：[C异步屏障、包边界及ACK归属](analysis/reimplementation/usb-contract/REPORT.md)，新增29项Python测试和20个C场景；[受控捕获草案](analysis/reimplementation/usb-contract/CAPTURE-PLAN.md)尚未执行/授权。
- 异步接线阶段：[固定宽度ABI→ctypes→包接收层](analysis/reimplementation/usb-sim-adapter/REPORT.md)，该阶段新增37项Python集成测试、10个C ABI场景，含真实SIGINT与中断后收尾。
- 异步桥接阶段：[异步模拟器→票据→通道/扫描桥接](analysis/reimplementation/usb-bridge/REPORT.md)，新增47项测试，覆盖单页行数据、SET分段写、两种取消、迟到ACK和中断清理。
- 离线记录核心阶段：[usbmon选择性记录与URB配对](analysis/reimplementation/usbmon-offline/REPORT.md)，新增56项测试，先选目标再访问负载；保留截断/丢失/身份变化证据。发现Linux v6.1提交错误丢失计数盲点，零dropped不等于捕获完整。该阶段仅处理内存记录，真实读取/监测仍未实现。
- 私有证据阶段：[文件落盘、批次边界与身份观察门](analysis/reimplementation/capture-io/REPORT.md)，新增57项测试。真实创建0700目录/0600文件，处理短写、磁盘满、同步失败、中断和子进程退出；只保存目标负载，失败不确认批次。没有真正Linux ioctl/mmap/netlink接收器。
- 全范围功能验收：[REIMPLEMENTATION-MATRIX.md](analysis/full-driver/REIMPLEMENTATION-MATRIX.md)
- 读取协调阶段：[MFETCH选择性读取、checkpoint与显式flush](analysis/reimplementation/usbmon-reader/REPORT.md)，新增44项；不再要求先复制整bus的ring，非目标负载不复制或落盘。修补旧writer的checkpoint目录同步，旧源码及哈希转移保留。没有真正Linux provider或mmap生命周期证明。
- 映射所有权阶段：[真实匿名映射、独立worker和借用/退出屏障](analysis/reimplementation/mapped-owner/REPORT.md)。24个原生场景通过，8个Python集成方法组织这些场景；真实fork/mprotect/本机socketpair/waitpid，不访问设备或LAN。确认、退出请求、匹配PID退出回执和借用归还分开；自有worker退出不证明内核usbmon或USB请求结束。
- 进程接线阶段：[独立worker→读取协调→私有文件](analysis/reimplementation/process-provider/REPORT.md)，31项新增测试，真实exec/管道/worker内匿名mmap，不接触设备。Linux源码核对确认VMA持有文件引用、最后fput可延迟；子进程退出不升级为内核reader或USB完成证明。超时保留进程/请求，迟到回复只作诊断，不恢复失败流。
- 此前[进程中断窗口修正](analysis/reimplementation/process-boundary/REPORT.md)：`.venv/bin/python tools/validate_process_boundary.py`，**全套867项（859+8）通过**，39项进程测试隔离通过。修复未知消耗性读取后继续读取、close标记中断误报关闭、readiness返回后超过期限仍发起I/O三类缺口；原版5个断言失败保留。仅代理有显式源码修订，旧worker/读取器/日志/C未改；没有新增设备访问或生产launcher。
- 上一进程接线阶段：**859项Python测试（828+31）通过**，31项隔离运行也通过。旧111份源码全部未改，62份原始证据/16份历史JSON未改；首轮1个计数失败及旧版预期失败保留。原请求和测试控制字节独立计数。本轮只重跑已核对的原生产物，无新native/sanitizer构建。
- 上一映射所有权阶段：**828项Python测试通过**。普通原生24场景、新ASan+UBSan 23场景通过（故意只读页写入故障只在普通构建验证）；没有新TSan或跨进程竞争证明。106份旧源码全部未变，62原始证据/15历史JSON未改，3个旧版断言失败保留。仍非实际Linux provider，禁止直接在任意CPython进程里通过ctypes fork。
- 上一读取协调阶段：**820项Python测试通过**；44项隔离通过，新C探针验证显式generic ioctl和固定宽度布局模型，不是ARM32运行证明。原99份源码中98份未变、1份明确修订；62份原始证据、14份历史JSON未改。旧C三种产物及故障控制重跑，无新sanitizer构建。首41项通过，新增3个反例失败后修复并保留旧版预期失败。真实provider/现场身份与起止窗口仍未完成。
- 上一私有证据阶段：**776项Python测试通过**。57项隔离运行也通过；62份原始证据、92份既有源码/工具/基线和13份历史验证JSON未改。本轮首47项中的4个失败、修复快照及旧版4项预期失败均保留。无新原生/sanitizer构建；旧C场景与正向控制使用哈希核对的既有产物重跑。文件哈希/fsync返回不是捕获完整性或断电耐久证明，capture_complete始终false。
- 上一阶段验证：719项Python测试通过。新C布局探针在Mac64位通过；原10/20/15/22个C场景使用哈希核对后的普通/ASan+UBSan/TSan产物重跑通过，本轮没有新sanitizer构建，也未覆盖Python解析器、整个CPython/FFI或实际内核。62份原始证据、此前86份源码/工具/基线及12份历史验证JSON未变，既有5条修订链核验；新阶段首轮52项中的4个失败和对应旧快照失败均保留。库有意持有进程生命周期引用，不声称全进程内存归零。
- 打印已有显式Gray8阈值/Bayer4与几何处理、含MX=16即时ATMOVE的三种受限JBIG、限定完整多页PJL/ZJS及严格PGM文件/本地导出入口。PRINT原生源码现已接真实libusb API但仅替身验证；下一优先项是Linux/ARMv6与实际内核核验、持久结果日志及服务协调，再另行授权独立打印；最终设备配置/原厂渲染、纸张/边距/份数及更多文档输入仍待补齐。此前print-wire的不透明测试体仍不是有效图像；当前完整离线字节作业也不是设备接受或提交授权。扫描/传输线仍缺Linux真正读取/provider、共享ring持有与flush结果、现场身份监测及起止窗口；本机私有写盘和不可变ring模拟不能代替这些。真实事件/context及父资源生命周期也未完成。claim/close异常事实仍未回传通道恢复API，bind入口前中断也不能凭外来票据解除隔离。不能把worker join当成异步USB完成，也不能把macOS libusb取消当成纯本地动作。硬件预检、服务暂停及参考扫描分别需要明确授权。当前没有照搬原厂reset/defaults/重试，不能直接部署替换插件。独立打印/扫描驱动、TWAIN/WIA、SDK算法、UI/安装等仍未完成；现有实机路径仍依赖HPLIP/HP插件。当前无需用户操作；需要实机捕获或扫描时，会先说明影响和恢复方案并请求确认。

## 全包反编译与材料范围

用户要求分析并复刻整个Windows驱动包的内容，不只满足Linux基本打印/扫描。已建立全包静态分析流程：285 个 PE 文件归并为 71 个代码组，x86/x64、打印、扫描、UI、USB/EWS、安装、家族共享和第三方组件均在范围内。第一轮批量导出已完成；2026-11-04补齐原3个失败后，原识别范围内80,224个函数有C伪代码。2026-11-04另补出首轮未识别的扫描线程入口0x10001000，不改写历史统计；这也说明零失败不等于代码已全部识别，更不代表独立实现完成。当前材料仍限于已取得的2012 CAB。

- 第一轮批处理完成报告：[RESULTS.md](analysis/full-driver/RESULTS.md)
- 三个失败函数的定向恢复：[REPORT.md](analysis/full-driver/recovery-20261104/REPORT.md)，原始证据保留，最终重复导出一致。
- 功能地图和使用说明：[FUNCTION-MAP.md](analysis/full-driver/FUNCTION-MAP.md)
- 模块清单：[MODULES.md](analysis/full-driver/MODULES.md)
- 首轮批处理进度记录：[PROGRESS.md](analysis/full-driver/PROGRESS.md)
- 首轮机器可读统计（保留原记录）：`analysis/full-driver/progress.json`
- 自动反编译结果：`analysis/full-driver/decompiled/`

本轮全包分析完全本地进行，不操作打印机；自动伪代码不等于原始源码或可用 Linux 驱动。

## 后续人工分析与独立解析器

- [状态、页数与耗材协议复核](analysis/focused/STATUS-PROTOCOL.md)：追踪到真实调用链、响应分隔及未知耗材百分比的处理。
- [扫描协议与 HPLIP 对照](analysis/focused/SCAN-PROTOCOL.md)：32 字节大端消息头、作业和图像块，修正 WIA2 的 htonl/ntohl 导入原型；确认已有 Marvell2 SANE 路径。
- `device_protocol.py`：独立离线解析器，只解析普通文件，没有设备通信、设置写入或扫描操作。
- 回归测试：`.venv/bin/python -m unittest -v test_protocol.py test_device_protocol.py test_usb_http.py test_scan_png.py`，共 50 项。
- 静态分析阶段没有操作设备；用户同意后，2026-11-03 的状态/页数实机只读查询成功：ONLINE=TRUE、状态码10407、累计5739页。见 [实机验证报告](analysis/focused/STATUS-HARDWARE-20261103.md)。
- `query_printer.py --group status` 默认只预览，额外加 `--execute` 才实机查询；原有 power 组仍为默认。
- USB EWS 耗材 XML 也已实机验证：HTTP 200，黑色耗材状态ok、估计余量60%、型号字段CC388A、品牌分类clone。见 [耗材查询报告](analysis/focused/CONSUMABLES-HARDWARE-20261103.md)。
- `query_consumables.py` 默认只预览，只允许一个固定耗材GET；`--execute` 才实机查询。
- 首次150dpi灰度平板扫描已于2026-11-03成功采集，耗时约22秒。原始PNG含多余压缩尾数据，已保留原文件并生成像素不变的严格校验副本。见 [扫描实机报告](analysis/focused/SCAN-HARDWARE-20261103.md)；用户已确认画面“清晰且完整”。
- 图像仅保存在Mac与Pi的私有scans目录；已用本机Preview打开，没有上传图像到外部服务。
- 2026-11-04已部署AirSane局域网扫描共享；随后用户在Mac「图像捕捉」中成功扫描并生成Scan.jpeg，截图显示使用US Letter，具体分辨率/颜色模式未核实。见 [AirScan部署报告](analysis/focused/AIRSCAN-SETUP-20261104.md)。
- 彩色/其他分辨率、并发打印扫描、电源设置写入仍未验证。没有设备保活轮询；saned.socket保持disabled/inactive，新增airsaned.service在eth0的8090端口提供LAN受限共享。

## 范围与当前结论

2026-11-02 第一阶段：在 macOS 本机只下载、解包、提取资源和反汇编，未运行任何 Windows EXE/DLL，也未向打印机发送指令。

第二阶段（用户同意只读验证后）：20:23 CST 在树莓派上通过现有 HPLIP 的 hpmudext 成功发送两个 INQUIRE 查询，读回休眠=15、自动关机=0。未发送 SET/DEFAULT/RESET、未提交打印任务、未更改打印机设置或固件。见下方实机结果。

已经从 Windows 驱动的界面定义和实际构造命令的代码中，追到两项电源设置：

| 界面功能 | Windows PrinterDriverData 值 | PJL 变量 | 单位/特殊值 |
|---|---|---|---|
| Sleep after | AutoOff（由 AutoOffCheck 控制是否使用该值） | POWERSAVETIME | 分钟；ErP 界面提供 1/5/15/30/60 |
| Auto Off after | PowerDown | INACTIVEOFFTIME | 分钟；0=Never，240=4小时 |

这不是仅凭字符串名称猜测：界面资源、注册表映射、反汇编中的参数读取/格式化、返回值解析四处证据相互对应。

**已上机验证查询：USB PRINT 通道、UEL 封装和 INQUIRE 返回格式均在 20140317 固件上成功。尚未验证 Linux 设置写入、是否需随打印作业发送、掉电保存行为或长期闲置后的表现。** 找到 `SET` 不等于证明 `DEFAULT` 或永久保存；不得自行替换指令。没有进行完整 C/C++ 源代码还原，采用的是资源提取与反汇编分析。

## 下载来源与版本限制

HP 支持页返回 HTTP 403，若干旧直链 404，未取得 2018 年完整安装程序。搜索索引中出现完整安装包名 `HP_M1130_M1210_MFP_Full_Solution-v20180815-10158769_1.exe`，但没有把未取得的包当成已分析对象。

实际分析对象是 Microsoft Update Catalog 分发、明确支持该型号的 Windows 驱动 CAB，不是第三方驱动助手，也不是完整 HP 安装套件。它已经包含 EcoSMART 界面和语言监视器。

- Catalog: https://www.catalog.update.microsoft.com/Search.aspx?q=HP%20LaserJet%20M1136
- Entry ID: `65a29c51-cb7f-4fc7-86f5-d618770875d3`
- Title: `Marvell - Printers - HP LaserJet Professional M1136 MFP`
- Catalog date: 2012-09-28.
- INF DriverVer: `09/29/2012,1.0.1.58769`; provider Marvell.
- INF `HPM1210.INF` lines 25/44/63 list `HP LaserJet Professional M1136 MFP` and USBPRINT ID `Hewlett-PackardHP_LaC38E`.
- Source: https://catalog.s.download.windowsupdate.com/msdownload/update/driver/drvs/2013/01/20515717_4f94ae4176d8162bca8eaaf8d3ce1ee798e9fe56.cab
- CAB SHA-1: `4f94ae4176d8162bca8eaaf8d3ce1ee798e9fe56` (matches Catalog's published digest).
- CAB SHA-256: `0325e9062d7336a0b1ab681480226909e860686a66663e090a4c567cf933cdb5`.
- CAT files are present. Full Windows catalog-signature chain validation was NOT performed; the integrity check above is not a substitute for that claim.
- Native-driver version on the user's Windows PC remains unknown. Do not assume byte-for-byte correspondence with this older package.

## 关键证据

### 1. UI 值和默认值

UTF-16LE 原文件：`extracted/catalog/English/PrntDriver/HPM1210SU.ent`。
UTF-8 分析副本：`analysis/HPM1210SU.ent.txt`，275–305 行。

- `SleepDelay_List` defines 1, 5, 15, 30, 60 minutes.
- `PowerDown_List` defines Never=0, 30min=30, 1h=60, 2h=120, 4h=240, 8h=480, 24h=1440.
- The resources explicitly call this `EcoSMART Console` for `T3in1 ErP`.

`HPM1210SU.DLL` resource `XML/MONO_CONFIGURE_TAB.XML/1033`, extracted under `analysis/resources/drv32/HPM1210SU.DLL/`:

- Lines 24–26: restore AutoOff, AutoOffCheck, PowerDown from corresponding registry stores.
- Lines 45–55: applying changed properties writes these stores and sets RecentChange=true.
- Lines 1619–1627: sleep combo is bound to AutoOff.
- Lines 1777–1785: shutdown combo is bound to PowerDown.
- Lines 1921–1926: stores live under PrinterDriverData; PowerDown UI fallback default is 240.

### 2. Actual command construction

Module: `extracted/drv32/HPM1210LM.dll`.
Description: HP Printer Language Monitor, version 2012.0929.1.58769, PE32 ImageBase `0x10000000`.
SHA-256: `f6ada9fbe1a9b09c833dbc9e8fc26eaf5e468fca8c999126fc1c6581d694983f`.

Evidence in `analysis/HPM1210LM-disassembly.txt`:

- Function at VA `0x1000abd0` reads printer data through helper `0x10004570`.
- That helper ultimately calls imported `GetPrinterDataA` (`0x1000b5b8` -> IAT `0x1001d1ec`); it is not an arbitrary local string lookup.
- AutoOffCheck is read at `0x1000ac6f`; nonzero selects AutoOff at `0x1000ac94`.
- Tsunami41 flag is read at `0x1000acb3`. When zero, PowerDown is read at `0x1000acd8`.
- `0x1000ad23` references string VA `0x1001d514`: `@PJL SET POWERSAVETIME=%d\n`.
- `0x1000ad3e` references string VA `0x1001d4f4`: `@PJL SET INACTIVEOFFTIME=%d\n` (only for Tsunami41==0).
- Values are formatted directly as decimal; no hours-to-seconds transformation is present in this path.
- The settings function is at vtable slot +0x24; caller `0x1000b375–0x1000b389` invokes it only when RecentChange==1, then uses the send helper `0x10007590`.
- Read-response parser at `0x1000ad60` recognizes corresponding INQUIRE replies and stores parsed decimal values back as AutoOff/PowerDown, unless RecentChange indicates pending UI changes.

The sibling x64 DLL contains the same named command templates, supporting that these are ordinary driver features rather than isolated dead strings. The detailed call/argument trace above was done on x86 only.

### 3. Queries and framing clues

String at VA `0x1001d450` includes these read commands (among PAGECOUNT/SERVICEID/LANG):

```
@PJL INQUIRE POWERSAVETIME
@PJL INQUIRE INACTIVEOFFTIME
```

Response parse templates exist at VA `0x1001d618` and `0x1001d5f4` respectively. A UEL delimiter (`ESC%-12345X`) exists at `0x1001d444` and is referenced during language-monitor initialization. The send helper has additional framing paths. **This is not yet sufficient to assert a minimal standalone USB packet.**

## 独立的离线原型

`m1136_power_protocol.py` implements only:
- validated generation of unframed PJL command bodies;
- parsing synthetic query replies;
- escaped preview output.

It intentionally has no USB/network/spooler access, no device discovery, no subprocess calls, and no send function. It does not load vendor DLLs. Example:

```
.venv/bin/python m1136_power_protocol.py query-preview
.venv/bin/python m1136_power_protocol.py set-preview --sleep-minutes 15 --auto-off never
.venv/bin/python -m unittest -v test_protocol.py
```

Ten unit tests cover value mapping, invalid values, synthetic responses, actual captured reply regression, query command allowlisting, and not mistaking echoed commands for confirmation. Unit-test execution itself does not access hardware.

## 实机只读查询结果（2026-11-02 20:23 CST）

- `query_printer.py` 默认 dry-run，显式 `--execute` 才使用 Pi 上的系统 hpmudext。
- 固定校验 M1136 的设备 URI 和 IEEE1284 identity，固件报告 `20140317`。
- 检查 CUPS 无未完成任务且队列 idle/enabled；临时暂停队列以避免 USB 争用，finally 恢复。
- 沿用 HPLIP `base/status.py:StatusType8` 的 UEL 封装：`ESC%-12345X` + 单条 `@PJL INQUIRE ...\r\n` + `ESC%-12345X`。
- 原始回复：`b'@PJL INQUIRE POWERSAVETIME\r\n15\r\n\x0c'`，耗时 0.026 秒。
- 原始回复：`b'@PJL INQUIRE INACTIVEOFFTIME\r\n0\r\n\x0c'`，耗时 0.049 秒。
- 所有 open/write(INQUIRE)/read/close 返回码为 0；整个诊断约 0.76 秒，队列恢复 idle/enabled。
- 完整记录：`analysis/power-query-20261102.json`。
- 这是当前设备设置的真实读回，不是 Windows 注册表或 CUPS 选项推测。仍不能仅据此声称掉电保存或 5 小时后的唤醒已验证。
- 只读查询也可能让设备退出休眠或影响空闲计时，若测试长时间闲置，不应频繁轮询。

## 电源课题的后续验证（与全驱动复刻分别跟踪）

1. 当前 15/0 已满足日常电源设置目标，无需为了验证而立即写入新值。
2. 等待超过五小时，在没有保活轮询的情况下观察 USB 在线及打印唤醒情况。
3. Only with explicit user approval, add a write path, perform a reversible setting change, read back, then restore. Test power-cycle persistence separately.
4. USB capture remains useful for investigating write/persistence semantics, but is no longer necessary to prove that the read queries work.

Original binaries/resources are retained locally for analysis. They should not be redistributed as part of any independently implemented tool.
