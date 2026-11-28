# 独立 Size 数字解析与既有驱动源码

整个驱动仍未完成。本包包含此前的独立扫描/设置窗口/图像处理源码，以及新 `twain_number` 文本转换核心。数字解析核心尚未接入当前窗口；完整Size页输入、像素tracker、扫描边界适配、原完整UI/本地化/多图、Windows/GDI、真实扫描、SDK/WIA/内核、打印其余模式与安装恢复验收保持开放。

需要C11编译器和Python3.11以上；既有图像检查需要Pillow，Windows构建验证需要pefile。在解压根目录运行：

```sh
python -m unittest -v test_twain_number
```

这是本次实际隔离执行的两个新方法；前阶段110个方法及18份驱动/辅助PE的冻结结果适用于未变化源码，不计为本轮重跑。包内所有测试可用 `python -m unittest -v` 运行。SOURCE-PINS.json覆盖所有构建源码和合成原版参考；无需原厂DLL，也不包含安装器或原厂可执行文件。

`tn_parse` 接收有长度的UTF16，返回binary64数值。它接受数字前缀、点、e/E/d/D指数、负零和默认C表中的空白（含U+00A0）；无数字返回正零。数字累积、80位幂乘、初始64位截断、最终半途向零舍入和原极小数的移位/舍入/丢位行为由整数实现，避免依赖运行平台CRT或浮点控制字。42份幂常量从精确有理数独立计算，没有复制原二进制表。

前导UTF16单元大于255时，调用方提供OS空白分类回调；0xffff是原WEOF例外，不委托。原CRT本身也对这一范围调用GetStringTypeW。合成测试提供明确分类替身，不能据此声称已验证原生Windows的Unicode类别成员或其他locale。缺少所需回调属于BADVALUE，结果不发布；数值溢出发布带符号无穷，由Size校验器决定是否接受。

`tools/build_twain_number_win32.py` 可交叉构建独立数字核心DLL，需要绝对路径参数 `--output`、`--clang`、`--linker`，可选 `--arch x86/x64` 和 `--linker-library-path`。默认只导出 `tn_parse`；测试用 `--test-fixture` 额外编译并导出合成分类回调。x86禁用SSE，不链接默认CRT，DLL没有OS导入。脚本只构建文件，不运行或安装Windows程序。

当前数字解析模块的独立PE/ARM验证不能替代完整DS/SDK ABI、当前GUI接线或真实设备验收。已有完整驱动范围与前阶段说明保持；本包额外提供本次解析器和9,202份实际原CRT数值参考。
