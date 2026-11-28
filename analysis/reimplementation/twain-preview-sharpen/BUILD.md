# 原预览顺序与锐化补偿源码构建

整个驱动仍未完成。此源码包包含四格式/三传输扫描、独立设置窗口、保留原图、选区/方向、颜色与有序锐化，以及本次修正的预览生成顺序和锐化高度补偿。输出缩放、原完整界面/本地化与多图、Windows 原生/GDI/真实扫描、完整 SDK/WIA/内核、打印其他模式与安装回滚仍待实现和验收。

需要 C11 编译器、Python 3.11 或更高版本；PNG 解码检查需要 Pillow。在解压目录运行：

```sh
python -m unittest -v
```

包内包含合成数据的原组件参考输出，无需原厂 DLL。包内没有安装器或可执行驱动。工作区 `source-rebuild-result.json` 记录隔离测试和 18 份当前 PE 的独立源码重建；源码与参考数据由 SOURCE-PINS.json 核对。

Windows 构建使用 tools/build_capture_win32.py，传入 --output、--arch、--clang、--dlltool、--linker 及需要时的 --linker-library-path；使用 MSVC 目标、独立导入库和 lld-link，不链接默认 CRT，x86 禁用 SSE。公共 DS 导出仍为 DS_Entry。构建只写出文件，不会安装或运行候选。

预览 worker 使用零编辑的 Gray8/RGB24 页面。窗口先按原二进制 fit 规则从保留原图生成未编辑缓存，再执行反相/通道/亮度与有序空间/颜色操作。每次从原图重建，不额外扫描、不累积编辑失真。处理后的 DIB 保留实际图像尺寸；窗口 ZOOM_FIT 只计算绘制矩形，交给 GDI 缩放。

锐化预览参数按当前记录位置的高度与 master 高度计算。目标更小且请求格式不是 Palette8 时，以 binary64 的除法、正确舍入平方根、乘法和向零取整补偿；已有旋转可能改变当前高度。执行记录副本使用补偿值，Source/UI 保留用户值。最终采集不应用预览补偿。当前数学对照采用原 CRT 常用 FPU 控制字 0x027f；完整 SDK/原生 Windows 的其他调用环境仍未验收。

PS 数学不依赖 libm。独立浮点 Windows 数学 DLL 需要 `_fltused` marker，绑定 DS 复用 twain_resample.c 中的定义，不能重复定义。所有像素、色表、结果和工作区按接口约定独立拥有，释放失败进入隔离。已有原始和色表锐化的填充、短色表、flags、抖动与尾位规则保持。

Pi 测试为普通 uid1000 的 ARMv6 构建和合成 API，不访问 USB 或扫描床文档，不修改服务。Windows/GDI、真实扫描、完整 SDK 和安装验收不能用这些合成结果替代。
