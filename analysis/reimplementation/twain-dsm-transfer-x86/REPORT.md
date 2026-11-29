# WinPE x86 官方 DSM 图像传输验收

基线为 `1f04290`。按现行源码重建 x86 测试版数据源和应用端客户端，两份产物与此前交叉构建的摘要相同。测试版保留生产 TWAIN 前端、异步和协议代码，USB 对端为合成数据源。官方 DSM 2.5.1 x86、客户端和测试数据源随附许可，验收 ISO 的五份文件读回均与源相同。[构建说明](../windows-real-dsm/BUILD.md) · [原生 x86 环境](../windows-x86-driver-lab/REPORT.md)

在原生 x86 WinPE `10.0.19041.1288` 执行 `E:\go.cmd`。通过官方 DSM 完成发现、打开、回调与图像传输。四种像素格式各通过 NATIVE、FILE 和 MEMORY 三种方式。终态 JSON 和运行回执由控制台目视核对。

| 路径 | 流程 | 合成页 |
| --- | ---: | ---: |
| 界面预览并导出 | 12 | 36 |
| 默认隐藏流队列 | 12 | 12 |
| 旧 worker 回退 | 12 | 12 |
| 采集中取消 | 3 | 0 |

`DSM_EXIT=0`、`RETIRE_EXIT=0`、`EMPTY_DIR_EXIT=0` 均已观察。测试结束后关闭 x86 来宾并恢复原验收光盘。主机另通过 10 项 TWAIN 事件、DIB、内存和文件回归。本次覆盖合成图像收据和三种传输接口。绑定 USBSCAN 的生产数据源已有同架构发现验收，完整 Windows 安装和实际扫描仍待完成。[生产数据源发现测试](../windows-x86-driver-lab/REPORT.md)

| 验收输入 | SHA-256 |
| --- | --- |
| 官方 x86 `TWAINDSM.DLL` | `cee9a6ff8026dde09eda9f892c57cc928d42e4a4d22bb740fe38ee6e91797a28` |
| x86 `m1136_native_pipeline_lab.ds` | `f0a39ee037cb02382301f4105b9122935671ca5c50acc4c485ab53a39bba4dad` |
| x86 `m1136_real_dsm_test.exe` | `7294e6535017ad58edc9e8496ff5055dd8b7e7545c59606695cc983d4178cf78` |
| 验收 ISO | `236300549bd3dd3e0a590bf9bebaf19958030d42ed0ac67ee97bdccc1bbcfa46` |
