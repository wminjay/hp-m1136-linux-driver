"""Report bounded indexed arithmetic evidence and the remaining full scope."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 ref=read('original-reference-results.json');pi=read('pi-native/result.json');ssh=read('pi-native/ssh-result.json');delivery=read('source-rebuild-result.json');cpu=read('windows-CPU-results.json');audit=read('instruction-audits.json')
 lines=['# 索引量化基础组件：整个驱动未完成','',
 '新增 scan_indexed 独立纯 C 组件，提供固定/web 色表、原最近色规则、任意 BGR 色表的 mode1 8 位索引成行，以及自适应量化器可提供的匹配表入口。它是后续 TWPT_PALETTE 采集/缩放的共用依赖，尚未接这些生产链路或开放像素类型3。','',
 '固定1..8位 palette 与网页256表逐字节匹配原静态表。最近色保留黑/白端点捷径、RGB 平方距离、通道顺序类别的并列优先和零距离提前结束，忽略 reserved。行量化与它不同：canonical 前缀会进入专用截位/分档，generic 会排除 reserved&3、保留原色号，用5位 RGB 桶并由桶内首个 eligible palette 颜色预种；冷桶在分量8的倍数处求最近色。所有 eligible 都被屏蔽时输出色号0。','',
 '外部32768项 uint32 匹配表会强制 generic，覆盖 canonical 快速路径；0是冷桶，1..256为 eligible-list 槽。原 context 的未用槽为零，故 eligible 数之外的合法槽映射色号0。独立接口复制匹配表而不借用/修改其输入；这属于私有 ABI 的所有权约定，不冒充原 SDK 的借用 cache ABI。>256 的危险值在写入前拒绝。自适应建表算法本身仍未实现。','',
 'mode1 按 BGR24 输入保留三个 RGB 误差数组，使用原7/5/3反馈、带符号向零截断和跨行边缘单元。宽1..65535、最多65535顺序行，支持精确原位，拒绝其他部分重叠。opaque state 为67616+12*(width+2)字节，复制全部使用中的 palette，未用256项存储清零。canonical 短前缀原本可能输出超过 count 的色号，此历史行为保留；正常256项始终在域内。无分配、浮点、I/O、可变全局或暗中重置。generic 每行验证 cache/错误界限的成本尚未在真实大页验收。','',
 '## 验证','',
 f'- 原 L_StartDitheringExt、MemoryCompare、cache 预种、FindPaletteIndex、L_DitherLine 实际指令：{ref["matcher_cases"]} 组最近色；{ref["frames"]} 图、{ref["rows"]} 行，逐行核对输出及全部三路错误数组（{ref["error_bytes"]} 字节）。含 canonical 各级/短前缀、web、任意色、flags、全屏蔽、预种/粗桶反例、513行上下文、4096宽行和4种外部表。',
 f'- 索引/错误向量 {ref["bytes"]} 字节，SHA-256 `{ref["sha256"]}`；最近色 {ref["matcher_bytes"]} 字节，SHA-256 `{ref["matcher_sha256"]}`。原 matcher 实际调用 {ref["original_function_calls"]["0x1002e020"]} 次，MemoryCompare {ref["original_function_calls"]["0x100537f0"]} 次，cache 预种 {ref["original_function_calls"]["0x1005cb00"]} 次。',
 '- 原参考替身仅分配/free 与 memcpy/memset 存储导入；palette 分类、比对、nearest、cache 预种/查找及 mode1 全行计算执行原指令。未执行完整 ColorResBitmap、源像素解码、bitmap/区域/状态/CRT/OS、自适应建表或真实扫描。',
 '- 22 C 组涵盖端点/并列、标志/缓存反例、拷贝所有权、上下文交错、精确原位、无效容量/别名/header/cache/error、非对齐 state、65535宽和行数上界预检；O2 与 ASan/UBSan 通过。12张 PNG 经 Pillow 独立解码。',
 f'- Pi uid1000 ARMv6：O0/O2各22组；实际 `.so` 复放 {pi["frames"]} 图/{pi["rows"]} 行和 {pi["nearest_cases"]} 最近色，两份完整向量取回与原指令一致。{len(pi["commands"])}命令、SSH wait {ssh["ssh_wait"]}、stderr {ssh["ssh.stderr"]["bytes"]}字节、{ssh["seconds"]:.3f}秒、取回3个 ARM ELF；无 USB、GDI、文稿、服务或 VM。首次 Pi 编译只因测试循环缩进告警结束，整理后重跑；初始回执保留。',
 '- x86/x64 私有 DLL 各7导出、无 imports，分别6144/6656字节；x86 SSE寄存器操作数0，x64 unwind8。每架构4063次实际导出调用，复放全部原向量及120个原位首行；检查返回/栈、非易失整型和 XMM，x64 另用高于4GiB的实际缓冲地址及含高位的寄存器初值。CPU 模拟不构成 Windows OS 或原 SDK ABI 验收。',
 f'- 已有10个PE与上一轮字节相同；2个新 helper DLL 加入构建。纯源码包 {delivery["files"]} 文件，隔离 {delivery["isolated_tests"]} 个测试方法通过，12个PE从包内源码复建一致。','',
 '## 交付','',
 f'[纯源码包](delivery/m1136-indexed-quantizer-source.zip)，{delivery["archive"]["bytes"]}字节，SHA-256 `{delivery["archive"]["sha256"]}`。不含原SDK或可执行文件。说明 [BUILD.md](BUILD.md)。','',
 '组件 [scan_indexed.c](../../../driver_reimplementation/native/scan_indexed.c)，头文件 [scan_indexed.h](../../../driver_reimplementation/native/scan_indexed.h)，测试 [test_scan_indexed.c](../../../test_scan_indexed.c)。原参考 [original-reference-results.json](original-reference-results.json)、Pi [result.json](pi-native/result.json)、两架构 [windows-CPU-results.json](windows-CPU-results.json)、源码复建 [source-rebuild-result.json](source-rebuild-result.json)；最终固定值 [final-check.json](final-check.json)。','',
 '## 尚未完成','',
 '原 ConvertTo8bppColor 静态顺序/flags 记录于 [pipeline-observations.json](pipeline-observations.json)。必须继续完成 identity 自适应 palette/lookup 建造、indexed 输入/输出缩放和 palette 编辑、不可变物理RGB请求/输出规划、public cache更新、三传输及能力协商接线，之后才可开放 TWPT_PALETTE。未以这组底层通过代替这些端到端要求。','',
 '真实预览/UI/编辑列表、完整 SDK bitmap/分配/回调/ABI/CRT、Windows原生DSM/GDI/加载/实扫、安装/卸载/回滚、打印/USB/内核和其余完整范围继续开放。本轮无 Windows原生执行、physical START、服务或 VM变更。非敏感测试稿及既有暂停VM强制停止仍未获答复，未以等待或选项预选代替授权。','']
 (HERE/'REPORT.md').write_text('\n'.join(lines));print(json.dumps(dict(report=str(HERE/'REPORT.md'),driver_complete=False),ensure_ascii=False))
if __name__=='__main__':main()
