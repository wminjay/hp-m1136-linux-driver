# Windows 原生界面测试夹具准备

整个驱动仍未完成。本轮完成了可供Windows桌面执行的独立测试包，**新增原生Windows执行次数为0**，没有实际扫描、设备访问、安装或虚拟机状态变更。

## 本轮交付

新增4个测试源码文件和`tools/build_twain_native_ui_lab.py`。x86/x64各有客户端EXE与固定名称LAB数据源，合计4份PE。LAB绑定36个未修改的生产模块，包括TWAIN核心、设置窗口、预览和最终图像管线；使用同步、有限的3页合成图像提供器及拒绝访问的USB替身。生产物理前端、生产异步工作线程和DSM加载器明确排除。本轮未重新运行之前155项生产回归；860项原有源码哈希与4541份上一阶段证据全部重新核验未变。

客户端为每个位数规划12个流程（BW/Gray/RGB/Palette × NATIVE/FILE/MEMORY），每流程3页，共36页；检查真实设置窗口、调用生产预览绘制回调、重复INFO不消费、无效MEMORY不消费、最终图像的每个像素、队列计数/EOJ、关闭和模块卸载。预览检查仅采样客户端自建内存位图的中心，不读取屏幕或其他窗口；不证明系统自动触发的绘制时序。上述流程目前是待执行断言，不能计入通过用例。

## 已完成的验证

两种位数均以C11/O2/警告视为错误、freestanding、无CRT构建，当前每个位数45条命令返回0且stderr为空。PE静态检查验证机器类型、精确3个LAB导出及ordinal、ASLR/NX、重定位、x64异常表、无TLS或延迟导入，以及实际导入仅来自Kernel32/User32/GDI32/Comctl32。实际产物不导入DeviceIoControl、生产线程入口、SetupAPI、网络、服务或注册表API。文件API用于测试合成BMP，不声称完全没有文件访问。

第一次静态检查因x64客户端未生成重定位目录而拒绝；客户端增加显式volatile入口指针后，两位数重新编译、静态审计和独立重建通过。初次产物和源码重建记录保留在`build-01-*`、`delivery-01`及历史记录中，不属于当前资格。

当前4份PE均从源代码ZIP解压到隔离目录重新编译，源码哈希和PE字节完全一致。源代码包160项、269665字节，SHA256 `d594a6c86978cdeac3bce6b0746e840ea78ef561b3cf78f14b268da984fb29a8`。运行包285454字节，SHA256 `043a44fbeb8731fecec92cbe8654f80c46a559d26a9275ee59f7e5d5042b8f4a`。

- 源代码包：`delivery-02/m1136-native-ui-lab-source.zip`
- Windows运行包：`delivery-02/m1136-native-ui-lab-run.zip`
- 当前构建：`build-02-x86`、`build-02-x64`
- 实际导入/导出和产物哈希：`static-audit.json`
- 重建/归档结果：`delivery-result.json`
- 构建和待执行步骤：[BUILD.md](BUILD.md)

源码包不含PE、原厂商业二进制或真实图像。运行包包含上述合成测试PE，不能作为打印/扫描驱动安装。

## Windows执行仍待恢复测试机

专用测试机“M1136 Driver Lab x64”（UUID `BDC3CA04-069D-4028-8525-97170877F939`）仍为paused，UTM 4.7.5。仅经正式CLI查询状态，未强制停止、恢复、导出或读取受保护磁盘。UTM [v4.7.5官方脚本实现](https://github.com/utmapp/UTM/blob/v4.7.5/Scripting/UTMScriptingVirtualMachineImpl.swift)要求源机stopped才能clone/export。强制停止会丢弃未保存状态，用户确认仍待回复，因此没有执行该动作。

即使本夹具以后通过，生产异步/DSM、完整原SDK/UI、真实非敏感扫描、WIA/内核及安装卸载等仍需各自验收。Pi上之前的生产核心资格继续有效；本轮是Windows专用准备，没有新增Pi运行。
