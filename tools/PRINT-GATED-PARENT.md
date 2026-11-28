# READY/GO 接入父流程：仅 fake，Linux 组合仍未实测

`driver_reimplementation/print_gated_parent.py` 的 `GatedFakeController` 复用既有 Linux 父流程的目录、快照、fd、procfd 与清理 helpers，接入未修改的 `FakeAdmissionChannel`。旧 Mac/Linux 控制器、原生入口/发送器/journal、旧执行允许表均不改。

**现有执行资格仅包含此前审核的两个 Darwin gate 产物。新 ARM gate 已在 Pi [编译并静态审核](../analysis/reimplementation/print-usb/gate-b1-pi/20261118-134649/REPORT.md)，但不获执行资格，`LINUX_GATE_BUILDS` 仍为空。** Linux/procfd 分支有五 fd 参数与控制流模型测试，但现在不能通过公开 API 在 Linux 启动。不能加入旧 ARM CLI、生产产物、任意调用者摘要来填补缺口。下一轮 Pi 操作仍需单独申请。

## 已接通的顺序

1. 私有根排他创建永久 `parent.once`，同步文件/目录；不因成功或失败删除、换 ID、解锁。
2. 核验固定合成 plan、候选 job/manifest 与已审核 fake 映像。Linux 分支要求源文件为 `0400`（B1 在 Pi 上保留的模式），不 chmod、不执行原件。只有通过构建资格及字节核验才能创建新的 `0500` 私有执行快照；关闭 writer 后保留 readonly fd。接受源文件模式不授予执行资格。
3. 准备两条阻塞 pipe；记录 spawn 意图。Popen 明确传入 root、bundle、image、READY writer、decision reader 共五个 fd。
4. **立即保留 Popen 返回的 child 对象**，再写启动返回记录、接收 READY。不得在还没有把 child 返回给控制器的 spawn helper 内等待 READY。
5. READY 后复核私有 plan/job/manifest/映像文件、native journal 初始缺失与尚无 stdout/stderr。Linux 分支另复核既有库文件，并调用 `print_child_maps.observe_known_child()`：只对已保留child读取有界stat/maps及exe元数据，核对生命周期与三项固定映射。该有限观察只有本地模型证据，**不是映射内存认证、真实批准或服务维护检查**。
6. 写入 `decision-intent`，必须观察到文件与目录 fsync 都返回，以及元数据检查完成；然后再次复核文件与停止状态，才能尝试写决定的首字节。布尔决定仅作用于固定 synthetic fake。
7. 保留写入已返回字节数、writer close 返回及可能已交付事实。任何错误后先关闭剩余已知 IPC，再对已知 child wait 一次，即使日志已坏也如此。
8. 实际 wait、stdout/stderr、native journal、收据判断与父日志最终 close 分开记录。已知 native fake 正常完成可以与父结果 `unknown` 同时存在。

## 新日志，不改旧解释器

- policy：`m1136-gated-fake-parent-policy-v1`；显式 `allow-fake` 或 `deny-fake`，不是用户授权。
- 日志魔数：`M1136GATEDPARENT\x01`，execution kind：`audited-gated-fake-only`。
- 仍使用旧有界写入/元数据/同步 primitives：64 KiB 父日志、4096 字节 payload、最多16帧。stdout/stderr 的64 KiB仅是读回限制，不是OS文件大小配额。
- 正常路径11条：
  `reserved → prepared → spawn-intent → spawn-returned → ready → checks → decision-intent → decision-returned → child-returned → receipts → end`。
- 失败前缀可以追加 `end(status=unknown)`；日志本身已失败则不能追加。提前出现的正向 END 被拒绝。
- `inspect_gated_parent_journal()` 只检查所选结构、顺序和摘要链；不核验全部字段关联，不从完整意图帧推断 fsync 返回、GO 写出、真实授权或进程结果。
- 新旧格式互不兼容；它们共享同一排他叶名，因此旧/残缺/新格式占位都阻止第二次启动，而不是被修复或覆盖。

结果独立保存 `decision_intent_checkpoint_returned`、`decision_returned`、channel 状态、实际 wait、native presence、receipt observation、文件与 IPC 的 close/acquisition uncertainty。正常 fake 与明确正常拒绝分别是 `fake-normal-observed`、`fake-denied-observed`；其余保守为 `unknown`。所有结果始终 `safe_to_retry=false`、`production_authorized=false`、`device_print_verified=false`。

特别注意：完整 GO 写出但返回丢失时，`accepted_decision_bytes=0` 仍可能伴随实际 fake 完成；关闭 writer 可以提供所需 EOF，**abort 不能撤回 GO**。完整意图帧也可能伴随 fsync/append 返回丢失，而控制器没有发送任何 GO。这两类不能混同。

## 本地验证

```sh
.venv/bin/python -B tools/validate_print_gated_parent.py
```

只在本机 Darwin ARM64运行，复用固定的普通和 ASan+UBSan gate 映像；先复核字节、20个 strong fake libusb 定义、旧 main 别名及动态依赖/导入，禁用 core。不编译 C、不执行 ARM/生产程序、不联系 Pi，不访问 USB/CUPS/eSCL 或用户文档。

[最终证据](../analysis/reimplementation/print-usb/gated-parent/20261117-131321-708880/REPORT.md)：32普通/32 sanitized（每组14模型+18实际本地 C 场景），14优化模型，115相邻回归；均无失败/错误/跳过。不是新全套1147、Pi Python3.11或 Linux 五 fd 实测。

专用 owner 线程、合作目录/OS、不篡改内部状态/fd、信号处理只置 stop 标志等假设保持。无析构器 I/O、kill、超时后的重启、未知 close 重试或根解锁。阻塞 IPC、磁盘同步、原生调用及外层 wait 没有硬截止时间；plan 预算不覆盖闸门。路径/hash/inode/PID/pipe、日志字节及已返回 fsync 都不是全局独占、运行认证或断电持久性证明。

## 后续有限proc观察增量

[实现与模型证据](../analysis/reimplementation/print-usb/child-maps/20261117-144131-908590/REPORT.md)：新增22专项/22优化模型，原32普通/32 sanitized、14优化与115相邻回归重新通过。只对READY处尚未写决定的已知child读取固定proc条目，不枚举其他进程、不读memory/environ/map_files、不从maps路径打开文件。每轮两份maps/stat观察须一致，GO意图后第二轮也须匹配；未知映射或I/O失败即拒绝，不提权、不自动扩展白名单。三文件及特殊映射profile未在Pi确认，合法预加载库等也可能导致拒绝。日志保留摘要与选择性事实，不保存原始maps全文，不作独立原始记录重建或持续身份认证。

## 剩余工作

1. B1 的 ARM 构建/静态审核已通过；准备并另批 B2，以该固定的 fake gate 验证 Linux procfd＋五 fd＋READY/GO＋映射检查＋新日志组合。旧三 fd 的 B 与只编译的 B1 均不覆盖这次运行。
2. 有限exe/stat/maps观察已接入Linux分支，但尚未在Linux/ARM执行，不验证映射内存或完整ELF加载语义；需要实际资格验证与明确的身份信任边界。真正批准、固定根/实际目标/预算、维护窗口绑定与维护执行器仍缺。
3. 独立的非 fake 结果接线及另批 C/D。生产仍拒绝 `production_policy_not_enabled`，旧路由仍拒绝 `audit_required`；本 API 不提供解除守卫的方法。
