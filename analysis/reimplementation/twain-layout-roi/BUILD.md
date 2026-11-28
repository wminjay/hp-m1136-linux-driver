# 独立源码包与验证

这是完整Windows驱动复刻项目的阶段源码，仍未完成整个驱动。新增Size有符号原始选区发布、原版Layout GET的无符号转换、扫描端点有符号除十与床界上限。内部尺寸提交可以保存不适合当前采集适配器的选区；公开Layout SET及手动物理控件保留原有校验。

轻微负坐标经除十变成零，以及右/底边略超界的请求，可继续使用已验证的床界内请求。负坐标经除十仍为负时，当前物理适配器仍拒绝；这项边界与原版SDK、设备行为的完整兼容还没有验收。UI重开和排队编辑保留原始选区，接受扫描前校验不会先丢弃预览。

需要C11编译器和Python3。根目录可运行 `python3 -m unittest -v test_twain_roi test_twain_scan_settings test_twain_settings_reference test_twain_size_ratio_window test_capture_win32`。更广泛的119项隔离测试见交付报告中的命令记录；这些测试使用合成API，不会打开设备。Python图像参考测试需要Pillow。

Windows交叉构建需要显式指定LLVM clang、llvm-dlltool与lld-link路径。`tools/build_capture_win32.py --help`给出绑定DS的参数，其他部分模块各有对应build工具；本包不附带预编译PE。两架构18份PE的逐字节独立重建记录在外部交付报告中。仅构建PE不代表Windows原生运行或安装通过。

本包包含当前扫描/TWAIN链路及相关数学组件，不含整个项目所有打印、WIA或内核复刻成果。原完整裁剪/多图/界面、本地化、SDK ABI、Windows/DSM/GDI、真实扫描、完整WIA/内核/打印其余模式、安装卸载回滚和故障恢复等仍开放。源码许可说明见各文件及COPYING；没有附带原始商业驱动二进制。
