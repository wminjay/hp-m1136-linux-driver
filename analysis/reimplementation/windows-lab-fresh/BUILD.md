# WinPE x64 原生界面验证增量

源码包对应生产WM_DRAWITEM返回值修正及合成测试客户端修正。仍为部分驱动；未安装完整Windows、未运行真实USB、生产异步/DSM、WIA服务、x86原生或驱动安装流程。

在源码根目录，沿用`tools/build_capture_win32.py`构建生产数据源，或`tools/build_twain_native_ui_lab.py`构建LAB数据源和客户端；两脚本均接受`--arch x86|x64`、`--output`新目录及显式`--clang`/`--dlltool`/`--linker`绝对路径。必要时传`--linker-library-path`。本机用Clang20.1.2与lld23.1.6。交叉构建不运行PE。

本机专项回归：

```sh
python3 -m unittest -v test_capture_win32.Bound.test_optimized test_capture_win32.Bound.test_asan_ubsan test_capture_win32.Bound.test_ui_preview_decoding test_twain_export_staging test_twain_setting_transitions
```

LAB每个位数各有固定相邻DLL与客户端，禁止混用架构或替换其他DLL。原生运行`m1136_native_ui_test.exe`，成功时输出12个流程/36页的JSON且进程返回0。需要可见的非Session0交互环境、ASCII TEMP路径；文件内容全部合成。客户端只检查自己创建的内存位图像素，不读取屏幕内容，不安装或注册组件。

本轮已在新的隔离Q35虚拟机中实际运行微软WinPE x64 10.0.19041.1288。输入载荷为只读ISO，日志写入WinPE的X:临时RAM盘，成功结果通过CUA控制台画面核对；没有把画面转录冒称为已从来宾提取的日志。该结果验证实际User32/GDI/Kernel32调用，但不能替代完整Windows和真实设备验收。WIA客户端返回2，且系统目录中未找到必需的WIASERVC.dll，故不计WIA模块装载通过。

WM_DRAWITEM先前只有DLGPROC的TRUE，未设置DWLP_MSGRESULT。现在在所有绘制/嵌套调用之后、返回TRUE之前写结果1，x86使用SetWindowLongW，x64使用SetWindowLongPtrW。依据[微软DLGPROC契约](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nc-winuser-dlgproc)和[WM_DRAWITEM契约](https://learn.microsoft.com/en-us/windows/win32/controls/wm-drawitem)。测试另修正FILE固定BMP24的检查及Palette8在传输前state6查询的顺序，像素核对保持。
