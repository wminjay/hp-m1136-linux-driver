# M1136 的 SDD 纸张尺寸和可打印区域

安装 INF 给 M1130 系列指定 `hpm1130sd.sdd` 作为 DataFile。英文版原件为 8916 字节，SHA256 为 `bd9dd373d1fcf887a9c0aed5005c5c17b03da94a2476ece114101c6298a0f913`。M1136 及同系列 M1139 的节继承 `DefaultPrinter` 中的纸张和边距设置。原件留在本地提取目录。

新增独立 `psdd_lookup`、`psdd_paper_size` 和 `psdd_paper_area`。读取有长度的 ANSI 文件内容，以不区分 ASCII 大小写的节和键查找借用值。纸张尺寸在 SDD 无定义时使用原 GC 的标准纸号尺寸与 Letter/A4 区域设置回退。可打印矩形优先读取 PaperArea，缺省时从模式节及默认节取得边距，按 `MarginPerInch` 或 `MarginPerCM` 换算，然后生成横向或纵向坐标。实际 SDD 的 47 单位边距在英制纸上换算为 16 个百分之一英寸，在公制纸上换算为 40 个十分之一毫米。独立实现拒绝不能形成有效矩形的几何。任意 Windows INI 文件的注册表映射与非 ASCII 比较仍未实现。[微软配置文件 API 说明](https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-getprivateprofilestringa)

## 对照与接线

原 GC x86 `GetPaperSize`、`SDDMGetPaperArea` 和 `SDDMGetPaperAreaAndSize` 实际执行，后者入口 RVA 为 `0x64a80`。观察在重定位后的机器码中执行纸张选择、尺寸读取、区域计算和横向坐标转换。文件读取和 Units 值来自实际 SDD，模块路径、资源字符串、Locale、CRT 线程状态及无队列配置覆盖由测试环境提供。观察包含两个型号、三组区域设置、两个方向、所有 41 项标准尺寸、实际 SDD 的扩展纸号和若干回退 ID。两次运行各 624 项，参考数据逐字节一致，几何二进制 SHA256 为 `bfced7fb73c35e8da08a658c8014a85992a587bf90347e417b5eae2bcae8bb4b`。

本机 O2 和 ASan+UBSan 均逐项匹配原 GC 的矩形和尺寸。另验证纸张自定义小节、非对称边距方向计算、越界区域拒绝和无 NUL 终止的输入。组合测试用真实 SDD 几何，经独立 GC 标准默认、SU A/W 包装、SD 参数及生产 PDEV 解析器，取得 600 dpi A4 能力值。组合中的纸盒、功能列表、默认值配置和 ASCII 服务仍由测试提供。x86 和 x64 COFF 对象均构建成功，本阶段尚未执行 Windows 或 Pi 版本。

下一步是将 `Bins`、`Papers`、`Resolution`、`Fields`、`Media`、`NUps` 和默认值键接到现有参数结构，再由正式 Win32 入口从队列获取 DataFile 与配置覆盖。完整驱动验收仍进行中。

## 复现

从仓库根目录运行，原指令脚本需要本地已核验的 SDD、GC、SD 和现有 Python 环境。每次选择新的输出目录。

```sh
scratch=$(mktemp -d /tmp/m1136-sdd-check.XXXXXX)
.venv/bin/python analysis/reimplementation/print-sdd/reference.py --output "$scratch/reference"
cc -std=c11 -O2 -Wall -Wextra -Werror -I driver_reimplementation/native \
  test_print_sdd.c driver_reimplementation/native/print_{sdd,defaults,packaging,parameters,devparams,mode,context,ddi,document}.c \
  -o "$scratch/test"
"$scratch/test" extracted/catalog/English/PrntDriver/HPM1130SD.SDD "$scratch/reference/geometry.bin"
```
