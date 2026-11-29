# Windows x86 打印设备 DLL 验收

基线为 `b0bf264`。从通过 InfVerif 的打印候选取出 x86 `m1136_print_device.dll`，并核对同一构建的验收客户端和摘要。两个合成夹具来自此前封存的设备和文档对照，验收 ISO 内五份文件读回与源一致。[打印候选](../print-infverif/REPORT.md) · [既有设备和文档对照](../print-ddi-document/REPORT.md)

在无硬盘的 x86 WinPE 虚拟机执行 `E:\go.cmd`。验收客户端先运行带合成服务的设备与文档模型，再装载包内设备 DLL，取得真实 DDI 表，运行 PDEV、图案位图和 ResetPDEV 实测。下面是控制台目视抄录。[x86 测试环境](../windows-x86-driver-lab/REPORT.md)

```text
Microsoft Windows [Version 10.0.19041.1288]
ARCH=x86
DDI_MODEL oracle=160 scenarios=113 allocations=566 bitmaps=1302 palettes=186 guards=566
DOC_MODEL oracle=10 pages=46 resets=3 io_failures=34 allocation_failures=6 invalid_states=21 guards=459
HATCH_READBACK unavailable winerr=0
DDI_NATIVE pdev=80 hatch_bitmaps=480 hatch_readbacks=0 retired_handle_checks=560 reset_pairs=1 registered_HDEV=0
DDI_EXIT=0
```

此轮对照验证当前生产图形 DLL 的 x86 装载、设备能力和 GDI 资源生命周期。图案像素仍只有模型证据，WinPE 的像素读回不可用。主表面关联、真实 Spooler 作业、签名安装和纸面仍待验证。测试完成后正常关闭来宾并恢复原 TWAIN 测试光盘。

| 验收输入 | SHA-256 |
| --- | --- |
| 打印设备 DLL | `55b744b7b7b94217a15e514641b8dedcbb29c62d430c66b232490322b63eca2e` |
| DDI 验收客户端 | `9b0c6514f99b4ee78de6c90bc551c723bb880fc3a3fdba0b3539a42c485c2602` |
| 设备夹具 `cases.bin` | `31d76c3047847c5c3a76ccb395983903312d8ac1f332ff605c56805312e9721b` |
| 文档夹具 `doc-cases.bin` | `75e628451fafeb3114369e3806119d370f5070bc04e1413ae5d7ab1fb39a6962` |
| 验收 ISO | `09f6edd7796ab4cd18f26dcb6fc407f963bb698d22748c12896a2905cab77c32` |
