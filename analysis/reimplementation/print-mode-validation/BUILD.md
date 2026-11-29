# 重建GC模式规则

```sh
.venv/bin/python analysis/reimplementation/print-mode-validation/reference.py --output /tmp/m1136-mode-original-new
.venv/bin/python analysis/reimplementation/print-mode-validation/validate.py --output /tmp/m1136-mode-host-new
python3 tools/validate_print_mode_pi.py --output /tmp/m1136-mode-pi-new --fixture analysis/reimplementation/print-mode-validation/original-01/cases.bin
.venv/bin/python analysis/reimplementation/print-mode-validation/package.py --output /tmp/m1136-mode-delivery-new
```

原观察需要已固定的SD32/GC32、pefile/unicorn及前两阶段的reference/API服务类；脚本只在模拟内存执行原函数，不操作Windows机器或设备。正式960份夹具和JSON已审阅纳入Git，主机/Pi/源码包不需要原厂库或SDK。主机使用系统 `/usr/bin/cc`，正式目录为host-01/pi-01，所有输出目录必须新建。

源码包README提供普通C11命令，测试链接新模式核心、原样SD叶函数及原样ZIMF标签读取。coff-01保存最终x86/x64交叉编译命令和摘要；它不是Windows运行结果，也没有原名导出适配。

`audit.py --preflight`核对2187份基线源码、142份旧证据、原输出重现、主机/Pi和隔离源码包。提交后 `--seal`建立本地固定清单，无参数复核；不会关闭完整驱动目标。
