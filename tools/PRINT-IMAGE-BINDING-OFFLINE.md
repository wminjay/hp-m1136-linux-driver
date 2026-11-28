# fake映像的只读文件绑定部件（本机离线，非Linux启动器）

`driver_reimplementation/print_image_binding.py`在先前bytes-only ELF检查之上增加POSIX文件读取/保留部件。它不创建映像、不改权限、不写日志/注册表、不启动程序、不加载库，也不提供公开fd转移接口。当前仅在Mac验证；并非Pi/Linux文件系统或fd-exec验收。

## 使用契约

`FakeImageBinding(parent_fd, directory_name, expected_directory=(dev, ino))`：

- `parent_fd`是调用者借出的、自己拥有的0700目录只读/CLOEXEC fd。调用者必须保持其生命周期稳定，不能并发关闭/复用；组件从不关闭它。
- `directory_name`是有界单一名称，拒绝路径、点段、NUL；具名子目录必须是自己拥有的0700目录，dev/inode与外部参数一致。
- 只读取固定普通文件`backend.data`，允许0600或0400，拒绝可执行权限、其他所有者、多硬链接、符号链接、FIFO及越界大小。
- 外部dev/inode参数仅是完整性输入，不是可信根来源或用户批准。借出锚点的绝对路径未认证；该锚点被改名但仍是同一fd对象时检查可以通过。

`acquire()`只允许尝试一次，打开子目录和数据文件，保留两个自有只读fd。open使用NOFOLLOW/NONBLOCK/CLOEXEC；使用pread有界读取、最多64次调用，不移动共享cursor。重核名称/fd、元数据及实际字节，再调用未修改的`inspect_pinned_fake`；仅5个历史fake数据pin可成功。

`check()`在同一实例仍正常持有时再次检查，不重新打开文件或刷新基线。目录身份/命名空间、文件inode/模式/所有者/组/链接数/大小/mtime/ctime、fd只读/CLOEXEC及实际字节必须一致；atime不纳入，避免正常读取自触发失败。子目录内其他命名空间变化也保守拒绝。父锚点允许无关目录项变化，仍检查对象身份/模式/所有者/组。

`status()`只返回诊断数据，可能观察操作中的过渡状态，不是线程间原子回执或能力令牌；成功也固定`execution_authorized=False`、`executable_fd_bound=False`、`running_image_attested=False`、`dependency_closure_verified=False`。

## 失败及关闭

- owner-thread、不可重入。跨线程/重入控制调用永久poison，不从错误线程或嵌套调用关闭正在使用的fd；正在工作的owner返回后停止并清理。若owner原本空闲，仍须由owner显式`close()`。
- 操作失败后不重读、不reopen、不刷新身份、不修复。已知自有fd逆序各尝试关闭一次，清理不依赖元数据/内容检查继续成功。
- open调用前即标记取得结果未知，返回并登记fd才清除；若返回丢失，不猜号码、不扫描或重试。即使普通open错误也保守保留unknown。
- close前标记本次结果未知、消耗关闭尝试；正常返回才清除本次未知，既有未知不清除。前置/后置错误均不重试，继续关闭其他已知fd；KeyboardInterrupt/SystemExit在必要的已知清理尝试后重新抛出。
- `close()`即使已经poison也可由owner清理。重复调用只是返回诊断，不再调用OS close，避免误关复用的fd。返回值的`close_uncertain`/`failed`不能忽略。
- `known_fds_not_close_attempted=0`不表示所有资源已关闭：未知取得或关闭仍可能保留资源。没有析构器、context manager或自动恢复；未知情形需要专用进程/另行人工处置设计。

这些是可信同步系统调用/合作目录下的应用状态机制，不保证抵御任意Python异步异常窗口。底层文件IO也没有硬截止。

## 不声称的能力

- 不是OS沙箱：预stat和NOFOLLOW不能原子保证在恶意同UID置换中只打开普通文件。ACL/mount变化、恶意写者、fd复用/内部字段修改、inode复用等不在保证范围。
- 保留数据fd不是可执行快照，更不是fexecve/execveat绑定或运行映像认证。文件仍不可执行，组件没有spawn/fileno/handoff接口。
- 检查是时点观察，不能阻止最后一次检查后的修改。
- 不创建`parent.once`、不消费批准ID、不协调其他观察者；两个只读观察者可以同时持有。不是固定registry提供者、全局锁或新根绕过防护。
- 没有真实授权、loader/递归依赖闭包、Linux父启动链、进程回执或服务维护策略；不连接真实后端。

## 验证

```sh
.venv/bin/python -B tools/validate_print_image_binding.py
```

新增专项独立存放于`tools/test_print_image_binding.py`，包括5个真实ARM fake数据样本、生产拒绝、元数据/替换/短读/重入/跨线程及unknown取得/close注入。丢失返回场景由测试夹具单独持有隐藏fd并收尾，不升级组件自身结果，也不代表生产可自动处置。

验证器建立新私有目录，正常/隔离`-I -O`执行专项，再调用未修改的上一Linux映像验证器，覆盖旧37项映像、39项包和1147/隔离34回归。旧回归仍用固定摘要Mac fake子进程；没有新C编译、ARM执行或Pi操作。旧验证器、计数和pins不改。
