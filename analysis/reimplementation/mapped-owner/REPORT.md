# 匿名共享映射与独立worker：原生生命周期实验核心

验证时间：**2026-11-08 11:39:36 +08:00**。

**24个原生场景通过；全套828项Python测试通过（原820项＋8个集成方法），无失败/错误/跳过。** 这8个方法组织运行24个原生场景，不将其称为24个新增Python测试。

## 实际运行与明确边界

新增 `driver_reimplementation/native/scanner_mapped_owner.h/.c`，在独立自建C可执行程序中真实运行：

- 匿名 `MAP_SHARED`、`fork`、父进程 `mprotect(PROT_READ)`；
- 自有子进程写入8192字节合成模式，release/acquire原子发布及确认消息；
- 无名称的本机 `AF_UNIX socketpair` 通信，不监听端口、不访问LAN；
- 精确owned PID的 `waitpid(WNOHANG)`、借用票据、复制、munmap及端点关闭。

**不是usbmon/Linux provider，未接到上一阶段InjectedReader。** 没有USB/usbmon、netlink、sysfs、Pi连接、捕获、新扫描、服务变化或部署。原始数据只有合成字节，不是页面或原始设备记录。

本例唯一写入者是自有子进程。**子进程退出只能证明这个自有writer结束，不能证明内核usbmon生产者、DMA、USB请求或扫描器资源结束。** 真正provider不能直接用本例waitpid结论替代内核生命周期。

## 生命周期规则

1. `mm_open`仅允许在专用、单应用线程的可执行程序中调用；**不能直接通过ctypes在任意CPython进程里fork**。不提供自动编译/加载、后台daemon或finalizer。不得从signal handler重入API，不支持外部longjmp。
2. 每个可执行进程同时只允许一个owner。否则第二次fork会继承第一个owner的映射/端点，扩大未计入的使用者。调用者也不得引入未跟踪的额外fork/映射使用者；测试中的辅助进程都另行等待。
3. 子进程的映射可写，父进程的映射改为只读；子进程后续写入真实可见。借用者只能拿到有界副本，不导出映射指针/memoryview。
4. 每次fill只有一个提交，pending时不重复提交。子进程先完成字节写入和原子发布再回确认；确认只意味着该合成写入完成，**不是子进程终止**。
5. 最多16份有效借用票据，编号在同一可执行进程内单调且不复用，跨owner也不重置；不是认证或跨进程安全ID。借用未归还时不允许下一次fill。
6. 显式 `mm_request_stop` 关闭本地命令/gate的写方向，使子进程观察EOF后退出；**不自动打开测试gate，不把请求返回当作退出回执**，不重试不确定请求。
7. 必须有自己取得的、匹配PID的waitpid回执，且所有借用均已归还，才允许父进程munmap/close。`ECHILD`不等于已取得回执，即使测试外部代码确实先wait了它。
8. 子进程已终止但尚有借用时继续保留父映射；最后一份有效副本复制/归还完成后才能销毁。子进程被杀或在pending时退出，不把原操作升级为成功。
9. 已尝试但失败/不确定的close不再重试，避免fd复用后误关别的端点。munmap失败也不进行盲目重试；不靠期限强制释放。
10. owner存储必须保持有效到明确dispose；失败/未知状态不支持重置或重新初始化。有意隔离的测试对象保留至该测试进程退出，不声称全进程资源归零。

这些是自建worker、匹配PID和已登记借用者范围内的规则，不是系统级排他性、安全沙箱、所有调度证明或生产捕获器的完整资源树。只读父映射也不是Linux usbmon的VM_MAYWRITE等内核机制复刻。

## 场景与发现的缺陷

普通构建24场景覆盖：完整拷贝、200代连续写/借用/归还、held gate、确认不等于退出、借用阻止写、旧/跨owner票据、16票据上限、溢出/边界复制、退出请求与回执分离、退出后仍有借用、held时停止、真实SIGKILL、真实SIGUSR1打断poll、控制线程/进程拒绝、丢失waitpid回执、重复初始化、真实只读页写入故障、单owner限制、序号上限、pending时子进程死亡、重复reap，以及失败close之后fd编号复用。

首轮19场景中18通过，跨owner票据碰撞失败。随后保留的两个反例再次使首版核心断言失败：

- 旧owner释放后，新owner会重新发出编号1，误接受旧票据；改为进程生命周期不重复编号。
- 原实现允许同时创建第二个owner；改为单活动owner，避免未跟踪的跨worker资源继承。

新增close边界测试又暴露一个**错误码分类问题**：旧实现已经阻止再次close，但把`STATE`拒绝折叠成`SYSTEM`。已修正返回原因；**没有把这个失败描述成实际重复关闭或use-after-free**。此时对应源码另存`source-before-close-result/`，没有覆盖首版。

最终验证重新编译旧核心及对应旧快照，用相同回归case正文运行，3个预期断言失败均保留。普通构建全部24场景成功。

## 检查器与Python集成

- 新编译普通和**ASan+UBSan**原生程序。ASan+UBSan通过23个场景，包含200代连续操作。
- `readonly`场景故意让辅助子进程写只读页，由普通构建核对SIGSEGV/SIGBUS；它**明确不在ASan+UBSan的23项内**，不是静默跳过。
- 没有新TSan构建；不以TSan或ASan推导跨进程共享内存无竞争，更不证明内核、真实USB、全部CPython或任意provider安全。匿名mmap的全部越界/生命周期问题也不是仅凭ASan即可证明。
- 之前10/20/15/22个C场景在哈希核对的普通、ASan+UBSan、TSan产物重跑；3个检查器故障控制保持预期诊断。
- Python只启动明确指定、核对SHA256的自建测试程序，不在CPython中fork。8个集成方法在独立目录运行通过，需1个测试文件及明确原生产物，不需运行包、HP文件或Linux参考源码。
- 测试超时属于失败，不是进程/映射回收回执。生产核心没有自动kill；测试SIGKILL仅针对自己拥有的合成子进程，绝非设备恢复手段。
- 在`stolen-reap`和`uncertain-close`场景，有意保留不能安全退休的owner元数据至测试进程退出；这不是“所有东西都已回收”。

执行环境仍为Darwin arm64/Python3.13.5、Apple clang；Linux/Pi/Windows未运行，Pi1性能和内存未测。Python3.11仅语法检查。

## 原始材料与历史保全

106份先前源码/工具/基线全部未改，本轮没有旧核心修订。62份原始证据、15份历史验证JSON、既有6条修订链均核对。当前111份源码快照、4份新构建/回归产物、22份先前原生产物、25份参考资料、6份首版源码及3份close问题快照均有哈希。

开发阶段原始19场景结果、两项反例、阶段性23场景构建（22项sanitizer）、8方法集成日志和对应程序均保留。第一次完整验证在新`uncertain-close`错误码断言处失败的日志也保留，最终报告不覆盖它。

- [validation.json](validation.json)、[validation-first.json](validation-first.json)
- 成功运行：`runs/20261107-193928-254546/`
- 首次完整验证失败：`runs/20261107-193746-049977/normal-uncertain-close.log`

最新入口：

```sh
.venv/bin/python tools/validate_mapped_owner.py
```

不执行旧固定输出验证器，避免覆盖已入链历史。

## 后续缺口

下一步是据此设计真正Linux provider的拥有者/借用关系与独立进程边界，并接回选择性读取协调层。要另行证明实际usbmon fd/mmap和内核写入者的关系、独占消费者、错误返回后的持有、身份观察及起止窗口；不能将匿名共享内存实验当作这些条件已经满足。

[捕获计划](../usb-contract/CAPTURE-PLAN.md)仍未执行。只读Pi预检、捕获/唯一参考扫描、独立后端实际提交需分别明确授权。现有HPLIP/HP插件服务不变；完整Windows驱动、打印编码、SDK/TWAIN/WIA/UI和安装器仍未完成。
