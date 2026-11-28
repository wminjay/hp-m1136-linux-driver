# V2 Pi 构建/fake 验证包——未获上传或执行授权

本包与旧v1并存，不覆盖旧包、工具或失败/成功证据。用途仅是验证新增SHA/审计核心、原生journal及受阻断CLI在Linux ARMv6上的编译和fake行为。源码已有Mac验证；新包准备或Mac通过不能冒充新版Pi结果。

## 内容与限制

- 精确17个源文件/许可证/测试/说明/合成fixture，另加外部摘要锁定的包manifest；没有二进制、凭据、真实设备配置或`scans/`。
- 唯一job为此前生成的56,455字节合成作业，SHA256 `30fa9475c3911332069d6b6c20bfc509ee0523aead2da8b6ead5347131561b47`。附固定合成manifest，不含用户文档或证件。
- 不携带Mac专用父控制器；固定fake Mach-O摘要不能用于Pi。包内Python仅是build/test runner，不是Linux生产launcher或实际批准来源。
- 所有capsule、ID及故障配置仅用于fake fixture；不会改变生产阻断。新生产入口仍拒绝`production_policy_not_enabled`，不允许借旧产物绕过。

## 必须另行批准的范围

本地生成/verify-only不联系Pi。上传、创建Pi目录、编译、运行fake均须**新的明确批准**，旧B许可不沿用。

获准后仍须先核对当前负载、空间及原有服务/队列状态；异常即停止，不安装依赖、sudo、改配置、取消任务或停服务。保留CUPS/HPLIP/AirSane原状态。未批准USB打开、枚举、抓包、打印、扫描、电源设置、detach/reset/clear-halt或恢复操作。

## 审定后才可采用的顺序

1. 在全新0700目录保存包。先用Mac记录的archive摘要核验，再检查18个成员全部是规定的0600普通文件，无符号/硬链接、特殊文件、重复名称或越界路径；只在来源验证后运行包内Python。此包不实现上传或自动解包。
2. 使用外部manifest摘要做默认verify-only（不启动子进程）：

   ```sh
   /usr/bin/python3 -I -B bundle/tools/print_pi_v2_build_check.py bundle \
     --manifest-sha256 <另行记录的manifest摘要>
   ```

3. 另行获准才追加 `--execute --output <源码bundle以外的全新目录>`。标志和摘要不是授权服务。
4. 执行门核对Linux/armv6l/32位、现有libusb头文件及库的精确摘要、pkg-config版本1.0.26及编译器target。变化即停止；不自动适配或安装。
5. 串行编译5个fake程序：audit-tests、required-tests、journal-tests、fake-cli、fault-cli。保留`-Werror`、ARMv6/VFP/hard-float参数；不向fake链接libusb。每个程序执行前核验ELF32/ARMv6/ABI、20个强fake libusb符号及fake clock、无USB/loader/device/process危险导入、限定动态依赖、无RPATH/RUNPATH。绑定审核前后及每次执行时的二进制摘要。
6. 运行170个C审计场景（42个回调边界）、旧无审计入口拒绝、309个journal/plan API例（280例是截断长度，并非USB场景）、fake CLI帮助及参数拒绝。六个合成CLI样例覆盖正常、bulk返回checkpoint丢失、最终checkpoint丢失、启动同步失败、部分header及close不确定；每例另测同ID拒绝，日志字节不得改变。重复调用仅是fake拒绝测试，不是生产重试许可。
7. 用原构建脚本编译真实libusb链接的受阻断入口，仅由readelf/nm及文件读取做静态检查。**生产程序绝不进入执行允许表，连`--help`也不运行；不用ldd或加载动态库。**
8. 重核来源及系统libusb摘要；保留不可覆盖的命令/报告快照、stdout/stderr、各fixture与最终结果。错误或超时停止，不自动重试/修复/删除或换目录续跑。单命令测试超时180秒不是整体完成时限，也不保证编译器所有派生进程已退出；只适用于这些非设备构建/fake任务。

## 信任与证明边界

哈希和fake链接不是OS沙箱。可信现有OS、编译器/binutils/pkg-config、文件系统及协作目录是前提；不抵御恶意同UID/root、工具篡改或不可靠存储。package manifest自述与测试capsule不构成实际用户授权。

文件检查与有界journal链读回仅服务于固定测试fixture，不是完整生产失败trace认证；完整文件不能证明最后fsync返回，主机计数/exit0不能证明纸面输出。没有Pi sanitizer、整套Python或Windows ABI验收承诺。

即使Pi未来通过，也只关闭新版构建/fake子阶段；真实授权、可信固定根/生产启动链、运行时身份/依赖/内核、维护窗口及条件恢复仍需完成，C/D仍须单独批准。
