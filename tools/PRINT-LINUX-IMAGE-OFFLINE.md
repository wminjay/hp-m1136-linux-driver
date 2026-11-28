# Linux映像离线核验：数据，不是启动许可

`driver_reimplementation/print_linux_image.py`只接收不可变`bytes`、返回不可变事实对象。没有路径读取、进程启动、动态加载、设备访问或执行选项；对象可由调用者构造，不是安全能力令牌。

## 两个不同入口

- `inspect_arm_load_image(data)`：有界读取本项目已观察到的ELF32/ARM/EABI5 hard-float **ET_EXEC**加载信息。可读取生产二进制作为数据，但所有结果均`execution_authorized=False`。不是“ELF有效/安全”的通用认证。
- `inspect_pinned_fake(data)`：先按精确大小与SHA256识别**先前那一次v2 B实验已审核的5个fake数据产物**，再检查加载信息及直接依赖`libc.so.6`。无调用者自选摘要或角色扩展参数。已知生产摘要明确拒绝；任何其他构建/修改也拒绝。旧B许可已使用完，这些pin不能授权再运行一次。

固定数据来自`analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence/`。取回文件0600，仅以数据读取，不运行ARM程序。

## 本次实际检查

- 输入必须为真正的不可变bytes，52字节至2MiB；固定ELF身份/ABI、表大小/计数/范围，禁止扩展编号。
- LOAD文件/虚拟范围、32位溢出、顺序、4KiB配置页的虚拟映射不重叠、权限和对齐；不接受W+X，声明的映射总量/跨度不超过64MiB。这是文件配置检查，不证明实际kernel页大小/内存用量。
- ARM对齐、文件支持的RX入口；PHDR、INTERP、DYNAMIC、GNU_STACK、RELRO唯一、与LOAD实际字节对应；固定解释器`/lib/ld-linux-armhf.so.3`。
- 动态表来自**程序头的PT_DYNAMIC**，字符串由**PT_LOAD虚拟地址→文件偏移**转换；不信任`.dynamic`等节名定位加载行为。
- 动态表最多4096字节、必须终止且尾部全零，单值tag不可重复，NEEDED有界且名称不重复/无路径/非ASCII；字符串表至多128KiB。
- 仅接受已记录的动态tag集合。RPATH/RUNPATH、AUDIT/DEPAUDIT、FILTER/AUXILIARY、TEXTREL、FLAGS/FLAGS_1和未知tag均拒绝，不擅自解释。
- 对部分指针/长度/权限、REL项宽度及版本需求计数作有界元数据检查；不遍历或认证重定位、符号/版本语义、GNU hash链或代码。

故意不支持ET_DYN/PIE、TLS、其他解释器、未知program header、其他CPU/ABI和许多合法ELF变体。未来扩展需独立审查，不用宽松fallback迁就输入。

节表只检查边界，内容不解释：节表被改变的文件可能仍提供相同加载信息，但必然失去精确fake pin。相反，所有真样本的 proper prefix均因表边界不足被拒绝。解析通过不能替代完整ELF/符号审核。

## 尚未完成

- 文件路径/目录身份、私有快照、可信固定registry、跨ID准入、fd-exec绑定和进程回执。
- 真正用户授权来源、当前维护窗口、服务/任务/持有者检查。
- 实际解释器、libc、libusb及其递归依赖闭包的内容/路径/运行映像绑定；NEEDED只是字符串，不证明实际加载对象。
- 构造函数、指令、IFUNC/重定位行为、动态链接环境、运行kernel认证与设备作用。

结果固定保留`running_image_attested=False`、`dependency_closure_verified=False`、`instruction_set_verified=False`、`symbols_and_relocations_verified=False`及`executable_fd_bound=False`。先前Pi readelf/nm、编译器和实际fake测试的历史证据仍单独存在；本模块不重新建立这些现场事实。

生产仍拒绝`production_policy_not_enabled`。本阶段不改任何native代码、v2包、Mac父控制器或生产门槛，也不把“继续”当成新Pi/USB/打印许可。

## 本机验证

```sh
.venv/bin/python -B tools/validate_print_linux_image.py
```

验证器创建新的私有证据目录，保留源快照/命令日志；固定读取已取回6个ARM数据样本，运行新增专项及隔离优化模式测试、既有39项包边界测试，并调用**未修改**的父控制器验证器取得原1147项全套及34项隔离回归。回归仍使用此前固定摘要的Mac fake；不新编译C，不执行ARM数据，不联系Pi。

新增专项位于`tools/test_print_linux_image.py`，单独记账，不改变历史根目录1147项的固定计数或pin。`-O`隔离检查验证新解析器没有依赖可被移除的assert。失败保留停止，不自动重跑；验证器超时也不是所有派生测试进程已经退出的证明。
