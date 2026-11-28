# MFETCH选择性读取与显式flush：注入式读取协调层

验证：**2026-11-08 11:11:29 +08:00**。新增44项，**全套820项Python测试通过，无失败/错误/跳过**；44项独立隔离测试通过。

## 本轮新增及范围

- `scanner_usbmon_ioctl.py`：明确caller位宽、字节序和asm-generic-14bit配置的GETX/MFETCH参数及offset编解码，不使用本机指针布局推断Linux ABI，不解引用地址或调用ioctl。
- `scanner_usbmon_reader.py`：注入式 `fetch → 只读头/选中负载 → 原选择/配对核心 → 私有文件checkpoint → 显式flush`，不再要求先复制整个bus的ring。
- `test_usbmon_ioctl_layout.c`：使用固定版本公开generic ioctl宏，编译运行32/64位固定宽度布局模型与命令编号检查。**这不是ARM32原生指针ABI或Pi运行验证**。
- 修补上一阶段 `PrivateJournal.checkpoint`：同步数据文件后，再同步所在目录和父目录，才返回。API和返回类型未变。

本轮实际执行了Mac本地文件I/O、合成provider、C布局探针和既有C测试。**没有联系Pi，没有打开USB/usbmon/netlink或读取sysfs，没有真实mmap、ioctl、内核flush、捕获、扫描、服务变更或部署。** 这仍不是生产Linux读取器。

## 源码检查改变了哪些设计

沿用Linux v6.1 commit `830b3c68c1fb1e9176028d02ef86f3cf76aa2476a`，10组检查输出在运行目录 `static-evidence.json`。

1. **GETX不是peek**：复制 `min(len_cap, nbytes)` 后移除整个事件。不能先用nbytes=0取头，再企图读取同一事件的负载。这里只提供显式codec，不把GETX用于选择性读取。
2. **MFETCH可能先flush后失败**：nflush非零时，先移除事件、再向用户写回flush数、再fetch；后续EFAULT不撤销已移除事件。本协调层始终 `nflush=0`，完全分开获取与移除。
3. MFETCH可部分写offset vector，最后写回nfetch也可失败。非零返回、缺失/坏输出不解释成成功批次，空结果不当EOF。
4. **MFLUSH返回实际移除数量**，不是普通的“0表示成功”。只接受与所持有批次数量完全一致的返回；零、短返回、错误及未知各自保留，不重试。
5. MFETCH不释放事件，但也不建立排他的借用票据；只读mmap不阻止同一open-file-description的其他消费者读/flush。未来真实provider必须处理这种排他条件，不能靠头部重读代替。
6. mmap启用后才改用连续分配；之前已排队的记录可能跨ring。本实现发现跨ring就停，不拼接、flush或假定没有启动窗口。
7. native与compat参数结构不同。caller32不等于producer内核32；64字节记录布局不等于ioctl指针结构大小。
8. native GETX有alloc上限检查，compat路径不同；codec使用共同保守上限，不借此尝试大额分配。
9. filler占用的事件数必须计入flush，但其负载不复制/持久化。
10. generic ioctl允许架构覆盖位数/方向；实现要求明确profile，不根据Darwin主机或历史Pi型号自动选择。

新增保存generic `ioctl.h`、原始GitHub响应和Linux-syscall-note；base64字节/长度/Git blob SHA1及SHA256核对。后续尝试取得`include/uapi/asm-generic/Kbuild.asm`得到404，预定ARM目录请求未执行，无重试；原错误记录保留。因此**未建立ARM生成头文件选择证明**，也未核实已安装内核。

## 协调层约束

- 每次批次使用精确 `BatchTicket`；不允许另取批次覆盖未完成批次。
- fetch输出最多256个offset，显式对齐/映射范围检查，要求队列向量相邻连续，可合法回绕；跨批次也检查下一个head。不按物理地址排序来猜事件顺序。
- 先验证全部头/范围，再只复制目标负载；foreign和filler负载不进入read_span或文件。已复制头在失败时留在对象内存中，不将foreign头写入报告。
- 复制后重读头可发现已观察到的变化，且必须返回精确不可变bytes。**相等不证明负载稳定、排他访问或恶意provider安全**。
- 保持现有IdentityGate，复制、写盘checkpoint之后、flush前后及封存后重新检查绝对期限/观察新鲜度。进度不延期。
- 存储失败不flush；文件命名目录同步失败也不flush。目录同步不能提升为硬件断电耐久证明。
- 每批flush只尝试一次。返回丢失时移除数量为未知，不当零；短flush保留已确认数，不重试剩余部分，否则可能删除下一批。
- flush已经返回全部移除但逻辑返回过晚：保存移除事实，流仍失败且不继续。文件已封存后才过期：保存文件封存返回事实，不宣布读取会话成功。
- provider是**借用的同步接口**，本层不打开/关闭/解除映射，不证明回调内native调用已终止，也不能抢占阻塞调用。provider持有者必须负责独占、pin和真实生命周期；没有自动清理或不确定结果后的恢复。这是下一步缺口，不是已完成的原生所有权屏障。
- `capture_complete`始终false；统计丢失盲点、现场身份订阅/快照竞态、最终排空仍未解决。

## 测试及发现的问题

首轮41项通过；随后增加3个反例，实际得到**3断言失败/0错误**：

1. 重读头为bytearray时因内容相等被接受；修为精确bytes。
2. 文件封存已返回但耗时超出reader期限，仍报告逻辑成功；修为封存后再检查，保留两种不同事实。
3. 旧checkpoint没有同步命名目录；模拟目录fsync失败未被触发，因而可能过早允许flush；修补旧writer。

44项最终通过。三项回归方法AST不变，配首版reader及旧writer实际重跑，仍得到3个预期断言失败/0错误。首版、反例日志和旧writer原文保留。

其他测试覆盖选择性稀疏读取、filler、跨ring/重叠/坏offset、有效回绕、分批head推进、空结果非EOF、部分/失败fetch、短复制、身份变化、ENOSPC/同步故障、flush零/短/负数/布尔值、迟到成功、返回中断、精确票据、线程/重入以及显式32/64和大小端codec。

- 全套820项通过；44项在9个运行模块和3个测试文件的隔离目录通过，不需要Linux源码、原厂文件或原生库。
- 新编译/运行普通C布局探针；旧10/20/15/22个C场景使用哈希核对的普通、ASan+UBSan、TSan产物重跑，3个检查器故障控制保持预期诊断。没有新sanitizer构建，也未对Python读取器、CPython、实际内核或设备作sanitizer验证。
- 验证器首次因历史stage字段已含`/validation.json`而拼错路径；第二次发现新生成清单意外记录了自身尚为空时的哈希。两次日志及原清单均保留；使用兼容历史schema的路径解析及另存的reviewed清单修正，未改原参考字节或历史JSON。
- 实际环境Darwin arm64/Python3.13.5；Python3.11只做语法检查。Linux/Pi/Windows运行、Pi1性能和完整页面预算未测。

## 保全与明确的旧源码修订

62份原始证据、14份历史验证JSON保持原哈希。99份既有源码/工具/基线中98份不变，唯一旧源码变化是checkpoint增加两次目录fsync及说明：

```text
文件：driver_reimplementation/scanner_capture_store.py
旧：1d7f58d1bb3bda76ee614791923950ca23176d031fe12893b29a799e47c36d2f
新：23b8147901b8a5fc97bb3b5900d0f919fac93af40d6982e576c714d50cf3f7e5
基线：baseline/driver_reimplementation/scanner_capture_store.py
```

验证器逐字核对这一处替换，没有其他旧源码变更；既有5条加本次1条共6条修订链记录。保存106份当前源码快照、25份参考资料哈希、1份新探针、21份先前原生产物、7份首版源码和开发日志。

结果：[validation.json](validation.json)，[validation-first.json](validation-first.json)。
运行：`runs/20261107-191125-197443/`。

```sh
.venv/bin/python tools/validate_usbmon_reader.py
```

不要重跑旧固定输出验证器覆盖已入链报告；本次writer修订应由新验证入口核验。

## 下一步

仍需实现并验证真正Linux provider及其借用资源生命期：非阻塞获取、真实mmap/offset所有权、fd共享消费者排除、ABI/架构确认、flush/close不确定结果和进程退出隔离；然后处理现场身份与捕获起止窗口。当前代码不能直接连到设备替换这些缺口。

[捕获计划](../usb-contract/CAPTURE-PLAN.md)仍未执行。只读Pi预检、受控捕获+单次参考扫描、独立后端硬件提交分别需要明确授权；现有HPLIP/HP插件打印扫描服务未改变。USB记录工具进展不等于整个Windows驱动、打印编码、SDK/TWAIN/WIA/UI或安装器已完成。
