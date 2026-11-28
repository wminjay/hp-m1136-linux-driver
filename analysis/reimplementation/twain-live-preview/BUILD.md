# 未编辑预览与实时参数构建

整个驱动未完成。本增量保存未编辑Gray8/RGB24预览，实时重算亮度/对比度/显示类型；完整有序编辑、颜色/反相/锐化/饱和度、输出尺寸/缩放、原完整界面、多图、Windows/硬件/SDK/WIA/内核/打印其他模式及安装卸载回滚仍开放。

测试需要C11编译器和Python，图像解码需要Pillow。示例：

```sh
python -m unittest test_scan_preview_edit test_twain_settings_ui test_twain_async test_capture_win32
```

本轮使用Python3.13/Pillow12、Clang和GCC12，完整隔离方法及构建参数保存在本阶段source-rebuild-result.json。源码包包含合成输入的原组件参考输出，不含原厂DLL、凭据或扫描文档。

Windows使用tools/build_capture_win32.py并提供--output、--arch、--clang、--dlltool、--linker和需要时的--linker-library-path；构建MSVC目标、独立Win32导入库和lld-link，不链接默认CRT，x86禁用SSE。脚本仅生成文件，不安装或加载。

scan_preview_edit不分配或持有指针，要求未编辑Gray8/RGB24与独立输出/色表/结果元数据互不重叠。黑白预览为8位索引/阈值色表，256色预览保持RGB；灰度MEMORY亮度改行值，其余灰度亮度改色表，随后执行对比度。变化色表走已有palette-aware缩放。最终采集、Native/文件/MEMORY路径继续使用最终格式。

窗口中的参数通知合并为应用线程私有命令，扫描/取消可覆盖待处理编辑；失败保留原图供重算，未知清理保留模块和Source。预览使用全床150dpi、物理Gray或RGB、零亮度/对比度/方向快照；应用的最终参数在start返回及失败时恢复。当前尚无完整有序编辑列表。

Pi验证为普通uid1000的ARMv6合成API/真实线程构建与执行，不能代替Windows/GDI/USB硬件验收。无需打开扫描文档、修改服务或操作VM。
