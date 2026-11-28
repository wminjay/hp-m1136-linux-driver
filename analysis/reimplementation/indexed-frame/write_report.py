"""Report concrete frame-level progress while retaining the full driver scope."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 ref=read('original-reference-results.json');pi=read('pi-native/result.json');ssh=read('pi-native/ssh-result.json');d=read('source-rebuild-result.json');audit=read('instruction-audits.json');cpu=read('windows-CPU-results.json')
 pe='\n'.join(f"| {r['arch']} | {r['bytes']} | `{r['sha256']}` | {r['unwind_records']} |" for r in audit['new_artifacts'])
 text=f'''# 索引图像整帧转换与色表感知缩放

**整个驱动未完成，目标保持原范围。** 本轮把已有构造器、量化器和样条接成两个可运行帧处理入口，补上采集链路所需的 BGR24→索引8 转换与索引图像缩放。真实采集资源/颜色顺序、亮度/对比度、缓存、三种传输及公开能力仍须共同接线；没有开放 TWPT_PALETTE。

## 实际实现

新 `scan_indexed_frame.h/.c` 提供四个独立私有 C 导出（两个 workspace 查询、两个处理入口），不是原 SDK/C++ ABI。无 heap/I/O/保留指针；调用者提供4字节对齐工作区并串行调用。源图、色表和描述符均由调用者所有。

`si_convert` 读顶向下 BGR24（**不是**现有 tw_page 的 canonical RGB24），输出紧密索引8及完整自有色表。selector1002固定256色、1004 identity/adaptive、其他 web256；只有1004读取可选系统快照。保留构造器原 count、匹配表和抖动决策：需要抖动时使用原 mode1 跨行三误差数组，否则逐像素 raw nearest。工作区2231312字节，完整色表只在整帧成功后发布。允许明确的 input==output 压缩，其他部分重叠拒绝；输入剩余尾部不变。

`si_enlarge` 私有地接受标记为 pixel_type3 的 index8 tw_page 和 count1..256 色表，不会使通用 TWAIN/capture 接受类型3。索引先按色表还原 BGR，再运行共享三通道样条，最后回到索引：标准256项升序线性灰阶走灰度转换（忽略 reserved 标志），其余使用同一色表的新 mode1 状态，不沿用构造器直方图匹配表。复制最初的重复输出行时只复制已经量化的索引，不推进误差状态。色表不变，输出紧密排列。

宽高1..65535，输入/输出分别受64MiB限制；只支持放大/同尺寸。源索引必须小于 count，否则在任何写入前拒绝。原量化器短 canonical 前缀可能输出大于 count 的色号，本实现保留该输出；下一次作为输入仍须满足域检查。这里明确拒绝原 resizer 未初始化 palette tail 的读取条件，未声称该未定义路径等价。通用量化缓存每行全扫描的性能限制仍在，真实整页性能未验收。

## 原指令证据

48组转换用**组合对照**：获得的 normal palette constructor 或原始 fixed/web 表，加实际 StartDitheringExt、分类/缓存/最近色/逐行 mode1，或无抖动时实际最近色。包含6类源图，固定/web/未知 selector、系统保留0/1/2/20/256，exact/需要表/禁用表等分支。对比完整 count+256槽色表、每个索引和需要抖动时最后三组误差数组。它没有运行整个 SDK ColorResBitmap。

192组缩放实际运行原 `L_BicubicResampleBitmapInt` 完整顶层正文、8位索引 palette expansion（FUN_10013090）、L_IsGrayScaleBitmap/Palette、共享原样条、转换/抖动循环。8类色表各24例：fixed/web、升序灰阶含阻断 flags、降序灰阶、17项随机、256项 flags、端点/重复/并列及3项 canonical 前缀。6种源尺寸×4种比例，包含1/2像素边界、非等比3×2及16×8。标准灰阶24例走无量化分支，其余168例对比最后三组误差数组；加转换42例，共210帧核对误差。

分配/TLS、默认设置、系统色、bitmap/palette 行存储及最终区域/bitmap bookkeeping 为明确替身；不是原 SDK 对象/区域/状态/CRT/OS 的完整验收。8→BGR 解码和灰阶判定本身在原指令中执行，未用自己的实现代替。色表输入固定且未改动，unused256槽按私有 wire 规范清零。只读继承旧模型，来源见 [original-sources.json](original-sources.json)。

完整240例输出/误差向量{ref['bytes']}字节，SHA256 `{ref['sha256']}`；完整本轮对照约{ref['seconds']:.3f}秒。见 [cases.json](cases.json)、[original-reference-results.json](original-reference-results.json)。初次沿用旧10M指令/10秒限额，在允许正文内 `0x1005e9d1` 停下；原 helper/stdout/stderr 保留为 `initial-limit-*`。仅扩大本阶段仿真至200M指令/120秒并增加逐例 checkpoint，再完整执行通过；未删减16×8案例或修改原二进制/生产算法规避失败。

## Pi、PE 与交付

Pi `{pi['directory']}`，uid1000 ARMv6，5条命令实际完成：O0/O2编译执行14组测试及 shared 构建，3个 ELF 全部取回。`.so` 重放240完整向量，并额外核对48次原地转换、源/系统色/输入 palette 不变。SSH wait0、stderr0，约{ssh['seconds']:.3f}秒，取回向量逐字节相同。无 sudo、USB/GDI、服务、用户文档或 VM 操作，见 [pi-native/result.json](pi-native/result.json)。

| 架构 | 新 DLL 字节 | SHA256 | unwind |
|---|---:|---|---:|
{pe}

新 DLL 各四个 `si_*` 导出、无 imports；x86 SSE 操作数0，x64 unwind31。旧14个 PE 均逐字节未变，见 [instruction-audits.json](instruction-audits.json)。各架构 CPU 仿真528次调用，包括240帧和48次额外原地转换，完整向量一致；检查非易失整数/XMM、完整64位种子/高地址、栈、输入/描述符及输出/工作区前后守卫。x87 CW027f、MXCSR控制1f80检查保留，不代表所有 FPU 环境。**本轮原生 Windows 执行0**，见 [windows-CPU-results.json](windows-CPU-results.json)。

[纯源码 ZIP](delivery/m1136-indexed-frame-source.zip)：103文件、{d['archive']['bytes']}字节，SHA256 `{d['archive']['sha256']}`。独立展开后重建16个当前 PE，全部逐字节相同；隔离54方法通过，包括14组优化/ASan/UBSan及16张独立解码 PNG。初次打包引用了过早的继承包，导致缺少 adaptive 构建工具；该失败包/展开/日志/helper 全保留为 `initial-wrong-baseline`/`initial-delivery.py`。现从本阶段 baseline 选择正确前驱并检查99个源码输入，再生成103文件包。最终证据见 [source-rebuild-result.json](source-rebuild-result.json)、[source-tests.stderr](source-tests.stderr)及 [BUILD.md](BUILD.md)。

根目录继承550输入，仅修改三份进度文档，新增六个实现/构建/测试文件，共556输入。旧生产 capture/core/DIB/BMP 实现不变。`verify_final.py` 核对所有向量/数组、原始来源、Pi回执/ELF、PE/CPU/交付和继承输入，随后独立重新读取全部 pins。

## 下一步与全范围缺口

现在已有色表、量化、帧转换和索引缩放，下一步应共同接入实际 capture：物理 RGB 请求和 BGR handoff、三 buffer 的容量/复用、转换→亮度→缩放→contrast 顺序、source-owned palette/cache 更新、内存/Native/文件传输和能力协商，完成后才开放类型3。原转换更新 cache 的 fallback 与 GET 不同，须保留；公开 palette 查询不应错误地借用已释放页面。

真实预览/UI、完整 SDK像素/区域/状态/CRT/对象 ABI、原生 Windows x86/x64、WIA/内核驱动、打印更多模式/恢复、安装卸载回滚和发行仍开放。真实扫描待明确非敏感测试页；暂停的 Windows VM 本轮未改动或强停。先前独立打印2807字节的USB证据与本轮合成图处理分账，不能推定纸面确认。**本轮真实扫描/USB/GDI/服务更改/VM更改均0；整个驱动未完成。**
'''
 (HERE/'REPORT.md').write_text(text);print(json.dumps(dict(report=str(HERE/'REPORT.md'),archive=d['archive'],driver_complete=False)))
if __name__=='__main__':main()
