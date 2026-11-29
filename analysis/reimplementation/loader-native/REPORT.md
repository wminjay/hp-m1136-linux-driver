# 原生装载器核心与 Windows x86 验证包

已把 Python 装载和卸载控制接入独立原生 C 核心。生成的 Windows x86 DLL 已在隔离 WinPE 执行下列装载测试。

## x86 WinPE 装载与释放

在 x86 WinPE 10.0.19041.1288 的 RAM 盘暂存独立加载器、测试客户端及 38 个合成 SDK DLL。40 个 PE 均核对机器类型和包内摘要，ISO 解包与源文件逐字节一致。验证包内的 8 份装载源码、测试源码与接口清单也和当前工作树一致。[ISO 摘要](../../../toolchain/windows-driver-lab/loader-native-winpe.sLaOLH/iso.sha256) · [源码摘要](../../../toolchain/windows-driver-lab/loader-native-winpe.sLaOLH/current-source-pins.json)

首次运行返回 0，确认三个名称与序号别名、重复装卸、进程状态、两个报告遗漏、Windows 模块引用释放和 908 字节向量调用配对。随后在 RAM 盘临时重命名合成的 `LVKRN15U.DLL`，客户端按预期报告装载失败并返回 1。恢复文件名后重新运行返回 0。测试来宾正常关机并恢复原数据光盘。另有 45 项主机加载器回归通过。实际 SDK 算法、x64 ABI、并发与完整安装仍待验收。[控制台记录](../../../toolchain/windows-driver-lab/loader-native-winpe.sLaOLH/observed-console.txt) · [关机状态](../../../toolchain/windows-driver-lab/loader-native-winpe.sLaOLH/vm-after.txt)

## 初始构建

[Windows合成测试包](m1136-loader-x86-synthetic-tests.zip)为188895字节，SHA256 `c23af3f3ce904f3c8daeccc6abd570703507e954c4c04ddffc87d20557c39642`。包含部分兼容DLL、测试EXE、38个合成SDK DLL、完整对应构建源码、接口事实、构建记录和GPL全文。合成SDK函数用于装载契约验证，不能安装到真实应用/系统目录，也没有实现SDK图像算法。

## 实现与接口范围

[`loader_core.c`](../../../driver_reimplementation/native/loader_core.c)接通38组选择/请求计数、1603项绑定、两处跨库查询、1595个清零槽和8个保留槽。重复请求、失败装载计数、uint32回绕、调用FreeLibrary前清符号/返回后清handle、忽略BOOL结果、两个报告遗漏和仅报告legacy handle均保持所研究的正常返回行为。共享908字节临时对象不猜布局或补零，供vector init/free依次使用。

[`loader_win32.c`](../../../driver_reimplementation/native/loader_win32.c)有单个进程内全局状态，直接使用[LoadLibraryW](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw)、[GetProcAddress](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress)和[FreeLibrary](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-freelibrary)。序号按GetProcAddress低字约定传入，固定ASCII DLL名转为UTF-16。DLL没有CRT、入口点或自动装卸操作；调用者须串行化，SEH/异常、并发、DLL卸载时的完整SDK全局清理及x64适配仍未验收。

| x86导出名 | 原序号 | 对应行为 |
|---|---:|---|
| ?GetLoadedLibraries@LBase@@SAIXZ | 2104 | 返回已报告库掩码 |
| ?LoadLibraries@LBase@@SAIII@Z | 2977 | 两个uint32选择参数，返回报告掩码 |
| ?UnloadLibraries@LBase@@SAXII@Z | 4260 | 两个uint32选择参数，void |

仅这三个生命周期入口进入本轮DLL。其他Ltwvc导出、1603项SDK算法、TWAIN/WIA、Windows spooler/UI/安装器等仍未实现，不能把这个DLL更名当完整原厂替代。

## 已取得的证据

- [45项本地回归](validation/20261126-105610-dde9fb/result.json)通过：原Python37项，原生ctypes逐槽/调用序列对照6项，C普通/ASan+UBSan两项。C程序每种构建实际执行358个场景；逐槽对照还覆盖全部primary/secondary选择及800步确定性混合调用。
- [Pi ARMv6/32位](pi-validation/20261126-105403-9e226c/ssh.stdout)实际编译并通过358个C合成场景，compile/fixture/SSH wait0。使用普通uid1000，无root、USB、服务或Windows DLL操作。它证明可移植C控制核心在32位Pi运行，不证明Windows API运行。
- [x86 PE核对](windows-x86-20261126-b/pe-verification-with-source.json)与固定源DLL的三个导出名/序号一致，公开入口均为不清理调用者参数的cdecl返回；产品仅导入上述三个KERNEL32函数，无CRT、TLS、delay import或可写可执行节。这是静态核对，不能升级为Windows实际ABI验收。
- [两次独立构建](reproducibility.json)得到相同83456字节DLL，SHA256 `4287c613249d5bb0f5fc132def10c0ecdf779294cd05c2dbe7932143a265eb0f`。
- [Windows测试包静态核对](windows-fixture-20261126-c/static-verification.json)确认38个合成DLL覆盖全部1603次查询所需的导出，测试EXE只使用7项KERNEL32函数。客户端检查名称/序号别名、重复装卸、报告遗漏、OS模块引用释放和908字节临时对象。**客户端尚未在Windows执行。**
- [从ZIP独立源码重建](independent-source-validation/result.json)：在没有原厂二进制的新临时目录中，重新生成全部40个PE文件，与准备包逐字节匹配。未执行任何PE。

压缩包内 `WINDOWS-RUN.md` 给出固定命令 `test-loader-x86.exe`、退出码和预期JSON；`source/BUILD.md`给出独立重建命令。缺失的22个原厂可选SDK DLL仍是材料缺口，38个合成DLL不改变材料范围。

## 工具链连带改动及恢复

为取得缺少的lld执行Homebrew安装时，包管理器连带安装LLVM23.1.6、z3、xz、lz4新版本并切换默认链接，旧Clang一度因z3动态库名变化无法启动。旧版本未清理；随后恢复LLVM20.1.2、z3 4.14.1、xz 5.8.3、lz4 1.10.0的默认指向及99个可核对旧目标的公共链接，[逐项恢复记录](toolchain-change/20261126-104134-c9d3d3/restore-plan.json)保留。原Clang20.1.2实际正常启动并用于成功构建；新lld只通过明确Cellar路径及其子进程专用dylib搜索路径调用。

新增keg文件仍保留，没有删除旧工具或修改tap信任。后续构建器只使用显式工具路径，不执行安装或切换默认链接。此次连带安装超出项目所需，后续工具准备应先检查依赖变更范围。

## 后续验收

继续核对完整 Windows 与 x64 的 ABI、原版 SDK 的算法差分、并发及进程全局清理。x86 WinPE 的实际原生结果见本报告开头。
