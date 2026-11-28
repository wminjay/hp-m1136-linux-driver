# 独立进程合成provider接线与Linux监视器生命周期核对

验证：**2026-11-08 12:31:01 +08:00**。新增31项，**全套859项Python测试通过，无失败/错误/跳过**。

## 本轮完成的连接

```text
独立exec的合成worker（只有它持有匿名mmap）
  → 有界、带序号的管道字节副本
  → ProcessSimulationProvider
  → 原InjectedReader / IdentityGate / SelectiveCapture
  → 原PrivateJournal / checkpoint
  → 显式合成flush / 封存 / EOF请求 / 自己的waitpid回执 / 管道关闭
```

新增 `scanner_process_worker.py`、`scanner_process_provider.py`。原111份源码/工具/基线未改。这里接通的是**独立进程的合成provider**，不是把上一阶段C匿名映射核心加载到CPython，也不是Linux ioctl实现。

真实执行了独立Python解释器exec、管道、worker内匿名mmap、私有普通文件、SIGINT及精确子进程回收。**没有Pi连接、USB/usbmon/netlink/sysfs访问、实际捕获、新扫描、服务调整或部署**。唯一外部网络访问是下载固定commit的公开Linux源文件，未上传记录或图片。

## Linux源码为什么要求这个边界

新增保存Linux v6.1固定commit `830b3c68c1fb1e9176028d02ef86f3cf76aa2476a` 的 `mon_main.c`、`usb_mon.h`、`file_table.c`、`mmap.c` 及原始GitHub响应。检查base64字节、长度、Git blob SHA1和SHA256，没有tag签名或Pi已安装版本验证。

10组检查及位置见运行目录`static-evidence.json`：

- reader从列表删除与提交/完成/错误回调均使用相应mbus锁。`mon_bin_release`先注销reader，再释放其缓冲。
- **VMA持有文件引用**；VMA close会调用其close回调、再fput。usbmon的VMA close本身只递减mmap_active，不等于注销reader。
- 最后fput可走task_work；某些情形下进入delayed_fput工作队列。不能把一次fd close、munmap或观察到子进程退出，凭空升级成用户态已取得“内核reader注销完毕”的回执。
- 注销监视器也不等于真实USB请求、扫描操作或其他程序的设备持有已经结束。

因此，本轮结构选择为**父进程绝不持有源映射/源fd，只接收有界副本**。即使未来helper退出时内核清理尚有延迟，父进程也不会继续解引用helper的源映射。这个结构决定不证明实际内核清理已发生；真实Linux provider仍需另行实现和验证。

## IPC和失败规则

- 固定24字节头，带magic、64位请求序号、操作、状态和长度；单帧负载最多64KiB，最多4096个正常请求。exact序号/op匹配，不搜索重同步或猜消息边界。
- worker仅支持固定合成身份、little32合成记录、8192字节匿名ring和公开测试故障profile。没有设备路径、ioctl或现场身份查询入口。
- worker只允许读取所持有批次的头及**目标记录**负载；即使绕过上层选择器直接请求foreign负载，也返回拒绝，数据不出worker。父进程仍会暂时看到其他设备的合成头，不把这些头写入证据或debug日志。
- 父进程管道非阻塞，发送/接收都有固定绝对期限、有限观察次数。普通IPC流的已确认正短写允许发送后缀，不能推广为USB短写续传；可见异常后不重放未知请求。
- 发送前已有输入/EOF会阻止新请求；序号/op错、负状态、坏vector、超限、短头/体和EOF都停止流。EOF不当作命令完成或子进程退出。
- 超时保留进程、pending请求和部分字节；没有自动kill、restart、gate release或flush重试。显式测试gate只解除合成等待，不是设备取消功能。
- **迟到回复只作为诊断**，不送回失败的InjectedReader、配对器或像素链。flush回复丢失时数量仍未知，不补成零；已知短flush保留数量并停止。
- 原请求与测试控制消息独立计数；控制消息成功不抹去原写入结果未知。确认数是下界，不是未知总量的替代。
- recovery期限只收紧、最多5秒，迟到观察最多8次；waitpid观察最多128次。不保证Python能够抢占任意原生调用。

## 进程与文件句柄所有权

`ProcessSimulationProvider`接收**调用者已经启动的、可信且独占的Popen对象和原始无缓冲管道**，不会自动创建进程。`ready()`核对合成HELLO不是认证机制。实际安全launcher、权限隔离、启动中断/半构造Popen的所有权**不在已完成范围**。

- 注册保留先于管道配置；无自己的finalizer/GC清理。正常流及收尾限定原PID/Thread对象，不支持外部共享消费者或waiter。
- 关闭stdin只是显式协作EOF请求。它可以终止本测试worker的stdin等待，**不能抢占任意阻塞native ioctl**，也不是退出回执。
- 不以`Popen.poll()`、returncode或输出EOF代替自己的匹配PID `os.waitpid`回执。外部抢先wait造成ECHILD、wait返回被中断丢失等保持UNKNOWN，禁止假造回执或重复尝试。
- 在退出回执取得前不关闭最后的输出管道/释放保留对象；有pending回复时先做有界诊断收集。只有明确满足本地条件才dispose。
- close被中断/失败后不重试，以免误关复用fd。`closed`已提交但保留表移除被中断时，可以再次完成纯元数据移除，不再次close。
- `facts.failed=true`表示该代理不再接纳正常I/O；正常流程最后显式request_stop也会置位。它不推翻此前已封存的文件字节事实，不表示合成正常演示的URB本身失败。
- 故意制造丢失wait/close回执的测试在独立驱动测试进程中保留对象至退出；对应worker已经由测试明确回收，不声称所有不确定情况均已解决。

## 执行结果与缺陷保全

首轮25项：24通过、**1断言失败/0错误**。释放测试gate的24字节误加到了原FETCH请求的28字节上，得到52；已分离计数和未知标志。

增加了控制写不抹去原未知结果、拒绝缓冲管道、单次gate、GC保留、真实wait返回丢失、close后fd复用等测试；改进磁盘满fixture，使其只在普通证据文件上注入ENOSPC，不误打到IPC写。另实际注入保留表移除中断，验证重复dispose不会重关管道。

- 最终31项通过；相同首轮回归方法AST不变，配原运行快照重跑得到1个预期断言失败/0错误，不是导入/构造错误。
- 31项在7个运行模块、2个测试文件的隔离目录通过，无原厂文件、Linux源码或自建原生库依赖。子进程也在隔离目录中执行。
- 覆盖正常接线、碎片IPC、foreign负载拒绝、父进程不映射源、短/丢失flush回复、超时后worker仍活着、迟到诊断、输出EOF但进程仍活着、错序/op/状态、超限/截断、预存回复、IPC短写/丢失返回、真实SIGINT、SIGKILL退出状态、ENOSPC、外部抢先wait、wait返回丢失和close结果未知。
- 全套859项通过。上一阶段映射原生24普通/23 ASan+UBSan场景及更早10/20/15/22场景三种构建均使用核对哈希的产物重跑；3个检查器故障控制仍有预期诊断。**没有新原生/sanitizer构建，Python进程代理和IPC解析未被这些检查器验证。**
- 本轮持久合成演示选中2条目标记录、合成移除3条记录（含1条foreign），保存1511字节、4个日志帧。文件校验通过，`capture_complete=false`；没有内核MFLUSH、图像生成或真实采集。

## 结果与来源

- [validation.json](validation.json)、[validation-first.json](validation-first.json)
- 成功运行：`runs/20261107-203048-801853/`
- 持久合成证据：该运行目录`demo-private/evidence/`，0700目录、0600文件。
- 111份旧源码/工具/基线、62原始证据、16份历史验证JSON未改，既有6条修订链核验。当前116份源码快照、34份参考资料、26份既有原生产物、5份首版源码、开发日志和合成文件均记录哈希。
- Darwin arm64/Python3.13.5实际运行；Python3.11仅语法解析，Linux/Pi/Windows和Pi1性能/完整页面预算未验证。

```sh
.venv/bin/python tools/validate_process_provider.py
```

旧固定输出验证器未执行，历史报告不改写。

## 下一步仍不是直接开捕获

现在连接的是合成独立进程provider。仍需安全launcher/部分启动结果处理、真正Linux fd/ioctl/mmap实现、实际架构/内核确认、设备身份监测及捕获起止窗口；此处的HELLO、调用者身份和文件哈希都不能代替它们。

[捕获计划](../usb-contract/CAPTURE-PLAN.md)仍未执行。只读Pi预检、捕获加唯一参考扫描、独立后端实际提交分别需要明确授权。现有HPLIP/HP插件打印扫描服务不变；整包打印编码、SDK/TWAIN/WIA、Windows ABI/UI和安装器等仍未完成。
