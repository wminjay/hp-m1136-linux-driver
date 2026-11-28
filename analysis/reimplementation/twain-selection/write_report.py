from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(name):return json.loads((HERE/name).read_bytes())
def main():
 delivery=read('source-rebuild-result.json');pi=read('pi-native/result.json');pe=read('PE-settings-results.json')
 report=f'''# 扫描预览选区与物理尺寸增量

当前独立设置窗口已经接入选区边框、八个缩放手柄、保持物理宽高的平移、取消恢复、完整图像复位以及左/上/宽/高四个英寸输入框。最终扫描读取已提交区域。**整个驱动未完成**：这里覆盖未旋转、未镜像、自由比例的路径，仍需完整编辑页、固定比例、旋转镜像、输出尺寸/缩放、多图、原生 Windows/实际扫描、完整 SDK/WIA/内核/打印及安装卸载回滚验收。

## 实现与原版依据

- 新增纯 C `twain_selection`，没有分配、OS 调用或保留状态。原版 `CPictWnd::CalculateSelectionRect`、`UpdateSelection`、`CImgSelTracker::AdjustRect` 与 mapper 的受限指令对照见 [original-results.json](original-results.json)。2,544 组包括 1,024 换算、160 物理到像素、160 像素到物理、1,080 手柄调整和120 平移。
- 保留实际图像尺寸/X DPI、两轴采用 X DPI、一像素边框、正数半入/负数截断和移动时保留原物理宽高。独立前端把物理范围限制在8500×11690 mils。原水平像素坐标以0为原点；居中显示先归一化再加独立窗口偏移。超床、旋转/镜像和比例约束未声称等价。
- 原版按钮与 tracker 的静态依据见 [original-tracker-input-instructions.txt](original-tracker-input-instructions.txt)：内部8像素手柄、现有框的缩放/移动、框外点击复位。MFC 真实消息循环和鼠标行为仍需 Windows 验收。
- 修正扫描请求端点从四舍五入为逐端点正整数除十截断。直接执行原 `1001fed6..1001ff12` 的11,691组结果见 [original-hardware-results.json](original-hardware-results.json)。这是有限算术片段，没有调用扫描设备。
- 尺寸控件接受最多三位小数英寸，拒绝无效、截断和越床输入；只在空闲状态原子提交。鼠标回调通过带会话/代次的应用线程消息提交，预览/最终扫描与 Cancel 可覆盖待提交选区。Escape、取消模式、失去焦点/捕获/左键及窗口尺寸改变恢复手势开始前区域。
- 窗口持有模块引用直到子窗口解除 subclass、鼠标捕获结束以及图像/父窗口清理得到确认。失败或未知所有权继续保留引用。真实 OS 行为仍待验收。

## 验证结果

| 检查 | 结果 |
|---|---|
| 本机 C/完整绑定回归 | O2、ASan/UBSan 均通过；每构建501场景，其中47个设置场景，新增21个选区场景 |
| 纯几何与输入/输出 | 每构建8组单元检查并重放2,544组原输出；扫描设置检查覆盖全部床面 top mils 和非整十端点 |
| 当前 x86/x64 几何 PE | 每架构2,544组，合计5,408次指令调用；输出与原29,696字节向量一致 |
| 当前 x86/x64 设置 PE | {pe['calls']}次调用、8次绘制、72次常规六参数鼠标回调和8次子窗口销毁回调；32次 Source 重入被拒绝 |
| 当前进度 PE 回归 |112次调用、4次 worker、28次窗口回调、10次重入拒绝 |
| 原完整传输回归 |204命令/408帧，3,235,060字节与前阶段相同；204幅图独立解码 |
| 当前构建 |18个 PE；4个 DS 更新，14个既有算法/客户端产物不变；x86 无 SSE 操作数 |
| 源码独立重建 |140文件、75项隔离方法通过，18个 PE 逐字节相同 |
| Pi ARMv6 |675条命令等待结果0且 stderr 空；8个 ELF；几何 O0/O2 各2,544组与本机一致，501绑定场景及原27设置/39真实 pthread 场景通过 |

PE 测试执行当前自己编译的 CPU 指令，OS、SDK 位图/MFC 访问及采集/释放由明确替身提供，**不是原生 Windows、GDI 或真实 USB 验收**。GUI 流程使用合成34×26视口/32×21图像；真实桌面尺寸/DPI、极薄预览及失效视口仍需后续检查。纯几何的原始指令比较使用已取得的 `M1130.ds`，SHA-256 `da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253`，没有把原二进制打进源码包。

Pi 目录：`{pi['directory']}`。本阶段使用 uid1000 的独立构建目录；未执行真实 USB/扫描、服务调整、文档读取或 VM 改动。4个合成预览 DIB 与本机逐字节一致。完整终态收据见 [pi-native/result.json](pi-native/result.json) 和 `ssh-result.json`。

## 交付与后续

[源码包](delivery/m1136-twain-selection-source.zip) {delivery['archive']['bytes']}字节，SHA-256 `{delivery['archive']['sha256']}`。构建说明见 [BUILD.md](BUILD.md)，复建结果见 [source-rebuild-result.json](source-rebuild-result.json)，各证据统一核验见 [final-check.json](final-check.json)。此前587个输入及2,535份证据按原哈希核对；本次12个已声明文件修改、6个新增源码/参考数据输入。当前输入593份。

真实扫描仍等待非敏感扫描床内容确认；Windows VM 的既有操作限制继续保留。本阶段只完成选区增量，完整驱动目标保持开放。
'''
 (HERE/'REPORT.md').write_text(report);print('wrote selection report')
if __name__=='__main__':main()
