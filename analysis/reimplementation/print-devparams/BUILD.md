# 重建DevParams核心

```sh
.venv/bin/python analysis/reimplementation/print-devparams/reference.py --output /tmp/m1136-devparams-original-new
.venv/bin/python analysis/reimplementation/print-devparams/validate.py --output /tmp/m1136-devparams-host-new
python3 tools/validate_print_devparams_pi.py --output /tmp/m1136-devparams-pi-new --fixture analysis/reimplementation/print-devparams/original-03/cases.bin
.venv/bin/python analysis/reimplementation/print-devparams/package.py --output /tmp/m1136-devparams-delivery-new
```

原观察需要已校验的SD32/GC32、pefile/unicorn，以及前阶段 `print-parameters/original.py` 中的服务夹具类。GC在同一模拟地址空间重新定位，只有所需的几何计算实际进入原模块，其余配置服务明确替代。各输出目录必须新建，不能覆盖旧失败/通过结果。

主机正式结果为host-03，使用系统 `/usr/bin/cc`；Pi正式结果为pi-02。主机/Pi测试只传自己的源码和合成夹具，源码包README提供普通C11构建命令，不需要原厂DLL或SDK。参数和原样生产PDEV解析器在同一个客户端链接，默认设备服务为空，不实际创建设备。

`coff-02/validation.json`保存最终x86/x64交叉编译命令及源码摘要。COFF引用共享pp函数；x86还需64位除法运行时。没有DLL/EXE链接或Windows执行，不能将此计为Windows原生通过。

`audit.py --preflight`检查2175份基线源码、114份前阶段证据、656份原观察重现、主机/Pi和隔离包。提交后 `--seal`建立本地固定清单，无参数复核。报告中保留完整驱动的剩余门槛。
