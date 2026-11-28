# 部分 TWAIN 数据源的 x64 构建与 ABI 检查

复刻版现在可以分别构建 Windows x86/x64 的未绑定数据源、采集数据源和直接调用客户端。原有 32 位产物保持本轮修改前当前基线的字节一致性。**Windows PE 执行次数仍为零；没有 DSM、安装或真实扫描验证，S05/S06 和完整驱动目标继续开放。**

## 来源与实现

[原包 ABI 证据](original-abi-evidence.json)确认 English/ScanDriver/x64/M1130.ds 是 PE32+，1,420,800 字节，SHA256 `bac884d28f902e67ee4a6b0064c13691c270c739ea9fc1c771bffcbf5525f4e2`，导出 DS_Entry/序号1。入口使用 Windows x64 参数寄存器和栈上的第五个指针；0x18002a173 读取调用者 32 位 Id，0x18002a183 读取 64 位事件指针，随后访问窗口消息偏移8。英文 x86 和简体中文 x64 也保存了摘要及入口指令，仅静态读取，没有执行原包。

[`twain_core.h`](../../../driver_reimplementation/native/twain_core.h)增加指针宽度、公开结构大小和字段偏移断言；Id/长度仍为 32 位，句柄和指针随目标扩大，公开结构保持 pack2。[官方头文件对照](header-oracle/result.json)以既有、固定摘要的 TWAIN 1.9 头检查 14 种公开结构、所有字段大小与偏移、对齐及 DSENTRYPROC 类型：x86/x64 各 143 项布局断言通过。头文件来源为 [TWAIN Working Group](https://github.com/twain/twain-specification/blob/master/versions/1.9/twain.h)，SHA256 `e8ccf06329c421aa39dfd89469c93c7c0208041e0055f5a88468dbd176b3b814`。

两个构建器新增 `--arch x86|x64`，默认仍为 x86。x64 使用无 stdcall 修饰的导入和 DS_Entry 导出、正确的 COFF machine、子系统6.00和高熵动态基址；x86继续使用原调用约定与子系统5.01。未绑定入口现在允许 x64；客户端输出标记对应架构。共享扫描/图像/文件算法和设备命令顺序没有改动，文件适配只更新架构注释。

初次 x64 构建发现 `-ffreestanding` 隐式关闭栈展开表。这与 Windows x64 非叶函数的展开约定不符；[Clang 说明](https://clang.llvm.org/docs/UsersManual.html#freestanding-builds)和 [Microsoft x64 约定](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention)解释了两者。构建器已为 x64 显式开启 `-fasynchronous-unwind-tables`。[当前展开检查](unwind-check.json)确认未绑定 DS、客户端、采集 DS 分别有 14/3/41 条记录，均覆盖公开入口；记录版本、顺序及代码/只读信息节经检查。初版未带展开表的两个目录和 [初始审计](pe-audit.json)保留为过程证据，**不进入交付包**。本轮只修订这两个 TWAIN 构建器，其他旧 x64 构建器仍需单独复核这一问题。

## 验证与产物

- [本地十二项检查](host-tests.json)与[三项坐标检查](coordinate-tests.json)均通过：核心、参数、原生位图、文件和绑定采集分别通过优化及 ASan/UBSan；另有192例 BMP、192例 DIB独立解码及12,917例坐标对照。
- [`test_capture_win32.c`](../../../test_capture_win32.c)现在在 64 位主机使用高32位非零的不透明设备、事件、SetupAPI、窗口、文件和全局内存句柄；全局句柄经独立表映射到实际分配内存。14个原有场景包含内存/原生/文件传输、配置、短写、待定、错误和释放隔离。32位分支保留可表示的句柄值。这些是合成 API 检查，并非执行 Windows ABI 的证据。
- [Pi摘要](pi-summary.json)及[原始收据](../twain-file/pi-validation/20261126-184227-13834f/ssh-result.json)：ARMv6、4字节指针、25份源码，五次编译和32次fixture运行全部wait0，SSH wait0，用时179.98秒。既有核心/参数/原生位图各12组、15文件场景、14绑定场景通过；普通uid1000，无root、USB、服务修改或图像采集。
- [最终六PE静态审计](pe-audit-final.json)：四个 DS 都只有 DS_Entry/序号1，无自动入口、TLS、延迟导入或可写可执行节。未绑定DS为5个系统导入，绑定DS为29个，客户端为9个；两架构的对应导入集合相同，无CRT/HP/LEADTOOLS运行库。该检查不证明Windows加载、异常展开或设备行为已实测。

| 架构 | 产物 | 字节 | SHA256 |
| --- | --- | ---: | --- |
| x86 | 未绑定 DS | 15360 | `8ed63744d32cca9c7449c1c8201772a997ddea87844eacdbe8ec07fcb60c57b7` |
| x86 | 采集 DS | 33280 | `4fae21a6aa9e50fa56de736209d4c2b5f3ae541261e28e2ad225eb44113956b4` |
| x86 | 客户端 | 4096 | `600939d641565b514df8b793c3c7e5d22a7d79f42034ff7d55c8f8f4dabc450d` |
| x64 | 未绑定 DS | 16896 | `c404a3e2ad4915ece5eebe15a9dd0666de8a3c60149e6fd56a10f632e28c195f` |
| x64 | 采集 DS | 36352 | `c53f9105029a75efa6b99513aed7c073412c8dafaee6be5b3b2f2054022fd5f1` |
| x64 | 客户端 | 4608 | `a047ad4dfcb7dce8a220dd6b29d93c22ac9f8840ede4f1cf1acaf6ceddffe3d6` |

当前32位比较使用本轮预改动工作树重建的基线，不覆盖之前阶段的历史产物。[修改前163份输入](before-source-pins.json)、[七份代码/注释及四份文档差异](existing-source-changes.diff)、[当前全局输入清单](current-source-pins.json)及[最终核验](final-check.json)保留版本关系。

[源码与产物包](m1136-twain-x86-x64-partial.zip)包含64个文件，其中47份source材料、六个PE及证据摘要；150358字节，SHA256 `bdcfa22fb78822e0cd04c966ff2e783f0ef4b0bffb9e5ce35fef66f20f535262`。[源码独立复建](source-only-rebuild/result.json)只提取包内source材料，重建四个DS和两个客户端，六个PE逐字节一致，没有依赖原包材料或执行PE。实际命令在构建记录内；[构建及使用边界](BUILD.md)明确了绑定DS的启动扫描和文件截断副作用。

本轮没有新装软件、启动Windows虚拟机、注册驱动或读取私人图像。完整TWAIN能力/模式、原包时机与异常差异、真实图像、DSM/线程/设备争用、Windows安装/UI及其余全包范围仍未完成。Pi上的配置实机证据沿用[此前阶段](../scan-config/REPORT.md)，不能升级为本轮x64或实扫验收。
