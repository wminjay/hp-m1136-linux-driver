# USB完成契约与包边界阶段（无设备）

验证时间：**2026-11-07T19:22:03.861018+08:00**。本轮实际编写并运行了代码，不是后台作业声明。

## 成果及边界

新增原生C异步生命周期核心和Python bulk IN包暂存层。**这仍不是可部署USB后端**：新C核心没有接到Python/原有owner树，没有live libusb函数绑定、设备打开、claim/close、事件线程或设备身份验证。旧Python→ctypes→C内存后端仍正常，未改其代码。

- `driver_reimplementation/native/scanner_usb_async.h/.c`：使用真实libusb 1.0.26公开头文件编译；运行时函数表全部由自写测试替身实现。头文件内联填充函数参与编译，但没有链接/初始化/执行libusb库或HP DLL/plugin。
- `driver_reimplementation/scanner_usb_packets.py`：显式包大小、只对IN容量对齐、保留合法余量和错误诊断；无I/O。
- `test_scanner_usb_async.c`、`test_scanner_usb_packets.py`：原生内存与C回调执行、受限跨线程拒绝测试、合成USB字节；不是USB硬件测试。
- `tools/inspect_usb_contract.py`：9组带原文、行号和哈希的静态检查。
- `tools/validate_usb_contract.py`：新旧回归、检查器阳性对照、隔离构建、原始证据/历史链验证。

全套**579项Python测试（原550+新增29）通过**，无failure/error/skip。新增**20个C场景**分别通过普通、ASan+UBSan、TSan构建；其中有40组status/count组合及200次串行传输。旧15个C ABI场景和22个owner场景也分别在三种构建重跑通过。新C和29项Python测试另在临时隔离目录通过，新C隔离构建使用ASan+UBSan。

检查器覆盖自写C核心/测试及先前C内存实现，**不覆盖真实libusb库、内核、整个CPython/ctypes进程**。有限测试不证明全部调度、所有原生provider或全进程无泄漏。只有Mac arm64/Python3.13.5/Apple clang21实际运行；Python3.11仅语法检查，Linux/Pi/Windows运行与Pi1性能未测。

## 新确认的契约

版本范围固定为libusb 1.0.26，不泛化到所有后端/版本。

1. **submit成功不是I/O成功。** `io.c:1490`的submit将成功提交标为in-flight。Linux `submit_bulk_transfer`在第二个及以后URB提交失败时仍可返回0：先取消/收割已提交URB，最后回调错误。不能把“内部提交有错误”误记为零字节/无残留。
2. **cancel不是完成。** 返回0只接受请求；NOT_FOUND也可能是正在取消、已经完成但尚未处理回调。超时自身会走取消流程，可能有部分数据。取消不意味着scanner协议CANCEL，更不意味着RELEASE。
3. **callback标记不是整个事件调用已退出。** `usbi_handle_transfer_completion`在调用用户回调后还有尾部操作。libusb允许按其契约在回调中释放transfer；本实现采用更保守的外部控制者屏障：匹配回调返回，且独占事件调用返回以后，才允许复制/销毁及由上层考虑父资源释放。不能用“提交worker已join”替代此屏障。
4. **32字节逻辑读不应直接变成32字节USB buffer。** 已保存的2026-11-03描述符中SCAN OUT05/IN85最大包均为512。若设备在一个包中发出头+数据，32字节IN容量可能OVERFLOW。IN容量按显式max-packet向上取整；多出的有效字节保留，不当作padding、不静默丢弃。此次未重新查询设备。
5. **OVERFLOW的actual_length和buffer内容不能当作可信图像。** 即使count落在0..capacity内，也不认定有效数据/确认零字节。完整初始化缓冲快照可作为诊断，明确不是像素长度；zero-init防止诊断泄露旧堆内容，绝不以其尾部补图。
6. **macOS取消有设备侧副作用。** 该版本Darwin bulk取消经过AbortPipe及ClearPipeStallBothEnds，文档说明会发ClearFeature(ENDPOINT_HALT)，并影响同端点传输。因此新核心拒绝Darwin配置；不能将其称作纯主机本地取消，也不能擅自用reset恢复。正常Mac扫描仍经LAN到Pi，不受此离线设计限制影响。
7. **同步包装的timeout不是硬截止。** `sync.c`等待完成循环可继续处理/取消，不能据其参数证明调用必定按时返回。新核心每次只调用一次events，给正期限且最多30秒等待参数；同样不能抢占卡住的native函数/内核调用。

完整原文及哈希见本轮运行目录的`static-evidence.json`。Linux DISCARDURB路径核对不等于对所有内核/设备的副作用或完成时延作了证明。

## C核心契约

`ua_create/submit/pump/cancel/snapshot/copy_read/copy_diagnostic/destroy`使用opaque slot，显式借用非NULL context/device。固定控制线程必须一直存活到destroy；函数表、context、handle及user存储也必须继续有效。不能跨线程接管、强制pthread_cancel、longjmp出调用、卸载代码或绕过API释放。线程检查不是认证，也不能解决线程ID回收；本层不是中断安全ctypes ABI/注册表。

- 每slot只submit一次；OUT按原字节复制，不做512字节补齐、不附加ZLP、不补写短尾。
- IN逻辑1..65536，包大小显式且为1..1024的2次幂，物理容量最多65536。SCAN端点固定IN85/OUT05；参数不是实时描述符/身份的替代品。
- submit明确失败与BUSY/未知返回分别处理。已知未提交可确认本次零字节；BUSY/异常代码保留潜在在途，等待正确完成，不能假定未提交。
- 回调只保存状态/count和标记，不交付图像、不重发、不释放、不调用同步USB API。测试在回调已返回、events尚未返回的间隙，确认copy/destroy/重入均被拒绝。
- quiescent表示本slot按受信任函数表契约不再被I/O/回调使用，不表示控制命令成功、设备扫描锁释放或整个context全部资源安全。
- COMPLETED/TIMED_OUT/CANCELLED且count在界内时可保留累计count/读前缀。ERROR/STALL/NO_DEVICE/OVERFLOW/未知状态采取更保守策略：保留原始状态/count和初始化缓冲诊断，不导出可信像素或确定零字节。这是本项目策略，不声称libusb所有错误都没有有效部分数据。
- 有效完成事实先入账，再处理events错误/迟到/坏时钟；错误不覆盖已确认的quiescence/count。`ua_pump==UA_OK`只是本次观察没有新调用级错误，不是transfer/scan成功；faulted是粘性的。
- 在途时destroy拒绝，cancel最多尝试一次；不自动循环pump。低层C只给单次期限，**总恢复次数/期限仍需未来桥接层施加**；显式迟到观察不会刷新原transfer.timeout。
- 错误函数表不在安全保证范围。错误回调身份拒绝；字段/flags被异常改写时保守保留资源，并且回调一旦出现，不再对可能已自动释放的transfer调用cancel；无法建立屏障时也不再pump。未知回调永不结束可永久保留，不能声称必定回收。无进程注册表/库pin/最终析构清理；这些需在后续固定宽度ABI接线时实现。

## 包暂存与ACK归属

`ReadPlan`按对象身份绑定；只在原生完成屏障成立后接受完整初始化缓冲快照。正常结果返回不超过逻辑请求的prefix，保存最多packet_size-1的有效spill；消费现有spill后才允许新USB读。零读不是EOF。

错误/取消/迟到结果仍保存有效前缀、余量及原始诊断，但流永久failed；后续take/plan不可重放。未settled或畸形候选保留pending，正确迟到终态只能成为证据，不复活失败流。

**物理接收可能提前包含后续帧，逻辑分帧仍不读过一帧。** 不能把先前收到的ACK归到后来才发出的命令。未来backend必须调用`before_write()`：有pending/spill则拒绝OUT并保留证据，不自动丢弃或排空。这也会保守拒绝有缓冲事件时的协议CANCEL，不是完整生产取消策略。它检测不到仍在设备/OS队列中的旧ACK，不是wire job_id或全局独占证明。

合成测试覆盖单包包含两帧、头跨两次物理读、错误ACK保留但spill不回放，另有1000组seeded无损字节边界。framer两帧测试不执行中间命令写入，不主张提前ACK可用于下一事务。

## 来源、首轮及验证记录

下载仅为公共源代码，不含用户图像：

- `https://deb.debian.org/debian/pool/main/libu/libusb-1.0/libusb-1.0_1.0.26.orig.tar.bz2`
- 同目录`libusb-1.0_1.0.26-1.dsc`及`libusb-1.0_1.0.26-1.debian.tar.xz`。
- upstream压缩包SHA256：`12ce7a61fc9854d1d2a1ffe095f7b5fac19ddba095c259e6067a46500381b5a5`。
- Debian补充包SHA256：`fdf5de721b46c9f411f833f531176f93de9e2b15101d55a4bff36ea6af0e0226`。
- 两者匹配所下载DSC摘要，所审源码逐字节匹配压缩包成员；Debian补充包没有quilt patches目录。**DSC PGP签名未验证**，匹配摘要不是独立信任链或Pi当前安装版本证明。上游COPYING保留，本项目不改变其许可证，也不声称头文件为独立重写或两团队clean-room。

首轮C19场景通过，源快照及日志保留。首轮Python25测试中22通过、3项集成测试因测试代码错误调用不存在的`Frame.to_bytes()`报错；修正为既有公开API`to_wire()`，未修改旧核心。随后加入4项metadata/写前边界测试，最终29项通过。保留`python-first.log`、`python-reviewed.log`及`source-first/`，没有抹去失败记录。

进一步复查发现一个防御性漏洞：错误provider若在回调中把flags改成自动释放，初版虽拒绝destroy，却仍允许后续cancel触达可能已释放的transfer。现已禁止该后续操作及无可靠屏障时的再次pump，新增第20个C场景。使用首个完整运行的C/header快照加新测试，旧版本恰好在fake cancel的`t==f->transfer`断言失败（exit -6），断言先于解引用；不是结构布局不匹配或真的调用设备。当前普通/ASan+UBSan/TSan均通过。

这个故障样例模拟异常auto-free transfer后，**有意通过静态根保留一份无法证明可释放的slot/buffer直到测试进程退出**，没有强制free或伪造修复；不能宣称此套件全部分配归零。正确libusb用法的flags本应始终为0，这不是声称libusb会自行篡改flags，也不证明任意错误provider安全。

首个完整19场景结果保留在`validation-first.json`及`runs/20261107-030714-579540/`；最终为`validation.json`及`runs/20261107-032152-445931/`，新日志为`validation-reviewed-run.log`，旧快照预期失败见`before-fix-expected-failure.log`。可复现：

```sh
.venv/bin/python tools/validate_usb_contract.py
```

脚本每次新建runs目录，重跑旧测试而不调用会覆盖历史报告的旧验证器。**62份原始文件、68份此前源码/工具、9份历史验证JSON均未改变**，4条历史源码修订链仍核验。当前75份源码/工具哈希及快照、12份原生程序/库哈希、10份引用材料哈希留存。三种故意错误的sanitizer对照均产生预期非零结果，不混入正常测试通过数。

## 未执行、下一步

没有SSH/Pi接触、USB打开、服务更改、固件/设置写入、扫描、部署或图像上传。只下载了公共libusb材料。

下一步先离线接通新C核心的固定宽度ABI/保留注册表与包暂存层，并验证整个传输所有权及异常claim/close事实；不能把这份C接口直接当成ctypes ABI。真实libusb绑定及全部事件/context使用者、设备/队列独占和真实消息模板仍未验证。硬件捕获的分阶段、隐私和恢复条件见[CAPTURE-PLAN.md](CAPTURE-PLAN.md)，**计划不是授权，尚未实施**。

整个Windows包的打印编码、SDK算法、TWAIN/WIA ABI、UI/安装卸载等验收仍未完成；当前实机打印/扫描仍依赖HPLIP/HP插件。
