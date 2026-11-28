# 方向与固定比例增量构建

整个驱动未完成。当前为四格式八方向、固定比例与现有独立设置窗口的增量；原完整编辑、未编辑原图/实时编辑、输出尺寸/缩放、Windows/硬件和安装验收仍开放。

纯 C 测试需要 C11 编译器和 Python；图像解码测试还需要 Pillow。本轮使用 Python3.13/Pillow12、Clang 和 GCC12。源码包含合成的原计算参考输出，不含原驱动 DLL。

```sh
python -m unittest test_scan_orientation test_twain_selection test_twain_scan_settings test_capture_win32
```

完整隔离回归方法与编译器绝对路径保存在本阶段 source-rebuild-result.json。

Windows 源构建使用 tools/build_capture_win32.py，显式提供 --output、--clang、--dlltool、--linker、--arch；x86/x64 采用 MSVC 目标、独立 Win32 导入库和 lld-link，不链接默认 CRT，x86 禁用 SSE。脚本仅生成文件，不安装或加载。

方向码低两位表示顺时针四分之一转，掩码0x4表示先镜像扫描床 X 方向。界面操作按显示空间合成并保留扫描床 ROI，原零角路径才保留平移时物理宽高。固定比例手柄依原顺序裁边/取整/执行最小尺寸。BW 内部行对齐四字节并定义未用位/填充为0；其余格式保持像素/索引值，输出行紧凑。传输继续沿用原有对齐和调用方填充规则。

Pi 程序是普通 uid1000 的 ARMv6 合成 API 构建与执行，不能代替原生 Windows、GDI 或真实扫描。初轮 GCC 拒绝测试程序缩进，收据保留；修正该测试后复用源码哈希未变所对应的25个本机组件对象和此前9个测试 ELF，完成剩余绑定检查。续跑记录对象哈希，但初轮没有独立对象哈希快照。
