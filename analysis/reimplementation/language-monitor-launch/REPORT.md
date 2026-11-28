# 监视器自动状态程序启动链路（部分实现）

本轮把固定同目录状态程序的启动请求接到 NT 上层语言监视器。正常双向作业启用通知时，传入原有输入管道和打印机 ID；特殊请求、HTTP/共享通道及禁用通知作业不启动。可选界面失败不直接改变打印结果。**Windows 尚无经核验的执行，P04/G01 和完整驱动继续开放。**

## 实现与原包差异

- [启动器源码](../../../driver_reimplementation/native/language_monitor_launch.c)固定使用模块同目录 `m1136-status.exe`，显式传绝对应用路径、可写且自有的命令行和工作目录。保留 `inputPipe=... printerid=...` 参数；输入管道不含空格/引号/额外路径层，ID 为无符号十进制，路径上限 260 UTF-16 单元。支持目录空格和 Unicode，不支持 UNC/长路径。
- 优先捕获现有交互调用线程身份，否则使用本进程交互用户；只有 LocalSystem/session 0 可以经 WTS 请求当前控制台用户。拒绝其他服务身份、session 0 用户和身份/会话不匹配。控制台启动前再次核对会话；不声称消除了登录/切换竞态。
- 新工作线程检查自己没有模拟令牌；调用线程身份保持不变。不枚举 Explorer 或提取其他进程令牌，不显式启用权限、不修改桌面 ACL、不加载用户配置文件。为目标身份创建不继承服务环境的 Unicode 环境，指定 `winsta0\default`，`bInheritHandles=FALSE`。
- 只有本进程用户在 `CreateProcessAsUserW` 已知失败 1314 且输出全部未动时，才重新核对 SID/session 并重建可能被 API 改写的命令行，随后调用 `CreateProcessW`。调用者/控制台选择、未知创建结果不使用这一降级。
- 环境、令牌、子进程/线程句柄的释放结果单独保存。未知创建或清理失败保留状态和代码引用，不重试创建或强制终止线程/子进程。正常创建后关闭本方进程句柄，不等待独立 GUI 退出；创建成功不等于界面就绪或收到消息。
- ClosePort 在释放其他端口资源前最多等待本轮启动线程 5 秒；未退出返回 busy，后续 close 只重看同一线程。最终状态不明确则保留整个端口和 DLL 引用。新的打印作业仍可使用其正常打印资源，启动器不会重放未知请求。

原包 x86 `HPM1210LM.dll` 的 `FUN_10001fb0`、x64 `FUN_180002600` 以及 StartDoc 调用点提供了独立程序、输入/输出管道和 printerid 参数证据。原包含令牌/旧系统及 Explorer 选择分支；本实现改用上述文档化的调用者/本进程/WTS 路径，未声称逐分支等价。没有找到原状态程序具名进程单例的充分证据，因此不捏造单例契约；每个符合条件的作业可以请求一次，前一启动线程仍在运行时跳过新请求。

**仍缺原 `outputPipe`/控制总线、跨作业及持久窗口联调、全部按钮/图文/本地化与原 C++ ABI。** 现有文本状态应用继续使用修正参数切分模式，其源码和本轮 `m1136-status.exe` 与此前默认 EWS 通道版本相同。

Windows 服务使用独立用户进程的路径参考 [Interactive Services](https://learn.microsoft.com/en-us/windows/desktop/Services/interactive-services)；[WTSQueryUserToken](https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/nf-wtsapi32-wtsqueryusertoken) 只适用于满足系统权限条件的服务。环境、可写命令行、桌面访问/配置文件前置条件以及创建返回早于初始化，分别依据 [CreateEnvironmentBlock](https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-createenvironmentblock) 和 [CreateProcessAsUserW](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessasuserw)。本实现不更改权限来消除这些系统前置条件，不能仅凭模型宣称真实服务可以弹窗。

## 验证及可复建材料

- 本机最终五个 unittest 方法通过：49 启动器场景和 54 工厂场景各运行优化版及 ASan/UBSan，另六项用 ThreadSanitizer，共 **212 次模型执行**。含精确路径/参数、Unicode、最大 ID、身份/会话拒绝、控制台切换、降级命令行重建、创建失败/未知、清理失败、忙关闭和两个作业。线程/内存真实，Windows 身份、API、子进程及 spooler 为替身。
- 当前源码在 Pi ARMv6/32 位普通 uid1000 下经 GCC O0/O2 四次构建、206 个模型场景，共 215 条命令全部 wait 0；SSH wait 0、375.060 秒，stderr 为空。四个实际 ELF 另做只读收集和本地结构/依赖核对；这不代表 Windows API 或真实设备执行。
- 两架构四组构建的十个 PE 已核对机器类型、NX/ASLR、非 RWX 段、导入、导出及 x64 unwind。原监视器导出 1/2 和表布局不变，诊断导出 3 不变；新增 ordinal 4 `M1136LMPlanLaunch` **只生成计划**。工厂新增 USERENV/WTSAPI32 及文档化令牌/进程接口导入。没有原 ABI/安装验收。
- [68 项纯源码包](delivery/m1136-language-monitor-launch-source.zip)，181,619 字节，SHA256 `961d15cb627c7b26fe900506fd9ff5773a254e030c6cfd514f5ee7aa603bdcd5`（以 [源码复建清单](source-rebuild-result.json) 为准）。包内源码在新目录独立构建，**十个 PE 全部逐字节一致**。构建和许可说明见 [BUILD.md](BUILD.md)。
- `candidates/x86` 和 `candidates/x64` 配套同目录工厂、状态应用和两类探针。新的 `probe-media-v4.iso` 保持 37 个入口、122 个文件；只更新两组工厂并补齐同目录状态程序。14,231,552 字节，SHA256 `28a8d98051d7e8499ed26569a0eab70c14f3fa4ce21b444a3ed885be6a624414`，**未挂载、未执行**。入口探针只验证表和启动计划，不自动启动状态程序。

本机初轮测试把“失败线程创建调用次数”当作实际句柄数、把禁用通知作业当作开启通知作业；后来禁用通知测试还缺少替身设备回包，导致两次 45 秒超时，均保留原记录，修正的是测试预期/输入。首轮 Windows 工厂因 WTS 单元素元组漏逗号而链接失败，后已修复。首轮 Pi 被 GCC 的六处 misleading-indentation 警告拒绝，后格式化并重跑，未关闭警告。首轮 PE 检查错误要求完整常量必须连续留在二进制，后移除此不成立的编译器假设；命令契约由精确模型核对。测试介质准备两次因清单文件名/未生成文件失败，后使用真实 `tests-manifest.json` 完成，未触碰 VM。

## 当前边界

正式 VM 状态于 2026-11-27 09:32 UTC 只读观察仍为 `paused`。没有恢复、强制停止、挂载介质、执行探针、装驱动或更改签名策略。用户关于保留/强停测试机的待答选择没有被当作同意；Pi 任意操作授权继续有效。

本轮没有 root、USB 操作、打印/扫描实机动作、服务更改、文档采集或对外消息。Windows 实际 spooler、用户/服务/桌面/会话和应用就绪、错误/恢复、完整安装/卸载/回滚仍待测。独立扫描成图、SDK、旧平台与整个包的验收门槛没有减少，完整目标保持 active。
