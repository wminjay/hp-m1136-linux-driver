# 参数核心重建

```sh
.venv/bin/python analysis/reimplementation/print-parameters/original.py --output /tmp/m1136-parameters-original-new
.venv/bin/python analysis/reimplementation/print-parameters/validate.py --output /tmp/m1136-parameters-host-new
python3 tools/validate_print_parameters_pi.py --output /tmp/m1136-parameters-pi-new --fixture analysis/reimplementation/print-parameters/original-04/cases.bin
.venv/bin/python analysis/reimplementation/print-parameters/package.py --output /tmp/m1136-parameters-delivery-new
```

生成原观察需要本地已有的SD32/GC32和Python pefile/unicorn。其导入API使用明确的合成配置/MulDiv替身。主机和Pi客户端只需自己的源码与已审阅的合成夹具；主机检测版使用 `/usr/bin/cc`，正式结果为host-04及pi-01。所有输出目录必须新建，避免覆盖失败/旧证据。

源码包README包含普通C11/GCC/Clang命令，可从包内直接构建。测试链接原样的生产DDI及文档核心，默认服务解析器为NULL替身，只调用参数解析函数，不创建设备。此包没有Windows工具链、原厂DLL、SDK、虚拟机或设备配置。

`audit.py --preflight`检查2163份基线源码、331份前阶段证据、原观察重现、主机/Pi源码摘要和隔离包。提交后 `--seal` 建立本地源码/证据固定清单，无参数复核。该审计不会关闭整个驱动目标。
