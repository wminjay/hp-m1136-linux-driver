# 保留预览页面传输：源码构建

当前增量把已有窗口图像列表接入 pending 与内存、native DIB、BMP 文件传输。每幅图像使用独立编辑记录和物理 ROI，通过已有最终转换、缩放和有序编辑生产代码生成输出。成功后移交一个独立 lease，ENDXFER 退休已传页面；RESET、取消和结束批次清理剩余原图。未知释放保留所有权并隔离，不重试。

原版在 state5、调用者 Count 非零时进入 state6 的有图像列表分支已接通。普通 M1136 平板 Accept 保持重新扫描；私有 `tw_source_accept_preview` 供接受保留页面的软件适配模式使用，不能据此声称 M1136 有 ADF。其他异常状态、原动态分配/SDK失败 ABI、跨 Gray/RGB 格式重扫提示、完整共享 ADF 与 UI 继续开放。

```sh
python3 -m unittest -v test_twain_preview_transfer test_twain_preview_core
```

需要 C11 编译器。测试分别运行优化及 ASan/UBSan；使用合成页和内存 Win32/API 替身，没有真实 USB、扫描 START 或 Windows 执行。像素对照使用此前封存的最终采集结果；原商业 DS 不在独立源码测试中加载。原 pending 指令观察另外记录其 MFC/SDK/OS/worker 边界。

其余回归可运行对应 `test_*.py`。交叉构建入口为 `tools/build_capture_win32.py` 和其余包内 `build_*_win32.py`，使用 LLVM clang、llvm-dlltool 与 lld-link；包内包含构建源、冻结合成参考、依赖许可和 `SOURCE-PINS.json`。绑定产物的正常 EnableDS 可以启动设备，本阶段仅进行交叉编译与 CPU/API 替身检查。

整个驱动仍未完成。Windows/DSM/GDI 原生、非敏感原稿实扫、完整 WIA/SDK/内核/安装回滚及 GOAL.md 其余要求继续开放。
