# TWAIN 活跃多页发布核心

整个驱动仍未完成。本包增加受锁保护的整页发布通道，以及 TWAIN 核心在工作线程仍存活时逐页接收、传输和 ENDXFER 的接线。当前实体 Win32 采集器、异步后端和前端尚未注册此通道，仍走已有单页路径。真实每页转换、完整多图界面及每图编辑继续开放。

需要 Python3、Pillow、支持 C11/pthread 的编译器。检测测试需要 ASan/UBSan；线程检测另需 ThreadSanitizer。解压后运行：

```sh
python3 -m unittest -v test_twain_live test_twain_pending test_twain_async
```

新测试使用实际原生 raw 解析器、合成内存帧及真实 pthread：48 条正常多页流程覆盖四格式/三传输；另有4组通道检查、19项所有权/标识错误及8项生命周期检查，包含接收后发生 EndJob 的受控时序和连续两次作业。测试中的黑白打包、索引调色板和文件写入接收器是显式合成生产端，不代表实体转换/文件系统或 SDK 的完整运行。

应用线程是唯一的 Source 修改者。`tw_stream_backend.receive` 从发布队列接走有独立 lease 的页与内联调色板；`async.collect` 只结算工作线程并返回不含图像 lease 的快照。ENDXFER 可释放当前页并保留正在接收的作业；后续页标志和 EndJob 与线程 join 分开。未知释放/标识错误保留对应所有权，不重试释放或卸载模块。Preview 保留原等待整次采集完成的路径，NoUI 和 Accept 可由明确注册的生产端选择流式路径。

当前核心分别限制发布队列和 Source 持有图像各64MiB，并要求生产端自行约束总缓冲、最大页数及设备预算。通道满时拒绝发布，仍由生产端持有被拒绝的 lease；这不是无限排队或新增 ADF 能力。

18个既有 Windows PE 的交叉构建参数见 `tools/build_capture_win32.py --help`，须明确指定 LLVM 工具路径。本包无预编译 PE、商业驱动、凭据或真实扫描数据。Windows/DSM/GDI、非敏感实扫、打印剩余模式、WIA/内核、安装卸载/回滚及 GOAL.md 全范围继续开放。
