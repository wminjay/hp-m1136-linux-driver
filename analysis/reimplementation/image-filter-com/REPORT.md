# HPImgFlt COM、回调与缓存流：注入服务阶段

2026-11-26。**整个驱动尚未完成。** 新增可移植类工厂、IWiaImageFilter、应用端IWiaTransferCallback及缓存IStream，已经通过注入服务调用既有处理核心。**尚未提供默认Windows属性/内存流适配、RAW转换、原四个DLL导出接线或安装注册；没有执行Windows PE或真实GDI+处理。**

源码入口：[COM实现](../../../driver_reimplementation/native/image_filter_com.c)、[接口与服务契约](../../../driver_reimplementation/native/image_filter_com.h)。[源码包](m1136-image-filter-com-injected-partial.zip)含13份源码/说明/许可证、14个ZIP条目，34470字节，SHA256 `03425318c2b5992b707f49986b31b2bc68e4ab303879fa4b4c1b39f7c257eeb1`。[构建说明](BUILD.md)、[最终核对](final-check.json)。该包不是可安装的HPImgFlt.dll。

## 已实现的行为

- 静态工厂查询、拒绝聚合、原工厂AddRef返回2/Release返回1、LockServer和模块计数；滤镜/回调共享引用和IUnknown身份。
- Initialize检查项类别，失败仍重置取消标记；SetNewCallback可置空。FILE/FOLDER/ROOT初始化拒绝，传输时FILE/FOLDER绕过滤镜，ROOT继续读取处理属性。
- GetNextStream读取类别、格式、五项色调/几何参数及宽/高/位深；后三项按原实现读取但不成为下载裁剪范围。替换当前缓存不处理旧页；原有调用方引用继续有效。
- 完整14槽IStream转发。Write/SetSize增加显式缓存大小限制；Clone按原包返回底层缓存流，不能据此宣称进程内存有硬上限。
- 进度报告使用实际输出字节，缓存累积阶段为零。ENDSTREAM仅处理当前页一次、关闭其底层流并释放滤镜持有的引用；处理错误优先于应用回调错误，处理失败仍转发回调。任意非零返回锁存取消，后续ENDSTREAM跳过处理。
- 预览按值传RECT，读取范围限制、区域、名称、五项处理属性及格式，扣除预览起点后调用处理服务。Apply入口已委托服务，实际Windows WriteMultiple仍待适配。
- 失败调用返回非空接口、属性服务阻塞、处理资源清理未确认或释放分配失败时保留对象，阻止卸载和自动重试。析构释放未结束缓存的自有引用，不自动处理页面。

## 原始依据与接口区别

[原包契约](original-contract.json)固定两份DLL的整体摘要、各13个函数的机器码/反汇编、11个GUID和三组虚表。每架构分别核对7个滤镜槽、5个应用回调槽、14个流槽。x86预览尾指令为`ret 0x20`，与按值16字节RECT的32字节参数栈一致。原导出序号依次为CanUnloadNow1、GetClassObject2、RegisterServer3、UnregisterServer4，本轮没有将新核心导出成同名替换DLL。

应用端回调IID是`27d4eaaf-28a6-4ca5-9aab-e678168b9527`，槽3为TransferCallback、槽4为GetNextStream；已有扫描微驱动使用另一IID及相反的方法顺序。两者需要WIA服务桥接，本轮没有强制转换接口或宣称微驱动到应用端已经贯通。微软的[接口说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wia_lh/nn-wia_lh-iwiaimagefilter)、[字节报告说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wia_lh/nf-wia_lh-iwiatransfercallback-transfercallback)和[公共属性类型](https://learn.microsoft.com/en-us/windows/win32/wia/-wia-wiaitempropcommonitem)用于核对公开ABI与属性约定。

## 验证及范围

- [本机COM结果](host-com-final-result.json)：4项测试通过，优化/ASan+UBSan各61个路由/故障场景和1个实际处理核心集成场景。
- 集成链为类工厂→初始化→GetNextStream→缓存Write→ENDSTREAM→既有`imf_process`→合成GDI+→应用流。测试检查完整78字节BMP的预定像素及引用清理。输入解码和像素生成由替身提供，**不证明真实GDI+可以解码该输入或正确调色、纠偏、旋转**。
- [既有核心回归](host-core-regression-final-result.json)：2项测试、优化/ASan+UBSan各50场景通过，含既有两种舍入摘要和11份合成BMP独立解码。纯数学源文件未修改，没有重复运行上一阶段的全部Python数学穷举。
- [Pi摘要](pi-summary.json)：82.945秒，uid1000/ARMv6/32位，10份上传源码，两次编译及62次运行全部wait0，SSH wait0。没有root、USB、服务修改、私有图像访问或真实扫描。
- [两架构对象检查](windows-objects/result.json)：x86/x64分别12929/14854字节，未定义符号为空；x64的`.pdata`含26条记录。头文件固定结构/槽位断言通过。这是COFF编译检查，没有新增可运行PE或Windows异常行为证明。
- [源码包复建](source-only-rebuild/result.json)：包内源码4项测试再次通过，两个COFF对象逐字节一致。[核心x86](core-regression-x86/build-result.json)、[核心x64](core-regression-x64/build-result.json)重新链接的原有四PE也与上一阶段逐字节一致，仍未执行。

首轮Pi因GCC的misleading-indentation警告编译失败，修正语句换行后才通过；[首轮记录](pi-validation/20261126-195703-b401ad/ssh-result.json)和[编译诊断](pi-validation/20261126-195703-b401ad/remote-compile-com.stderr)保留。首次COFF复建仅时间戳字节不同，[失败记录](initial-object-rebuild-failure.json)保留；新增`-mno-incremental-linker-compatible`并断言时间戳为零后复建通过。另一次旧测试导入因`.venv`缺Pillow失败，随后使用既有系统Python成功运行，失败记录未覆盖。

## 差异与后续

当前实现为串行、不可重入的服务调用契约，只有引用和模块计数使用原子操作，不能当作完整多线程COM实现。相同对象更新时先AddRef再Release，避免原包自替换悬空问题；析构释放原包遗漏的当前缓存引用；关闭后流方法返回E_UNEXPECTED。对溢出矩形、失败脏输出、预算和清理失败的拒绝/保留也是明确差异。ENDSTREAM在应用回调前快照消息类型，不复刻应用篡改消息结构可能引出的旧引用异常。

下一步实现IWiaItem2/IWiaPropertyStorage与系统内存流服务、精确属性清理及RAW/BMP转换，再按原名/序号导出和接入Windows服务链。真实GDI+/WIA/TWAIN执行、非敏感实扫、更多打印模式/恢复、SDK算法、UI和安装仍在完整目标内。
