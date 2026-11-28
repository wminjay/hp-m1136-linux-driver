"""Write the palette-generation report from completed source/Pi receipts."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 ref=read('original-initializer-results.json');current=read('current-reference-results.json');pi=read('pi-native/result.json');ssh=read('pi-native/ssh-result.json');delivery=read('source-rebuild-result.json');audit=read('instruction-audits.json')
 lines=['# 调色板初始化与 GDI 保留色：完整驱动未完成','',
 '正常初始化生成已进入共享核心和两个前端：owner 每次调用 EnableDS 时，在状态检查前生成 web/fixed/identity 表；不再维持此前“启用后仍空表”的状态。真实预览/UI、TWPT_PALETTE、完整 SDK/Windows/实扫与整个驱动继续开放。','',
 '固定调色板为 B 最快变化的 4×8×8 立方体，网页为 6×6×6 后接 40 个黑色项。公开表均为 256 色、RGB 类型，已有 Index 字节逐项保留。系统表接入 GDI 的 NUMRESERVED/SIZEPALETTE：前 floor(n/2)、后 ceil(n/2) 个 OS 颜色，n 限制为 0..256。','',
 '保留了原包的尾部沿用行为：100×100 黑色临时图只有一个不同颜色，identity palette 缩成 min(n+1,256) 项；GetColors 只复制这些项，而原本装着 fixed 的临时数组其余位置没有被覆盖。因此系统表是 identity 前缀加 fixed 尾部。n=20 时，前 10 项是 OS 色，10..20 项黑色，21..255 项仍为 fixed；不直接返回一张 Windows 系统调色板。','',
 '原程序把初始化放在 EnableDS 状态检查前；本实现也在错序、空 UI、后续获取失败前刷新。外部 owner 仍先被拒绝。预览快照/selector 不受初始化重置；ENDXFER/关闭/重开仍保持表缓存。新生成器直接算颜色，无临时位图或堆分配。它对应正常零映射图的行为，不代表原分配回退/不足、C++ 对象或 SDK 像素/抖动 ABI 已完成。','',
 '两个前端在 fresh state3 注册 GDI 读取器，GetDC 后检查 RC_PALETTE，再取 NUMRESERVED/SIZEPALETTE 和两端系统色，转换 PALETTEENTRY RGB→BGR 并清 flags。同一同步调用/线程只 ReleaseDC 一次，读取失败也释放；ReleaseDC 失败后保留 DC 并隔离读取器，不再盲释放或 GetDC。短读和无效容量在发布前失败，避免原代码忽略短读后使用未初始化内存。失败时 web/default 可更新、system 保留旧表、私有诊断记录原因；EnableDS 继续，与原 void 初始化器的后续控制流一致。真实 GDI 故障/线程/OS 行为仍须 Windows 验收。','',
 '既有公开 pack(2) TWAIN 布局、tw_page、tw_backend 及 48 字节私有扫描请求不变；私有 tw_source 增加源持有系统快照、reader 和诊断槽，所有使用者已共同重建。Windows ABI 客户端新增失败 unbound enable 后 web palette 的完整颜色和不支持 palette 消息 CC0 检查，当前仅交叉编译。','',
 '## 验证','',
 f'- 原 InitializePalette 函数体、BGR→TW_ELEMENT8、kernel palette 选择/系统保留色/黑24不同色计数/部分 GetBitmapColors 实际 x86 指令：{ref["cases"]} 组，0..256 各保留色数量及无 DC/非调色板模式。向量 {ref["bytes"]} 字节，SHA-256 `{ref["sha256"]}`；独立实现和 GDI 替身输出逐字节一致。',
 '- 原参考明确替身：C++ constructor/Create/copy/destructor 存储，正常黑色映射位图的行读取，分配/内存复制/TLS/SetRect/无区域状态与 GDI。ColorRes 桥仅执行真实 palette kernel，未执行完整 SDK pixel dithering/分配器/原 C++ GetColors wrapper；实际 GetBitmapColors 的部分复制和原 InitializePalette 后续转换均执行。原程序无任何 OS 加载或宿主图像读取。',
 f'- 原计数算法实际读取 {ref["kernel_substitutions"]["black-bitmap-row-storage-fixture"]} 行黑24测试存储；没有 one-color-count 捷径。777 次 palette bridge、777 次真实 GetBitmapColors 复制。',
 '- 新 fixture 15 组：生成/Index/fixed 尾部、启用错序前刷新、外部 owner、acquire 失败仍初始化、reader 错误/非法 reserved、无 DC/非 palette、保留数截断、短读/无效容量、ReleaseDC 失败隔离；O2 与 ASan/UBSan 通过。',
 f'- Pi uid1000 ARMv6：O0/O2 各 15 组；实际 `.so` 复放 {pi["reference_cases"]} 组并取回 {ref["bytes"]} 字节与原向量一致；当前绑定采集 O2 的 {pi["bound_cases"]} 场景通过。{len(pi["commands"])} 命令、SSH wait {ssh["ssh_wait"]}、stderr {ssh["ssh.stderr"]["bytes"]} 字节、耗时 {ssh["seconds"]:.3f} 秒，取回 {len(pi["artifacts"])} 个 ARM ELF。GDI 是合成替身；无 USB、服务、文稿、VM 操作。',
 '- Windows 交叉构建 8 任务/10 PE；4 个 DS 和 2 客户端更新，4 个数值 DLL 与前轮相同。新的 imports 为 USER32 GetDC/ReleaseDC 与 GDI32 GetDeviceCaps/GetSystemPaletteEntries；x86 两 DS/客户端反汇编 SSE 寄存器操作数为 0，x64 unbound/capture unwind 为 29/81。无 Windows 原生执行。',
 f'- 纯源码包 {delivery["files"]} 文件；隔离目录 {delivery["isolated_tests"]} 个测试方法通过（含当前 240 个绑定场景）；10 PE 从包内源码重建与当前产物逐字节一致。','',
 '## 交付','',
 f'[纯源码包](delivery/m1136-palette-init-source.zip)，{delivery["archive"]["bytes"]} 字节，SHA-256 `{delivery["archive"]["sha256"]}`；不包含原 SDK 或可执行文件。说明 [BUILD.md](BUILD.md)。','',
 '核心 [twain_core.c](../../../driver_reimplementation/native/twain_core.c)，GDI [twain_palette_win32.c](../../../driver_reimplementation/native/twain_palette_win32.c)，测试 [test_twain_palette_init.c](../../../test_twain_palette_init.c)。原参考 [original-initializer-results.json](original-initializer-results.json)、Pi [result.json](pi-native/result.json)、源码重建 [source-rebuild-result.json](source-rebuild-result.json)，最终固定值 [final-check.json](final-check.json)。','',
 '## 未完成范围','',
 '真实预览/UI 和编辑列表、TWPT_PALETTE 量化/抖动/色表转换后更新、完整 MEMORY/其他客户端成图、SDK 位图分配/回退/错误/区域回调/原 C++ ABI/CRT、Windows 原生 GDI/DSM/加载/实扫、安装/卸载/回滚、打印/USB/内核及其余全范围验收继续开放。本轮实现并未完成整个公共 palette 或全驱动目标。','',
 '本轮未进行 Windows 原生执行、物理 START/实扫、服务修改或 VM 变更。尚未收到无敏感测试稿确认或既有暂停 VM 强制停止的答复，未把预选或等待当成授权。','']
 (HERE/'REPORT.md').write_text('\n'.join(lines));print(json.dumps(dict(report=str(HERE/'REPORT.md'),driver_complete=False),ensure_ascii=False))
if __name__=='__main__':main()
