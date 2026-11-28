# 独立源码包与验证

这是完整Windows驱动复刻项目的阶段源码，整个驱动尚未完成。本次新增独立四格式像素/物理坐标裁剪核心及接收几何，保留黑白图像移位尾字节，并在预览采集后、颜色转换和编辑之前接入。原平板隐藏传输线程不调用CropImage，该路径保持原始采集尺寸。

极窄/极高图像的原fit可以请求零宽或零高；原SDK拒绝这次重采样但保留已有图像，窗口随后仍拷贝它。当前预览准备实现相同的保留尺寸回退。完整SDK分配器、调色板所有权、全部退化窗口行为和原SDK ABI仍未验收。

需要C11编译器和Python3。根目录可运行 `python3 -m unittest -v test_scan_crop test_scan_preview test_twain_size_ratio_window test_capture_win32`。完整122方法隔离测试的命令及结果见外部交付记录。这些测试使用合成输入，不打开设备；Python图像参考测试需要Pillow。

Windows交叉构建需要显式指定LLVM clang、llvm-dlltool及lld-link路径。`tools/build_capture_win32.py --help`给出绑定DS参数，其他模块各有对应build工具。本包不附带预编译PE；两架构18份PE逐字节独立重建见交付记录。交叉构建和CPU模拟检查不代表Windows原生运行或安装通过。

本包包含当前扫描/TWAIN链路及相关数学组件，未包含整个项目所有打印、WIA或内核成果。选中图像的完整坐标归一化和多图生命周期、完整界面/本地化、SDK ABI、Windows/DSM/GDI、实际扫描、完整WIA/内核/打印其余模式、安装卸载回滚和恢复仍开放。许可见各文件及COPYING；不包含原商业驱动二进制。
