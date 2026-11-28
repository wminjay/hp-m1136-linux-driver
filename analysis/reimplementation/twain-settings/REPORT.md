# TWAIN 参数协商与动态扫描请求

已将分辨率、灰度/RGB和扫描区域从TWAIN接口传递到原生采集后端，默认恢复为原包初始化的150dpi RGB。**没有执行Windows程序或真实扫描，完整驱动仍未完成。**

## 本轮实现

[`twain_scan_settings.c`](../../../driver_reimplementation/native/twain_scan_settings.c)与[`twain_core.c`](../../../driver_reimplementation/native/twain_core.c)提供可选的参数协商。原有固定配置provider保持固定，新绑定provider开放75/100/150/200/300/600/1200dpi、Gray8/RGB24、inch区域及15项能力子集。设置任一X/Y分辨率都会同步两轴；GET返回枚举容器，GETCURRENT/GETDEFAULT/RESET返回单值，容器由应用释放。

原包X/Y表各有11档：75至19200。当前只开放前7档直接模式；该上限与[HP公布的1200dpi光学上限](https://support.hp.com/us-en/product/product-specs/hp/4075453)相符，**是待实测的软件配置集合，不是逐档硬件验收**。2400/4800/9600/19200的插值处理仍未实现，原分母不变。原始常量、初始化、联动设置及布局处理见[指令与数据核对](original-contract.json)。

新增28字节 `TW_IMAGELAYOUT` GET/SET/GETDEFAULT/RESET。内部区域以千分之一英寸保留，请求设备时按本实现策略量化到百分之一英寸。存储区域和实际像素尺寸分开；物理位置、缩放及原包到设备的精确量化仍待实测对照。闭合再打开逻辑会话恢复默认RGB/150dpi和完整平板区域。

保留了已确认的原包异常行为：非负FIX32转换为 `floor(value×65536)+1`；极小负坐标可截为0；GETDEFAULT把物理尺寸乘当前DPI返回，RESET调用它但不保存新的区域；无效SET改变调用者的返回frame，但保留已选区域。这些返回值不能被解释为更大的物理台面。12,917例数学/边界对照包含上述行为，没有执行原厂代码。

[`scanner_capture_win32.c`](../../../driver_reimplementation/native/scanner_capture_win32.c)在设备发现前取得不可变请求快照，再按该快照配置DPI、Gray6/BRG10和区域。内存按请求预算分配，帧至多16MiB、源/像素各至多64MiB、行数至多10000、输出步长至多16384。超预算组合在接触设备前返回错误；默认完整平板的RGB600/Gray1200等组合尚受这些限制，不能称为完整高分辨率支持。

RGB能力报告总位深24，图像每通道仍为8，符合[TWAIN对总位深的说明](https://twain.org/wp-content/uploads/2017/03/TWAIN-2.4-Specification.pdf)。SET位深24会选择RGB。BW1、palette及原包部分独立8/24位深与像素类型组合仍未等价实现；其他单位、完整能力协商与SDK图像处理继续开放。

## 实际验证范围

- [最终本地9项检查](validation-20261126-134540/result.json)：固定TWAIN核心12组、参数12组、绑定链路10个场景分别通过优化与ASan/UBSan；另三项参考测试覆盖12,917个坐标/默认值/边界案例。
- 绑定场景包含默认RGB、300dpi RGB小区域、600dpi Gray小区域、参数透传、实际采集字节到TWAIN内存输出、重复会话，以及超预算时零设备调用。像素、事件和Win32 API全部为合成，不能计为真实图像。
- [Pi最终版本](pi-validation/20261126-134540-bfe5c2/ssh.stdout)：12组参数、12组既有核心和10个绑定场景通过；三次编译、12次fixture运行及SSH wait均为0。普通uid1000，没有root、USB、服务变更或Windows PE执行。
- [公开头文件核对](header-oracle/result.json)：Windows x86目标下13个公共结构大小/偏移和枚举列表偏移14通过。依据已固定的官方TWAIN1.9头文件，非Windows运行证明。
- [当前源码/PE核对](revision-verification.json)：绑定DS26624字节，SHA256 `7af0db56a1255c980c39b51ad3837221ddcdce549ea07257d9685686384e6136`；未绑定DS10752字节，SHA256 `01742457674e7d8e9eb7ffaab2c10f178c1bc21a60ba3add55ce804ea6252ee4`。均保留DS_Entry/序号1、stdcall尾声，无CRT、自动入口、TLS、延迟导入或可写可执行节。客户端4096字节摘要保持此前值。PE均未执行。
- [独立源码包复建](independent-source-validation/result.json)：只解压本包的新临时目录重建两个DS和客户端，三个PE逐字节一致；包内12,917例数学对照通过，无原厂材料依赖或PE执行。ZIP100185字节，SHA256 `63f42e6ca3ef810b5342c143d63b34a5fc8e2cc3ac0cb82aa8d62649dc898640`。

Pi首轮因GCC严格缩进警告停止，[诊断日志](pi-inspection/20261126-133034/ssh.stdout)及对应源码保留；只调整循环后的换行后通过。随后补上极小负坐标兼容边界，最终引用的是该修订后的本地/Pi/PE版本。

[源码、两个数据源与ABI客户端包](m1136-twain-settings-partial.zip)附[构建和运行范围说明](package/BUILD.md)。绑定版EnableDS可能启动扫描；ABI客户端加载未绑定版本。完整对应源码、定义文件和GPL全文齐备，本轮未安装工具或数据源。

## 版本与剩余工作

本轮修改共享核心，旧报告的哈希指向各自历史修订，不再要求当前工作树等于旧哈希。历史ZIP及源码快照保留，[本轮原文件基线](before/all-source-pins.json)和[现有文件差异](existing-source-changes.diff)可审阅。

仍需Windows/DSM实际运行、独立实扫与纸面确认、其他单位/颜色/插值及大页流式存储、完整UI/WIA/SDK/安装卸载、并发与异常恢复、x64等。扫描原稿和Windows环境尚未确认。S05/S06继续开放，完整目标没有缩小或标记完成。
