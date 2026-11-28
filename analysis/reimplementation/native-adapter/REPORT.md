# Python桥接 → ctypes → 原生C内存后端

日期：2026-11-07。最终验证`2026-11-07T17:41:02.823417+08:00`。

本轮将既有Python事务/传输/完成确认，接到上轮C资源所有权核心。**执行真实的自有C代码、原生缓冲区和pthread，但资源和输入流仍为合成；没有USB后端。**

- Python新增**39项**，合计**550 = 511 + 39**，0失败/错误/跳过。
- 新增**15个C ABI场景**，普通、ASan+UBSan、TSan构建均通过，每轮含200次串行传输。
- 旧22个原生所有权场景直接重新编译并在ASan+UBSan下通过，未覆盖其历史验证文件。
- 新39项及三个演示在隔离目录通过，只用13个项目Python运行模块、自有C源码与本地新编译的库，不需要原厂文件或SDK清单。
- **Python/ctypes进程本身未作全进程sanitizer运行**。检查器结论针对原生C ABI测试程序及其共享库，不扩展成整个CPython/FFI系统的形式化安全证明。

没有Pi/打印机访问、真实扫描、服务修改或部署，也没有执行原厂DLL/HP插件。现有实机路径仍依赖HPLIP/HP插件。

## 文件与复现

- [原生ABI头](../../../driver_reimplementation/native/scanner_memory_abi.h)、[C内存provider](../../../driver_reimplementation/native/scanner_memory_abi.c)
- [Python适配器](../../../driver_reimplementation/scanner_native_memory.py)、[桥接演示](../../../driver_reimplementation/scanner_native_demo.py)
- [Python测试](../../../test_scanner_native_adapter.py)、[C ABI测试](../../../test_scanner_memory_abi.c)
- [验证器](../../../tools/validate_native_adapter.py)、[validation.json](validation.json)

```sh
cd /Users/jamie/m1136-power-research
.venv/bin/python tools/validate_native_adapter.py
```

每次验证生成新的`runs/<本机时间标签>/`目录，不热覆盖已经加载的共享库。该次运行目录及普通构建库路径分别记录在`validation.json`的`run_directory`、`memory_library`。本次演示可直接运行：

```sh
.venv/bin/python -m driver_reimplementation.scanner_native_demo \
  --library analysis/reimplementation/native-adapter/runs/20261107-014053-303379/libmemory-normal.dylib
```

只显式加载可信的本地自编译库；版本magic用于发现不匹配，**不是代码信任或安全沙箱**。加载动态库本身会执行原生代码，不应把不可信文件路径传入。导入Python模块不会自动编译/加载库，不搜索HP插件、不打开设备。

## 1. 不把平台线程结构硬塞进ctypes

C ABI只暴露固定宽度整数、数据指针及显式容量，不让Python猜测`pthread_t`、互斥锁或`struct ns_owner`的布局。原生owner保留在C注册表，Python拿到单调生成的本地ID。

调用链为：

```text
ScanBridge / BoundedChannel（recovery=True）
  → NativeMemoryBackend
    → ctypes.CDLL（明确argtypes/restype）
      → scanner_memory_abi
        → scanner_owner
          → 自有C工作函数 / pthread / 模拟资源
```

工作线程不回调Python、不持有Python对象指针、不依赖获取GIL才能结束。所有传入字节在返回到Python前复制到C拥有的内存；读取结果只有join确认后才能复制回Python。

这里的内存provider没有可切换为USB的运行参数，也不接受外部工作函数指针；不能把同一演示改个设备路径就当真实驱动使用。

## 2. 同一次调用，从绑定前中断到释放后中断

Python先保留`CallTicket`对象身份、序号和当前绑定，再跨入C。C记录bound/started/finished，避免“超时后新建一个通道就算恢复”。

覆盖的断点包括：

- **C bind前**：若注册表证明该序号从未被接纳且无在途工作，回报确定未提交，finish封存序号，禁止后来再启动同一序号。
- **bind后、start前**：保留绑定，恢复仅确认没有启动worker，不重试原调用。
- **start后**：C可能已经运行工作线程，即便Python还没收到返回值，缓冲区及调用身份仍由C/Python两侧保留。
- **observe/copy后**：未retire前原生结果仍存在，可以再次复制已完成的结果，不能重新执行原读写。
- **finish后**：先把结果和证据保存为Python不可变数据，再retire原生传输；C已释放但Python还没收到返回值时，使用缓存及幂等finish，不再访问已释放缓冲区。
- **close/forget后**：C先保留“已关闭”的元数据记录，Python确认后再删除；中断后明确dispose可以完成本地收尾，不重复释放父资源。

新测试既有受控Python异常注入，也有测试进程内实际`SIGINT`。实际SIGINT测试在ctypes阻塞等待时发给该测试进程，不涉及打印机。**Python处理信号可能延迟到C调用返回，不能因此声称可以抢占任意卡住的原生函数。**

## 3. 取消、完成、原始证据继续分开

- 主机取消只设置原生合作式标记并唤醒测试条件变量；不是扫描协议CANCEL=3、RELEASE=1、pthread_cancel或USB reset。
- 忽略取消的原生工作仍保持在途。只有测试明确放行gate、实际join后才可完成回收；生产代码没有自动放行、自动重试或析构清理。
- 已知短写只确认其字节数，不补后缀、不发下一段。原生有效count只代表单次调用结果，不代表整条命令或设备ACK。
- 完整已settled的带错ACK仍走原有事实保留路径：例如LOCK ACK加原生错误可以保留扫描锁HELD事实，同时会话FAILED。
- 收割路径的晚到字节只作为证据返回，不重放到失败会话；本地关闭不会把扫描锁状态改为NONE。
- 原生完成报告已经标记过期，即使外层时钟尚未判超时，也保留为错误；有效完成/字节事实仍可记录，不假装成功。
- 非法/未知原生count保留原始十个报告字及同时出现的原生错误，不能变成确认0字节或导出未初始化数据。适配器可以在**已join**时返回带错的settled结果，允许本地收尾；写count仍为None，读数据仍不被猜测。
- C内存provider还拒绝“实际只准备2字节，却报告3个有效读字节”这类会导出未初始化内存的配置。超容量count故障测试只制造错误报告，不真的越界写。

整体恢复期限和观察次数仍由原有Python通道执行，适配器不刷新它们。C入口接收正的相对预算，内部重新换算原生单调时钟，不假定注入时钟与C时钟有相同绝对起点。单次最多30秒，不是硬实时调度保证。

## 4. GC、库卸载和资源遗留

没有`__del__`或自动关闭：仍在途时“析构就free”会制造悬空指针。

- Python显式保留未dispose的backend；`retained_backends()`让同一控制线程能找回它们进行明确收尾。以Thread对象身份而非可复用的数字线程ID匹配，并对注册表取快照。控制线程应在退出前完成收尾；不支持跨线程接管遗留owner。
- C注册表独立拥有原生session/work/缓冲区，不依赖Python引用是否及时赋值。
- 原生库通过`dladdr`找到自身并保留**进程生命周期的dlopen引用**，避免Python对象回收/解释器收尾时仍运行的C线程失去代码映射。**该引用有意不dlclose，不宣称共享库已经卸载或整个进程内存归零。**
- 每库最多64个owner；每backend有1MiB输入流、1MiB/1024步脚本、1024条/4MiB保守证据预留上限。达到上限会拒绝，不静默丢弃证据。
- 源码/库路径按明确版本使用；已加载路径的文件哈希变化会被拒绝，不热替换原生代码。DLL符号版本检查与文件哈希不是防恶意依赖或其他进程干扰的安全边界。

正常关闭后各owner及传输分配归零，但仍可能保留用户要求的Python字节证据和库映射。不以此声称无任何形式的进程常驻内存。

## 5. 三个端到端演示

本次`runs/20261107-014053-303379/demo.json`及隔离演示一致：

1. **正常单页**：命令`[0,7,2,1]`，SET头/体分两次原生写；Gray8两行`abc/def`，完整源字节`abcXdefY`保留，随后协议释放ACK与本地关闭分开完成。
2. **在途LOCK写取消**：只有一次原生提交；主机取消后确认累计7字节、合成状态77。本地关闭后会话仍FAILED、扫描所有权仍POSSIBLE。
3. **晚到LOCK ACK读取**：原读超时，显式测试放行后保留32字节；不重放、不恢复会话或改写扫描所有权，最后仅本地收尾。

测试另外区分正常扫描协议取消`[0,7,2,3,1]`与主机传输取消：前者的主机cancel计数为0。

全部设置、状态标签、ACK和像素均为合成内容，不是捕获的真实扫描消息，也不是硬件模板。

## 6. 验证和版本链

- 初测33项及其源码在`tests-first.log`、`source-first/`；补充逐字节分片、带错ACK事实和协议/主机取消区分后，首轮完整验证36/547保留于`validation-first.json`及对应run。
- 复查补上原生期限标记、并存错误的传播，以及Thread对象身份绑定，最终新增39项、全套550项通过。另一次38/549验证也保留在独立run中。
- 三项新回归在首轮快照上产生3个预期断言失败、0错误，见最终run的`regression-before-fix.log`。旧C/头文件也从该次快照重新编译，没有混用结构布局。
- 全套550项仍包括较早管理协议的捕获回复；不能把整个回归称为纯合成。
- C ABI 15个场景涵盖读写复制、取消/忽略取消、未提交证明、错序号、无效count、线程归属、容量和64-owner上限等，每轮含200次串行传输。不同检查器构建重复同一组场景，不冒充45项独立功能。
- ASan释放后访问、UBSan整数溢出、TSan竞争三个故意错误控制再次被检出，独立日志保留；它们的非零退出是预期，不是正常测试失败。
- **62份原始证据、61份此前源码/工具、8份历史验证JSON全部未变**。本轮7个新源码/工具文件，仍沿用已登记的4次历史源码转换，没有修改旧Python核心或C owner。
- 源码快照、构建命令、全部日志、库/可执行文件哈希和依赖表在本次run目录；`validation.json`同时存一份于run目录和本报告目录。
- 实际环境Darwin arm64、Python3.13.5、Apple clang21。Python3.11仅语法检查；Linux、Pi、Windows没有运行验证。动态依赖未见libusb/hpmud/HP插件，这不是内核USB系统调用审计。

## 7. 仍未解决的边界与下一步

**NativeMemoryBackend不是USB后端。** 原生worker join也不证明外部异步USB/内核传输或事件回调已结束；真实后端必须单独证明全部使用者的生命周期。

claim/close中断虽能由明确的backend.dispose回收其本地模拟资源，**原有BoundedChannel的UNKNOWN租约或close在途标记不会被私下改掉**。该类事实回传尚未接入通道恢复API；绑定前的参数/容量拒绝也不承诺均能按新票据收割，必要时仅显式backend.dispose收尾；不能把backend清理完成说成桥接自动恢复，也不能重复提交旧扫描。

下一项是实际USB后端的API/完成回调契约与受控捕获方案，包括身份、独占、队列/服务保护、可用模板、取消、重复扫描和恢复验收。每次两个线程的原型仍缺Pi1性能验收，不能直接替换现有插件。

目前无需用户操作设备；进入实机步骤前先说明操作、影响、隐私及恢复计划，再请求确认。完整打印编码、TWAIN/WIA、SDK、Windows ABI、UI/安装卸载仍按[矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)推进。本轮不是原厂二进制差分或双团队clean-room证明，不改变原材料许可。
