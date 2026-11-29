# Windows 多页作业逐份整理

基线为 `17040c2`。Windows 打印首选项新增 Collate copies。配置 DLL 按 SDD 公布 `DC_COLLATE`，并在应用请求中保留公开 `dmCollate`。较早的队列默认模式即使没有保存该字段，也可在更新配置后选择逐份整理。默认仍为关闭。[Windows 设备能力](https://learn.microsoft.com/windows/win32/api/wingdi/nf-wingdi-devicecapabilitiesw) [DEVMODEW 字段](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/ns-wingdi-devmodew)

同一多份作业内各页的份数和整理状态需一致。关闭逐份整理时，保留 ZJS 每页设备份数。开启时，每页先按设备份数 1 编码。收齐并校验 IMF 文档结束和 EOF 后，按原顺序复用整套已压缩页面，仅写一次作业开头和结尾。复制开始前核对展开后的输出容量，失败保留调用者缓冲区并且处理器不打开端口。保留 32 张逻辑页和既有 16 MiB 输出上限。

## 验证

- 本机 O2 与 ASan/UBSan 的配置、转换和处理器模型通过。新队列和旧模式能启用整理，经属性页、非交互合并及 PDEV 保留选择。
- 原 GC x86 的选择器对照确认，有 `DM_COLLATE` 时 `DC_COLLATE` 返回 1，清除时返回 0。重跑时六个原能力列表的参考文件字节未变。[原选择器对照](../print-device-capabilities/reference.py)
- 处理器模型将 3 张合成页输出为两份，与显式编码的 1、2、3、1、2、3 逐字节一致。测试覆盖恰好足够的容量、少一字节、999 份超出输出预算、混合整理状态及无效模式值，也覆盖既有取消和短写路径。
- 362 项既有离线编码回归通过，三张全尺寸 A4 单份仍输出 1295 字节。624 项纸张几何和两条 SDD 默认模式入口复测通过。
- Pi 上以 GCC O0 和 O2 构建的处理器和队列模型均通过，包括逐份页面顺序及容量拒绝测试。
- 两次 Windows x86/x64 候选目录与清单逐字节一致。候选位于 `toolchain/windows-driver-lab/m1136-print-collate.iidLjB/candidate/driver`。
- 已将该候选与既有服务探测批处理和 InfVerif 一起打包为 `toolchain/windows-driver-lab/print-collate-native.EyjP3l/m1136-spooler-validation.iso`。7-Zip 解包的 10 个文件均与输入逐字节一致，其中驱动子目录也与候选直接比对。ISO SHA-256 为 `1c64ac191eac4ef112d52f74991fd607e38035cf80b53b36479982e02c795100`。

逐份整理在主机端完成，按输出容量限制可展开的份数。完整 Windows 上的应用与 Spooler 协商，以及设备实际打印顺序和份数仍待验收。
