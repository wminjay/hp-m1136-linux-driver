# HPImgFlt 图像处理核心移植

## x86 和 x64 WinPE 原生 GDI+ 验收

基线为 `4cf73b6`。在两台隔离 WinPE 10.0.19041.1288 来宾上，新的双架构探针加载独立滤镜核心，使用系统 OLE32 内存流传入 5×4 彩色合成 BMP，并由系统 GDI+ 解码、绘制和返回 BMP24。每种架构核对五份输出的文件头、尺寸、字节数及 258 个颜色通道值。原样、亮度、裁剪和 90 度旋转的最大通道误差为零。对比度相对参考整数公式的最大差为一个码值。两台来宾均返回零。[探针源码](../../../test_image_filter_windows.c) · [x86 控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-native.lueQ84/x86-console-transcription.txt) · [x64 控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-native.lueQ84/x64-console-transcription.txt) · [微软 WIA 图像处理说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/image-processing)

Mac 的 13 项滤镜回归通过。测试 ISO 的五份文件均读回核对，其中四份 PE 通过架构、导入及 x64 展开表检查。两台测试机已关机，两份配置和原光盘通过 SHA-256 恢复核验。WinPE 此次直接调用处理核心，完整 Windows 的 WIA 扩展加载、RAW 滤镜调用、纠偏及实体扫描仍待验收。[复跑介质](../../../toolchain/windows-driver-lab/wia-filter-native.lueQ84/m1136-filter.iso) · [ISO 和成员摘要](../../../toolchain/windows-driver-lab/wia-filter-native.lueQ84/image-filter-sha256.txt) · [关闭状态](../../../toolchain/windows-driver-lab/wia-filter-native.lueQ84/vm-after.txt)

## 初版核心移植记录

已新增独立C亮度/对比度、几何规划、GDI+处理及BMP24流输出核心，并构建x86/x64部分DLL和ABI探针。**尚未接入原滤镜COM类工厂、WIA回调、缓存流、RAW转换或预览，也未执行Windows PE或处理真实GDI+图像；完整HPImgFlt和整个驱动仍未完成。** 原包处理分层沿用[上一阶段证据](../wia-processing-inputs/filter-registration.json)。

## 来源与数值语义

[原始契约](original-contract.json)固定x86 HPImgFlt.dll SHA256 `2268f37b5d0138b84e023b0b4002712e5f367cb8f05af375ae06cf71a2f31aa5`、x64 SHA256 `24bb36e6c96d29ca087141cd9dfa079f5bdff9b4dd6a1be33ba97dd80cd5284b`。两架构的系数、处理主体、BMP写出和状态映射共八个函数区间、字节摘要及关键浮点常量均已保存；原包只作静态数据读取，没有执行。

[`image_filter.c`](../../../driver_reimplementation/native/image_filter.c)复现合法属性范围-1000…1000的映射：先作有符号整数 `(value+1000)/2`，结果最小1；黑点最多0.95，对比度分段计算增益，最高档用原始binary32常量0.9999。颜色矩阵的RGB对角为增益，最后一行RGB为平移，alpha和齐次项保持1。

原 x86 RVA0x29f0 用x87计算乘积和减法后才存回binary32；x64 RVA0x32b0用SSE先舍入乘积，再舍入减法，部分平移系数会相差末位。代码显式保留两种模式：x86用整数表示精确乘积/差并作最近偶数舍入，x64分两次binary32舍入，避免在ARM编译时悄悄合并或改变语义。Process随目标架构选用模式。证明范围为默认最近偶数舍入环境及合法属性值，不覆盖异常FP控制字或原包越界整数溢出。

[本地最终四项检查](host-final-result.json)通过。独立Python有理数/整数舍入oracle检查全部1,002,001组量化输入映射，两种模式共2,004,002次系数调用；它覆盖全部合法属性值的映射，并确认两种模式确实有差异。完整结果流的FNV32校验为x86 `2749153276`、x64 `322313729`，同一摘要随后在Pi重建中再次验证。摘要用于跨构建一致性，算法依据是独立oracle及原始指令。

几何核心保留裁剪平移、原纠偏分支和0/3/2/1旋转映射；零裁剪尺寸沿用原fallback，left归零而top保留。1,024组几何参数及状态映射对照通过。大于原32位平方范围的纠偏算术、非法尺寸/旋转以及超出调用者输出预算的请求明确拒绝；原包的非法参数/溢出行为未完整复刻。

## 实际处理调用与所有权

[`image_filter_win32.c`](../../../driver_reimplementation/native/image_filter_win32.c)接入系统GDI+：Startup、ICM流解码、原始格式/编码器匹配、目标位图/graphics/attributes、平移/纠偏、颜色矩阵绘制、释放绘图对象、旋转、RGB24 LockBits和BMP输出。这里使用Windows平台图像服务，没有用HP DLL替代处理，也没有自行猜测GDI+的像素量化和重采样算法。公开接口事实参考 [GDI+位图API](https://learn.microsoft.com/en-us/windows/win32/gdiplus/-gdiplus-bitmap-flat)、[Startup输入](https://learn.microsoft.com/en-us/windows/win32/api/gdiplusinit/ns-gdiplusinit-gdiplusstartupinput)及 [IStream](https://learn.microsoft.com/en-us/windows/win32/api/objidl/nn-objidl-istream)。

BMP保持原包24位、bottom-up、4字节行对齐、零DPI字段及向输出流末尾追加的行为；写出锁定位图提供的真实行字节及padding。正负Stride依据[公开BitmapData布局](https://learn.microsoft.com/en-us/previous-versions/ms534421(v=vs.85))处理。输出预算由请求max_output_bytes给出，单行上限128KiB；没有宣称GDI+解码内部RSS受硬上限控制。

与原包尚存的明确差异包括逐行写出替代128KiB批次、检查实际写入计数、部分非法输入拒绝及不确定释放隔离。输入/输出各持有一个引用；已知失败正常清理，不重发写入。解锁/释放失败、失败创建却返回非空对象等无法确认所有权时，保留相关对象、token和流引用并阻塞该状态，禁止重置后假装成功。原Win32Error映射到非失败HRESULT的异常组合在处理管线中归为unexpected，纯状态映射helper仍保留原映射。

## 合成、Pi与Windows构建

- 优化和ASan/UBSan分别通过50个C场景：参数/编码器/分配、各处理调用失败、脏输出、六种清理失败、短写/失败/越界计数、重入、正负步长、旋转/裁剪/纠偏和矩阵传参。索引格式的graphics失败按API返回传播，没有伪造成功。
- 11个BMP由Pillow独立解码，验证头、尺寸、行序、颜色通道和padding；像素来自合成GDI锁定缓冲区。**这证明流写出及调用契约，不证明真实GDI+的调色、纠偏或旋转像素效果。**
- [Pi摘要](pi-summary.json)及[SSH收据](pi-validation/20261126-192922-55dfe9/ssh-result.json)：ARMv6/32位、六份C/头文件，一次编译及50次fixture运行均wait0，SSH wait0，29.93秒。两模式全部量化输入摘要、11份合成BMP逐像素检查通过；uid1000，无root、USB、服务修改、Windows或私人图像。
- [Windows静态检查](windows-audit.json)：两架构部分DLL四个核心导出/序号1…4，29个系统导入；客户端六个KERNEL32导入。无自动DLL入口、TLS、延迟导入或可写可执行节。x64 DLL九条展开记录、客户端一条，导出/进程入口均有表或叶函数检查。四条GDI+/IStream结构布局断言随两架构编译通过；不是使用完整SDK/WDK头的编译，也没有运行Windows。

系统依赖为GDIPLUS、KERNEL32及MSVCRT的atan2/cos/sqrt三项。与原MSVCR90数学库/GDI+实际运行的像素和几何取整差异仍需Windows差分；不能把公式对照当作整个平台等价。

| 架构/产物 | 字节 | SHA256 |
| --- | ---: | --- |
| x86 处理核心DLL | 8704 | `cc710528317efdb41056c2f26bfe8470cdecbbd9095937bd637e3211f5bd848b` |
| x86 ABI客户端 | 3072 | `667f84fa62f230c77b7319711fa419b545973c2d181e6ccbc4554f18d781570b` |
| x64 处理核心DLL | 9216 | `5033f07aef14a3de25cb547ee70761306db0f77630bd4ba3cec58b6918372f2f` |
| x64 ABI客户端 | 3584 | `134017be1deb5ca836e0871a1f7923554622f5c0a47d3b33fa83ecdb78982d55` |

初版两个Windows目录保留链接失败记录，交付只使用`-final`目录。当前入口是M1136FilterProcess/Close/Tone/Geometry，尚不是原HPImgFlt COM导出，不能安装替换原模块。

[部分源码包](m1136-image-filter-core-partial.zip)23个文件、11份source材料、四PE；47741字节，SHA256 `235351b59f305422f38a66c5591147a95ba84aef4cadf4b14fa6426db6296da4`。[仅源码复建](source-only-rebuild/result.json)重建四PE逐字节一致，没有依赖原厂材料或执行PE。[构建/API及使用边界](BUILD.md)随包附上，GPL全文保留。包不含原厂二进制、反编译文本或实际图像。

[原183份输入](previous-source-pins.json)、[现有文档差异](existing-source-changes.diff)、[当前全局清单](current-source-pins.json)及[最终核验](final-check.json)保留版本关系；本轮处理代码全部新增，既有产品/测试/构建器不改。完整HPImgFlt COM/流/RAW/预览接线、Windows/WIA实测、真实扫描、SDK、UI与安装卸载继续开放，不关闭完整驱动目标。
