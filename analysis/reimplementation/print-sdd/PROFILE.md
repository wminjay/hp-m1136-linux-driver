# M1136 SDD 配置与标准 W DEVMODE

`psdd_resolve` 从实际 `HPM1130SD.SDD` 给 GC 校验、SD 参数和 GC 标准默认值构造配置。支持型号节与 `DefaultPrinter`、自动送纸的纸型过滤、分辨率配对、地区默认纸型、能力位掩码和私有默认值键。解析出的值经已有的纸张几何回调交给 PDEV。原 GC 的介质列表读取容量为 12 项，文件中的 16 项介质里，前 12 项进入兼容校验结构。分辨率列表优先使用 `ResolutionXY`，否则把 `Resolution` 中的每个值作为 X/Y 对。

`psdd_defaults_w` 提供尺寸查询、ANSI 标准默认值生成、独立私有校验和和既有 A/W 包装。调用方仍提供打印机名称、设备名、系统版本和超时，并接入当前代码页服务。Win32 队列的 DataFile 定位和注册表覆盖、原始 DocumentProperties UI 和合并路径、正式 DLL 导出及安装验收仍待完成。

## 验证

- 实际文件驱动原 GC 指令解析 5 个纸盒、18 个纸型、12 个介质、1 对分辨率、6 个 N-up 值以及 9 个功能字段。实际文件内容通过测试的 profile 服务传入，并使用无队列覆盖的环境。三组区域设置的原 GC 标准默认值均执行实际 SD 默认规则。两次对照得到相同的 `profile.bin`，SHA256 为 `debe625716b63686226bab5ea8f9aaf0aec74cf7503490d82db16f60e4c8a416`。
- 本机 O2 和 ASan+UBSan 比对六个列表的每项及三份完整的 976 字节 ANSI 默认模式。同时通过 624 项已有原几何对照、非等轴 DPI、型号覆盖、自动送纸过滤和输出容量边界。A4/600 dpi 本机实现在传入已签名默认 W 模式和生成默认模式两条路径均通过生产 PDEV 解析。Win32 x86/x64 对象交叉编译通过，既有 480 项包装回归通过。本阶段测试未运行新 Windows DLL 或访问实机。
- `Compression=JBIG` 在原标准默认值的旧式整数查询中归约为 0，`BitFlags=0x10041A` 则读成十六进制值。本地 WinPE 系统映像的 `GetPrivateProfileIntA` 调用路径使用 `RtlCharToInteger`。在指令模拟中执行该 Windows 例程，确认了这两项以及数字前缀与无符号 32 位回绕。原 GC 对照里的系统整数读取服务据此建模。[微软配置整数接口](https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-getprivateprofileinta)

## 重建

从项目根目录运行，需要已有的本地 SDD 与原 GC/SD 提取材料。新目录中的生成文件保留供对照。

```sh
scratch=$(mktemp -d /tmp/m1136-sdd-profile.XXXXXX)
.venv/bin/python analysis/reimplementation/print-sdd/reference.py --output "$scratch/geometry"
.venv/bin/python analysis/reimplementation/print-sdd/profile_reference.py --output "$scratch/profile"
cc -std=c11 -O2 -Wall -Wextra -Werror -I driver_reimplementation/native \
  test_print_sdd.c driver_reimplementation/native/print_{sdd,defaults,packaging,parameters,devparams,mode,context,ddi,document}.c \
  -o "$scratch/test"
"$scratch/test" extracted/catalog/English/PrntDriver/HPM1130SD.SDD \
  "$scratch/geometry/geometry.bin" "$scratch/profile/profile.bin"
```
