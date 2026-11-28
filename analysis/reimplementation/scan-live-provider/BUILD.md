# Win32 活跃多页采集与发布

整个驱动仍未完成。本包已将实体 Win32 采集代码、NoUI/Accept 前端及工作线程接到整页转换和发布通道；当前验证全部使用内存设备/Win32 API 替身，没有运行 Windows 或启动真实扫描。

需要 Python3、Pillow、C11/pthread 编译器；检测构建需要 ASan/UBSan，线程检测另需 ThreadSanitizer。解压后可运行：

```sh
python3 -m unittest -v test_scan_live_provider test_twain_stream_win32 test_twain_live test_capture_win32
```

`test_scan_live_provider` 对比48份改动前本项目单页生产链的输出，覆盖四格式/三传输和高DPI、缩放、方向、亮度、颜色/空间编辑及调色板；它不是新的原商业驱动参考。新生产链在EndJob之前交付已转换的借用页，接收方复制到独立lease后才可保留。原始接收缓冲与逐页转换工作区分开，页完成后的取消/错误先合作结算设备。

`test_twain_stream_win32` 运行实际异步/队列/lease/模块拥有者，线程与事件用真实pthread实现，生产端页为替身。24条正常流程和24个其他入口覆盖背压、64MiB总页预算、活跃调色板缓存、错误后缓存、启动失败、未知句柄/事件/堆/模块操作及不重试释放。实际采集链另有8个真实线程交接场景；完整绑定前端每构建2450场景，包括双页传输。

NoUI和Accept会逐页发布；Preview仍使用原等待整次完成的路径。发布队列8槽、应用待传7槽，整个独立页池限制64MiB像素；raw/转换/编辑工作区另计并沿用各自预算。背压等待合作取消，并保留180秒作业预算。协议预算为65535页/10000帧/64MiB回复字节，没有新增硬件ADF能力。

Windows交叉构建使用 `tools/build_capture_win32.py --help`，须明确提供LLVM路径。本包只含源码、合成参考和工作说明，不含预编译PE、原商业驱动、凭据或真实图像。完整多图界面/每图编辑、SDK对象及失败ABI、Windows/DSM/GDI、非敏感实扫、打印剩余模式、WIA/内核和安装卸载/回滚继续开放。
