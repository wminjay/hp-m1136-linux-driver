"""Write a report only after the final Pi receipt and current delivery exist."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def main():
 pi=read(HERE/'pi-final/result.json');receipt=read(HERE/'pi-final/ssh-result.json');assert not receipt['ssh_wait'] and len(pi['commands'])==320
 delivery=read(HERE/'source-rebuild-result.json');ref=read(HERE/'original-reference-results.json');windows=read(HERE/'windows-results.json')
 elapsed=sum(c['seconds'] for c in pi['commands']);archive=delivery['archive'];sha=hashlib.sha256((ROOT/'extracted/catalog/English/ScanDriver/M1130.ds').read_bytes()).hexdigest()
 lines=['# 11 档 DPI 到绑定采集器的接线','', '**整个驱动复刻未完成。** 本轮完成受现有资源上限约束的高 DPI 合成采集接线；没有真实图像扫描，也没有 Windows 原生执行、安装或 DSM/UI 验收。', '',
 '## 实现与原行为','',
 '原 M1130.ds 的分辨率表包含 75、100、150、200、300、600、1200、2400、4800、9600、19200。ScanToLeadBitmap 的 0x1001fad0 路径把物理请求限制到 1200；ApplyScanEdits 的 0x10007720→0x10007480 路径先编辑、再按取得图像尺寸放大。本轮只接对应的等轴、整数倍率分支，原预览比例、不等轴与完整编辑组合尚未重建。', '',
 f'原 DS SHA-256：`{sha}`。SDK ltkrn15u.dll 的来源和执行范围见 original-source.json；新原始参考执行的是其转换/样条/抖动指令，分配器、位图行存储、TLS 等替身边界继承并保留在 original_model.py/kernel_base.py。没有用原 DLL 代替交付实现。', '',
 '当前私有 tw_scan_request 在原字段末尾追加 output_dpi；dpi 表示 min(选择值,1200)。私有结构从 40 字节变成 44 字节，所有当前提供者一并重建。公开 packed TWAIN 结构和 DS_Entry 签名保持不变。未绑定 DS 仍拒绝实际采集，外部提供者必须自行实现所选输出。', '',
 '绑定采集器先取得完整观测行列数，按原有顺序处理亮度或 Gray8→BW1。AC_DONE、释放设备作业和关闭 USB 句柄后，才把实际宽高乘以 2/4/8/16。三格式经过 BGR24 中间转换、原样条、输出转换；BW 保留 mode1 跨行抖动。输出尺寸不是请求区域推算值。', '',
 '预先分配的 pixels 仍保存物理图像；source 容量取物理原始存储与放大输出预算的较大值，frame 终态后复用为插值工作区。完成后交换 source/pixels 指针，由既有三块缓冲的所有者释放；没有第四块分配。最终观测超出预算时返回 LOWMEMORY，已知终态资源正常清理；原未知设备所有权隔离行为保留。', '',
 '预算估计只用于预检。现有 16 KiB 输出行、65535 输出宽高、64 MiB 存储、10000 物理行与物理行宽上限仍存在。许多全幅高 DPI 请求会被资源预检拒绝；不能据 11 档协商声称全幅均可用。', '',
 '## 发现并修复的坐标差异','',
 '新增边界对照发现 19200 DPI、units=3、3414 mils 的布局右边界：旧整数公式返回 0xcccd000c，原指令返回 0xccce000c。原 FloatToFix 先加 0.5；其舍入函数截为 64 位，却只把低 32 位按无符号值重载用于余数比较。超过 65535 整数单位后，比较总会触发递增，因而某些小数再多一个 LSB。from_fraction 保留这一异常，并新增固定回归。', '',
 '47,009 个高 DPI 布局值（含四档各自全部 0…11690 mils 的 units=3）、48 个物理尺寸值和 4 个 DEFAULT frame，与受限原 x87 指令结果一致。另有 66 会话、990 次完整 11 档能力操作，1,518 次原函数调用，状态/完整容器不再投影移除高 DPI 项；该组没有覆盖 palette 能力。', '',
 '## 验证结果','',
 '本机最终 34 项方法通过，包括优化与 ASan/UBSan 的绑定采集、设置/能力、现有颜色/插值/单位/亮度/黑白/核心/NATIVE/FILE 和独立解码回归。每个绑定构建运行 141 个场景：原 30 个、108 个高 DPI 组合，以及 3 个高 DPI 资源失败。108 个组合覆盖三格式×四档 DPI×三传输×三种亮度，每例连续采集/传输/释放两页。', '',
 f'108 份像素金样来自实际原 SDK 插值指令，共 {ref["bytes"]:,} 字节 canonical RGB，SHA-256 `{ref["sha256"]}`。亮度/阈值是另行验证公式构造的显式输入夹具，**未执行原完整 ApplyScanEdits**，不能把这组结果扩展成所有编辑组合兼容。MEMORY、NATIVE 与 BMP24 FILE 的像素、方向、行尾、调色板和 DPI 在测试内分别解码核对。', '',
 '三种新增失败分别为：全幅输出预检拒绝（未打开设备）、首块分配失败（设备未打开、其余分配被释放）、实际返回宽 400 导致 19200 DPI RGB 行超限（真实协议替身已完成 RELEASE/close 后返回失败，三块内存清理）。成功 NATIVE 容器在 ENDXFER 释放源页后仍由应用持有。合成设备故意只返回 3×2，输出为 6×4、12×8、24×16、48×32，证明未把 ROI 预算伪装成观测尺寸。', '',
 f'最终 Pi 运行：uid1000、ARMv6，320 个已等待命令，累计命令时间 {elapsed:.3f} 秒，SSH 实际 wait0/stderr0；当前源码摘要与上传内容一致。O0/O2 各运行全部 141 绑定场景，共 432 次成功高 DPI 页会话、6 个高 DPI 失败场景。另实际加载能力与单位两个 .so，对照相同 990 操作、47,009 布局值及 4 个 DEFAULT frame。', '',
 'Pi 八个 ELF（六个测试程序、两个实际加载共享库）：', '', '| 文件 | 字节 | SHA-256 |', '|---|---:|---|']
 for n,v in pi['artifacts'].items():lines.append(f'| {n} | {v["bytes"]} | `{v["sha256"]}` |')
 lines+=['', '首轮 Pi 优化编译在 90 秒上限中断，SSH wait1，保留 pi-native/ 原始失败证据；其 O0 结果不作为最终版本验收。随后针对同一任务目录的普通用户编译器清理检查，第一次遇不可读 /proc 项并退出；第二次跳过不可访问项，无提权/绕过，未发现仍运行的可识别任务编译器。最终改为逐个源文件编译后链接，使用 pi-final/ 新目录、修复后的源码和新增高 DPI 单位检查，全部通过。', '',
 'x86/x64 各重建绑定 DS、未绑定 DS、未绑定测试 client 及数值 DLL，共八个 PE。绑定 x86 为 x87（13,031 条反汇编指令，SSE 操作数 0），x64 有 69 个 unwind 记录。没有新增数学 CRT 导入。两份数值 DLL 与上一阶段已作纯 CPU 对照的组件字节一致；没有执行本轮绑定 PE 的 Windows OS 路径。', '',
 '## 源码交付与范围','',
 f'纯源码包：[m1136-high-dpi-source.zip](delivery/m1136-high-dpi-source.zip)，69 文件、{archive["bytes"]:,} 字节，SHA-256 `{archive["sha256"]}`。从包内独立目录重建八个 PE 与当前构建逐字节一致；隔离目录的相同 34 项方法通过。构建方法、浮点编译选项、私有结构变化、资源限制及许可见 BUILD.md。', '',
 '本阶段普通用户 Pi 工作没有 USB、服务修改、root 调用或用户文档读取；没有执行 START、预览或实扫图像。Windows VM 未改动，此前待确认的强制停止和非敏感测试原稿问题均未以默认选项或等待时间作为批准。', '',
 '完整目标继续包括独立打印/USB/内核/扫描/TWAIN/WIA、SDK、界面、安装卸载/回滚、本地化和旧版 x86/x64 兼容。真实扫描、纸面验收及更多打印模式、Windows 驱动签名/加载/电源/Verifier、DSM/UI、不等轴、palette/缩小/其他编辑、完整 SDK ABI 与尚缺的可选依赖仍开放。本报告只关闭本轮有界合成接线检查，不关闭 S05/S06 或整个驱动。', '']
 (HERE/'REPORT.md').write_text('\n'.join(lines));print(json.dumps(dict(report='REPORT.md',Pi_wait=receipt['ssh_wait'],source_archive=archive)))
if __name__=='__main__':main()
