from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(name):return json.loads((HERE/name).read_bytes())
def main():
 pi,delivery,original,pe=(read(n) for n in ('pi-native/result.json','source-rebuild-result.json','original-preview-result.json','PE-settings-results.json'))
 text=f'''# 主设置、独立预览和 Accept/Cancel：已接线，完整驱动未完成

绑定 DS 现在接受 ShowUI，创建独立 modeless 主窗口并进入状态5。New Scan 以整床
150dpi 采集预览，保留独立原图和显示 DIB后释放采集页面/worker引用；预览完成不发
XFERREADY。Accept 清除预览，再以用户选择的区域/DPI/格式启动最终采集；完成后
通知 DSM，已有 MEMORY/NATIVE/FILE 与 ENDXFER/RESET 继续工作。Cancel 先结算或
保留活 worker，再请求 DSM 关闭。**这不是完整原界面或整个驱动完成。**

当前原窗口1001的457×369几何、预览区1019及 New Scan1018/Accept1003/Cancel2
约定已经独立构造。紧凑参数区提供四种格式、11档 DPI、亮度/对比度和三种色表。
原六个编辑页、区域/尺寸工具、全部图像编辑、菜单/图片/本地化/布局与可访问性仍缺；
当前主窗口是独立的功能增量，不能据此关闭完整 S05/S06 或 SDK/界面条目。

## 原版依据与接线

本阶段额外执行 {original['cases']} 组 `M1130.ds` 受限预览包装指令（`100207e0`）和
实际坐标舍入（`10023350`）：原平板整床为0/0/8500/11690，预览用150dpi，随后恢复
所选 ROI，X/Y 均恢复成旧 X DPI。原 source-mode/设备模式组合也观察到300dpi及
15000高度分支；当前绑定提供者仍只实现平板，不把这些分支冒充已实现 ADF。
预览调用前 accepted 清零，原 previous/final 标志按采集结果更新。

扫描、MFC字符串/日志和模式查询明确采用替身，Windows/USB 未执行。原主窗口
按钮分支沿用前阶段192份 Accept、16份 Cancel 及资源/消息映射证据。400ms自动
预览保留 Ctrl 键查询与空闲条件；本方空闲来自当前 capture 所有者，不额外打开设备。
Source 的预览 worker 快照使用150dpi整床，GUI 选择与公共能力不会暂时泄露到重入。

`tw_source_enable_settings` 注册可选后端，unbound DS仍不提供 ShowUI。绑定窗口
使用现有 fit/shrink/enlarge 和 DIB 编码，不借用最终传输页面显示。预览源图、实际
色表和显示 DIB由窗口独立持有；短色表的公开 preview cache补成256槽，未用项为0，
显示 DIB仍保留实际色表数量。Gray使用规范256灰阶表。

## 线程、窗口和重入

原按钮及 worker 使用直接/MFC调度。本方窗口程序只向应用父窗口排队三个带
session/settings代次的私有动作，应用必须经 DAT_EVENT/MSG_PROCESSEVENT 路由。
DSM与资源结算因此运行于正常 DS入口的模块所有权内。窗口回调、open/complete
及分配/销毁期间拒绝公共 Source重入，保留外层条件；DSM仍可在适当入口同步重入。
排队门只接纳一个动作，重复点击不额外扫描，Cancel可覆盖尚未执行的预览。

主窗口有独立 FROM_ADDRESS计数引用，和 progress、worker/page引用分开。关闭先
结算 worker/page，再关闭进度、观察主窗口 WM_NCDESTROY和 DestroyWindow成功，
释放自己的图像，最后归还主窗口引用。错误线程、未知创建/销毁、HeapFree或引用
失败保留资源并隔离，不猜测或重试释放。普通同步调用者仍须持有正常模块引用。
图像开始清理前停止发布显示；销毁后不再使用旧 pane HWND调用 InvalidateRect。

`DRAWITEMSTRUCT`按 Windows LLP64构造（x86 48、x64 64字节），绘制参数和返回
均保留各自宽度。声明依据 [Microsoft WinSDK](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/WinUser.h)
与 [StretchDIBits 文档](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-stretchdibits)。
实际 Windows绘制、焦点、尺寸和生命周期验收仍待运行。

## 当前验证

- 27个设置生命周期场景，每个通过 O2与 ASan/UBSan，包括临时预览选择、DPI恢复、
  过期动作、预览不通知、最终结果、取消/重入关闭、超时和未知资源。
- 39个真实 pthread场景，每个通过 O2与 ASan/UBSan；新增7个覆盖预览、最终扫描、
  预览后接受、取消、先醒后退出、活动中关闭和显示结算不确定。
- 480个当前绑定场景，每个通过 O2与 ASan/UBSan，其中26个执行当前原生设置代码
  的合成 USER32/GDI32接口。包括四格式预览及最终取图、Ctrl/计时器、重复/覆盖/
  过期动作、绘制重入、分配/创建/销毁/线程失败和清理中绘制。
- 四份实际预览 DIB分别通过独立 BMP、PNG解码；采集页面/worker引用已经释放后，
  同一独立 DIB仍能重复绘制。不是借入采集页的截图，也不是实际 Windows画面。
- 204条原转移检查，408帧、3,235,060字节和204份独立解码全部相符，与上一绑定
  基线逐字节一致。新 UI没有改变既有非 UI像素/传输字节。
- 当前两架构新增 {pe['calls']} 次入口/回调指令检查、{pe['paint_calls']} 次绘制、
  {pe['reentries_rejected']} 次拒绝嵌套关闭；128位 XMM、整数、栈/参数/高地址守卫通过。
  RGB/Gray/BW预览与本机 DIB字节相同，预览后执行最终 MEMORY取图及取消关闭。
  **采集/释放是私有函数替身，OS也是替身；图像准备、DIB、窗口与传输指令实际执行，
  不是 Windows/真实USB证明。** 当前旧 progress另有112次回调/入口检查通过。
- 当前18个 PE构建；4个 DS变动，14个数字组件/客户端保留前阶段字节。两个绑定 DS
  仍只导出 DS_Entry，新增私有 linker map用于指令测试，不增加 SDK公开 ABI。

## Pi实测与源码交付

Pi目录 `{pi['directory']}`。
普通uid1000、ARMv6/GCC12：{len(pi['commands'])}条命令全部 wait0/stderr0；27设置与
39真实线程场景各跑 O0/O2，480绑定场景跑 O2，五个 ELF已取回并核验。四种预览
DIB共4660字节与本机完全一致。无 sudo、USB、服务修改、用户文档、Windows/GDI或
VM操作。中间只读观察的190条不是终态；最后同一次SSH wait0和645条完整记录为准。

[纯源码包](delivery/m1136-twain-settings-source.zip)：{delivery['files']}文件、
{delivery['archive']['bytes']}字节，SHA256 `{delivery['archive']['sha256']}`。
隔离解包后73个方法通过，18个 PE逐字节复建一致；不含厂商 DLL/DS/SYS或编译产物。
许可、工具和行为范围见 [BUILD.md](BUILD.md)。

首次链接发现结构赋值生成 memcpy，已改用独立显式复制。检查中修复了销毁后使用旧
pane句柄的问题，并在清理前撤销图像发布。测试替身曾错误地禁止在采集缓冲释放时
绘制仍有效的独立 DIB，现按实际所有权校验；另有重名helper、初始 finish故障注入、
Unicorn字节类型、原资源helper的ret4和x64栈int高32位未定义等fixture修正。
初始失败与当前结果均保留，未降低生产所有权或 ABI要求。

下一步仍是原完整编辑页、选择/尺寸/其他编辑与布局/本地化；多图、完整SDK/CRT/
C++ABI、设备错误恢复、原生Windows/DSM/GDI验证、明确非敏感稿件实扫，以及WIA/
内核/打印其余模式和安装卸载/回滚。当前未启动真实扫描，也未恢复或强制停止暂停VM。
整个驱动目标保持未完成。
'''
 (HERE/'REPORT.md').write_text(text)
if __name__=='__main__':main()
