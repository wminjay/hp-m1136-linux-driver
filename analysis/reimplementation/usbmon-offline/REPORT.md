# usbmon选择性记录与严格离线配对核心

验证时间：**2026-11-07T23:55:49.633220+08:00**。

**新增56项、累计719项Python测试全部通过，零failure/error/skip。** 本轮只做Mac离线开发、公开Linux源码下载和自写布局探针；没有联系Pi、打开USB/usbmon、抓包、扫描或修改服务。

## 本轮完成了什么

新增：

- `driver_reimplementation/scanner_usbmon.py`：明确ABI的64字节记录解析、目标选择、原始证据保留、URB生命周期配对及受限字节提取。
- `driver_reimplementation/scanner_usbmon_demo.py`：完全合成的过滤/导出演示。
- `test_scanner_usbmon.py`：56项测试，另含200组固定随机种子的无损字节案例。
- `test_usbmon_layout.c`：独立编写的C布局/字节探针，不是内核代码或ioctl客户端。
- `tools/inspect_usbmon_contract.py`、`tools/validate_usbmon_offline.py`：来源核验、回归及隔离验证。

这是**离线核心，不是真实捕获器**：没有`/dev`/sysfs读取、ioctl、mmap、设备身份监听、文件写入或服务协调。`export()`只返回已经选择的目标记录的JSONL字节，不会自行落盘。也不是pcap/pcapng或usbmon文本格式解析器。

## 固定版本的源码核验

参考Linux v6.1提交：`830b3c68c1fb1e9176028d02ef86f3cf76aa2476a`，材料位于 `analysis/reference-source/linux-6.1-usbmon/`：usbmon文档、`mon_bin.c`、COPYING、GPL-2.0、API原始响应及取得记录。原文件许可保持不变，没有编译/执行内核源码。

最初文档下载成功，但下一次raw GitHub请求返回429；另一个公开镜像URL返回404。均有记录，没有自动重试循环。缺失文件随后通过GitHub contents API取得，保留原始JSON、校验base64长度和Git blob SHA1，并记录SHA256。**没有验证tag签名，也没有把这个参考版本当作Pi实际安装的内核。**

核验了10组关键契约：

1. 完整记录头64字节；`read(2)`/旧GET接口只有48字节，不能混用。
2. 头内固定宽度字段与compat ioctl指针/size_t是不同问题；不套用Mac的ioctl结构去操作32位Pi。
3. 内核可按环形缓冲大小的五分之一截断有效负载，`flag_data==0`仍不证明完整。
4. GET/GETX按`min(len_cap, nbytes)`复制数据，但复制出去的头仍可写着更大的`len_cap`，随后整条事件被移除。
5. `dropped`是自上次stats调用以来的**增量**，内核先清计数再复制给用户；stats读取失败不能假定零。
6. **`mon_bin_error()`分配记录失败时不增加`cnt_lost`**，源码甚至有明确注释。因此零dropped不是完整性证明。
7. E事件的length等字段被初始化为零，不能据此宣布该逻辑操作“实际传输了0字节”。
8. ISO的`len_cap`包括16字节描述符，稀疏buffer可长于actual，不能按bulk解释。
9. `@`填充记录只清头，填充体可能是旧环形缓冲内容，不能保存成目标数据。
10. 事件时间是实时时钟，且取时间在锁之前；不能用它重新排序，也不能把倒退当作单调采集时钟。

最重要的结论：本工具始终输出 `capture_complete: false`。`observed_records_consistent: true`仅表示**提供给解析器的记录在当前受限规则下自洽**，不证明所有内核事件、真实总线事务或设备数据都被捕获。

## 过滤、身份与原始证据

采用两步接口：

```text
select(已复制64字节头, 来源序号, 身份观察, 单调时间)
  ├─ 非目标bus/address或@填充：返回None，根本不访问负载
  └─ 目标：返回精确身份的Selection
commit(同一个Selection, 已复制负载, 身份观察, 单调时间)
  → 原始头/负载 + 诊断 + 配对
finish(最终身份/时间/stats) → 显式封存
export() → 仅目标证据的有界JSONL字节
```

- 先按bus/address路由，非目标负载不解码、不hash、不repr、不存入账本；测试使用“访问就抛错”的非目标负载，确认过滤发生在负载访问之前。
- 目标设备的全部接口记录可保留，SCAN数据仅按显式指定的bulk端点提取，不把EP0、EWS、PRINT或interrupt误当扫描图像。
- 身份包括epoch、重新枚举generation、bus/address、VID/PID、序列号、物理路径、configuration、扫描interface/alternate、IN/OUT端点、包大小和描述符快照SHA256。配置只读，字段不设猜测默认值。
- 身份/配置/描述符变化立即停止。**这些仍是调用者提供的观察，不是现场监测、认证或硬件证明**；usbmon头没有序列号，未观察到的同地址设备替换仍无法由本解析器发现。真实读取器的监测新鲜度、竞态与原子性尚未解决。
- 原始64字节头不重写；负载短缺保留实际前缀，不补零。超过`len_cap`的输入尾部不属于该记录，可能是别的环形缓冲内容，明确丢弃并标记，不混入目标原始证据。
- 原始记录和其编码一次性存入同一账本条目；返回被中断时保留两者，标明Selection尚未收尾且记录是否已存，不重复接收。
- JSONL有效负载只是base64数据，不执行USB setup、ASP命令、Python文本或其他捕获内容。

测试及演示的序列号、路径、描述符hash、内核名称和负载全为合成；没有使用真实扫描图像或真实捕获样本。

## URB配对和有限提取

- 每个实例固定一个设备/epoch；按URB ID追踪S与C/E，同一ID完成后复用有独立occurrence。重复的在途ID保持歧义，不猜哪次S对应C。
- 不匹配的C/E、未结束的S、端点/类型不一致、来源序号缺口/乱序、未知事件均保留事实并阻止成功提取，不扫描字节寻找“下一个看起来像头”的位置。
- 内核status保留原errno，**不映射成libusb transfer status**。E事件的actual是未知；C记录的length只作为“内核报告的actual”保存，不冒充真实总线确认。
- OUT的S只证明观察到提交字节；只有成功C、actual与请求一致且记录完整时才进入受限成功字节列表。短OUT或错误之后不把后续WRITE拼起来假装续传。
- IN允许合法短读及零字节，零不推断EOF。出错/超范围/截断的字节仍可检查原始证据，但不能成为成功流或像素。
- 同一端点同时存在多个URB时，仍按ID保存配对，但拒绝推断字节顺序。**正常的一个libusb传输也可能拆成并发URB**，当前保守限制可能拒绝正常捕获，不代表硬件出了错。控制EP0的两个方向视为同一控制管道，bulk IN/OUT分别处理。
- ISO只保留原始记录和描述符区域，不导出bulk字节。其他接口、未知扩展或歧义会保守阻止整个当前范围的成功提取。

`scan_chunks()`输出的是带提交/终止来源序号的观察字节块，**不是libusb transfer、ASP frame或图像行**。跨方向列表按观察到的提交序号提供来源索引，不声称是双向总线的实际字节时间顺序；不自动喂给失败的ScanBridge或像素消费者。

## 边界、预算与未完成部分

调用者必须明确给出记录数、编码字节数、单记录负载、在途URB、输入头数量及总时长限额；硬上限分别为100000条、64MiB编码、1MiB/记录、4096个URB ID、1000万个输入头、200秒。达到限制即标记不完整，不逐出旧证据或继续“修复”。首次和末次stats都必须明确提供，最多64次观察且为末次保留位置；增量丢失相加，未知保持未知。

预算是逻辑/编码限额，不是RSS上限，也不是Python可抢占的硬实时期限。程序同时持有原始和编码证据，Pi1内存/吞吐尚未测；控制者Thread检查不是安全隔离或系统级独占。异常之后可显式封存失败证据，不能恢复成功流。

**尚未实现：**

- 真正的GETX/MFETCH读取、环形缓冲偏移/边界验证、内核通知与身份变化监听。
- 独占创建的0700目录/0600文件、短写/ENOSPC/中断/进程崩溃下的持久化与校验。
- 实际内核版本对照、设备/服务仲裁、stats不确定性和捕获终止窗口的现场解决。
- 同端点多URB排序证据、libusb传输分组、真实ASP/像素离线回放。

因此，[捕获计划](../usb-contract/CAPTURE-PLAN.md)仍不能直接执行，也未请求或获得硬件预检/捕获/扫描授权。

## 验证、首轮与来源链

```sh
.venv/bin/python tools/validate_usbmon_offline.py
.venv/bin/python -m driver_reimplementation.scanner_usbmon_demo
```

最终[validation.json](validation.json)，运行目录`runs/20261107-075543-817236/`。

- 首轮52项：48通过、4个断言失败、0错误。修复了可重新赋值的配置、达到记录上限时丢失已选择头、stats没有给末次留位、summary暴露内部可变stats这四处缺口。首轮代码和日志原样保存。
- 后续增加明确描述符/配置/端点身份及记录提交中断测试，共56项。56项在仅复制4个运行模块/测试的临时目录通过，不需要任何native模拟库、Linux源码或HP文件。
- 用首轮代码和匹配的首轮metadata fixture复跑4项，得到4个预期断言失败、0错误。这四个测试方法与当前版本AST完全相同；不是构造签名不匹配或导入错误造成的“失败”。
- 自写C探针在**当前Mac 64位little-endian**验证64字节及全部字段offset，并与Python逐字段核对；Python另测显式32/64位来源和big-endian合成记录。**没有在Pi32位、Linux或Windows上运行。**
- 本轮新编译普通native模拟/内存库供719项回归，并编译上述布局探针。旧10/20/15/22个C场景使用上一阶段18份哈希核对后的普通/ASan+UBSan/TSan二进制重跑通过；**没有新做sanitizer构建**。故意错误对照也有预期诊断。检查器不覆盖本轮Python解析器、整个CPython/FFI、实际内核或USB。
- **62份原始证据、86份此前源码/工具/基线、12份历史验证JSON未变**；5条既有源码修订链核验。当前92份源码/工具/基线哈希与快照、3份新构建产物、18份旧native产物及10份Linux参考文件哈希记录完整。旧阶段报告与失败记录不覆盖。

整个打印/扫描驱动、Windows ABI、TWAIN/WIA、SDK算法、UI及安装卸载仍未完成；本轮没有替换HPLIP/HP插件或任何已部署组件。
