# 合作根内一次性fake DATA准备（不启动）

`driver_reimplementation/print_sealed_preparation.py`把一次永久占位与既有`PrivateFakeSnapshot`串起来。仅本机离线开发；没有进程启动、fd handoff、USB、打印、恢复或新的授权来源。

## 协议

`SealedFakePreparation(root_fd, expected_root=(dev, ino), attempt_id=64位小写hex标签, directory_name=有界单段名称)`借用自有0700、只读/CLOEXEC根fd，调用者必须保持其存活/私有/稳定。参数、inode和标签是完整性输入，不是真正用户批准或可信根提供者。

`run(data)`仅尝试一次：

1. 检查借入根身份/所有者/权限/flags。
2. 对固定`parent.once`执行RDWR/APPEND/CREAT/EXCL/NOFOLLOW/NONBLOCK/CLOEXEC的0600创建。**任何已有对象都拒绝**：空/残缺/其他格式文件、目录、链接或FIFO；不读取或采用其内容。
3. 写入有界、规范化、带SHA256的单条准备意向，最多64次正向短写；按fd和名称检查单链接/身份/大小，完整读回，冻结元数据。
4. 依次观察占位文件、根目录fsync返回，前后检查身份/内容。两个检查点都完成之后，才调用既有快照部件。
5. 既有部件核验五个固定fake字节之一，独占创建新的0700子目录/0400非执行数据文件，完成其自身5个同步关卡、关闭写端并只读核验。
6. 检查占位仍未变化；对已知快照调用一次close，再检查占位；最后对占位fd调用一次close。正常返回时自有资源均已观察到关闭，借入根fd不关闭。

成功也不删除占位。相同根更换标签/快照名称仍拒绝。未知结果、错误输入乃至输入不是bytes，都可能已经永久消耗该根——输入分类位于占位之后，这是故意的保守策略。

## 单条意向不是完整事务日志

占位格式`M1136PREP\x01` + BE32长度 + 规范JSON + SHA256，整体≤1024字节。JSON只含format/scope/root/attempt_id/directory；**不认证待写映像，不包含最终结果、批准或USB目标**。

`inspect_preparation_seal(bytes)`仅检查结构、规范编码/类型/范围/摘要；构造或篡改后重新计算摘要仍可得到有效数据。即使字节完整，返回也始终：

- `reservation_acknowledged=False`
- `snapshot_observed=False`
- `safe_to_retry=False`
- `execution_authorized=False`

不能从占位解析出文件/目录fsync、快照调用、最终close或进程退出是否返回。这里只新增准备意向，不冒充native/旧父进程日志或持久结果收据。

`parent.once`名称与旧Mac fake父控制器一致，使双方的O_EXCL存在性检查互相阻断；**格式不同，不支持跨格式继续或接管**。测试验证已有旧前缀也拒绝，以及旧控制器相同open flags会拒绝新占位；本阶段没有通过旧父控制器实际启动任何新程序。

## 失败与清理

- 未观察open返回，保留`acquisition_unknown`，不猜fd。未观察写入返回/进度合法性，保留`write_uncertain`，不补写、不截断。
- fsync前记录`pending_checkpoint`，只有返回才进入`checkpoint_returns`。两次占位同步中任何失败都不调用快照。
- 快照调用返回丢失时，已有快照对象仍获得一次必要close尝试。快照内部可能已完成读回，外层` snapshot_prepare_returned`仍为false；不能升级丢失的返回。
- 复合close前消耗一次尝试；异常、错误类型或过早的held返回都保留`snapshot_close_unknown`，不重试。其他已知清理继续；底层已知资源数0不等于全部资源已关闭。
- 最终占位close普通错误可使`run()`**返回failed状态而不抛异常**。调用者必须检查`preparation_completed`、failed和未知字段，不能把正常Python return当成功。
- KeyboardInterrupt/SystemExit在其余必要的已知清理尝试后传播；没有任意异步异常窗口或硬IO截止保证。
- 单owner thread、不可重入。外线程/嵌套控制会poison，不在活跃owner下面关闭资源。快照子步骤没有外层撤销回调；若在子步骤中poison或占位被改，检测可能在该调用返回后发生，之后停止并清理。不是对并发恶意写者的逐操作防护。
- 没有unlock/resume/retry/rollback/context manager/destructor。已有文件、目录、权限均不修复；所有现场保留。

## 边界

- 仍是**不可执行DATA**，没有Linux fd-exec、父启动器、继续执行接口或公开fd转移。
- 只约束同一合作根、采用此控制器/同一占位协议的调用。**不同根可以各自成功，直接调用低层快照部件也不受占位拦截**。不是全局设备锁、可信固定registry或生产全局准入。
- 根锚点被改名但fd身份不变可以通过，绝对路径未认证。调用者给出的dev/inode和标签不是真正授权。
- 信任合作OS/目录/标准库和稳定描述符；不抵御同UID/root、ACL/mount/inode/fd复用、内部对象修改、证据删除。文件/目录fsync返回不证明断电持久性。
- 状态为可构造、非原子诊断，不是能力令牌。`root_released`、`safe_to_retry`、执行授权、可执行fd绑定、运行映像/依赖认证、断电证明均永远false。
- 只在Darwin验证；Python3.11语法检查不是Linux/Pi运行证据。旧B许可已消耗，现场动作仍需另行批准，生产阻断不变。

## 本机验证

```sh
.venv/bin/python -B tools/validate_print_sealed_preparation.py
```

专项和隔离`-I -O -B`分别运行32个测试方法，包含两个独立Python进程/不同标签和名称竞争同一根，只有一个进入快照准备；并保留输入错误、部分写入、同步/返回丢失及关闭未知等本地样例。单元夹具可单独清理注入时已知的隐藏资源，不能据此升级控制器结果。

验证器调用未修改的既有快照/绑定/ELF/包及全套回归。仅重用固定Mac fake/sanitizer旧产物，不新构建C、不执行ARM、不联系Pi、不读取私人文档；新测试在tools独立计数，不改历史1147项的定义。
