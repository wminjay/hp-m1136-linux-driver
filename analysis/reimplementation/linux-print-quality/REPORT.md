# 独立 CUPS 的省墨和边缘增强

基线为 `710e8c3`。PPD 0.4 增加 `EconoMode` 省墨和 `RET` 边缘增强。两项分别读取 CUPS Raster v3 的私有整数 9 和 10，过滤器逐页接受 0 或 1。0 对应原有默认值，省墨关闭、RET 开启，因此旧 PPD 或零填充的 Raster 页头仍产生原来的作业。过滤器把省墨写入 ZJS 条目 23。开启 RET 时附加 ZJS 条目 22 和数值 1，关闭时省略该条目。USB 后端按页核对两种合法形式以及字段唯一性。分辨率和 JBIG 像素保持原来的规格。[原省墨属性](../print-zimf-job/MODE.md) · [原 RET 属性](../print-ret/REPORT.md)

独立队列启动时会将完全匹配旧模板摘要的 PPD 0.2 和 0.3 原子替换为现行模板。自定义或符号链接 PPD 一直使用原配置。在临时目录执行队列准备脚本，核对了全新队列、两个旧版模板、自定义 PPD、符号链接和重复启动。隔离替身提供账户权限、GNU 移动参数和网络配置。[队列准备脚本](../../../tools/m1136_cups_prepare.sh)

macOS 原生 CUPS 分别将四种开关组合由同一页 PDF 转成 Raster。原生过滤器输出经独立 JBIG-KIT 逐像素核对。新默认输出与基线 PPD、基线过滤器逐字节相同，旧 Raster 输入也得到相同结果。关闭 RET 仅缩短该页 12 字节。四页混合作业保留逐页选择，两页各两份逐份整理保留原来的顺序和选择。后页出现非法 Raster 值时整个作业无输出，后端拒绝非法、缺失和重复的选项条目。11 个介质选项的离线回归和其余 91 项相关测试均通过。[合成验收](validate.py)

Pi 原生 CUPS 到实体 USB 的组合及打印机的省墨、边缘增强效果仍待验收。本轮未访问 Pi 或打印机，用纸 0 张。

## Pi ARMv6 的 lab47 构建与离线作业

Pi 原生构建 lab47 后，从安装包解出的滤镜与 PPD 经系统 CUPS 和同机独立编译的 JBIG-KIT 核验。默认作业与 lab45 逐字节一致。四种省墨和 RET 组合、逐页设置、逐份整理、坏页全作业拒绝及逐像素解码均通过。USB 计数在试验前后均为 86，候选包留在私有目录。实体纸面效果仍待验证。

- 安装包 SHA-256 为 `d3e4bc53ce5c2730761180ec439c1ac89b7aaa5c6a09f5f1246b42083c0b66f2`。[ARM 安装候选](../../../toolchain/windows-driver-lab/pi-linux-printquality47.cDOhUx/m1136-independent_0.1.0~lab47_armhf.deb)
- 对应源码 SHA-256 为 `35b00b14205d86b217acb09d4829e96570138980356c2d7204d423e9ff4dda21`。[对应源码](../../../toolchain/windows-driver-lab/pi-linux-printquality47.cDOhUx/m1136-independent_0.1.0~lab47_source.tar.gz) · [构建回执](../../../toolchain/windows-driver-lab/pi-linux-printquality47.cDOhUx/pi-build.txt) · [离线验收](../../../toolchain/windows-driver-lab/pi-linux-printquality47.cDOhUx/pi-print-quality.txt)

## lab56 包内选项复核

在 Pi 上使用 lab56 包内的 PPD 和 `rastertom1136`，以同一份已出纸的 A4 PDF 演练四种省墨和 RET 组合。CUPS 整数 9 和 10 对应每种选择，ZJS 条目 23 写入省墨值，RET 关闭时省略条目 22 且作业缩短 12 字节。四份 Raster 像素与已归档光栅完全一致，四份 ZJS 的 JBIG 数据也与已出纸样张一致。省墨关闭且 RET 开启的默认打印流与实机发送记录逐字节相同。测试只写隔离文件，USB 缓存计数为 86。省墨和 RET 的实体纸面效果仍待量测。[四组合回执](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-lab56-a4-quality.txt) · [实体默认样张](../print-cups-single-sheet/GEOMETRY.md)

## 标准 IPP 打印质量

PPD 0.7 向 IPP 客户端提供 Draft 和 Normal，默认 Normal。省墨默认跟随打印质量，Draft 启用省墨，Normal 关闭省墨。PPD 在打印质量之后应用省墨开关，因此显式选择 On 或 Off 时会覆盖打印质量的省墨设置。RET 单独控制，两个质量档均以 600 dpi 渲染。队列准备脚本将未修改的 0.6 模板更新到 0.7，并保留自定义 PPD。[PPD](../../../driver_reimplementation/native/m1136-cups.ppd) · [队列准备脚本](../../../tools/m1136_cups_prepare.sh)

在禁用网络的 ARM64 Bookworm 容器中，用 CUPS 2.4.2-3+deb12u10、cups-filters 1.28.17-3+deb12u2 和 Ghostscript 10.0.0~dfsg-11+deb12u9 运行 22 项 Unix 套接字 IPP 打印作业。PDF、PNG、PWG Raster、Apple Raster 的默认 ZJS 均与 0.6 逐字节一致，Draft 均与 0.6 显式省墨逐字节一致。逐页以 JBIG-KIT 核对像素，同时覆盖显式 Normal、省墨的 On 和 Off、关闭 RET，以及带 Apple 打印票据和显式黑白属性的 Draft。另验证模板升级及保留自定义设置。未连接实体打印机。[隔离重放](../linux-print-layout/replay.sh) · [IPP 检验](../linux-print-layout/verify_quality.py)

```sh
sh analysis/reimplementation/linux-print-layout/replay.sh --print-quality
```

## lab57 在 Pi ARMv6 的安装包验证

从校验过的对应源码原生构建 `0.1.0~lab57`。候选包 SHA-256 为 `0277e79943f9d45d2c7fa1512fee1eed523d38d1d5d5222f7c9736a14ca581ae`，已从 Pi 回读并重新校验。隔离 CUPS 用包内滤镜和 PPD 0.7 运行 10 项 PDF 作业。队列公布 Draft 和 Normal，默认 Normal。默认与显式 Normal 都和旧模板逐字节一致。通过 IPP 选择 Draft 与旧手动省墨作业逐字节一致，另核对了显式省墨开关、Apple 打印票据和 RET。所有独立 JBIG 解码结果均为同一 600 dpi 位图。

两个测试队列均使用私有 Unix 套接字和唯一文件捕获后端。USB 缓存计数始终为 15657。已安装的 lab33／lineart5 和原 CUPS 可用，`HP_M1136` 空闲并接收作业。草稿和 RET 的实体纸面效果继续验收。[Pi 构建与十项回放](../../../toolchain/windows-driver-lab/pi-lab57-draft.PmravA/pi-build-and-quality.txt) · [ARM 安装包](../../../toolchain/windows-driver-lab/pi-lab57-draft.PmravA/m1136-independent_0.1.0~lab57_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/pi-lab57-draft.PmravA/m1136-independent_0.1.0~lab57_source.tar.gz)
