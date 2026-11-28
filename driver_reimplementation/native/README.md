# 原生核心与平台适配

最新[status_ews_win32默认通道](../../analysis/reimplementation/status-ews-channel/REPORT.md)通过GetPrinterW/SetupAPI/ConfigMgr定位单一USB EWS接口，拥有双互斥量、同步设备句柄及超时快照/恢复，已接状态服务默认回调和关闭路径。未知完成/释放保留原状态与报文缓冲。**内核实现、原库ABI、网络/SCSI及Windows实测仍缺，尚非完整驱动。**

最新[status_ews及Linux所有者/控制器接线](../../analysis/reimplementation/status-ews/REPORT.md)可生成原模板一致的GET/取消POST、按显式HTTP收帧并解析耗材序列号；`nsc_win32_ews`绑定借用的同步通道，查询值经控制器写回历史，失败锁存不重放。`serial_query`临时C回调新增id输出，需要重编调用者。**默认Windows通道/自动发现、原EWS库/内核ABI和实机验收仍缺。**

最新[status_controller、系统设置/历史和status_gui](../../analysis/reimplementation/status-controller/REPORT.md)新增UI线程串行控制器、280字节v4历史编解码/持久化、AlertMask/Status服务、窗口回调与独立应用入口。状态按原范围/特例分派，同类型不重复开窗；EndDoc只关自动弹窗。WM_NCDESTROY确认窗口释放，未知销毁隔离原view，不能卸载回调代码。Windows MSG按28/48字节及字段偏移核对；设置写入请求ADMINISTER权限，不自动提权。**默认EWS序列号/取消hook、原图文/本地化/全部按钮、启动器和Windows实测仍缺。**

最新[status_runtime及Win32接收所有者](../../analysis/reimplementation/status-runtime/REPORT.md)新增参数表和消息克隆、接收线程/ready事件与租约队列。Options借用输入属性文本，Open后运行所需管道名已复制；Take返回独立不可变消息，必须Release成功。预算包含排队及已借出消息，Close要求队列和租约均清空、线程及原I/O确认完成；未知观察可再次观察同一对象，清理失败不自动重放。原始空格切分模式保留end-index-as-count异常，修正模式是显式差异。**没有GUI/控制器/原C++ ABI或启动器，Windows执行仍为0。**

最新[status_message及Win32客户端](../../analysis/reimplementation/status-message/REPORT.md)新增两个独立C模块及11项临时C入口。Next/Request可并发，回调只借用当前消息；异步界面须先复制。Stop仅协作信号，Close须由调用方与新调用串行，并先确认所有待完成I/O；未知完成保留原对象，可用Settle观察，不能重发。**原C++总线/CLI、GUI、启动器及Windows实测尚缺，不能作为完整状态服务器替换。**

最新[language_monitor_shared及工厂HTTP路径](../../analysis/reimplementation/language-monitor-shared/REPORT.md)拥有映射/对端进程/五事件/读线程，按DWORD请求块投递读写；内部stream新增confirmed_shared，需整组重建。queue_stop与wake现与队列ResetEvent共用临界区。**对端应用/状态服务器、Windows运行和完整目标继续开放。**

最新[PJLPass/AppRequest工厂路径](../../analysis/reimplementation/language-monitor-requests/REPORT.md)接受原大小写敏感前缀及其后缀，选择class-3；DOC_INFO_2通道模式优先。请求/普通作业切换、失败StartDoc恢复与空作业已纳入验证。**HTTP共享缓冲、状态服务器、Windows运行及完整驱动仍开放。**

最新[计数策略](../../analysis/reimplementation/language-monitor-counting/REPORT.md)为系统配置新增COUNT_EACH=0与COUNT_ONCE=1，标准工厂使用后者。独立counter_consumed标记保证每个状态只消费一次已接纳计数，诊断次数回绕不影响所有权；重复完成保留控制调用而不重复触发零计数生命周期。COUNT_EACH保持原uint32行为。内部结构需一起复建；原监视器公开表和诊断ABI不变。Windows/物理测试及完整功能仍开放。

最新[工厂与标准作业组装](../../analysis/reimplementation/language-monitor-factory/REPORT.md)新增`language_monitor_factory.h/.c`，将原13槽基础表及14槽NT MONITOREX、Open/Start/Write/Read/End/Close/Data接到现有所有者。默认设置/GetJob/online/SetPort/SetPrinter、模块驻留、通知与端口关闭有实际实现；未确认清理保留引用。class-3双完成计数回绕保持可见，特殊请求先返回50，不能据原名导出称完整监视器或注册替换原DLL。

最新[本地IPC所有者](../../analysis/reimplementation/language-monitor-ipc/REPORT.md)新增`language_monitor_ipc.h/.c`，提供监听线程、ZLMS消息投递、重叠请求/缓冲保留与端口引用。IpcAttach须先于worker初始化，将notify及完成broadcast/job_signal接到管道，其他服务保留显式代理；先关闭worker/端口、释放绑定，再关闭broker。文档列出ACL、短写、消息原子组合和线程退出相较原版的差异。Windows实测、原工厂/StartDoc、状态服务器启动/请求、默认UI/监听hook与安装仍缺。

最新[缓存所有者](../../analysis/reimplementation/language-monitor-cache/REPORT.md)新增`language_monitor_cache*`，提供原三种格式、UTEnc/路径、Win32暂存/profile/替换/备份及读线程store_report默认接线。60新场景、1,458向量、独立OpenSSL、优化/sanitizer/ThreadSanitizer和Pi模型、四PE源码复建通过。CacheClose要求先确认WorkerClose并释放引用；未知文件清理/替换保留状态。原版不确定填充和不安全行为的差异显式记录；Windows运行、原工厂/StartDoc、其他默认效果与IPC/上层所有者仍缺，不能注册替换原DLL。

最新[原生线程/队列所有者](../../analysis/reimplementation/language-monitor-workers/REPORT.md)新增`language_monitor_workers.h/.c`与九个Worker临时API，拥有读线程、完成线程、三事件和锁；通过EndDoc发布钩子传控制，通过独立副本延迟完成，两个线程确认退出后才释放句柄/事件。44新场景+19复测经真实pthread模型优化/sanitizer/ThreadSanitizer和Pi验证，340旧场景及四PE源码复建通过。调用方须保持下层端口、线程安全效果与代码驻留；上层notify/release hook仍必需，原工厂/StartDoc、IPC/缓存及Windows运行尚缺，不能注册替换原DLL。

最新[回复与读循环核心](../../analysis/reimplementation/language-monitor-replies/REPORT.md)新增`language_monitor_reply.h/.c`及`language_monitor_reader.c`。状态由单一读线程所有者持有；ReplyBatch按一次ReadPort分FF完整帧并丢弃尾段，ReplyRun要求可取消/有限读取及实际线程/事件/队列代理。效果回调借用数据、负值阻止复用，pending_job只查已拥有的排队作业。79新场景、261旧场景和数值对照本机/Pi、四PE源码复建通过；实际Windows线程、IPC/缓存及原工厂尚缺，不能注册替换原DLL。

最新[系统服务层](../../analysis/reimplementation/language-monitor-system/REPORT.md)新增`language_monitor_system.h/.c`，提供GetJob/EnumJobs/注册表和完成计数、事件、SetJob/SetPrinter与通知帧的实际Win32调用。SystemPortInit借用事件/回调并拥有临界区；SystemConfigure仍要求读线程/队列代理，未提供虚假的默认所有者。89新场景、172既有场景和两组各1,600向量本机/Pi及四PE源码复建通过。原生读线程、IPC投递与Windows实测尚缺，不注册替换原DLL；端口绑定、销毁及StartDoc计数由上层串行管理。

最新[EndDoc/EOJ核心](../../analysis/reimplementation/language-monitor-end/REPORT.md)新增`language_monitor_end.h/.c`及供收尾使用的内部控制写入。EndConfigure要求完整注入生命周期服务表；Finish保留命名/延迟分支返回0且finished为1的原语义。70新场景、53流层与49基础回归、两组各1,600向量本机/Pi和源码复建通过。实际读线程/队列/通知服务仍需原生接线，不能据此注册替换原监视器；有活读线程、待完成队列或阻塞状态时保持相应所有者与代码驻留。

最新[语言监视器流层](../../analysis/reimplementation/language-monitor-stream/REPORT.md)新增`language_monitor_stream*`、`language_monitor_pjl.c`和Windows默认后端。先完成base Open/Start，再显式传入class/reader/named状态调用StreamBegin；StreamWrite首次发默认PJL，随后按4 KiB地址边界分块。53新场景、49基础回归及1,600组字节对照本机/Pi通过，四PE源码复建一致。原工厂/状态线程/IPC/上层EndDoc及Windows执行仍缺；阻塞后保留状态与模块，不得重放或用base End代替完整收尾。

最新[打印语言监视器基础层](../../analysis/reimplementation/language-monitor-base/REPORT.md)新增`language_monitor_base*`及`language_monitor_win32*`，接通作业/端口委托、NT与13槽表及动态spooler符号；49个合成场景本机/Pi通过，四PE源码复建一致。只提供临时M1136LM API，原工厂与PJL/状态/线程、Windows运行未完成。

最新[滤镜系统适配与RAW](../../analysis/reimplementation/image-filter-win32/REPORT.md)新增`image_filter_com_win32*`、`image_filter_raw*`，接通IWiaItem2/IWiaPropertyStorage、OLE流及四原名导出；预览先转RAW再申请应用输出。50个新场景/61个既有COM场景及头对照本机/Pi通过，四PE源码复建一致。真实Windows/GDI+/设备及安装尚未验收，完整目标继续。

最新[图像滤镜COM层](../../analysis/reimplementation/image-filter-com/REPORT.md)新增`image_filter_com.h/.c`：工厂/双接口、14槽缓存流、ENDSTREAM/取消及预览服务委托。61个合成场景和到既有处理核心的集成本机/Pi通过，两架构对象可复建。默认Windows属性/流及RAW适配尚缺，没有原DLL替换产物或Windows执行，完整目标继续。下方为此前阶段记录。

最新[图像处理核心](../../analysis/reimplementation/image-filter-core/REPORT.md)新增`image_filter*`：原HPImgFlt色调系数/几何和GDI+/IStream处理调用，输出BMP24，x86/x64部分DLL可复建。50个合成场景及1,002,001组系数对照/Pi摘要通过；系统GDI+真实像素、COM/RAW/预览及安装仍需验证。

最新[WIA处理参数修正](../../analysis/reimplementation/wia-processing-inputs/REPORT.md)去掉非零亮度/对比度的采集拒绝，保留九项读取/类型校验/清理。七组输出与零值基线一致，两架构指令与INF分层有原始依据；独立HPImgFlt滤镜仍需复刻，不能当作最终图像调整支持。

最新[WIA及已有端口x64展开修复](../../analysis/reimplementation/windows-unwind/REPORT.md)只调整三个构建器的x64参数，C/头文件/资源/客户端源码未改。六个64位产物补齐展开表，六个32位PE不变，12个PE源码复建一致。静态入口和回调核对不等于Windows异常处理或实机验收。

最新[TWAIN x64构建报告](../../analysis/reimplementation/twain-x64/REPORT.md)：两个数据源构建器支持`--arch x86|x64`，默认x86。公开结构保持32位Id、随架构扩展指针和pack2；x64显式生成栈展开表，六PE从源码复建一致。64位主机模拟API和Pi32位回归不等于Windows/DSM或真实扫描验收。

新增 `twain_scan_settings.h/.c`，将可配置的DPI/Gray-RGB/ROI接到绑定Windows采集请求；默认RGB150，inch区域，7个直接分辨率候选、15项能力子集。固定provider保持固定，两个构建器已纳入新模块。最终本地/Pi及公开ABI结构检查通过，原厂坐标/RESET异常行为和预算限制有记录；[报告与对应源码包](../../analysis/reimplementation/twain-settings/REPORT.md)。Windows/真实扫描及完整驱动仍未验收。

新增 `scanner_acquire.h/.c`、`scanner_capture_win32.h/.c`及 `twain_capture_win32.c`：独立原生单页会话和Gray/BRG重组已绑定到Windows USBSCAN/TWAIN采集回调，新DS已交叉编译。本地两种构建各12组核心/6个绑定场景、19例Python对照及Pi32位最终源码验证通过。该变体EnableDS可能启动扫描，但本轮没有Windows运行或真实USB/图像采集；[报告与源码包](../../analysis/reimplementation/scan-acquire/REPORT.md)明确限制。旧unbound DS保留。

新增 `scanner_usb_win32.h/.c`、`scanner_win32_api.h`及DEF：独立Windows x86 USBSCAN传输层已交叉编译，覆盖SetupAPI发现、设备打开、拥有缓冲区的重叠读写、超时/取消与完成确认。两种本地构建和Pi32位各16组合成API场景通过；没有Windows运行、真实USB或TWAIN后端连接。[报告与源码包](../../analysis/reimplementation/scan-win32/REPORT.md)。

新增 `twain_core.h/.c`、`twain_win32.c`和导出/导入定义：可移植会话、能力子集及Gray8/RGB24快照内存传输已实现，x86 `DS_Entry`序号1已交叉编译。两种本地构建及Pi32位各12组合成测试通过；Windows后端未绑定，没有真实扫描或Windows运行证据。[TWAIN报告与源码测试包](../../analysis/reimplementation/twain-core/REPORT.md)。

新增 `loader_core.h/.c`、`loader_tables.inc` 和 `loader_win32.c`：38组生命周期与1603绑定进入原生C，三个原始x86名称/序号入口可交叉编译成DLL；Pi32位358个C合成场景、本地45项回归与两次DLL重建一致均通过。[Windows源码/合成测试包及限制](../../analysis/reimplementation/loader-native/REPORT.md)已备齐，尚未执行Windows程序或实现SDK算法。

新增 `device_usb_linux.h/.c` 固定PRINT/EWS/SCAN三接口核心；PRINT/EWS五个管理只读查询已在Pi用独立Python/C路径完成，正常关闭并恢复四服务。[管理实机报告](../../analysis/reimplementation/management-usb/REPORT.md)。

新增 `scanner_usb_linux.h/.c`：自有libusb context/handle、固定设备/SCAN接口核对、有界同步IN/OUT及一次性释放/关闭。一次独立GET6已在Pi收到32+100字节，正常退出与四服务恢复；同核心共享库和Python接线已构建/模型验证。独立图像扫描仍未执行。[扫描报告](../../analysis/reimplementation/scan-usb/REPORT.md)。PRINT固定2807字节作业也已真实USB正常返回，[报告](../../analysis/reimplementation/print-usb/first-page-execution/20261126-080024-822dac/REPORT.md)；以下为此前阶段记录。

**此前专用入口：** `print_first_page_main.c`、`print_first_page_admission.c` 和 `print_first_page_authority.c` 已将固定页事务接到真实 checked/libusb 程序，并提供强定义的独立 gate；没有弱默认许可或布尔旁路。它独立要求固定 root 授权、父子/会话/计划/最终文件/启动/时限绑定及决定意图 checkpoint。该 50,080 字节程序已在 Pi 到达 READY，父侧代码页核验后零决定写入、EOF 拒绝、实际 wait2，无传输或 journal。[报告](../../analysis/reimplementation/print-usb/first-page-supervised/20261126-010028-b77203/REPORT.md)。签发、维护、正向父流程及真实打印尚未验收；旧 CLI 和通用允许表不变。下文保留历史阶段说明。

**2026-11-25：** 父侧新增 [`print_runtime_text.py`](../print_runtime_text.py)，已在 Pi 的独立无设备测试程序中核验实际加载的可执行内存：程序加六个库共 1,929,216 字节匹配，私有代码改动被拒绝，两个实际 wait0。[报告与证据](../../analysis/reimplementation/print-usb/runtime-text/20261126-004527-20f098/REPORT.md)。本目录生产 C、缺失的专用准入符号与旧守卫没有更改；不是项目真实后端执行或独立打印通过。下一步接通真实父子流程，保留批准、维护和完整运行身份的缺口。

`scanner_owner.h` / `scanner_owner.c` 是独立编写的C11/POSIX原型，使用真实的`malloc`、pthread工作线程、线程join和条件变量。**不包含USB实现，不打开设备。** 新增`scanner_memory_abi.h/.c`，已通过固定宽度C ABI和ctypes接到Python桥接，但字节流及资源仍为合成，不向设备发送协议。

## Linux PRINT输出（以下为早期原型记录）

最新[native收据离线评估](../../analysis/reimplementation/print-usb/native-receipts/20261114-193541-601714/REPORT.md)只新增Python数据解释层，核对操作配对/host计数/部分资源与CLI字段，分开END候选、真实函数返回记录、checkpoint/close及调用者报告的退出。35专项/隔离35与旧回归通过，本目录4个profile源码pin未变；6组历史Pi fake数据和9组合成trace不冒称新native执行。无新C/ARM/真实USB，仍非完整native语义/运行认证，生产阻断保留。

此前[合作根内一次性准备](../../analysis/reimplementation/print-usb/sealed-preparation/20261114-182554-332616/REPORT.md)只新增Python准备控制器：占位及file/root同步先于0400快照，成功/失败都保留同根封存，跨编号/名称及双进程竞争已测。32专项/隔离32与旧回归通过；本目录C/Pi产物不改，无新构建/ARM/USB，不是Linux启动器或生产准入，生产阻断保留。

此前[私有fake数据快照](../../analysis/reimplementation/print-usb/image-snapshot/20261114-175237-851528/REPORT.md)只新增Python落盘部件：独占创建、0400、同步/关闭写端后只读绑定，失败保留停止；新36专项/隔离36及旧回归通过。本目录C/Pi产物不改，没有新编译、ARM或真实USB执行；不是可执行快照/Linux启动器，生产阻断保留。

此前[只读映像绑定部件](../../analysis/reimplementation/print-usb/image-binding/20261114-171703-372326/REPORT.md)增加POSIX只读目录/文件fd保留、名称/身份/字节检查及unknown取得/关闭处理；新36专项/隔离36及旧37/39/1147回归通过。仅Mac验证，本目录C、Pi产物和生产阻断不改；没有新编译/ARM执行，不是可执行快照、Linux启动链或全局锁。

此前[Linux映像离线检查](../../analysis/reimplementation/print-usb/linux-image/20261114-074322-736491/REPORT.md)只增加Python数据检查部件：程序头/动态加载信息边界及5个历史fake精确pin；37专项/隔离37、39包边界、旧1147/隔离34通过。本目录C、生产阻断和Pi产物不改，没有新的编译或ARM运行；不能把数据pin当运行许可、递归依赖证明或Linux启动链。

此前[获准v2 Pi验证](../../analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/REPORT.md)使当前SHA/审计/journal/受阻断CLI获得实际ARMv6/32位构建/fake证据：170审计、309journal-plan例和6组故障样例通过。5个fake先审核再调用，生产27,328字节ELF仅编译/静态检查，从未执行。没有改本目录源码、真实USB/服务操作或独立打印；Pi没有跑sanitizer、全套Python或Mac父控制器。生产权限、Linux启动/运行身份和维护策略仍缺，不能把编译结果当运行验收。

此前[v2包准备](../../analysis/reimplementation/print-usb/pi-v2-prep/20261114-033058-416422/REPORT.md)没有修改本目录C：从固定包内源码新编译5个Mac普通fake，170审计/309journal-plan例及6组故障样例通过；包边界39项、全套1147及隔离34通过。无新sanitizer构建，不是Linux/ARMv6证明。真实libusb链接程序本轮不编译或执行；生产拒绝仍保留，Pi上传/构建/fake需新的单独许可。

`print_usb_linux.h/.c`是PRINT核心，新专用入口为`print_usb_transaction_main.c`，持久sink为`print_usb_journal.h/.c`；旧`print_usb_main.c`保留用于历史接口回归。它们不是下面扫描模拟核心的别名。限定Linux/libusb1.0.26、M1136 PRINT接口0/OUT01；私有context/handle/claim/release、严格身份/配置/端点检查、分块提交和未知/短写停止已实现。旧修订版已在Pi ARMv6/GCC12.2构建并链接系统libusb，产物仅静态审核、未执行；实际在Pi运行的只有fake-linked程序。见[构建/fake子阶段报告](../../analysis/reimplementation/print-usb/pi-build/20261113-053622-014930/REPORT.md)。

默认无设备活动；`--help`本地输出。执行标志不替代单独授权或服务仲裁。同步timeout不是硬截止，SIGINT/TERM只在native调用之间停止；release/close不能宣称纯本地无副作用。[对应6.12.109源码审查](../../analysis/reimplementation/print-usb/kernel-review/20261113-184811/REPORT.md)已完成：正常内核alt0跳过SET_INTERFACE/toggle重置，但仍清理URB，open/close涉及整机PM；不是现场行为测试。无重发、detach、主动reset/clear-halt或自动恢复服务；主机计数成功不等于出纸。

此前[仅fake父启动链](../../analysis/reimplementation/print-usb/parent-rehearsal/20261114-025433-299540/REPORT.md)新增Python父控制器，启动前封存、私有fake执行快照与同根跨ID拒绝已通过本机验证；1147项全套、34项隔离通过。没有改动或重编译本目录C；复用已审计的普通/sanitized fake。Mac路径快照不是fd-exec/运行映像认证，实际授权、可信固定根、Linux/runtime及服务策略仍缺；生产阻断保持。

此前[原生持久sink/受阻断CLI](../../analysis/reimplementation/print-usb/native-journal/20261114-011735-748736/REPORT.md)已有规范计划、实际字节核验、绑定根/ID排他占位、file/directory fsync记录链、函数返回快照及保守读回；1113项全套、29项隔离/新C sanitizer组合通过，309项C文件API/计划边界分别通过普通/sanitizer（其中280项截断长度，不是USB场景）。新生产入口仍拒绝`production_policy_not_enabled`，旧无审计入口仍拒绝`audit_required`。可信批准/构建/runtime及跨ID/维护策略未完成，新版未Pi构建。

上游[`pu_send_checked()`](print_usb_linux.h)保持[此前170项审计场景](../../analysis/reimplementation/print-usb/native-audit/20261113-204103-336848/REPORT.md)的源码不变：同一缓冲区SHA、日志错误锁存，停止新工作但不跳过cleanup。

callback必须是可信同步sink，不能重入/longjmp/调用libusb/改缓冲区；没有可直接放进任意CPython会话的安全ctypes异常桥。END是其自身落盘及最后预算检查之前的候选结果，不是最终成功承诺。Python侧[离线基础](../../analysis/reimplementation/print-usb/transaction-core/20261113-193357-675256/REPORT.md)和旧C test-only sink不是本轮native-v1格式。新格式即使有完整function-returned帧，也不能证明其fsync、日志close、stdout/进程收据或纸张成功。

```sh
.venv/bin/python -B tools/validate_print_pi_v2_bundle.py
```

历史 `validate_print_usb.py` / `validate_print_transaction.py` / `validate_print_native_audit.py` / `validate_print_native_journal.py` 保留各阶段源码pin和计数，不作为当前全套入口。

此前Mac修复回归1028项Python、12项隔离及普通/ASan+UBSan各64个C场景通过；sanitizer只覆盖C/fake，不覆盖真实libusb/内核/CPython。本次Pi新编译普通fake程序通过64个C场景、56,455字节合成作业内存比较和3项CLI检查；Pi没有运行完整Python套件或sanitizer。旧`tools/build_print_usb.sh`曾在Pi构建真实后端但不执行；当前脚本已切换新受阻断入口，尚未在Pi重跑；旧修订版B构建/fake已通过，后续内核核心生命周期源码已审查；[生产日志/服务协调](../../analysis/reimplementation/print-usb/PRODUCTION-GATES.md)已有原生持久sink及受阻断CLI，但真实批准/运行身份/全局协调、服务保护及C/D实机步骤仍未实现/授权。详见[历史首版报告](../../analysis/reimplementation/print-usb/REPORT.md)及[分阶段验证计划](../../analysis/reimplementation/print-usb/PRINT-VALIDATION-PLAN.md)。

下方均是此前扫描/所有权阶段的实现和历史验证，不能套用为PRINT硬件结果。

首张页专用 `print_first_page_inputs.{h,c}` 提供不访问设备的 `pfp_check_inputs()`：固定候选页与 manifest、物理路径/序列号，比较独立预期的当前地址/预算/目录身份，校验返回的私有 C 作业副本。仅材料检查，不是新的 CLI，也不移除旧生产拒绝。[本地 C 数据测试与边界](../../analysis/reimplementation/print-usb/first-page-inputs/20261123-150205/REPORT.md)。

`print_first_page_transaction.{h,c}` 连接该交接的两次核验与一次 checked 事务、真实 journal 和最终收据。无 main；必须解析专用强符号 `pfp_require_first_page_admission`，尚无生产实现。[Pi 上仅编译的 ARM ET_REL 与静态依赖](../../analysis/reimplementation/print-usb/first-page-backend/20261125-130355/REPORT.md)。

## 既有核心验证

在项目根目录：

```sh
.venv/bin/python tools/validate_print_wire.py
```

Mac验证明确使用`/usr/bin/clang`（Apple clang 21），不改变系统默认编译器。此前[Gray8渲染阶段](../../analysis/reimplementation/print-render/REPORT.md)全套961项通过。新增`tools/render_reference.c`为自写反向几何/Bayer公式模型，不是厂商或独立外部渲染器；普通/ASan+UBSan构建在16组组合通过，检查器只覆盖C模型。Python渲染连到既有codec/作业，135旧源码未改；无新USB入口、厂商执行或实机操作。此前[两行TP与完整离线作业阶段](../../analysis/reimplementation/print-job/REPORT.md)全套938项通过。新公开C/C++参考程序普通/ASan+UBSan各1个，使用原HPLIP作业函数与未修改JBIG-KIT；20组图像编解码及1份多页作业经检查器通过，只覆盖参考代码/内存记录环境，不覆盖Python或设备。新两行TP与作业核心均为Python，不新增USB原生入口；130旧源码未改。此前[JBIG压缩阶段](../../analysis/reimplementation/jbig-core/REPORT.md)全套913项通过。Python受限编码器不调用原生库；新编译`tools/jbig_reference.c`与未修改JBIG-KIT的普通/ASan+UBSan参考程序及普通上游自测。20组新sanitizer图像各编码/解码一次，只覆盖公开C参考代码及实验包装，不覆盖Python、Windows或设备；没有新TSan构建。GPL公开算法移植关系在报告中单列，不是clean-room或新USB后端。此前[打印封装阶段](../../analysis/reimplementation/print-wire/REPORT.md)全套895项通过。新编译普通C++公开HPLIP函数参考程序，在内存环境与独立封装做909组字节对照，不执行原厂DLL/插件，不是新USB核心或JBIG压缩器；无新sanitizer构建。此前[进程中断边界修正](../../analysis/reimplementation/process-boundary/REPORT.md)全套867项通过，新增8项；仅Python代理有显式旧源码修订，C源码未改、无新native/sanitizer构建。已有产物核对后重跑不覆盖Python代理的检查器验证。此前[独立进程合成provider接线](../../analysis/reimplementation/process-provider/REPORT.md)全套859项Python通过，新增31项；本轮无新原生/sanitizer构建，只重跑已核对哈希的产物。新的Python exec worker映射只在子进程，不是在CPython中调用下述C fork实验；现已接回InjectedReader，但非Linux设备provider。此前[映射生命周期阶段](../../analysis/reimplementation/mapped-owner/REPORT.md)全套828项Python测试通过，8个新集成方法组织24原生场景。新普通/ASan+UBSan构建分别24/23场景通过，故意只读页写入崩溃只在普通构建核对；没有新TSan或跨进程无竞争证明。此前[读取协调阶段](../../analysis/reimplementation/usbmon-reader/REPORT.md)全套820项Python测试通过，新普通C探针仅验证generic ioctl宏及32/64固定宽度模型；未建立ARM32/Pi ABI或现场映射生命期证明。旧C/sanitizer产物核对后重跑，无新sanitizer构建。此前[私有写盘/边界阶段](../../analysis/reimplementation/capture-io/REPORT.md)全套776项Python测试通过，新增57项覆盖真实本机文件及合成采集输入；没有新原生构建，不覆盖Python/文件路径的sanitizer检查。此前usbmon阶段719项通过时，新编译普通回归库及独立usbmon布局探针；旧C核心未改。原10个模拟C ABI、20个异步/15个内存ABI/22个owner场景用已核对哈希的普通/ASan+UBSan/TSan产物重跑，未重新构建sanitizer版本。此验证入口需要保留上一桥接阶段的原生产物。直接重跑旧测试而不覆盖历史JSON。见[USB契约报告](../../analysis/reimplementation/usb-contract/REPORT.md)、[跨语言报告](../../analysis/reimplementation/native-adapter/REPORT.md)及[原生所有权报告](../../analysis/reimplementation/native-owner/REPORT.md)。

此前纯Python演示不变，不自动编译/加载此库；新`scanner_native_demo`必须明确提供可信库路径。Python/ctypes测试进程未作全进程sanitizer运行，原生检查器结论不能扩大到全部CPython/FFI。Linux、Pi ARMv6和Windows未运行验证，当前也不是Windows驱动ABI。

## 匿名映射/独立writer（不是Linux provider）

`scanner_mapped_owner.h/.c`真实使用MAP_SHARED、fork、父映射mprotect只读、AF_UNIX socketpair及waitpid。仅合成字节、无设备或LAN I/O；尚未接入InjectedReader。收到写入确认不等于writer退出，只有匹配PID退出回执且所有借用归还才可unmap/close。未知close结果不重试、ECHILD不补造回执；两个场景故意保留未知元数据至测试进程退出。

每个专用可执行程序仅一个活动owner，进程内票据不复用，禁止未跟踪使用者和signal handler重入。必须在单应用线程程序内启动，**不可经ctypes在任意Python进程中fork**。测试使用subprocess启动自建程序；自有子进程退出不证明内核usbmon生产者、DMA或USB请求结束。详见上方新报告。

## 离线usbmon布局核验（不是捕获器）

新增根目录`test_usbmon_layout.c`只按公开64字节记录结构验证字段offset和字节，不调用ioctl、不编译内核源码。实际运行仅Mac64位little-endian；Python另测明确32/64位及big-endian合成头，不能当作Pi32位验证。Linux v6.1参考的提交错误事件存在不递增dropped的丢失路径，不能以零计数证明捕获完整。详见[离线记录选择/配对报告](../../analysis/reimplementation/usbmon-offline/REPORT.md)。

## 异步模拟ABI与ctypes接线

新增`scanner_usb_sim_abi.h/.c`，将下述C异步核心封装为24个固定宽度状态词、native ID和有界字节复制，已通过`scanner_usb_sim.py`连接Python包暂存层。native callback只执行C，不回调Python；没有真实设备句柄跨FFI。

每库最多64个条目；close只释放已quiescent的合成slot，closed metadata保留到显式forget。C控制者以不复用的TLS生成号匹配，Python按Thread对象身份匹配。库有意保持进程生命周期dlopen引用，包括TLS析构代码；不声称卸载或全进程内存归零。

创建输出ID在finally收存，结果复制缓存先于close，close/forget可应对返回被中断；无finalizer/自动开测试门/重试。真实SIGINT只发给测试进程。新AsyncSimulationBackend现已将此路径接到BoundedChannel/ScanBridge的精确票据、完成确认及单页行重组，详见[异步桥接报告](../../analysis/reimplementation/usb-bridge/REPORT.md)。仍没有真实context/device/interface资源树或claim/close恢复；本地dispose不解除通道隔离。旧Python包装层只有两处已关闭分支的保留表移除修补，基线/哈希已保存；没有新增C调用。此前阶段见[异步模拟接线报告](../../analysis/reimplementation/usb-sim-adapter/REPORT.md)。

## 异步USB契约核心（无设备）

`scanner_usb_async.h/.c`依赖libusb 1.0.26公开头文件，但当前仅注入测试替身，**不链接/执行libusb库、不打开USB**。它不使用worker join推断USB完成：保存匹配回调事实，等独占事件调用退出后才允许copy/destroy。borrowed context/device及provider必须维持有效，不能擅自关闭父资源或卸载代码。

每slot一次submit、最多一次显式cancel；pump每次只调用一次events，正timeout最多30秒但不能抢占原生阻塞。C层没有整体恢复预算。IN容量按显式最大包取整，OUT不padding/ZLP；错误/短写不续写。OVERFLOW保留初始化缓冲诊断而不导出像素。Darwin cancel有clear-halt副作用，拒绝该配置；Linux契约参数不是平台检测/授权机制。

上层新模拟ABI已提供固定宽度FFI、保留注册表和库pin；父资源树整合与claim/close恢复仍未实现。它与已有内存ABI是分开的原型，不可直接用ctypes猜底层结构后当成真实backend。正常控制线程必须一直存活并明确destroy；无最终析构清理，不支持线程ID回收后的接管、外部longjmp/强制取消。若错误provider改写自动释放flags，回调之后也不再调用cancel/pump；对应故障测试有意保留一份无法证明可释放的slot/buffer到进程退出，不声称所有内存归零。

Python `scanner_usb_packets.py`负责逻辑prefix/物理spill，写前有未消费数据则拒绝以防ACK归属错误；目前已通过新模拟ABI连接这个C核心，并以测试专用包装器验证既有逻辑分帧；不是完整扫描桥接backend。真实libusb实现、kernel和整个Python/ctypes进程不在新C sanitizer覆盖中。

## 无设备跨语言适配

`scanner_memory_abi`只暴露固定宽度整数、字节指针/长度和本地ID，不把pthread结构交给Python猜布局，不从工作线程回调Python。绑定先于启动，结果复制先于retire；迟到/中断后收割不会重新提交原读写。

注册表独立保留C对象；Python端显式保留未dispose的backend，并按Thread对象身份匹配控制者。库有意持有进程生命周期的dlopen引用，不宣称已经卸载。每库最多64个owner，控制线程退出前需明确收尾，不能跨线程接管。

主机取消与扫描协议取消分开；claim/close中断的通道状态回传仍未实现，backend本地清理不会私下清空通道UNKNOWN标记。具体预算、证据、真实SIGINT验证及限制见新报告。

## 关键生命周期

```text
调用者持有、清零初始化的 owner（固定控制线程）
  context → device → interface → 单个在途 transfer / 原生 buffer
                                  ↑ 工作线程及其TLS清理
                                  ↑ 必须实际join后才可retire

独立、引用计数的 join receipt ← detached joiner
```

- 测试中的context/device/interface是堆分配的模拟资源，不是libusb句柄。
- `ns_acquire/release/inspect`由注入provider返回带资源ID的事实；错误码与HELD/ABSENT/UNKNOWN分开。ABSENT须覆盖该节点的全部残余资源/异步使用者，不只是“句柄为空”。子资源未知或传输尚未retire时，不释放父资源。
- 不确定释放禁止盲目重试；`inspect`必须由provider提供可信的本地资源证据，不能靠猜测错误码。没有自动释放循环；显式释放与检查各最多8次/节点。
- 写入复制到独立原生缓冲区，调用者随后修改原始输入不会影响它。读取只允许在join确认后按已知实际count复制，不填充或猜测未知数据。count有效不等于整条写命令已完成；短写/分段及禁止续写策略仍须由上层传输层执行，本层不会自动续写。
- `ns_request_cancel`只设置合作式主机取消标记，既不调用`pthread_cancel`，也不发送扫描CANCEL或USB reset。工作函数可能忽略它。
- 回调返回不等于线程结束：TLS析构函数仍可能使用缓冲区及父资源。独立joiner做真正的`pthread_join`；控制线程有界等待join回报，不在超时后直接free。
- joiner只持有独立回执和worker线程标识，没有owner/transfer/provider指针。回执有控制者和joiner两份引用，允许树先收尾而回执最后释放。
- `ns_retire`只有join确认后才销毁传输；它是**显式销毁数据**，不是归档接口。调用者需先保留有效字节和错误结果，包括取消后的部分数据。即使未先observe，错误结果也阻止继续submit。
- owner必须先置零，只能在成功dispose后重初始化；资源回调内重入及非控制线程的owner API调用被拒绝。这不是安全沙箱、跨进程锁或USB独占证明。

## 必须遵守的后端合同

工作函数不得把借用指针交给会在worker结束后继续运行的线程、内核I/O或异步回调。**仅仅把`libusb_submit_transfer`放进worker然后返回，不满足这个合同；join该worker不证明USB传输完成。** 真正USB适配还需独立核验取消、完成回调、事件循环和内存寿命。

任意工作函数或TLS析构可能永远不结束；此时缓冲区、父资源及joiner继续保留，不能通过新建owner来冒充恢复。观察最多等待本次期限及30秒上限中的较小值；它不抢占工作函数。单独C核心不限制调用者重复observe的总次数/总时间；经新适配使用时，由既有Python通道施加固定恢复期限与次数预算。绕过通道直接调用provider不具备这层总预算，不能把单次有界误作整体有界。资源provider回调也必须自己兑现给定的正timeout，C核心不能强行中止它。

C调用者必须保持owner、provider及work user数据有效到明确dispose；不得直接改写状态或绕过API释放资源。线程ID/生成号用于防误用，不是认证机制。没有析构时的隐式关闭或强制丢弃在途资源。

该结构用于验证资源所有权，不是生产性能方案：每次传输创建worker和joiner，尚未在Pi1上测内存/性能，也没有服务仲裁、设备身份核验、真实设置模板或设备锁释放证明。
