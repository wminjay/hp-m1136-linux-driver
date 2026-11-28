"""Write a terminal-evidence report without closing the full-driver goal."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(path):return json.loads(path.read_bytes())
def main():
    ref=read(HERE/'reference.json');pe_path=sorted(HERE.glob('PE-*/result.json'))[-1];pe=read(pe_path)
    pi_path=sorted(HERE.glob('pi-*/result.json'))[-1];pi=read(pi_path);ssh=read(pi_path.parent/'ssh-result.json');delivery=read(HERE/'source-rebuild-result.json')
    assert ref['result'].startswith('PASS-') and pe['calls']==74608 and pi['result'].startswith('PASS-') and ssh['ssh_wait']==0
    assert delivery['files']==290 and delivery['isolated_tests']==124
    report=f'''# 选中图像区域、默认区域与预览元数据生命周期

整个驱动仍未完成。本轮把当前选中图像ROI与全局默认ROI分开，并把EndPage归一化后的物理mils从采集工作线程传递到应用线程和窗口。Layout、Size、鼠标映射、Full image及最终采集请求使用当前图像区域；关闭当前预览后回到独立的全局默认区域。当前仍只有一份保留预览，完整原多图/图像列表及全部生命周期没有因此完成。

原`SetupSelectedImagePreview 0x10013e60`整函数的控制流实际执行，包含原图像向量/index查找、CropImage调用、坐标减去left/top、原点归零及`+0x7b4`一次标志。144个场景覆盖四格式、六种形状/DPI、首次/已处理、裁剪失败、缺失控件与无选择；每个场景重复调用，确认不会第二次裁剪。窗口/控件、编辑读取、preview.Copy/Apply和OS cursor边界为明确记录替身。CropImage中的DS坐标及SDK像素函数执行，resident分配/释放、CRT内存、TLS和字典仍使用前阶段说明的替身；不是完整原UI/SDK ABI或多图验收。

原Layout GET随后从实际选中指针读取归一化区域，另取得672份结果，覆盖六种capability单位及75/150/300/1200dpi。查询时全局默认区域刻意保持`(1000,2000,3000,5000)`，与选中区域不同，因而真正区分选中/全局两条路径。当前新增核心测试及PE调用使用实际`selected_present`和独立字段，不再仅把同一矩形放入全局槽来代替选中路径。

当前源对象追加独立的selected_roi、selected_extent和preview_region字段，不改变公开TWAIN或page ABI。生产者完成预览裁剪后保存原接收区域的宽高，成功发布时才置有效标志；异步收集把它与页面一同带回。窗口在借用已完成页面时建立选中记录，保存规范化extent；后续编辑只修改选中ROI，原默认区域和extent都不被覆盖。页面释放会清除瞬时preview_region，窗口的选中记录继续有效。新扫描清除旧选择，临时整床150dpi快照停用选择；Accept的最终请求保持使用当前选择。

例如5×1760、150dpi的原EndPage区域归一化后是`(0,0,33,11691)`。裁剪后的像素高1754重新换算并夹到床界会得到11690，丢掉原区域的一个mil。当前64份裁剪预览场景都检查独立Layout结果，修改为10×20mils后Full image恢复原接收区域；旋转/重画不重扫，关闭窗口后Layout恢复原默认区域。鼠标映射现在接受有界的归一化extent（最高15000mils），包含原奇数差留下的8501/11691边界；公开Layout SET原有床界校验保持原行为，内部物理控制允许保留该图像已有边界。

原始选择向量{ref['selection']['bytes']}字节，SHA256`{ref['selection']['sha256']}`；原选中Layout向量{ref['layout']['bytes']}字节，SHA256`{ref['layout']['sha256']}`。原DS SHA256`{ref['DS_sha256']}`。这些参考及边界说明见[reference.json](reference.json)和[original_selected.py](original_selected.py)。

当前本机22方法通过，含新增选择/所有权、原ROI、鼠标、异步、设置生命周期及绑定测试；优化和ASan/UBSan每份完整绑定构建2443场景。既有512份Size、19712组读数及240份预览参考继续通过，64份裁剪预览DIB/绘制字节不变。旧场景在预览后仍期望全局ROI的断言已按原选择语义更新，最终USB合成请求也使用归一化选择端点，未更改原像素gold。初次完整回归的209个失败属于这些旧断言/请求预期；修正后最终22方法全部通过。

两架构16个交叉构建产生18份PE：4个DS变化，14份不变。当前私有/绑定x86/x64 PE共{pe['calls']}次接口调用通过。每份保留9360 Layout、2340端点、780请求和780原始ROI提交回归，新增672份实际选中记录建立、完整指针查询、Layout、signed/strict修改、清除及全局恢复，并核对忙状态拒绝。完整源对象仅允许相应字段变化，输入/输出guard、64位高地址指针、栈、非易失整数/XMM和FP控制均检查；当前布局由本架构编译的小型fixture给出。没有运行Windows OS/DSM/GDI，也没有证明原包完整SDK ABI。

Pi在普通uid1000完成{len(pi['commands'])}条命令、{len(pi['artifacts'])}个ARMv6 ELF。O0/O2各672份选中Layout及源对象所有权/异步元数据发布检查通过，既有裁剪2240/物理坐标360/接收几何1750、预览及1500份zoom corpus继续通过。970个UI流程、8个隐藏平板无裁剪传输和824份参考流程通过，新增64份选择/Full image/关闭恢复断言随实际窗口执行。SSH实际wait0、stderr为空，耗时{ssh['seconds']:.9f}秒，目录`{pi['directory']}`。没有root、真实USB、扫描START、服务、用户文档、Windows或VM操作。

[阶段源码包](delivery/m1136-selected-image-region-source.zip)为{delivery['archive']['bytes']}字节，SHA256`{delivery['archive']['sha256']}`，含290项。124方法包内隔离测试通过；18份PE从包内源码独立重建，逐字节一致。它不包含原商业驱动二进制，也不是完整打印/WIA/内核发行包。

原指令检查中还发现并修正了继承夹具的一处调用约定：`DumpBitmap 0x10023f80`为cdecl，CropImage会复用其两个栈参数；旧替身提前弹出8字节，破坏了调用者保存的非易失寄存器。旧阶段没有声称该完整调用链ABI通过。本阶段仅在新夹具中改为不弹参数，原Setup整函数的寄存器/栈检查随后通过；另外360份冻结mils结果已用修正后的替身重查，坐标、状态和像素均未变。旧冻结文件保持原样。参考脚本第一次重查因JSON list与Python tuple比较方式停止，统一序列表示后通过，没有改gold数值。

本阶段源根737增至743，11个既有文件改变、6个新增；前阶段2456份冻结证据保持。原Setup还会忽略CropImage失败并归一化/置一次标志，当前预览生产者仍在裁剪失败时终止；该异常分支、完整图像列表/多图/原UI、SDK分配器/调色板/全部ABI、Windows原生/DSM/GDI、实扫、完整WIA/内核/打印剩余模式及安装卸载回滚/恢复继续开放。[remaining-gates.json](remaining-gates.json)保留完整目标的剩余项。
'''
    (HERE/'REPORT.md').write_text(report)
if __name__=='__main__':main()
