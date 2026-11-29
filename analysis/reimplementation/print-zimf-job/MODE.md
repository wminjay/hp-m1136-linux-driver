# Windows 页面模式到 M1136 ZJS 参数

基线提交 `0cfb65e`。新增 `pz_build_m1136_job`，从生产 SD 序列化器的每页结束包读取 W DEVMODE。调用方只需传入完整 ZIMF 与输出缓冲区，页面数从实际记录得到并与索引头核对。跨页 Reset 后以该页 DEVMODE 为准。多页作业要求设备份数一致，逐页份数变化和多份逐份整理会拒绝，避免以全作业的单一份数字段误表请求。

HPM1130SD.SDD 的 18 个纸型均以名称和尺寸对应到 HPLIP M1136 PPD 的 `cupsInteger0`。Letter 从 Windows 1 转为 ZJS 2，Legal 5 转为 3，A4 保持 9。双日本明信片 82 依据 SDD 和 PPD 都给出的约 148×200 mm 对应 72。Windows 自动和手动进纸分别对应 PPD 的 MediaPosition 7 和 2，Windows 普通纸对应 cupsMediaType 0。三个参考文件的 SHA256：

| 文件 | SHA256 |
| --- | --- |
| HPM1130SD.SDD | `bd9dd373d1fcf887a9c0aed5005c5c17b03da94a2476ece114101c6298a0f913` |
| hp-laserjet_professional_m1136_mfp.ppd | `30ebe9d9e2d9edc4e7b4af229be81613982065da1d85e3edf02004acef0ab3cb` |
| HPM1210SD.DLL x86 | `54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa` |

从原 SD x86 的 `0x10007722–0x10007775` 可核对省墨的来源。代码以私有块 +0x180 建立选项对象，首虚表入口 `0x10001ab0` 读取对象 +4 的数据指针，测试首字节 bit 3 后向属性表写 `tonersave=1`。原指令 `0x100079d3–0x10007a0d` 在私有 +0x40 等于 1 时写垂直 DPI 400。实际 SDD 默认模式触发该分支，现按原指令输出 X=600、Y=400。ZJS 编码仍采用现有位图行和对齐策略，纸面尺寸待实测。

`mode_reference.py` 执行原 SD 的页面定制函数。它在 12 个私有选项组合中截获实际属性写入，核对省墨、RET、Y 分辨率和调用者栈及非易失寄存器。模式上下文、属性表以及空光栅属性为合成服务。原 RET 属性的出现取决于 bit 2，当前 ZJS 编码继续使用 HPLIP 的固定 RET 值，完整原输出仍待对照。

当前编码采用纵向、单面、普通纸、600 dpi 输入模式和 128 行双行 TP。纸盒、纸型、省墨与份数来自受支持的模式字段。校验公共及私有长度、签名标识、私有区边界和每页模式标签结构。SD 文档写入的是去掉计算扩展的私有前缀，作业入口据此读取字段。原 SD 对齐策略、其它介质、双面、缩放、分栏、特殊渲染分支及打印处理器接线仍需验证。纸型及进纸编号来自公开设备路径，尚无覆盖全部编号的原 Windows 输出或纸面结果。

本机 O2 和 ASan/UBSan 验证两个跨 Reset 的模式派生页面，作业和直接编码的 2659 字节一致，核对 18 个纸型、Y 分辨率覆盖及 9 项模式拒绝。既有显式参数的两页输出仍匹配 2675 字节，并复测 18 项分配故障和 10 项拒绝。实际 SDD 生成 W 模式后，经 SU 包装和 PDEV 解析，生产序列化器输出的一张合成光栅生成预期的 A4 作业。已有模式和现场生成默认模式两条入口均通过，同时保留 624 项原几何和六个配置列表、三组默认值的对照。

Pi 普通用户环境中的 ARMv6 ELF32 O0、O2 两版通过同一合成测试。Windows x86/x64 DLL 已交叉链接，PE 均含两个预期导出，导入表为空。实际 Windows 调用仍待验证。

用上一阶段报告的本机命令复建合成转换测试。验证实际 SDD 时，加 `-DTEST_ZIMF_JOB` 并额外链接 `print_zimf.c`、`print_job.c` 和 `print_zimf_job.c`。Windows 链接在原转换导出之外增加 `/export:pz_build_m1136_job`。原指令对照在项目根运行 `.venv/bin/python analysis/reimplementation/print-zimf-job/mode_reference.py`。[SDD 配置构建命令](../print-sdd/PROFILE.md)
