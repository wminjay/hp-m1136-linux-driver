# 有界多图预览：源码构建与验证

本阶段将原始逐页接收接入绑定Win32 Preview，最多8幅/64MiB像素的已结算批次；窗口拥有每页独立原图、编辑记录与物理ROI，并通过水平up-down控件切页。平板Accept仍按全局默认和当前选区重新扫描。共享ADF模式的已编辑页面直接传输、完整原界面/SDK、Windows原生、实扫及整个驱动仍未完成。

新图像按原构造器建立空编辑记录，切页只恢复该页状态，不把它覆盖到作业默认。标量编辑更新当前页和默认；New Scan替换整个批次。四格式、切页/选区/标量、Accept、空页、超限、分配失败与未知释放的合成窗口检查：

```sh
python3 -m unittest -v test_twain_multi_preview
```

需要C11编译器；命令分别使用优化和ASan/UBSan构建。测试不访问真实扫描器或用户图像，native Win32/USB/GDI是明确的内存替身。

线程/通道所有权以及其余核心、格式、尺寸和图像处理回归，可运行包内相应`test_*.py`。源码包的隔离验证执行145方法；冻结参考只包含合成输入的结果，不加载原商业二进制。当前报告和checkpoint记录本轮实际结果，不以测试数量代表完成比例。

Windows绑定版的两个架构可按项目构建工具编译，例如：

```sh
python3 tools/build_capture_win32.py --help
python3 tools/build_twain_win32.py --help
```

构建需要LLVM/clang、llvm-dlltool和lld-link，参数中指定本机路径。完整构建脚本与原有各组件的`.def`/头文件/源码随包提供，`SOURCE-PINS.json`给出包内摘要。绑定版本的EnableDS可启动设备；本阶段没有在Windows或真实USB上执行它。

阶段的18份PE由源码隔离重建逐字节比较。现有NoUI/Accept CPU/ABI用例使用受控API替身，不代表新的Preview窗口在Windows上实际运行。原构造/选中控件读数参考使用受限SDK/UI边界；界面消息、焦点、本地化、共享ADF及全部失败分支仍需继续验证。
