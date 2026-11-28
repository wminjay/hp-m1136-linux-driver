# 原生异步模拟ABI → ctypes → 包接收层

最终验证：**2026-11-07T22:32:51.204455+08:00**。

这轮实际接通了此前分离的C异步核心与Python包暂存层。**仍没有真实libusb传输、USB打开、Pi访问、扫描或部署**，不把测试替身当作硬件后端。

## 本轮文件与数据路径

```text
NativeTransfer / PacketLink（Python，显式调用）
    ↓ ctypes：固定宽度整数、native ID、字节指针/长度
scanner_usb_sim_abi.c（C注册表、合成provider、原生回调）
    ↓ 未修改的scanner_usb_async.c
独占控制者的submit / 一次events / callback / events退出
    ↓ 复制完整初始化buffer与状态词，先缓存再close/forget
PacketReservoir → 逻辑prefix + 保留spill → 既有FrameDecoder
```

新文件：

- `driver_reimplementation/native/scanner_usb_sim_abi.h/.c`
- `driver_reimplementation/scanner_usb_sim.py`
- `test_scanner_usb_sim_abi.c`、`test_scanner_usb_sim.py`
- `tools/validate_usb_sim_adapter.py`

新ABI没有libusb句柄、pthread布局、C结构体布局或回调函数指针跨进Python。libusb公开头文件及其内联填充函数参与编译；submit/cancel/events均为自写的设备无关C函数，**不链接/执行libusb传输实现**。Python不被native回调调用。

`PacketLink`是新的调用者驱动异步原型，**尚非完整BoundedChannel.Backend/ScanBridge接线**。现有framer端到端测试通过一个测试专用claim/read/close包装器；claim/close只代表本地测试对象，不是USB资源。旧Python→ctypes→C内存后端及owner树仍保留，未修改。

## 已验证

- **37项新增Python测试 + 原579项 = 616项通过**；零failure/error/skip。
- **10个新C ABI场景**在普通、ASan+UBSan、TSan构建通过，每轮含200次串行传输，结束时新ABI注册表为空。
- 旧20个C异步场景、15个C内存ABI场景、22个owner场景也分别在三种构建重跑通过。
- 新37项Python测试在只复制10个运行模块、自己的C源码/测试及libusb公开头文件的临时目录通过；没有HP二进制、伪代码或SDK manifest依赖。
- 真正向**测试子进程自身**发SIGINT，发生在ctypes调用里的原生nanosleep等待；Python收到KeyboardInterrupt后保留native slot，明确打开测试门后收割迟到字节，失败流不恢复。
- 6种C ABI边界（create、submit、pump、copy、close、forget）各测调用前/后中断；还测试PacketReservoir.accept已更新状态而返回被中断，不重复接收或翻倍spill。
- 真实C缓冲中164字节的两帧，经512字节物理容量接收，Python先得到32字节首帧，再从spill得到下一帧。只进行一次合成native传输；不是提前ACK可归属于未来命令的证明。

检查器覆盖自写C ABI/core/harness，**没有覆盖整个CPython/ctypes进程、真实libusb库、内核或设备**。只在Darwin arm64/Python3.13.5/Apple clang21实际运行；Python3.11仅语法检查，Linux/Pi/Windows及Pi1性能未测。有限场景不证明全部并发调度或任意provider安全。

## C ABI与所有权

`SB_ABI=0x53420001`，24个`int64_t`状态词。导出create/submit/pump/cancel/ready_for_test/snapshot/copy/close/forget/registry_count；没有open/claim/reset/clear-halt/控制命令接口。

- 每库最多64个registry对象，ID单调且不复用，溢出拒绝。未关闭条目不能forget；close在未quiescent时拒绝，关闭后保留metadata，forget单独进行且幂等。
- C控制者另用**不复用的TLS生成号**，不只依赖可能回收的pthread ID。线程退出时仅释放TLS token，不释放其未完成slot；不会允许新线程冒领遗留资源。控制线程仍必须在退出前显式收尾，当前没有跨线程接管机制。
- 库以dladdr/dlopen保持**进程生命周期引用**，也覆盖TLS析构函数代码；不调用dlclose。注册表为空不代表库已卸载、TLS token已全部释放或全进程内存归零。
- 合成READ必须有足够已提供字节支撑合法count；物理容量1..65536、包大小显式，OUT保持原字节长度，不补齐、不附加ZLP、不续写。
- submit/cancel/events的原始返回码和完成状态分别保存。cancel返回0不会打开测试门或虚构完成；NOT_FOUND仍需等待回调。`ready_for_test`是显式测试辅助，不是实际设备恢复API。
- 模拟events最多等待100ms且不超过给定正等待参数，nanosleep被中断后不自动重试。等待返回和完整回调后的屏障沿用先前C核心，绝不以worker join代替USB完成。
- native复制的是完整初始化buffer诊断；实际count另存。未知/OVERFLOW等不变成可信像素或确认零字节。新ABI释放合成slot，并不证明设备扫描锁已RELEASE。

24词索引：0 attempted、1 submitted、2 not_submitted、3 callback_seen、4 quiescent、5 count_known、6 faulted、7 status、8 raw actual_length、9 submit_rc、10 cancel_rc、11 event_rc、12 first_backend_error、13 last_backend_error、14 logical_length、15 usb_capacity、16 confirmed_count、17 callback_count、18 pump_calls、19 cancel_attempted、20 closed、21 last_api_code、22 read_direction、23 test_gate_held。

## Python中断与证据

- 仅显式从可信自编译路径加载；所有ctypes函数配置argtypes/restype，不自动编译/加载。ABI magic和文件hash只是版本/一致性检查，不是认证或安全沙箱。
- NativeTransfer先存入保留表再调用create，C输出ID在finally读取；已分配但丢失Python返回值的对象仍可由原控制Thread对象恢复。Python检查的是Thread对象身份，不是数字线程ID。
- allocate/submit不自动重试。collect只在quiescent之后复制，以不可变Evidence缓存原始状态词和字节，缓存完成后才允许close。C已close但Python未收到返回时，metadata仍在；forget返回被中断可再次forget，不重发I/O。
- 未进入allocate或未提交native ID时，使用单独的本地事实`Evidence(words=None, diagnostic=b'')`，**不捏造native状态词或像素缓冲**。失败的逻辑plan仍留作证据，不能据此复活流。
- PacketReservoir已经accept但Python赋值被打断时，用同一plan身份核对last_receipt，不再次accept。迟到结果可保留字节/count，`Result.ok`仍为false。
- native的count_known是权威门槛，不因status看似正常就推断count。传给暂存层的不可用count映射为-1，原始数值保留在Evidence；不把未知映射为0。
- 事件错误即便仍在途也使流停止正常poll；之后仅显式reap/close。已有native完成若超过整体操作期限，也只作为失败证据收尾。
- public stop及可变操作要求同一控制Thread；重入变更拒绝。没有finalizer清理，不因GC强制free；保留表提供原线程的显式收尾入口。

## 预算与限制

PacketLink最多16个保留流；每流最多16份物理记录、1MiB诊断容量预留，不静默逐出旧证据。这是逻辑容量预算，不是RSS/所有Python副本的上限。NativeTransfer保留表最多64个条目，C注册表另有限额。

每次begin在分配前建立操作绝对期限；最多8次正常观察。显式reap/cancel首次建立共享恢复期限，后续调用不能延长；最多8次reap、一次cancel请求。不自动pump循环或释放测试门。低层NativeTransfer原语只给单次时间参数，绕开PacketLink不具备整体预算。

预算用尽或出现异常仍可能持有native对象；测试夹具会**明确**解开合成门、直接观察完成后清理，这不是生产自动恢复。C实际库/内核调用若卡住，Python仍不能抢占；当前没有原生后台事件线程或可中断命令队列。

有pending/spill时拒绝新OUT，以免已缓冲ACK误归后发命令；仍可能保守拒绝有缓冲扫描事件时的CANCEL，也检测不到设备/OS尚未交付的旧回复。尚无wire job_id、生产仲裁、真实context/device/interface树、异常claim/close回传或Scanner RELEASE证明。

`Result.evidence`/`packet`是事实，`Result.ok`才是本次流级交付判断；历史记录不等于已经交给扫描会话/像素消费者。所有数据保持合成，未使用真实扫描模板。

## 首轮、修正和回归

首轮C10场景通过；首轮Python**34项中33通过、1失败**，原始日志及`source-first/`保留。失败指出：events报错但I/O未完成时，外层因collect返回None而未立即标记失败。已将粘性错误检查提前到collect之前。

复查还补上：native已由显式低层调用完成时不能绕过外层绝对期限；未进入分配的对象可明确关闭；外线程不能调用stop修改流状态。C时钟失败也保留last_api_code。增加3项测试后为37项。

用首轮Python及配套C/header快照运行两项当前回归测试，得到**2项预期断言失败、0错误**，分别覆盖pending事件错误与迟到完成；不是ABI布局不匹配。新旧源码/失败记录都保留。

## 复现与来源链

```sh
.venv/bin/python tools/validate_usb_sim_adapter.py
```

最新记录：`validation.json`、`validation-first.json`、`runs/20261107-063235-964097/`；首轮`build-first.log`、`native-first.log`、`python-first.log`独立保存。

验证器不调用会覆盖历史JSON的旧阶段脚本，而是直接重跑旧测试。**62份原始证据、75份此前源码/工具、10份历史验证JSON未变**，4条历史源码修订链仍核验。当前81份源码/工具哈希及快照、18份原生库/程序哈希、10份参考材料哈希保存。sanitizer的3个故意错误对照分别出现预期非零诊断，不计入正常测试成功数。

新ABI测试结束时registry为0；旧C异步套件仍按原报告保留一个异常auto-free故障slot至测试进程退出。两者范围不同，不能合称所有分配归零。

## 下一步

下一步离线将新的异步/packet路径对接现有BoundedChannel/ScanBridge的身份绑定、完成确认及失败收尾接口，验证正常单页、短写、取消和迟到ACK的整条路径。之后仍需真实libusb/context事件使用者、身份/队列保护与授权硬件验证。

[捕获草案](../usb-contract/CAPTURE-PLAN.md)仍未授权/执行。整包打印编码、SDK算法、TWAIN/WIA/Windows ABI、UI、安装卸载仍未完成；当前实机路径依旧依赖HPLIP/HP插件。
