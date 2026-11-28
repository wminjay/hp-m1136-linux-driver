from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def main():
 d=read(HERE/'source-rebuild-result.json');pi=read(HERE/'pi-native/result.json');receipt=read(HERE/'pi-native/ssh-result.json');sdk=read(HERE/'original-bitmap-reference-results.json');reference=read(HERE/'capture-reference-results.json');codec=read(HERE/'palette-codec-results.json');audit=read(HERE/'instruction-audits.json');assert not receipt['ssh_wait']
 text='''# 缩放后对比度与调色板传递

**整个驱动仍未完成。** 本轮将 SDK 对比度组件接入内部编辑入口、采集后处理和
NATIVE/FILE 调色板输出；MEMORY 保留索引。真实 GUI、公共 palette 查询/调色模式、
完整 SDK/CRT/回调/Windows/实扫与安装仍未验收。

## 接线与兼容边界

新增私有归一化编辑入口 twain_capture_set_contrast / tw_source_set_scan_contrast，
接受 SDK -1000…1000；要求初始化/open 后的配置源处于 state4/5 idle、没有 acquiring、
held 或 uncertain 页。没有额外 DLL export，也未新增原包不支持的 ICAP_CONTRAST。
当前 GUI 仍未实现，这个入口供内部 UI/嵌入调用，并不等于应用已可打开原界面。

请求在设备发现之前冻结；亮度/BW 阈值在缩放前，对比度在缩放后，均在已知设备
RELEASE/关闭后处理。沿用三块分配/所有权，未增加第四块；RGB 在正确容量的实际
像素缓冲中映射分量，BW/Gray 映射 display palette，索引字节不变。像素行列仍来自
设备观测。原 SDK 与完整 ApplyScanEdits 的界限见下文。

公开 packed TWAIN 布局、tw_page、tw_backend 保持不变；私有请求追加 int32 contrast，
从44到48字节、offset44，各提供者已重建。私有 tw_source 持有 copied BGR+reserved
调色板和 acquisition flag。采集 callback 只可向它的确切输出页附加 metadata；在
发布前复制2/256项，临时 provider 缓冲随后可失效。只对当前 held/known 页借出 const
metadata；成功 release 清空，失败 release 保留存储并禁止借用/重用。

新增 palette-aware DIB/BMP 辅助接口，旧入口传 NULL 保持 canonical 行为。NATIVE
复制完整 palette 到应用 DIB，应用句柄在 ENDXFER/close 后继续有效；BMP24 根据索引
展开 BGR，忽略 reserved 字节。新文件 writer 与旧 backend 共用同一 file/row owner
及 quarantine，没有另建绕过未决 close/free 的资源上下文。

MEMORY 返回同一索引位流，不擅自改变像素格式或把 BW 的灰色端点压回黑白。
这不构成完整 TWAIN consumer 验收：原 DAT_PALETTE8 GET 在 state4…6 按 preview 或
配置的 default/system/web palette 返回256项，并非读取任意当前 held 页。
本轮 private getter 未冒充该公共接口；原公共查询、TWPT_PALETTE 量化、UI preview/
编辑列表/缓存与 consumer 配合仍待实现。现有16KiB行、64MiB等资源上限继续适用。

## 原程序与像素顺序证据

原 M1130.ds 的 0x10007720→0x10007480 先亮度/阈值、缩放，再处理编辑列表的 case4
contrast；vtable0x250 包装层进入 ltimgclr15u.dll 的 0x1001d750。沿用上一阶段曲线的
100位 CRT log/pow/截断替身；本次进一步执行 L_IntRemapBitmapIntensity、validation、
RemapBitmapIntensity 的真实 dispatch，8位以下 palette 循环 0x1000d750 和 RGB 行循环
0x1000de20。分配、palette get/put、full-row storage、clip/status 初始化仍为替身；
没有 region/status callback，没有原 CRT、完整 ApplyScanEdits 或 Windows OS 验收。

'''
 for r in read(HERE/'original-sdk-sources.json'):text+=f'- `{r["path"]}`：{r["bytes"]}字节，SHA256 `{r["sha256"]}`。\n'
 text+=f'''
99 个原 export/remap 位图分支案例通过，{sdk['bytes']:,} canonical RGB字节、SHA256
`{sdk['sha256']}`。66个 indexed bitmap 的实际内存索引保持不变；33个 RGB bitmap
执行396行 get/put fixture，像素 LUT 循环为原指令；所有 fixture 分配/复制/释放正常
返回且没有未决分配。这些替身只证明所选无region/无callback路径，未关闭完整 SDK。

绑定金样由已审查 resample 结果与受限原 LUT 组合，270个参数组合（并非全数绑定
场景）共{reference['bytes']:,}字节，SHA256 `{reference['sha256']}`。实际绑定选99例：
三模式、五档150/2400/4800/9600/19200、三传输、正1000/负683，以及9例额外亮度。
原 resize 先/后对比度的 RGB 4800dpi 反例有{reference['different_channel_values']}个通道值
不同，证明测试能区分错误顺序。非零亮度基底继承上一阶段已核对的公式/向量，未冒充
整个原 ApplyScanEdits 执行。

## 本机、Pi 与源码交付

- 当前绑定 fixture 优化/ASan+UBSan 各跑240场景，包含原141和新99；每个成功 contrast 场景连续两页。覆盖源请求、实际尺寸、三传输像素、native palette/end-of-owner survival，以及旧资源失败回归。
- 新 ownership fixture 优化/ASan+UBSan 各12例：临时 palette 复制、入站状态/值拒绝、acquiring 时禁止改值、native OOM 后重试、成功释放/重开清空、release 失败、附 metadata 的坏页清理、失败 acquire 带未决 lease 的 quarantine，以及 encoder 元数据/alias 写前失败。
- 本机独立解码60份DIB/BMP（30输入），其中48份普通图像保留；含65535宽BW/16384宽Gray边界、colored与灰阶端点、reserved字节、padding/方向/源码不变。{codec['bytes']:,}编码字节，SHA256 `{codec['sha256']}`。
- Pi uid1000/ARMv6：ownership O0/O2各12例，当前绑定O2全部240例（新增99个contrast、198页会话）；实际加载当前.so，60编码文件全字节取回一致。260命令wait0，SSH实际wait0/stderr0，{receipt['seconds']:.3f}秒。没有root、USB、服务、用户文档或VM动作。

| Pi 产物 | 字节 | SHA256 |
|---|---:|---|
'''
 for n,r in pi['artifacts'].items():text+=f'| {n} | {r["bytes"]} | `{r["sha256"]}` |\n'
 text+='''
八个构建任务产生十个PE；四个DS、x86诊断client改变，x64client和四个数值DLL保持字节
不变。x86未绑定源/client此前自动使用SSE，现与capture一致禁用SSE/SSE2；该client的
aggregate初始化随后产生_memset引用，新增仅x86启用的volatile标量实现，避免CRT DLL
依赖。42个实际COFF代码CPU/栈/寄存器/guard-byte案例通过。首轮无SSE链接失败记录和
过早开始的交付尝试保留；最终源码包按成功构建记录重建。该静态/CPU检查不证明物理
旧CPU/Windows系统运行。x64 native unwind 信息保留；没有执行本轮Windows PE。

'''
 a=d['archive'];text+=f'''[最终源码包](delivery/m1136-edit-palette-source.zip)：{d['files']}文件、{a['bytes']:,}字节，
SHA256 `{a['sha256']}`。独立源目录重建十个PE全部逐字节一致，41项隔离方法通过。
使用/ABI/预算/生命周期见BUILD.md。来源和编译证据不作为原厂或 clean-room 声明。

本轮没有执行真实START/扫描，不读取未确认台面；已再次询问非敏感测试稿状态，
未以预选选项或等待时间代替答复。Windows VM没有操作，强停问题也未自行放行。
完整目标仍包含打印/USB/内核/扫描/TWAIN/WIA、完整SDK、UI、安装卸载/回滚、本地化
和旧版x86/x64兼容。真实图像、纸面/更多打印模式、Windows签名/加载/Verifier/电源/
DSM、公共palette/调色模式、完整UI/编辑列表/SDK/CRT与安装继续开放；不关闭整个驱动。
'''
 (HERE/'REPORT.md').write_text(text);print(json.dumps(dict(report='REPORT.md',source_archive=a,driver_complete=False)))
if __name__=='__main__':main()
