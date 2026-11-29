# 打印参数叶函数与页面尺寸

基线为 `22b217b3866379d9e370b634c9443aeb71fa2ca7`，2163份既有源码已核对。本阶段新增独立 `print_parameters.c/.h`，实现原SD私有GetDefaults、ValidateDevmode的计算规则和原GC ReportDimensions的整数计算。已有生产DDI、文档序列化、ZIMF接收、渲染/JBIG及扫描源码没有修改。

## 实现及边界

`pp_defaults`补原私有版本/标志、区域制式标志和16项默认纸张。`pp_validate`保留原私有标志判断、五段3位纸盒选择、有效自定义尺寸的保留、纸张回退、单位转换、分辨率列表校验及DefaultRes→PrintQuality/YResolution回退。ANSI和Unicode公开字段按各自偏移访问，输入有长度和配置数组上限，不执行名称编码转换。区域制式和国家查询的成功状态独立，调用者显式提供已解析配置及纸张描述回调。

`pp_dimensions`保留原单位选择、Win32 MulDiv舍入、按8倍alignment向下取整、毫米/像素/偏移和物理大小、非方形分辨率的原整数近似aspect算法。方形分辨率的aspect为100/100/141，没有把它替换为DPI或通用sqrt。负偏移和正负半整数包含在合成对照中。[MulDiv官方契约](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-muldiv)用于明确导入API替身的舍入和溢出语义；它仍是替身，没有实际调用Windows MulDiv。

`pp_apply_dimensions`将13项计算结果写入已有完整私有W DEVMODE的几何扩展。它先检查长度、版本、偏移、DPI和当前24bpp PDEV存储域；拒绝时不写入。**尺寸计算本身可以返回无法创建设备的结果，不能将计算成功等同于可打印。** 默认/校验接口在纸张回调失败前可能已经修改私有标志；头文件要求使用工作副本，没有虚构事务回滚。

这四个pp接口是有长度的自有API，返回值不是原导出的ABI；原GetDefaults返回0x134，pp_defaults成功返回1。它们没有实现GC标准默认DEVMODE的构造、完整私有合并、配置/注册表加载、DevParams全流程、纸张方向/缩放/渲染策略或原SD/GC导出适配。现有Win32默认入口没有自动切换到这组函数。

## 原指令依据

原SD32 SHA256 `54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa`；原GC32 SHA256 `346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6`。`original.py`实际执行SD GetDefaults RVA1660、ValidateDevmode RVA1670及其内部指令，和GC ReportDimensions RVA65460及内部整数算法。配置、纸张/纸盒/分辨率列表、两项Locale查询及MulDiv是显式合成服务，不加载Windows或访问设备。每次调用检查stdcall栈和四个非易失通用寄存器。

正式 `original-04` 保存160份私有默认、1000份校验、722份几何结果；每份输入/完整输出和摘要都保存。1000份校验包含200份针对自定义尺寸非正值、纸盒位段及分辨率组合的额外输入。722份几何覆盖8组DPI、5种显式/隐式单位、3种纸张单位、6种alignment（含超过32），正负偏移及两项零DPI。生成器快照与重新生成的三份文件逐字节一致。

合成夹具3001484字节，SHA256 `c0b2e265be480ffd64f18009495891a70b8c59788e923ad2e3d4d37115311ab3`。随机数据使用固定种子1136，来自自行构造的DEVMODE和描述，没有用户文档、图像或原厂实现代码。

## 验证结果

| 方法 | 实际通过 |
| --- | --- |
| 本机O2、ASan+UBSan | 每版320次默认、2000次校验、722次几何、573次PDEV解析接线、147次几何拒绝、40项故障/边界 |
| Pi ARMv6 ELF32 O0/O2，uid1000 | 同一组C客户端及上述结果，普通临时目录，无root/服务/USB |
| 隔离源码包 | 仅源码、GPL全文和合成夹具重新构建并通过相同结果，不依赖原厂库 |
| Windows x86/x64 COFF | 新生产核心严格交叉编译通过；没有链接DLL/EXE或执行，不能算Windows原生通过 |

320/2000分别是160/1000份原ANSI观察的ANSI及字段布局转换后Unicode两次读取；**不是320/2000份原Unicode函数调用**。几何写入测试实际调用未修改的生产 `pd_parse_devmode`，核对像素、DPI、毫米、物理大小、偏移和aspect。573份进入其支持域；147份因当前尺寸/存储域拒绝，另两份零DPI原函数和新核心均返回失败。测试没有注册HDEV、创建真实GDI表面或提交spooler作业。x86 COFF还有待链接的 `__aulldiv` 运行时符号，x64无未定义符号；两者均未作为可加载模块交付。

初次客户端包含头文件不完整的编译失败保留在host-01。host-02暴露原参考调用中纸张描述/区域参数顺序错误，原始original-01及其重现保留，未作为正式几何依据。修正原调用后host-03优化通过；Homebrew Clang 23 ASan在main前的初始化重入锁中停留，120秒超时终止，sample栈记录保留。正式host-04使用系统Apple Clang 21，优化和ASan/UBSan均通过。source/Pi包和主机最终源码摘要一致，没有通过更改生产数学来迁就错误参考。

## 剩余工作

原DevParams还会组合上下文、纸张区域、方向/缩放、双面、字体和设备配置；本阶段不以三个叶函数替代该完整入口。下一步需独立还原GC配置来源与完整DEVMODE重建，把正确参数交给ZIMF解释和原渲染/FED，再连到最终PJL/ZJS及spooler。原Imf/GC ABI、注册安装/签名、Windows原生参数路径和更多设备/纸面验收仍开放；整个驱动目标未完成。
