"""Record integrated palette capture progress without closing the full goal."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 ref=read('original-reference-results.json');cap=read('cap-reference-results.json');dib=read('dib-reference-results.json');host=read('capture-host/result.json');pi=read('pi-native/result.json');ssh=read('pi-native/ssh-result.json');d=read('source-rebuild-result.json');audit=read('instruction-audits.json');pe='\n'.join(f"| {r['kind']} {r['arch']} | {r['bytes']} | `{r['sha256']}` | {r['unwind_records']} |" for r in audit['artifacts'] if r['name'].endswith('.ds'))
 text=f'''# Palette8 采集、编辑、缓存与三传输接线

**整个驱动未完成，完整目标保持不变。** 本轮将之前的独立算法接入实际绑定采集器代码，恢复原四种像素类型。已通过完整合成 Win32 API 链路及 Pi ARMv6 执行；**本轮没有真实扫描、真实 GDI、Windows 原生加载/运行或安装验收**。

## 新的运行路径

配置型 source 的 ICAP_PIXELTYPE ENUMERATION/SET 现在接受0/1/2/3。SET3保留独立 BITDEPTH 槽，BITDEPTH8不改变类型3，BITDEPTH24改回RGB；这是原 handler 行为。公共 tw_page、TWAIN 结构和48字节私有 request ABI不变。

类型3按物理RGB请求采集，ASP/BRG平面仍由现有引擎解成 canonical RGB；取得结束/RELEASE、USB handle关闭后才逐行原地交换为BGR并运行 si_convert，原地压缩为 index8。selector1002固定、1004 identity/adaptive、其他 web。依次执行：**转换→转换缓存→色表亮度→色表感知放大→色表对比度→附加页面色表**。

保持三个既有 heap buffer：pixels 原地转换、frame作为算法工作区，放大时复用已结束的raw-source buffer并交换指针。系统快照/色表为有界栈对象，没有第四个 raster分配。资源预估分别预算物理RGB及紧密索引输出；仍有64MiB、65535维度、16KiB传输行等边界，实际设备返回尺寸在结束后再次核验。分配失败、观察尺寸超限、系统色读取失败分别验证清理；已有未知USB/Heap所有权隔离和不盲重试规则不变。

identity 的系统色读取与 EnableDS 初始化**独立**：实际转换时再次通过注册 reader 读取新的自有栈快照，不复用早前快照。新增两个时点系统色不同的原组件例和绑定案例，证明转换使用新颜色；正常 identity 每页两次 GDI snapshot读取。非identity转换无第二次读取。系统色 reader 失败发生在USB已经结束关闭后，三个 buffer 清理，原输入不重放。

类型3亮度对实际 palette分量应用原 SDK偏移（所有transfer机制相同），索引不变；对比度在放大后映射颜色。页面持有实际1..256色并清零其余槽，复制后临时 palette 可失效。成功释放清掉页面metadata，失败释放保留存储、禁止borrow getter且不重试。

## 缓存与输出契约

新 acquire-only `tw_source_palette8_conversion` 只在当前采集阶段接收source对象之外的 palette，保留 TW_ELEMENT8.Index。selector1004写SYSTEM，否则写DEFAULT；GET的fallback仍为WEB。缓存先于亮度/缩放/contrast更新，独立于当前held page，释放/close后仍存在。真实preview/UI生产者未连接，不能用页面getter替代原公共查询选择逻辑。

原 ConvertTo8bppColor 的 short-GetColors 栈buffer尾部未初始化。本实现对实际颜色前缀保持原转换，对未用缓存颜色定义为0；**不声称该未定义尾部与原内存内容等价**。超出容器有效范围的输入保留严格边界，不把原内存依赖行为当作必须复现的协议。有效输入147例未使用此前去掉palette的投影。

MEMORY交付紧密index8，IMAGEINFO为type3/一个8位样本。NATIVE交付单独app-owned8bpp DIB，实际 biClrUsed/count和相应数量的RGBQUAD，reserved0、bottom-up/四字节行；源页面释放后仍可用。FILE继续输出原24位BMP并按实际palette展开。MEMORY的公共查询缓存按原顺序反映转换时的颜色，实际预览优先行为仍须UI生产者接线；没有声称整个公共palette/预览行为已验收。

## 原指令与实际传输证据

- [图像组合对照](original-reference-results.json)：51配置，包括两种源图案和一次系统色改变；fixed/web/unknown/identity，保留0/1/2/20/256色，150及四档高DPI，正负亮度/contrast。原构造器与量化器、已获得的原亮度/contrast表、完整原索引resizer按同一顺序组合。没有执行整个 ApplyScanEdits/ColorResBitmap/SDK对象。最终向量{ref['bytes']}字节，SHA256 `{ref['sha256']}`。前50例约{ref['seconds']:.3f}秒，fresh例另行执行/合并，base50完整保留。
- [原能力对照](cap-reference-results.json)：{cap['cases']}例，状态、返回码/condition和完整descriptor逐字节相同，四种pixel无palette投影；向量{cap['bytes']}字节，SHA256 `{cap['sha256']}`。分配/descriptor/日志/GlobalLock为替身。
- [原DIB构造](dib-reference-results.json)：{dib['cases']}例，运行 L_ConvertToDIB/FUN_1001f0f0正文；实际count1/2/3/7/16/127/255/256、reserved清零、header/dpi/rowflip等一致。原palette/bitmap行、allocator/Global操作为存储替身，明确使用零padding原行；不是任意原未初始化padding证明。向量{dib['bytes']}字节，SHA256 `{dib['sha256']}`。

[当前绑定链路](capture-host/result.json) 对51配置×三种transfer执行153命令，每个命令采集/释放两页，共306页。**完整实际输出取回**，不是只比较FNV或摘要：MEMORY索引、NATIVE的索引/实际色表、两份公开cache与冻结向量比较；NATIVE/FILE共204张图片另经Pillow独立解码核对RGB。总wire {host['bytes']}字节，本机约{host['seconds']:.3f}秒。完整流有两个cache和原始transfer payload，见 `capture-host/*.stdout`、[capture_wire.py](capture_wire.py)。51例包含272×304大图，多次MEMORY transfer/offset、变量色数及返回DIB在释放后继续读取。

396个绑定场景在O2和ASan/UBSan下通过（240继承、153索引正例、3索引失败），另有8组core所有权/cache/transfer及56幅变量palette DIB/BMP解码。分配失败在USB前，系统色失败和观察尺寸超限在已结束关闭后；后者还检查转换cache已更新。只有synthetic API，不是Windows/GDI/真实设备执行。

## Pi、交叉构建及交付

Pi `{pi['directory']}`，普通uid1000/ARMv6。{len(pi['commands'])}条受等待的命令，4个ELF全取回：8组O0/O2、shared重放147cap/64DIB，17个生产C和test分别编译后链接完整绑定程序，396个synthetic API场景。153份完整indexed transfer流全部取回，与本机逐字节相同，再逐帧核对原向量并独立解码204幅图。SSH wait0、stderr0，约{ssh['seconds']:.3f}秒。无sudo、真实USB/GDI、服务、用户文档或VM操作。见 [pi-native/result.json](pi-native/result.json)。

| 前端 | 字节 | SHA256 | unwind |
|---|---:|---|---:|
{pe}

四个DS只导出DS_Entry，import保持明确的Kernel32/User32/GDI32/SetupAPI范围；x86已解码SSE操作数0，编译禁用SSE/SSE2；x64 unwind29/97。十二个客户端/math PE与上一阶段逐字节相同。**没有原生Windows执行/安装**，CPU/ARM synthetic不能代替。见 [instruction-audits.json](instruction-audits.json)。

[纯源码ZIP](delivery/m1136-indexed-capture-source.zip)：106文件、{d['archive']['bytes']}字节，SHA256 `{d['archive']['sha256']}`。独立展开重建16个PE全部逐字节相同，57个隔离方法通过；不含获得的厂商二进制、凭据、密钥或实际扫描数据。见 [BUILD.md](BUILD.md)、[source-rebuild-result.json](source-rebuild-result.json)。继承556个输入、修改17个既有文件、新增3个测试文件，共559；最终pins后独立重新读取核对。

开发中首轮误按32位读取旧亮度byte表，已修正/保留 `initial-LUT-width-*`；首次大图仿真在允许的vertical正文达到旧限额，保留 `initial-resize-limit-*`，仅扩展本阶段适配器至600M指令/300秒，保留完整16×16案例，再执行通过。源适配精确替换和旧模型SHA见 `resizer-limit-provenance.json`，未改旧目录或厂商二进制。能力边界探索的未定义容器结果没有纳入有效147例等价验收，原严格bounds不变。

## 全范围仍开放

这关闭了先前 Palette8 格式的采集/资源/编辑/cache/三传输接线和四类型能力投影缺口。下一步仍须真实预览/UI及编辑列表、完整SDK pixel/region/status/对象/CRT契约、原生Windows x86/x64与真实GDI/DSM、非敏感页的独立实扫、WIA/内核、打印更多模式与恢复、安装/卸载/回滚/发行验收。暂停的Windows VM未强停或更改；真实扫描仍待明确非敏感测试页。此前独立打印2807字节USB证据与本轮分账，不推定纸面成功。

**本轮真实扫描0、USB/GDI操作0、服务/VM更改0；整个驱动未完成。**
'''
 (HERE/'REPORT.md').write_text(text);print(json.dumps(dict(report=str(HERE/'REPORT.md'),archive=d['archive'],driver_complete=False)))
if __name__=='__main__':main()
