# HPImgFlt 处理核心的部分移植

本包提供独立C处理核心和 Windows GDI+/IStream 适配，以及 x86/x64 DLL和直接ABI客户端。它还没有 IWiaImageFilter/IWiaTransferCallback 类工厂、缓存流、RAW转换和预览接线，不能替代原 HPImgFlt.dll，也不提供注册/安装脚本。所有Windows PE本轮都未执行。

在解压后的 `source` 目录构建，工具及输出路径须为绝对路径、输出目录须尚不存在：

```sh
python3 -B tools/build_image_filter_win32.py --arch x64 --output /absolute/path/filter-x64 --clang /absolute/path/clang --dlltool /absolute/path/llvm-dlltool --linker /absolute/path/lld-link
```

将x64改成x86构建32位版本。Homebrew lld需要时传 `--linker-library-path`。本轮使用clang/llvm-dlltool20.1.2、lld-link23.1.6，完整命令在evidence。目标子系统6.00，x64显式生成栈展开表。构建不执行PE。

DLL名为 `m1136_image_filter_core_partial.dll`，四个临时核心入口为 M1136FilterProcess/Close/Tone/Geometry，序号1/2/3/4；它们不是原滤镜的COM导出。系统依赖为GDIPLUS（图像/颜色矩阵/几何变换）、KERNEL32（进程堆和错误）、MSVCRT（atan2/cos/sqrt）。不需要HP DLL或Visual C++ 2008的MSVCR90运行库；没有重新实现GDI+编解码器或像素重采样。

`image_filter.h`定义亮度/对比度系数与几何请求。合法亮度/对比度-1000…1000分别先映射 `(value+1000)/2`；原包黑点0.95、最大对比度0.9999边界保留。默认最近偶数舍入环境下，x87与SSE不同的平移系数舍入分别实现；调用核心Process时随目标架构选择。几何处理为裁剪平移、原始纠偏公式、颜色矩阵绘制，再执行0/3/2/1的旋转映射。

Process接收有效、同步的完整IStream。它持有输入/输出各一个引用，输出先seek到末尾，再写BMP24文件头、位图头和bottom-up行；DPI字段为零，步长填充保留锁定位图的实际字节。调用者通过max_output_bytes提供输出预算；单行限制128KiB，超出原始32位纠偏平方范围会拒绝。GDI+自身解码的内部内存没有硬RSS上限。

需要新建、清零的imf_state并串行调用。失败写入不会重试，written只记录确认的字节；output_uncertain标记失败/越界计数。无法确认解锁、释放或脏输出所有权时，状态和相关引用保留并永久阻塞；不能重置或卸载模块。这些故障处理以及逐行写入与原包128KiB批次不同，尚不是全部异常路径等价证明。

用现有C编译器、Python3和Pillow可运行：

```sh
python3 -B -m unittest -v test_image_filter
```

四项检查覆盖两种优化/ASan+UBSan构建、50个合成GDI+/IStream场景、两种数值模式的1,002,001组映射输入及1,024组几何对照。11个BMP输出由Pillow解码。合成GDI只验证调用参数、资源生命周期和写出字节；它没有实现或证明真实GDI+的像素调整/重采样。Pi也只执行合成API和数学检查，没有设备或Windows运行。

`test-image-filter.exe`只针对同目录部分DLL做系数、几何、空参数与空状态ABI探针；未执行。不能把它通过的可能结果当作真实滤镜、图像、WIA或安装验收。

本项目独立实现按源码标注GPL-2.0-or-later，全文在 `source/GPL-2.0.txt`；非clean-room。本包不包含原厂二进制、反编译文本、系统DLL、私人图像或Windows SDK头文件。
