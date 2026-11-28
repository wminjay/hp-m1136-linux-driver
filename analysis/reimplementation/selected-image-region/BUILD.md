# 独立源码包与验证

这是完整Windows驱动复刻项目的阶段源码，整个驱动尚未完成。本次新增独立的选中图像ROI和原始默认ROI，预览工作线程携带EndPage归一化后的物理区域。窗口保存这份mils边界，Layout、Size、鼠标和最终请求使用当前图像区域，移除选中图像后恢复原默认区域。它与裁剪后像素/DPI重新换算的结果可能不同。

需要C11编译器和Python3。根目录可运行 `python3 -m unittest -v test_twain_selected test_twain_roi test_twain_selection test_twain_async test_twain_settings_ui test_capture_win32`。完整124方法隔离测试的命令和结果见外部交付记录。测试使用合成输入，不打开设备；Python图像参考测试需要Pillow。

Windows交叉构建需要显式指定LLVM clang、llvm-dlltool及lld-link路径；绑定DS参数见 `tools/build_capture_win32.py --help`。包内不包含预编译PE，两架构18份PE从源码独立重建逐字节一致的记录见交付报告。交叉构建和CPU模拟检查不代表Windows/DSM/GDI原生运行或安装通过。

本包包含当前扫描/TWAIN链路和相关数学组件，不是完整打印/WIA/内核发行包。完整原多图选择/编辑列表/图像列表生命周期、原UI/本地化、全部SDK失败/分配器/调色板所有权/ABI、Windows/实际扫描、完整WIA/内核/打印剩余模式、安装卸载回滚和恢复仍开放。特别是原SetupSelectedImagePreview忽略CropImage失败后仍归一化/置一次标志；当前预览生产者在裁剪失败时终止，此异常分支尚未统一。许可见各文件及COPYING，不包含原商业驱动二进制。
