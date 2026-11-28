"""Record bounded constructor progress and the still-open full driver goal."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 ref=read('original-reference-results.json');pi=read('pi-native/result.json');ssh=read('pi-native/ssh-result.json');d=read('source-rebuild-result.json');cpu=read('windows-CPU-results.json');audit=read('instruction-audits.json')
 pe='\n'.join(f"| {r['arch']} | {r['bytes']} | `{r['sha256']}` | {r['unwind_records']} |" for r in audit['new_artifacts'])
 text=f'''# 自适应调色板构造增量

**整个驱动未完成，目标继续有效。** 本轮实现独立 `scan_adaptive`，为后续索引采集/缩放补上 exact、RGB555 加权自适应及 identity 系统色合并。尚未接入采集、缩放、编辑、三种传输或 UI，未开放 TWPT_PALETTE；不能把此组件验收当作整个驱动、SDK 或 Windows 验收。

## 实现与获得的行为

- 两个私有 C API：`qa_palette_workspace`、`qa_palette_build`。不是原 SDK 导出或 C++ 对象 ABI；BGR24 顶向下输入、显式 stride、maximum1..256、fast0/1、可选自有系统色快照。
- 小颜色集合保留完整8位分量，按 R/G/B 排序；超过空闲色预算后，使用 RGB555 直方图及第一次出现顺序。
- 单桶达到32768时全表向上除2；主色剥离阈值标准64/fast2；整数加权均值、32位回绕方差、分箱/轴并列规则、不稳定双指针划分、5位代表色扩展、色表/分箱顺序同步排序，均与获得的原指令路径一致。
- 系统色先 floor(n/2)、后 ceil(n/2)，尾部位置相对原 maximum；小颜色集合缩短 count 时可以截掉尾部系统色，保留原行为。
- **优化要求空闲区从色号0开始**。保留0或1色允许匹配表/跳过抖动的相应分支；有保留色前缀（n>=2）时关闭匹配表，即使 exact 小颜色集合也保留抖动。没有空闲色时直接返回系统色布局。
- 成功结果132108字节：count+256个 BGR/reserved 项、has_match、dither_required、32768个 uint32 匹配项。未用项清零。匹配表是原排好序的1基 cluster slot；冷桶为0，供已有 `ix_dither_init_match` 复制消费。无抖动分支用 raw nearest，不运行 mode1 反馈。
- 工作区2099204字节、4字节对齐，由调用者提供；无 heap/FP/I/O/可变全局或保留指针。宽高1..65535，最后逻辑行受64MiB及输入容量限制，别名/无效容量前置拒绝；成功才发布输出。有效计算失败可能改变工作区。

具体契约及构建命令见 [BUILD.md](BUILD.md)、根目录 `scan_adaptive.h`。这是纯数据算法，不读取真实显示器或设备。

## 原指令对照

[original_adaptive.py](original_adaptive.py) 只读继承前一阶段的 kernel 仿真模型，运行获得的 `ltkrn15u.dll` 中 `FUN_10005830` 及颜色计数、直方图/缩减、分箱、排序、匹配表生成路径。新增允许范围为10027f30..10028290、10029400..100295a0、10029b20..1002a2c0。GDI、分配/TLS、SetRect、完整行/无区域 bitmap 存储为明确替身；实际合成 BGR 行进入原算法。**没有执行完整 SDK ColorResBitmap、原 C++ 对象生命周期或原生 Windows。** 原始文件/基类/函数表 pins 在 [original-sources.json](original-sources.json)，旧目录内容未修改。

12类输入、112例，覆盖 exact 低位不同色、256/257颜色、同一5位桶512色、随机、全部32768桶、padding、常量、大比例主色、频数缩减、轴对称；色数预算1..256、fast两种模式、系统色0..256及预算截断。对比完整色表、count、两个标志和整个32K匹配表，未只比摘要或部分颜色。三类分支分别31例(0,0)、32例(0,1)、49例(1,1)。

完整向量：{ref['bytes']}字节，SHA256 `{ref['sha256']}`。原指令运行约{ref['seconds']:.3f}秒，单例最大{ref['max_case_seconds']:.3f}秒。输入/每例切片/实际分箱数量见 [profiles.json](profiles.json)、[cases.json](cases.json)，结果见 [original-reference-results.json](original-reference-results.json)。对照不是实际页面性能或全参数证明。

## Pi 与两架构 PE

Pi `{pi['directory']}`，普通 uid1000 ARMv6。5条实际命令：O0/O2各编译执行18组 C 测试，加一次 shared 构建；3个 ELF 全部取回，source pins、wait、输出和依赖核对。实际加载 `.so` 重放全部112例，取回完整{ref['bytes']}字节并与原向量逐字节相等。SSH wait0、stderr0，约{ssh['seconds']:.3f}秒。没有 sudo、USB/GDI、服务/用户文档/VM 操作。收据见 [pi-native/result.json](pi-native/result.json)。

| 架构 | 新 DLL 字节 | SHA256 | unwind |
|---|---:|---|---:|
{pe}

新 DLL 各两个 `qa_*` 导出、无 imports；x86 SSE 操作数0。旧12个 PE 与此前版本逐字节相同。[instruction-audits.json](instruction-audits.json) 记录静态核对。

各架构执行113次私有导出调用，完整112输出与原向量一致；检查源图/系统色不变、输出前后守卫、栈清理及非易失整数寄存器，x64另检查 XMM、完整64位种子及高地址缓冲区。见 [windows-CPU-results.json](windows-CPU-results.json)。这是 CPU 仿真，**Windows 原生执行次数0**。

初次沿用量化器20M指令/20秒仿真上限，在 x86 构造器正文停下，未完成返回；记录保留为 `initial-CPU-run.json` 和原 helper。仅将本阶段适配器限额改为200M指令/120秒，保留完全相同 ABI 检查，随后两架构通过。变更来源及精确替换见 `CPU-adapter-provenance.json`。最初构建辅助脚本的语法错误版本也保留；未改驱动算法来规避校验。

## 可重建交付

[纯源码 ZIP](delivery/m1136-adaptive-palette-source.zip)：{d['files']}文件、{d['archive']['bytes']}字节，SHA256 `{d['archive']['sha256']}`。含显式许可和 BUILD 文档，无获得的厂商二进制/密码/密钥/设备数据。展开到独立目录，重建14个当前 PE，全部逐字节一致；从独立展开目录运行51个方法全部通过，包括新18组 O2/ASan/UBSan 和10张独立解码 PNG。

第一次交付遗漏 Python 新测试文件，隔离导入失败；该包、展开目录、构建/测试日志及 helper 均以 `initial-missing-test`/`initial-delivery.py` 保留。修正打包列表并增加新文件覆盖断言后，完整97文件包与51方法通过。没有把第一次49方法/失败结果当作通过。最终见 [source-rebuild-result.json](source-rebuild-result.json)、[source-tests.stderr](source-tests.stderr)。

继承544个根输入，只改三份进度文档，新增六个源码/构建/测试文件，共550个。旧生产实现不变，未接入或宣称像素类型3。`verify_final.py` 核对原始来源、每例向量、Pi全部回执/ELF、PE/CPU、交付包及继承输入，并生成新 pins；随后独立重新读取全部 pins 验证。

## 剩余验收

下一项是将索引转换正确接入原先的编辑顺序，并补齐索引缩放、色表/亮度/对比度、内存/Native/文件三传输及缓存更新，完成后才开放 TWPT_PALETTE。原 ConvertTo8bppColor 在通道调整后、亮度/缩放/有序编辑前；selector1002固定、1004 identity、其余 web，缓存 fallback 与 GET 仍有已记录差异。

完整 SDK 像素/区域/状态/CRT/对象 ABI、真实预览 UI、Windows 原生 x86/x64、WIA/内核驱动、打印各模式与恢复、安装/卸载/回滚和发行验收继续开放。真实扫描仍待明确非敏感测试页；暂停的 Windows VM 未改动，也未强停。之前独立打印2807字节的USB发送与本轮合成算法测试分开，纸面确认不由本轮推定。**本轮实际扫描0、USB操作0、真实GDI0、服务更改0、VM更改0；整个驱动未完成。**
'''
 (HERE/'REPORT.md').write_text(text)
 print(json.dumps(dict(report=str(HERE/'REPORT.md'),archive=d['archive'],driver_complete=False)))
if __name__=='__main__':main()
