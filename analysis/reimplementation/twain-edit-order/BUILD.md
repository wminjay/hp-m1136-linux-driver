# 有序记录、颜色前处理及灰度色表构建

整个驱动未完成。本源码包包含独立设置窗口、未编辑原图缓存、选区、方向、亮度/对比度、反相和 RGB 前处理。锐化、饱和度、输出缩放、完整原界面与多图、Windows 原生/实扫、SDK/WIA/内核及安装卸载回滚仍需继续实现和验收。

测试需要 C11 编译器、Python 3.11 或更高版本，图像解码需要 Pillow。在解压目录运行：

```sh
python -m unittest -v
```

源码包包含合成数据的原组件参考输出，测试不依赖原厂 DLL。构建记录和隔离测试证据保存在工作区本阶段的 source-rebuild-result.json。此处仅分发源码和测试参考数据。

Windows 使用 tools/build_capture_win32.py，提供 --output、--arch、--clang、--dlltool、--linker 和需要时的 --linker-library-path。脚本使用 MSVC 目标、独立导入库及 lld-link，不链接默认 CRT；x86 禁用 SSE。构建只生成文件。公共 DLL 导出仍为 DS_Entry。

Source 和设置窗口拥有独立编辑记录，worker 复制完整记录；原始预览使用零编辑的全床 150dpi Gray8/RGB24。实时编辑从保留原图重算，连续操作不累积处理误差。反相和 RGB 通道发生在量化、一般亮度和缩放之前；现有对比度与方向随后处理。当前仅实现这些编辑的有序记录与已接通分支，其他编辑不接受非默认参数。

Gray8 的 Native/FILE 亮度修改色表并保留行索引，高 DPI 缩放按真实色表解释颜色。MEMORY 亮度修改索引；Native DIB 带实际色表，BMP24 按色表展开，MEMORY 继续交付索引。原始灰度和彩色输入以及预览输出、色表、结果元数据必须互不重叠。scan_preview_edit 不分配或保留输入指针。

Pi 验证使用普通 uid1000 的 ARMv6 合成 API 与真实线程，记录了完整源码或依赖核验的对象重建路径。它不替代 Windows/GDI、真实扫描和安装验收。
