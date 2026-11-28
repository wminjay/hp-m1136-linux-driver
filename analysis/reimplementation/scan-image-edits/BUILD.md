# 每图编辑与导航组件的独立构建

这是完整多图预览的组件增量，尚未接入绑定设置窗口。它没有实体采集入口，不是完整驱动包。

本机 C11 编译器和 Python 3 可执行合成记录/滚动/连续切页测试：

```sh
python3 -m unittest -v test_scan_image_edits
```

该命令运行优化及 ASan/UBSan 两种构建。需要支持这两个 sanitizer 的编译器；使用原始项目时也可加跑 `test_scan_image_list`、`test_scan_edit_order`。

源码依赖是 `scan_image_edits.c`、`scan_image_list.c` 与包内六个头文件/实现文件；不依赖扫描器、Windows API 或原商业 DLL。`sie_set` 当前实现七类标量控制的逐页/默认路由，旋转、镜像、反相和缩放仍使用其既有组件，尚未完成相应逐页 UI 路由。

Windows x86/x64 的私有无导入 DLL 构建及指令/ABI对照：

```sh
python3 analysis/reimplementation/scan-image-edits/check_pe.py
```

此脚本使用本机 LLVM20.1.2、lld23.1.6 的记录路径，并需要 `pefile`、`unicorn`。它检查 4,332 次当前组件调用、高位指针、栈、非易失寄存器和缓冲区，不执行 Windows/DSM/GDI，也不构建或注册完整设置前端。

`cases.json`、`original-vectors.bin`、`selection.json` 和连续切页参考均来自合成输入。重新取得原版参考需要原始私有材料和项目中的 `original_image_edits.py` / `make_reference.py`；这些原商业二进制不在源码包内。测试只消费已经冻结的参考，不调用原商业驱动。

独立记录容量为32。容量不足返回LOWMEMORY，两个记录集均保持原值；这不是原CArray分配失败/异常展开ABI的复现。调用方串行化访问并拥有列表与每页记录；组件不保留指针，不负责像素lease释放。完整多图窗口、采集页到图像条目的接线、逐页ROI/编辑及传输仍需继续完成。
