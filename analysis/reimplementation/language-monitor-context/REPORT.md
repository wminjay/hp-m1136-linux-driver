# 语言监视器：状态上下文与晚连接初始化

**NT 上层监视器现在会先发打印机/端口身份消息，新连接也会先收到保存的上下文，再接收后续通知。模型、构建和源码交付验证通过；Windows 执行仍为零，完整驱动未完成。** 自动启动状态程序、原 C++ ABI、真实 spooler/UI/安装及设备验收没有因此关闭。

## 修复内容

此前工厂只发 Begin/Document/状态/EndDoc 消息，状态控制器没有收到用于打印机设置及 EWS 查询的队列/端口身份。修改前 `before-regression/` 的实际合成通知测试以 SIGABRT 失败；旧实现只生成八个管道消息块，缺少身份头和载荷两块。

当前 `lmi_context()` 复制 UTF-16 名称，按原 ZLMS category 0/subcode 1 输出：port+NUL、printer+NUL、四个零字节。原两架构常量和文件摘要见 `source-facts.json`。工厂在启用普通双向状态通知的 StartDoc 中注册上下文；特殊/HTTP/禁用路径清除它。已连接客户端立即接收，新客户端在加入投递列表前完成重放。EndDoc 只清除相同 job ID 的上下文，旧作业的延迟结束不清除新作业上下文。

绑定列表、复制、重放、发送帧和释放均受现有 broker 锁保护。已知写失败丢弃该客户端；未确认的 I/O/清理保留原 OVERLAPPED、缓冲和句柄并阻断 broker。还修复了安全描述符释放失败返回负数、被 BOOL 风格调用者误判为成功的问题。

新增测试进一步复现停止竞态：停止在重放期间到来时，初版仍会继续重放并发布新客户端。`stop-before-regression/` 保留两个失败时序；当前在每个上下文之间和发布之前检查停止状态，两个时序均通过。

原启动器的有限轮询/重试在这里采用保存/重放策略；没有声称两者时序完全等价。自动启动器本身仍未接线，尚未执行原程序跨用户/会话启动行为。独立状态应用当前仍需另行启动。

## 私有接口与 Windows 准备

内部结构更新为 ABI 2。独立 IPC 测试 DLL 改名为 `m1136_language_monitor_ipc_v2_partial.dll`，必须与匹配头/客户端配套；既有私有序号 1–54 保留，`M1136LMIpcContext` 追加为 55。稳定序号不代表旧结构布局可以混用。原 MONITOR/MONITOREX 和原监视器入口名保持不变。

两架构 IPC 与工厂共四组、八个 PE 构建通过。结构检查确认体系、导入、导出、内存节和 x64 展开；没有 HP 软件核心导入。Windows IPC 探针新增实际本地管道晚连接/身份字节检查，使用有界重叠读取，不提交作业或打开真实打印机；尚未执行。首次客户端缺少 freestanding `memcpy` 实现的两项链接失败保留在 `build-results.json`，恢复在 `build-retry.json`，最终四项在 `build-final-results.json`。

新的 `probe-media-v3.iso` 仍有 37 个入口、120 个文件，只更新四组 IPC/工厂二进制，其他组保留前版产物。介质为 14,094,336 字节，SHA256 `45f9219a00678f5aa38b6700603dff0d0781ad2b6ac13cc5d2a294bf981640a2`，没有挂载或执行。Windows 测试机正式接口观察仍为 `paused`；本轮没有恢复、强制停止、安装或改签名策略。

## 实际验证与源码包

- 本机：七项 unittest 方法通过，共 **217 场景运行**（上下文优化/ASan+UBSan及五项 TSan 共53，既有 IPC72、工厂92）。真实 pthread 配合替身 Windows API；原解码器及控制器实际参与，Python 独立构造头/UTF-16字节。正常、中文、边界名称、复制/替换、晚连、多绑定、并发、旧作业结束、停止和错误清理均覆盖，原生 EWS 回调仅为替身。
- Pi 当前修订：普通 uid1000、ARMv6/32 位 GCC O0/O2 六项构建、**212 场景/225 命令**全部实际返回0，无 stderr。严格主机密钥 SSH 收据在 `pi-model-v3/`。约504.5秒为构建/模型全流程，不是驱动性能或设备延迟。此步骤没有 root、真实 USB/打印机服务调用或服务改动。
- 独立取回六个实际 ELF，摘要匹配，ELF32/ARM 及标准系统动态依赖由本地解析核对；`pi-model-v3-collection/` 仅做只读收集，没有重跑测试。Windows API 在 Pi 上由本项目替身实现；这些结果不证明 Windows ABI/系统行为。

Pi 包装器的首次本地 AST 预检失败未连接 SSH，记录在 `pi-model/`。随后 v2 实际完成44个旧修订上下文场景，在第一项 IPC 输出比较时因大小写不符退出；v2 收据及只读取回记录保留，不计入当前修订通过。最终 v3 使用当前源码及正确的输出比较，全部完成。

[纯源码 ZIP](delivery/m1136-language-monitor-context-source.zip)含49项源码、测试、构建说明与 GPL-2.0 全文；136,616字节，SHA256 `ef36e121433a1173ee5b0920c4ddb30b87f552426cb09e33e21b3eb8fc0ec961`。没有原厂二进制、编译PE、工具链、OS介质或凭据。从 ZIP 排他解包后独立复建四组八个 PE，全部逐字节一致，见 `source-rebuild-result.json`。这只是对应组件的源码交付。

`verify_final.py` 仅核对本地材料；结果与当前源码/材料摘要分别在 `final-check.json`、`current-source-pins.json`、`evidence-pins.json`。完整 P04/G01、原进程总线/启动与会话权限、跨作业窗口生命周期、Windows真实读写/取消/恢复、SDK/UI/安装及独立扫描仍按[全范围矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)推进。此前 Windows 强制停止与非敏感扫描原稿状态仍待答复。
