# WIA 2.0 原生属性校验层

新增WIA2属性校验核心及Windows服务适配，覆盖原包的校验方法和两个属性依赖助手；x86/x64模块及ABI客户端已构建。**当前模块不是可安装的WIA COM驱动，没有设备树或采集接线，没有执行Windows PE、注册组件或真实扫描，完整驱动未完成。**

## 本轮实现及原始依据

[`wia_properties.c`](../../../driver_reimplementation/native/wia_properties.c)重建原包x86 `10007640`、x64 `180008ff0`的属性处理，以及扫描意图/数据类型助手。[原始二进制契约](original-contract.json)记录两个文件完整摘要、函数位置、GUID和分支规则；[x86指令](x86-7640.asm)与[x64指令](x64-8ff0.asm)保留。反编译参数错位通过指令和两种架构交叉核对，没有执行原厂代码。

- Root类型直接调用最终属性校验；Flatbed/Auto读取台面尺寸，更新75/100/150/200/300/600/1200的X/Y合法列表，两轴的nominal均取当前X值。
- Feeder选择1/32启用、2禁用，其他值保留前态；读取返回S_FALSE按2处理。启用且X分辨率在七档列表中、又不为300时，标记X/Y改变并写300；未知分辨率不冒充已支持值。此分支存在不代表M1136拥有馈纸硬件。
- CurrentIntent低四位1/2/4分别选择RGB24/Gray8/阈值1位；其他非零组合拒绝。数据类型变化时处理位深，随后更新通道数和每通道位数。调用changed-value助手时，位深的NoValidation参数传递数据类型的changed标志。
- 图像类别经服务更新格式与区域；FinishedFile/Folder保留对应跳过规则。RAW/BMP的扩展名按大小写精确比较，必要时改为大写RAW/BMP；其他格式不强改。最后调用服务的普通属性校验。
- 保留原包flags不使用、device-error输出不改写，以及部分读取/合法列表/馈纸写入错误被忽略的行为。不能把这些分支返回成功解释为实际Windows已接受属性或硬件支持该模式。

Microsoft说明[属性校验需要处理依赖关系](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/writing-wia-properties-by-a-driver)，[changed-value结构](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/ns-wiamindr_lh-_wias_changed_value_info)保存前后值；[wiasUpdateScanRect](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamdef/nf-wiamdef-wiasupdatescanrect)使用千分之一英寸的台面范围。本模块把实际属性存储、格式和区域处理交给Windows WIA服务，没有把替身实现计为这些系统函数的运行证明。

[`wia_services_win32.c`](../../../driver_reimplementation/native/wia_services_win32.c)接到15个WIASERVC及2个OLEAUT32函数，构造PROPSPEC/VT_I4 PROPVARIANT并处理BSTR。核心与服务调用分开，可供后续真正的IWiaMiniDrv实现委托；现在只导出自有 `M1136WiaValidate`（序号1），不提供DllGetClassObject或注册入口。

输入与资源边界有明确差异：无效NULL状态/已知格式的NULL BSTR返回错误；Feeder上下文创建失败时停止；失败创建留下资源或释放失败时保留上下文并阻止该state继续调用，不猜测释放完成、不重试。原包相应路径可能忽略错误或继续使用无效上下文。这些边界、线程/COM生命周期及完整失败语义仍待Windows验证，不能称为所有输入等价。

## 验证与产物

- [最终本地2项检查](validation-20261126-145154/result.json)：优化和ASan/UBSan分别通过12组、180次合成请求。覆盖五类条目/未知类别、16种意图组合、数据类型/位深依赖、扩展名、选择/分辨率组合、服务失败逐步注入、上下文/BSTR释放及阻止重复操作。服务替身核对参数、结构内容和保留字节，不读取图像。
- [最终Pi结果](pi-validation/20261126-145153-dbcbc0/ssh.stdout)：ARMv6、4字节指针下，同一核心和服务适配通过12组/180次请求，compile、fixture和SSH wait均为0，用时28.83秒。普通uid1000，无root、USB、服务修改、注册、Windows PE或真实扫描。
- [两目标ABI布局检查](abi-layout-probe/result.json)：依据公开字段与原始调用方的步长/偏移，分别在Windows x86/x64目标通过12项断言。PROPSPEC为8/16字节，property context为12/24，changed-value为40，当前VT_I4 PROPVARIANT布局为16/24。**这不是对安装WDK头文件的编译核对，也不是Windows运行证据。**
- [x86静态检查](windows-x86/static-verification.json)和[x64静态检查](windows-x64/static-verification.json)：模块分别6656/7168字节，均只有M1136WiaValidate/序号1；x86尾声ret0x1c，x64为标准ret。无CRT/原厂库、自动DLL入口、TLS、延迟导入或可写可执行节，只有上述17个系统导入。
- 模块摘要分别为x86 `3691921d0937a9054963ed25c9a6d792c5b4c0604547218e3bb644b1bf5aacfd`、x64 `b2a1331b3bdb9dd81f759e4103611ffe894146c9735724a191f61e6936c235bb`。ABI客户端3072/2560字节，只加载模块并测试在服务调用前被拒绝的非法参数；未运行，不能代替WIA条目或设备验证。
- [独立源码复建](independent-source-validation/result.json)：只解压本包10个source文件的新目录重建两模块与两客户端，四个PE逐字节相同；包内优化/sanitizer两项检查通过，无原厂材料或PE执行。
- [源码及两平台结果核对](revision-verification.json)确认新源码匹配本地/Pi/PE；既有产品代码未改动。文档另列差异，没有无理由重跑不相关扫描/打印测试。

最初本地包装器把请求数预估为200，而C程序实际180次全部通过，已改为精确核对180；早期测试替身缩进也已整理。Pi首轮在测试替身的GCC缩进警告处停止，[诊断](pi-inspection/20261126-145043/ssh.stdout)保留；只修改该行换行后重跑通过，产品代码/PE没有因此变化。

[完整源码及四PE包](m1136-wia-properties-partial.zip)28文件、50189字节，SHA256 `9d703dfff90ca8de32260d8e3406fe97697c16d4d5056f69879e43773682ab1a`；含GPL全文及[构建/调用范围](package/BUILD.md)。包不含原厂二进制或反编译代码，没有安装工具或驱动。初版包仅因验证字段明确排除文档变更而修订，旧包及复建记录保留；最终引用修订后的摘要与检查。

[文档基线](before/source-pins.json)、[文档差异](existing-source-changes.diff)及[当前源码清单](current-source-pins.json)可审阅。既有TWAIN发布包与历史记录保持。

仍需真正的COM类工厂/IStiUSD/IWiaMiniDrv对象、设备树和属性初始化、格式枚举、设备状态/错误、图像传输与取消、WIA1分支、Windows运行和安装卸载。独立实扫/纸面、其余打印和SDK/UI/架构/恢复范围不缩减；S07及完整目标继续开放。扫描原稿和可用Windows环境信息尚未确认。
