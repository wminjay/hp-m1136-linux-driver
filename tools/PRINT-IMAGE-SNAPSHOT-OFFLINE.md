# 私有fake DATA快照：落盘、关闭写端、只读核验，不执行

`driver_reimplementation/print_image_snapshot.py`接收已在内存中的不可变bytes，只接受已有5个历史ARM fake精确pin。它不读取任意源路径，不接收用户自选摘要，不接受生产产物，也不授予任何执行许可。

## 单次流程

`PrivateFakeSnapshot(parent_fd, directory_name)`借用调用者稳定的自有0700、只读/CLOEXEC目录fd；它不认证该锚点绝对路径、来源或用户批准，也不关闭借入fd。

`prepare(data)`只允许尝试一次：

1. 在任何创建前核验不可变字节/限定ELF/固定fake pin；生产或未知输入拒绝，不创建目录。
2. 以单一有界名称独占mkdir一个0700子目录。已存在即停，不打开/覆盖其内容，不改用其他名字。
3. 只读打开该目录，核对名称/身份/所有者/权限及空目录；先观察子目录、父目录两个fsync返回。
4. 独占创建固定`backend.data`（WRONLY/APPEND/CREAT/EXCL/NOFOLLOW/NONBLOCK/CLOEXEC，0600）。只在这一次自身创建边界允许目录size/times及nlink的0或+1变化（APFS会计入新增文件）；dev/inode/模式/uid/gid不变，且成员必须恰为该文件。之后冻结完整目录身份。
5. 有界短写推进，至多64个write调用，逐次核对实际大小、名称/fd和私有单链接属性；APPEND防止cursor偏移覆盖先前字节。这里是本地文件写入，不是USB补尾/重传。
6. 将这个新建文件改为0400，只读且**不可执行**。核验后依次观察文件、子目录、父目录fsync返回，并逐次复核元数据。
7. 对写fd只尝试一次close；只有观察到正常返回且未poison，才创建既有`FakeImageBinding`并读取核验。权限改为0400本身不会撤销已打开写fd，所以不能跳过此顺序。
8. 原始目录fd继续保留，独立核对写端创建的文件身份；既有绑定器保留两个只读fd。正常held时共3个自有只读fd，无公开转移/执行接口。

`check()`继续复核原身份和既有只读绑定，不重新打开写端、不重新同步/封存，不更新旧基线。`close()`先关闭绑定器，再对其他已知自有fd逆序各尝试一次；借入fd不动，文件/目录全部保留。

## 失败状态及边界

- owner thread、一次prepare、不可重入。任何失败永久停止；不自动retry/reopen/rollback/rename/unlink/rmdir/truncate，不修复权限，不覆盖既有数据。
- mkdir/open调用前记结果未知，观察返回才消除本次未知。普通错误也保守处理；没有目录不等于获得重试资格。
- write异常、非法计数或元数据不符保留已有字节；不因失败补写。`accepted_write_bytes`是被接受的调用返回计数，不是磁盘持久性或任何USB确认。
- `pending_checkpoint`表示某次fsync没有观察到返回；`checkpoints_returned`只列观察到的函数返回。完整字节或最后一次fsync返回不等于后续检查/close/读回完成，更不证明断电持久性。
- `mode_seal_returned=False`等不证明动作没发生。`writer_close_returned`专指正常制备顺序中、进入只读绑定之前的关闭关卡；失败清理时即使观察到close正常返回，也不把这一制备关卡设为true。清理不确定性另记`close_uncertain`，状态不是完整逐调用历史。错误发生后仍尝试必要的已知清理，不为保存诊断故意跳过。
- close前记未知、消耗尝试；不确定不重试，以免关闭复用的fd。其他已知关闭继续进行。KeyboardInterrupt/SystemExit在这些必要尝试后重新抛出；不承诺任意Python异步异常窗口安全。
- 取得结果丢失不猜fd；未知reader结果向外传播。需要专用进程/人工处置设计，不扫描或猜测资源。
- `known_fds_not_close_attempted=0`不代表全部资源已关闭。`readback_observed=True`也可只是较早成功的历史记录；当前`verified_and_held`仍会因poison/关闭变false。

输出始终`execution_authorized=False`、`executable_fd_bound=False`、`running_image_attested=False`、`dependency_closure_verified=False`、`power_loss_durability_proven=False`。状态对象是可构造诊断，不是权限令牌或线程/进程间原子回执。

## 明确未提供

- **不是可执行快照**，没有fexecve/execveat/spawn/handoff；0400也不是不可变封印，所有者仍可外部chmod，其他写者不在保证内。
- 同名目录存在期间可阻止同名创建；不是root-wide `parent.once`、批准ID消费、跨名字/新根防护或可信固定registry。另一个名字仍能创建独立DATA观察，不能据此重试未知打印。
- 借入锚点改名但fd仍是同一对象可以继续通过；未认证绝对路径。mkdir后查名/open也不是抵御恶意同UID置换的原子身份取得。
- 依赖合作私有目录、可信OS/标准库/编译器与固定源码；不抵御恶意同UID/root、ACL/mount/inode/fd复用、内部字段/自有fd修改。没有OS沙箱、硬截止、真实loader/递归依赖/运行内核或纸面证明。
- 没有Linux现场运行证据。本轮在Darwin验证；0/+1目录链接数关系模型不冒称Linux文件系统实测。

## 本机验证

```sh
.venv/bin/python -B tools/validate_print_image_snapshot.py
```

新专项正常及隔离`-I -O -B`运行；五个真实ARM文件只作数据输入。覆盖五个fsync位置的前/后效果错误、短/零/异常写、丢失取得/close、替换/链接/重入/线程及同名竞争。首次APFS目录链接数误判和测试辅助方法重名已保留，修正及回归单独记录。

验证器创建新的私有证据目录，保留源快照及成功/失败DATA样例，再调用**未修改**的既有绑定/ELF/包/全套验证器。旧回归仍使用固定摘要Mac fake；不新编译C、不执行ARM、不联系Pi、不访问私人文件/服务或真实USB。测试在tools独立记账，不改历史根目录1147项的计数/pin。
