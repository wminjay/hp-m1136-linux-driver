"""Write the current cache-query acceptance report from terminal receipts."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 ref=read('original-reference-results.json');pi=read('pi-native/result.json');receipt=read('pi-native/ssh-result.json');delivery=read('source-rebuild-result.json');audit=read('instruction-audits.json');windows=read('windows-results.json')
 lines=['# TW_PALETTE8 缓存查询增量：完整驱动未完成','',
 '共享核心现已处理 DG_IMAGE / DAT_PALETTE8 / MSG_GET，两种 Windows 前端随之取得该查询入口。仅本轮缓存查询和元数据边界已对照；SDK InitializePalette/GDI 表生成、实际预览界面、TWPT_PALETTE 量化及整个公共调色板链路仍未完成。','',
 '新增 pack(2) TW_ELEMENT8 为 4 字节、TW_PALETTE8 为 1028 字节。所有既有公开结构、tw_page、tw_backend 与 48 字节私有扫描请求保持不变；私有 tw_source 追加独立缓存/选择器/预览快照，使用者须一起重建。','',
 '查询规则：allocated 恰为 1 且预览位深为 8 时，先把完整的 256 项 BGR 快照转换进预览缓存，再校验状态；转换不写 Index 字节，也不使用 reserved 字节。其他情况 selector 1002 选默认、1004 选系统、其余值选网页缓存。状态 4/5/6 复制全部 1028 字节，状态 7 等返回 CC11。其他消息 failure/CC0；外部 owner 在清条件码和预览转换之前被拒绝。','',
 '缓存独立于当前 held page 的显示调色板，不读取或借用像素/lease；GET 可在 acquisition 所有权未知时读取其独立快照。释放、ENDXFER、关闭与重开均不自动抹掉这些持久缓存。私有供表函数复制完整输入，并在突入 acquisition、未知所有权、不完整颜色域或 source 自身存储别名等情况下先拒绝再写，且不改公开条件码。','',
 '原包进程起始四表为零，InitializePalette 到 EnableDS 才执行，且在该函数的状态校验之前。原初始化使用 100x100 RGB24 临时位图，ColorRes8 的 flags 0x40/1/8 分别产生网页/默认固定/identity 系统结果。此初始化与 GDI/自适应量化尚未接线，当前前端在启用后仍需生产者供表；不能据查询测试宣称启用后的实际颜色表兼容。预览快照供表 API 也不代表真实 UI 或预览扫描已实现。','',
 '## 验证','',
 f'- 原 DS_Entry、GET 选择/状态和 BGR→TW_ELEMENT8 实际 x86 指令：{ref["cases"]} 组，向量 {ref["bytes"]} 字节，SHA-256 `{ref["sha256"]}`。覆盖 11 种状态、7 个选择器、6 种 allocated/位深组合、不支持消息、外部 owner、零初始缓存；检查输出两侧哨兵和全部四份缓存。',
 '- 原参考替身边界：MFC ambient state/无切换、日志格式化、预览 IsAllocated/GetBitsPerPixel/GetColors 完整元数据。实际执行原分发、外部 owner 拒绝、消息 CC0、索引保留、选择、转换和 257 DWORD 复制；未执行 SDK InitializePalette、原 GetColors 实现、真实预览像素、GDI 或 Windows OS。原空指针崩溃不复现，独立实现允许状态下 NULL 返回 BADVALUE。全局 PROCESSEVENT 路由不属于本轮覆盖。',
 '- 本机新 fixture：15 组缓存/状态/别名/复制所有权和生命周期案例，O2 与 ASan/UBSan；继承当前 240 个合成绑定采集场景。',
 f'- Pi：uid1000 ARMv6，O0/O2 各 15 组；实际加载 `.so` 复放全部 {pi["reference_cases"]} 组，取回完整 {ref["bytes"]} 字节，与原向量逐字节一致；当前绑定采集 O2 的 {pi["bound_cases"]} 场景通过。共 {len(pi["commands"])} 个命令，SSH wait {receipt["ssh_wait"]}、stderr {receipt["ssh.stderr"]["bytes"]} 字节、耗时 {receipt["seconds"]:.3f} 秒，取回 {len(pi["artifacts"])} 个 ARM ELF。未接触 USB、服务、用户文稿或 VM。',
 '- 首次 Pi 尝试因 GCC 的测试代码 misleading-indentation 告警在编译阶段结束；已仅调整测试换行并保留失败回执于 pi-initial-gcc-warning。该尝试未执行测试或接触设备。',
 f'- Windows 静态构建：{len(windows)} 个任务、10 个 PE，4 个 DS 更新，6 个客户端/数值 PE 与前轮逐字节相同；x86 两 DS/客户端 SSE 寄存器操作数为 0。x64 unbound/capture unwind 为 27/79。构建和反汇编不构成 Windows 运行验收。',
 f'- 纯源码包 {delivery["files"]} 文件；隔离环境 {delivery["isolated_tests"]} 个测试方法通过，10 个 PE 从包内源码重建与当前构建逐字节一致。','',
 '## 交付','',
 f'[纯源码包](delivery/m1136-palette8-query-source.zip)，{delivery["archive"]["bytes"]} 字节，SHA-256 `{delivery["archive"]["sha256"]}`。包内无原 SDK 或可执行文件；构建说明 [BUILD.md](BUILD.md)。','',
 '新查询 fixture [test_twain_palette8.c](../../../test_twain_palette8.c)，核心 [twain_core.c](../../../driver_reimplementation/native/twain_core.c)；原参考 [original-reference-results.json](original-reference-results.json)、Pi [result.json](pi-native/result.json)、源码重建 [source-rebuild-result.json](source-rebuild-result.json)。最终 [final-check.json](final-check.json) 包含输入和证据固定值。','',
 '## 尚未完成','',
 'SDK InitializePalette/GDI 和完整供表/转换更新顺序、真实预览/UI/编辑列表、TWPT_PALETTE 及 MEMORY 客户端成图、完整 SDK bitmap/ABI/CRT/区域回调、Windows 原生加载/DSM/扫描、安装/卸载/回滚、打印/USB/内核与其余全范围验收继续开放。完整目标仍为“完成整个驱动的复刻”，没有改为组件交付。','',
 '本轮没有 Windows 原生执行、物理 START/实扫、服务修改或 VM 变更。非敏感测试稿确认及既有暂停 VM 的强制停止确认均未收到答复；没有把选项预选或等待时间当成授权。','']
 (HERE/'REPORT.md').write_text('\n'.join(lines));print(json.dumps(dict(report=str(HERE/'REPORT.md'),driver_complete=False),ensure_ascii=False))
if __name__=='__main__':main()
