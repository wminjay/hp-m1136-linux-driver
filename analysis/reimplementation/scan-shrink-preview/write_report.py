from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(name):return json.loads((HERE/name).read_bytes())
def main():
 shrink,preview,corpus,abi,pi,delivery=(read(n) for n in ('shrink-results.json','preview-results.json','corpus-result.json','windows-CPU-results.json','pi-native/result.json','source-rebuild-result.json'))
 text=f'''# 预览尺寸与四格式图像准备：阶段完成，整个驱动未完成

本阶段新增独立 `scan_shrink` 与 `twain_preview` 组件，补齐原主窗口预览需要的
缩小路径，并组合已有放大算法与原尺寸复制。它是可编译、可调用的图像处理基础，
**尚未接入绑定 DS、主设置窗口或原生预览显示，也没有新实扫或 Windows 验收。**
整个驱动目标不变，不以本阶段或测试数量替代完整验收。

`tp_plan` 计算窗口适配尺寸、行宽、输出及工作区预算；`tp_prepare` 对 BW1、Gray8、
RGB24、index8 选择缩小、放大或复制。输入页面及实际色表不变，由调用方提供独立
输出和工作区；组件不分配堆、不保存指针、不采集图像、不改 DPI 或应用编辑。
四字节对齐的 BW 尾位/填充清零，其余格式输出紧凑行。色表沿用既有 mode1 量化
规则，包括原短色表索引异常；后续作为输入仍必须通过实际色表数量校验。

## 原版依据与有意保留的行为

- `M1130.ds` 的 `100273f0..100274f1` 比较源/客户区比例，存储 binary64 比例后
  截断两轴；小图可以放大。原 Copy 必须返回1才调用 Size(...,4)，后者也须返回1。
- `ltkrn15u.dll` 的 SizeBitmap 分派显示：两轴均不放大时用另一个 resample 路径，
  尺寸完全相同直接返回。本次没有放宽已有 cubic 放大函数冒充缩小。
- `10030d40` 横向 Q10 比例四舍五入，`10034b20` 纵向 Q10 比例截断。前后边缘
  权重、源行钳制和 unsigned32 累加溢出均保留。65535 个白像素缩成一个得到62，
  并非255；20001 个得到45，16449 个横向白像素得到0，均与原指令一致。
- 缩小先把行展开为 BGR24，再横向/纵向加权，最后转换或持续抖动回原格式。
  标准 ascending gray256 色表绕过索引抖动，即使 reserved 字节均为3。

原件摘要、指令范围、替身及差异见 [contract.json](contract.json)。预览 fit 对照执行
实际 CRT 的 SSE 快路径及 fallback 路径，使用规范 x87 FPCW `0x027f`。这是受限
指令模拟，不是原生 Windows/x87 或整个 CRT 的证明。GetWidth/GetHeight、Copy/Size
副作用采用替身；SDK 图像执行中的分配/TLS、行存储、调色板读取和最终对象记账也
明确采用替身。数值转换、灰阶判断、权重、样条及量化对应指令执行。

原 fit 会给细长图算出0维并调用 Size；本方有界 API 在复制前拒绝0维，不强制补成1。
原 Size 在0维的实际返回不由成功替身证明。API 限制维度1..65535、页面64MiB、有效
输入索引、4字节工作区对齐及不重叠缓冲。原未初始化的 BW 填充不参与逻辑图像比较。

## 验证结果

- 行对照 {shrink['rows']} 组；{shrink['frames']} 个缩小/复制案例中，168 个执行原缩小图像
  路径，21 个复制预期依据 SizeBitmap 的同尺寸短路与源字节。
- fit {preview['fit_cases']} 组：1170 个两种 CRT 路径的尺寸观察，4 个 Copy/Size 失败分支。
  {preview['preview_cases']} 个统一预览案例包含35缩小、42放大及35同尺寸复制。
- 另有 {preview['overflow_cases']} 个原溢出案例。移植用对照文件共 {corpus['records']} 条，
  {corpus['output_bytes']} 输出字节，封装 {corpus['bytes']} 字节，SHA256
  `{corpus['sha256']}`。
- 17 个独立 C 场景组在 O2 和 ASan/UBSan 通过；包含空/越界/容量/重叠/输入索引/
  不修改失败输出、全小宽度比率、极宽输入及 BW 规范复制。ASan/UBSan 另通过整份
  {corpus['records']} 条对照；48 份合成 PNG 由 Pillow 独立保存及解码。
- 新 x86/x64 DLL 均无导入，六个私有导出。每架构 {abi['builds'][0]['calls']} 次入口调用、
  {corpus['records']} 条记录全部相符；检查栈、整数/XMM 保存、FPU 控制、源/描述符/
  色表不变及输出/工作区守卫，x64 使用高地址缓冲。两架构输出摘要
  `{abi['builds'][0]['output_sha256']}`。这是 CPU 模拟，不是 Windows 运行。
- 当前18个 PE构建成功；前阶段16个 PE字节保持，两份新预览 DLL从归档复建一致。

## Pi 上的当前源码运行

目录 `{pi['directory']}`。
普通 uid1000、ARMv6/GCC12，22条命令 wait0且 stderr0。每种 O0/O2 构建均通过17组
单元和 {corpus['records']} 条对照/{corpus['output_bytes']} 字节；两份 ELF已取回核验。
这是实际 ARM 数值执行，没有 sudo、USB、服务修改、用户文档、Windows/GDI 或 VM
操作。SSH 本身 wait0；全部输入摘要与当前源码及原对照一致。

## 源码交付与限制

[纯源码包](delivery/m1136-scan-preview-source.zip)共 {delivery['files']} 个文件，
{delivery['archive']['bytes']} 字节，SHA256 `{delivery['archive']['sha256']}`。
没有厂商二进制或编译产物；隔离解包后70个测试方法通过，18个 PE逐字节复建一致。
许可和编译方法见 [BUILD.md](BUILD.md)。

初始测试有两个期望错误：白色溢出误写63（原指令和 uint32 算术为62），场景数量
误写18（实际17）；另一个嵌套 for 缩进被 -Werror 拒绝后加括号澄清。
这些修正没有改变生产逻辑或放宽断言，初始 stderr 与说明保留。早期缩小脚本的同尺寸
BW 预期也曾只保留一个字节，修正为逐行复制/尾位规范；生产实现未因此改动。

下一步仍是完整主设置及预览链路：独立原图/编辑图所有权、原 full-bed 150/300DPI
预览采集、UI 工作线程完成通知、原生渲染/选择区域、Accept/Cancel/队列及编辑页。
`ShowUI=1` 当前仍拒绝，不能将数值组件当成可用主窗口。完整 SDK/C++ ABI/CRT、
多图/设备错误恢复、WIA/内核/打印其余模式、安装卸载/回滚/本地化、原生 Windows
运行与明确非敏感稿件的实际扫描继续开放。没有启动扫描或恢复/停止暂停的 Windows VM。
'''
 (HERE/'REPORT.md').write_text(text)
if __name__=='__main__':main()
