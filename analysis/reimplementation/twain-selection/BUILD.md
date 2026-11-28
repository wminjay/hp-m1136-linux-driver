# 扫描选区增量的源码构建

这仍是部分驱动源码；整个驱动未完成。当前选区仅覆盖未旋转、未镜像和自由比例，不能替代原生 Windows/硬件验收。

在含 C11 编译器和 Python 的目录执行：

```sh
python -m unittest test_twain_selection test_twain_scan_settings test_capture_win32
```

完整隔离回归命令及工具绝对路径见本阶段 source-rebuild-result.json。选区测试附带取得的原版几何输出数据，不含原驱动二进制。

Windows 构建使用 tools/build_capture_win32.py；必须明确传入 --output、--clang、--dlltool、--linker 与 --arch。使用 LLVM 的 MSVC 目标及 lld-link，无默认 CRT。仅交叉构建，不安装或加载。其他构建脚本和既有组件保留在源码包内。

选择框和尺寸控件在空闲状态提交；预览仍使用独立全床低 DPI 页，Accept 再按选区采集。原完整标签页、固定比例、旋转/镜像、输出缩放、多图、SDK/WIA/内核和安装发行尚未全部实现。
