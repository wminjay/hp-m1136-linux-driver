from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def main():
 d=read(HERE/'source-rebuild-result.json');pi=read(HERE/'pi-final/result.json');receipt=read(HERE/'pi-final/ssh-result.json');ref=read(HERE/'original-reference-results.json');palette=read(HERE/'palette-reference-results.json');curve=read(HERE/'cutoff-reference.json');builds=read(HERE/'windows-results.json');assert not receipt['ssh_wait']
 text='''# SDK 对比度、标量与调色板映射

**整个驱动仍未完成。** 本轮新增五个独立 C 数值 API，未接 UI/采集编辑列表，未开放
原包不支持的 TWAIN 能力；没有真实扫描、Windows OS 执行或安装验收。

## 原调用与边界

原 M1130.ds 的 CImageEdits::Apply 0x10007720 先执行亮度/BW 和缩放，再按编辑列表
处理 case4 对比度；调用 LBitmap 的虚函数 0x250，包装层进入 ltimgclr15u.dll 的
L_ChangeBitmapContrast 0x1001d750。GET/GETCURRENT/GETDEFAULT/SET/RESET 五种原
TWAIN 处理器均对 ICAP_CONTRAST 返回 failure/CC13，见 TWAIN-contrast-unsupported.json。
因此本轮保留现有 TWAIN 前端行为，未虚构公开能力或把对比度插进错误的采集顺序。

原材料及 SHA256：

'''
 for s in read(HERE/'original-sources.json'):text+=f'- `{s["path"]}`，{s["bytes"]} 字节，`{s["sha256"]}`。\n'
 text+='''
参考不是 clean-room。本轮实际执行原对比度控制、RemapInterval、signed LUT 转换和
独立调色板内核指令。分配/释放、表长度、Win32 MulDiv、CRT log/pow/截断、位图 remap
sink 使用明确替身；并未执行原完整 L_IntRemapBitmapIntensity 或证明原 CRT/FPU 行为。

曲线分界为：m=abs(c)，lo=MulDiv(m,128,4000)，k=trunc(5.34*1.5^log2(128*m/1000))，
hi=max(lo,256-k)。lo/hi 再乘 entries>>8。正对比度分为黑段、线性映射段和白段；负值
把整域压入 lo/hi。保留其非对称性、Win32 half-up 及指定表长小于256时的算术退化，
未替换为熟悉的居中线性公式。c=0 执行原 no-processing 分支；参考文件此时提供显式
identity 语义夹具，原函数不分配 LUT，不能称这些为原始内存表。

100 位精度从原 binary64 常数生成整数转换阈值；运行时只有整数表与算术，无 log/pow
或浮点依赖。1000 个非零幅度距离最近整数的最小间隔为 '''+curve['nearest_integer_margin']+'''，
出现在 683。此误差间隔支持选定数学公式的整数化；CRT 函数本身仍作为未验收边界。

signed LUT 同时移动输入索引和输出值各半域，输出转为对应补码存储；不是仅交换半张表。
它在原临时分配/复制/释放替身下执行原转换循环。当前 C API 预先验证每个 DWORD 在域内，
应用两次恢复原表。8/16 位行函数处理标量；12 位为未打包 uint16 样本，不冒充原 SDK
packed/left-aligned 栅格。精确原地/独立输出均支持；局部重叠、LUT 别名、无效容量/值
在写输出前失败。没有堆分配、I/O、全局可变状态或原 SDK bitmap ABI。

调色板函数处理 BGR+reserved 四字节项，channel0 全部/1红/2绿/3蓝，保留未选择分量和
reserved 字节。原 0x1000dd10 内核被单独执行，唯一替身为无状态回调。负对比度可使二色
BW 调色板成为灰阶端点，而索引位流保留；采集接线必须保留这种调色板信息，不能把它
错误压成严格黑白。全位图 region/回调/状态/错误语义和 UI 所有权仍待实现。

## 验证

'''
 text+=f'''- 本机四项方法通过：优化 C、ASan/UBSan C、独立解析公式/signed 对照、14 份 RGB/调色板 BMP 独立解码。C 有九组，包括域/容量/重叠、写前失败、8 位全部2001个参数、所有幂二域的边界、原地行及 reserved 字节。
- 受限原流程 **{ref['tables']:,} 份 LUT**，{ref['unsigned_tables']:,} unsigned、{ref['signed_tables']} signed；其中25份为零对比度 no-op 语义夹具，实际signed转换72次。覆盖8位全部2001值及2/16/128/512/4096/65536的选定值，CW027f/037f。共 {ref['bytes']:,} 字节，SHA256 `{ref['sha256']}`。CRT transcendental/截断和 bitmap sink 均为替身，不能称原完整 SDK 输出。
- **{palette['cases']} 个原 palette 内核案例**，独立/原地共 {palette['independent_calls']} 次本方调用；{palette['bytes']:,} 字节，SHA256 `{palette['sha256']}`。覆盖1/2/3/16/17/256色、四通道选择、七个对比度，并重放当前最终源码全部2,169 LUT。
- 两个新数值 DLL 均有五个私有 C export、无 imports/初始化；x86 {builds[0]['bytes']} 字节/无SSE，x64 {builds[1]['bytes']} 字节/{builds[1]['unwind_records']} unwind。各自实际 CPU 模拟核对全部2,169 LUT、336次 palette 和50次标量行调用，检查非易失寄存器/栈返回。不是 Windows OS 加载或原 SDK ABI 验收。
- Pi uid1000 ARMv6：O0/O2 C九组通过，实际加载当前 `.so`，重放2,169 LUT及336次 palette，两个向量文件全部取回并逐字节一致；五命令 wait0、SSH实际wait0/stderr0，{receipt['seconds']:.3f}秒。三个 ELF 见下表。首次 GCC 因测试中三处 misleading-indentation 警告返回1，完整保留 pi-native/；修正测试格式后在 pi-final/ 新目录执行，生产实现未改动。没有 sudo、USB、服务、用户文档或 VM 操作。

| Pi 产物 | 字节 | SHA256 |
|---|---:|---|
'''
 for n,v in pi['artifacts'].items():text+=f'| {n} | {v["bytes"]} | `{v["sha256"]}` |\n'
 a=d['archive'];text+=f'''
## 源码与剩余目标

[源码包](delivery/m1136-contrast-source.zip)：{d['files']} 文件、{a['bytes']:,} 字节，SHA256
`{a['sha256']}`。从包内独立目录重建两个新 DLL 和原有八个 PE，十份均逐字节一致；
38项隔离方法通过。旧的八个 PE 不变；本轮没有扩大旧驱动的运行验收范围。
构建、容量单位、输入契约、位图/CRT 边界与许可见 BUILD.md。

下一项编辑接线需要原 UI 编辑列表顺序、BW/Gray 调色板元数据和原位图生命周期，
本轮不添加一个遗漏这些条件的采集开关。完整范围继续包括独立打印/USB/内核/扫描、
TWAIN/WIA、SDK、UI、安装/卸载/回滚、本地化及旧版 x86/x64。实扫原稿状态和 Windows VM
强停问题仍待答复，未以等待时间或默认选项当作批准；未触碰其运行状态。真实扫描、
纸面与更多打印模式、Windows加载/Verifier/电源/DSM、完整SDK/ABI/CRT/回调及安装均未验收。
不关闭完整S05/S06/G或整个驱动目标。
'''
 (HERE/'REPORT.md').write_text(text);print(json.dumps(dict(report='REPORT.md',source_archive=a)))
if __name__=='__main__':main()
