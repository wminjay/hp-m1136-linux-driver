# 原生启动闸门：仅fake资格验证，不是生产准入

目的：补出一个实际原生子进程已经启动、但尚未进入旧checked事务的停点，让未来父控制器能在这个停点检查已启动进程和维护条件。不是再建DATA封存层，不是新增发送器或通用授权服务。

## 文件与现状

- `driver_reimplementation/native/print_fake_admission_main.c`：独立fake入口，通过重命名main包含**未修改**的`print_usb_transaction_main.c`；GO被完整接受后直接调用原main，仍在同一进程，不另exec后端。
- `driver_reimplementation/print_fake_admission.py`：`FakeAdmissionChannel`，只拥有匿名pipe端点、传递固定消息，不启动任何进程、不选可执行程序、不读取设备/服务。
- `tools/test_print_fake_admission.py`：15项Python通道测试和19项实际C fake场景。
- `tools/validate_print_fake_admission.py`：仅本机Darwin的构建、静态审核及资格验证；不是Pi脚本或新操作许可。
- [最终本地证据](../analysis/reimplementation/print-usb/fake-admission/20261117-024539-341123/REPORT.md)。旧Linux正常fake接线B已完成，但不覆盖这个新增入口/IPC模块。本轮Mac测试是审核后的私有路径执行，尚未验证Linux procfd与五个继承fd的组合。

旧Linux/Mac父控制器、允许的执行摘要、原生发送器/日志/受阻断main、生产构建脚本均未改。新入口必须定义`PU_OFFLINE_TEST`，禁止`PUJ_TEST_IO`；缺少fake宏会编译失败。仅靠选择hash、改plan的offline位或传GO不能得到生产能力。

## 固定协议与边界

两个独立的阻塞匿名pipe：child写READY/parent读；parent写决定/child读。每个方向恰好64字节，**随后必须EOF**。

| 偏移 | 内容 |
|---|---|
| 0..15 | `M1136FAKEGATE1`加两个NUL，专门的FAKE魔数 |
| 16 | READY=1、ALLOW-FAKE=2、DENY=3 |
| 17..19 | 必须为零 |
| 20..23 | 实际child PID，big-endian uint32 |
| 24..55 | 280字节plan的SHA256原始32字节 |
| 56..63 | 必须为零 |

只接受固定2807字节候选页的job/manifest pin，以及offline、TEST-M1136、bus1/address7、端口1.2、100/1000ms的合成计划。C在READY前还核对继承的registry/bundle、plan字节摘要及注册根dev/ino；READY**不声称job已由C读完、native journal已建好、USB就绪或已批准**。放行后原main重新核验plan/manifest/实际job，最后checked核心仍对实际发送缓冲区核验摘要。

C侧发现错误PID/hash/opcode/padding、截断、多余字节、没有完整有效决定的EOF、停止标记或其自身的pipe close错误时，不进入旧main。父侧丢失close返回与此不同，不能据此推断child没被放行。SIGPIPE在专用测试child内忽略，失去READY读者变成错误而不是信号杀死。有效GO即使已完整到达，也要等GO writer关闭所产生的EOF；close本身可能因此释放child，不能当成纯粹无副作用的资源回收。

## 调用顺序（控制器内部API，不是打印命令）

1. 调用者先验证固定fake映像、保存输入并永久消费其尝试根；这里的IPC类不提供注册根/执行身份/真实批准。
2. `FakeAdmissionChannel(capsule)` → `prepare()` → `mark_spawn_attempted()`；最后一步只返回两个**IPC** child fd，记录启动可能性，不证明Popen真的发生。
3. 调用者Popen一次，明确继承所需目录/映像和这两个pipe fd；把返回的child对象立即保留。不要把READY等待塞进一个可能抛异常、却还没返回child对象的spawn包装函数。
4. `child_started(child.pid)`关闭父侧不需要的child端副本；`receive_ready()`要求固定消息和EOF，并核对调用者所报告的PID/plan pin。
5. 未来完整控制器应在这里进行实际进程/依赖、批准和维护核对，持久记录决定意图，才调用`decide(True)`。本模块的布尔值仅是fake协议决定，**不是这些检查或真实用户批准的替代品**。`decide(False)`或`abort()`拒绝未发送的放行。
6. 无论日志、检查或决定发送是否失败，先`abort()`关闭剩余已知pipe端点，再对已知child调用一次wait。否则保留着GO writer直接wait，可能使双方一直等待。
7. `abort()`对每个已知端点只做一次close尝试，不抛close错误掩盖其他清理；必须检查返回的`ChannelStatus.failed/close_uncertain/acquisition_uncertain`。已尝试close的fd不再次使用/关闭，不猜未知取得的fd。

`allow_may_have_been_delivered`在尝试写ALLOW后就保持true，即使write或close的返回丢失；已返回的字节数不证明child读到，也不能撤销已交给pipe的完整GO。`pending_known_descriptors=0`仅表示没有尚未尝试关闭的已知端点，不证明未知取得/关闭已解决。

无timeout、kill、重新spawn、wait重试、解锁或析构器I/O。I/O调用数/消息大小有界，但阻塞read/write及外层wait没有硬时间上界；`request_stop()`只置位，不能保证立即唤醒阻塞read。plan的call/total预算属于原发送器，不覆盖此闸门、磁盘I/O或外层wait。协作OS/单控制线程/调用者不篡改内部fd的假设仍适用；PID和pipe不是运行映像认证，也不防敌对同UID/root。

## 后续接线与仍未实现项

后续[READY/GO父流程集成](PRINT-GATED-PARENT.md)已用新控制器/新日志格式接入本模块，复用旧Linux helpers；首字节GO之前的file/root同步返回、立即保留child及先清pipe再wait已有Mac实际组合验证。旧控制器与本模块未改。Linux五fd/procfd仅模型，新ARM gate执行允许表为空，不是Linux新组合或生产准入已通过。

- 真实用户批准/固定注册根提供者，以及它与固定作业、真实目标、预算和生产产物的绑定。
- 后续父流程已接入已知child的有界stat/maps/exe元数据观察，见[有限proc观察报告](../analysis/reimplementation/print-usb/child-maps/20261117-144131-908590/REPORT.md)。它只有本地模型证据，不验证映射内存或持续运行身份；本IPC类本身不承担该读取，维护状态检查仍缺。
- 新父控制器已经记录READY、固定fake文件检查、决定意图与write/close事实，并在第一字节GO之前观察file/root同步返回。仍缺真实批准/进程/维护检查；完整帧不能证明同步返回，不能事后根据close记录猜是否放行。
- 非fake原生stdout、失败、实际wait与人工结果处理的生产接线。当前严格正常fake收据不能直接用于生产。
- 新代码适用的Pi构建/fake验证及另批C/D；本轮没有任何Pi联系或生产后端执行。

验证器中的各目录是独立、明确的本地合成实验，不是对未知设备作业换根重试。失联场景通过关闭pipe端点制造EOF，没有强杀父/子进程；遗失close返回由Python在真实close之后注入异常，并非声称内核真的返回了close错误。
