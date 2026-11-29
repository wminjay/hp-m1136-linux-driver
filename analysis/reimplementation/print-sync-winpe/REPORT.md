# Windows x64 打印处理器同步 API 验收

基线为 `e47c2f5`。打印处理器导入的 `SleepConditionVariableSRW` 经 `KERNEL32.dll` 转到 `api-ms-win-core-synch-l1-2-0`。新探针先使用与驱动相同的四个静态同步导入，再直接加载该 API set 并获取同一函数。两次均使用已持有的 SRW 独占锁执行零时限等待，核对 `ERROR_TIMEOUT`，释放锁并调用唤醒入口。[静态依赖核对](../windows-system-imports/REPORT.md) · [探针源码](../../../tools/print_sync_winpe_probe.c)

隔离 WinPE x64 中执行 `D:\go.cmd`，以下为控制台目视抄录。执行后退出控制台并确认换回原 Windows 安装镜像。

```text
Microsoft Windows [Version 10.0.19041.1288]
PASS KERNEL32 synchronization imports and zero-timeout wait
PASS API set l1-2-0 loaded, waited, and released
SYNC_EXIT=0
```

对照启动 WIM 的索引 2 与完整安装 WIM 的索引 1 和 2。`kernel32.dll`、`KernelBase.dll`、`ntdll.dll` 和 `apisetschema.dll` 分别在三个来源中 SHA-256 相同。探针覆盖当前构建的 Windows 同步接口与转发解析。打印处理器 DLL 在 Spooler 中的实际加载、队列 I/O 和多作业并发仍待验收。

ISO 中两个文件已读回并逐字节比对。初次链接缺少匹配的 Z3 动态库，为链接器指定本机已安装的依赖目录后重建成功。

| 测试输入 | SHA-256 |
| --- | --- |
| `sync.exe` | `e70ffc6c1c4d8c92fa4cde2a51a5040d6af40777c1d3ba84d6c9a2a8145db164` |
| `m1136-sync-winpe.iso` | `ca751bb87074fea1f4e8c63a7e9a2858219b36c3e6cfb48c479385c4cdf7ac06` |
