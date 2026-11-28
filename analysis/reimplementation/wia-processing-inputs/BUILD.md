# WIA 采集参数兼容增量

本包提供部分 WIA COM DLL 和直接调用客户端的 x86/x64 构建，以及共享 C/测试源码。尚未在 Windows 执行、安装或通过真实图像验收；不能替代整个 HP 驱动。

在解压后的 `source` 目录执行；工具路径、输出路径须为绝对路径，输出目录须尚不存在：

```sh
python3 -B tools/build_wia_com_win32.py --arch x64 --output /absolute/path/wia-x64 --clang /absolute/path/clang --dlltool /absolute/path/llvm-dlltool --linker /absolute/path/lld-link
```

将 x64 改成 x86 构建32位版本。还需 `llvm-rc`，默认取 clang 同目录工具，可传 `--resource-compiler`。Homebrew lld 需要时传 `--linker-library-path`；本轮使用 clang/llvm-dlltool/llvm-rc 20.1.2、lld-link 23.1.6。两架构均声明子系统6.00，x64显式生成栈展开表。构建不会执行 PE 或注册驱动。

原包采集方法读取九个属性，只将前七项用于采集配置。复刻版已取消对非零亮度/对比度的 E_NOTIMPL 拒绝，并继续读取、检查类型、清理全部九个返回值；这些值不改变本采集层的请求和像素。属性发布/校验仍保留-1000…1000范围。测试中的INT32极值只验证直接采集方法没有额外范围检查，不代表范围元数据已扩大。

**亮度、对比度图像调整滤镜仍未复刻。** 原始M1130安装INF将独立 HPImgFlt.dll 注册为图像处理滤镜。本包只复现采集层的兼容行为，没有提供该滤镜或完整预览功能。软件输出未经本轮的色调调整，不能把接受非零参数当作已实现最终图像效果。

现有采集支持受整页/行预算约束的Flatbed、Gray8/RGB24、BMP1/8/24与部分WIA RAW、四种旋转和相同X/Y的75/100/150/200/300/600/1200dpi候选。格式枚举仍只广告BMP，RAW扩展名差异、其他类别/模式、SDK处理、服务生命周期与并发/错误恢复仍有限制。

用已有 C 编译器和 Python3 可运行纯合成回归：

```sh
python3 -B -m unittest -v test_wia_acquire test_wia_com test_wia_item_actions test_scanner_capture_port
```

八项检查分别运行优化与ASan/UBSan构建；本轮有96个流场景、46个独立BMP/RAW解码，含七个非零参数输出与对应零值基线的整文件比较。COM路径另检验三对色调参数不改变输出。API、设备回复和像素全部合成，没有USB或真实文件删除。

`windows/<arch>/test-wia-com.exe`只针对同目录 `m1136_wia2_com_partial.dll`，直接加载类工厂和接口，不安装/注册驱动；本轮只编译，未执行。DLL中另有会进入真实采集和文件项删除的入口，需正确服务上下文及隔离Windows环境验证。

项目 C 实现按源码标注为 GPL-2.0-or-later，完整文本附于 `source/GPL-2.0.txt`。本包没有原厂DLL、设备图像或官方SDK头文件。
