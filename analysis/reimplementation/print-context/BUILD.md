# 复现

在项目根目录使用现有`.venv`（pefile/unicorn）执行。输出目录必须不存在；使用新的编号保存重跑结果。

```sh
.venv/bin/python analysis/reimplementation/print-context/reference.py --output analysis/reimplementation/print-context/original-03
.venv/bin/python analysis/reimplementation/print-context/validate.py --fixture analysis/reimplementation/print-context/original-02/cases.bin --output analysis/reimplementation/print-context/host-02
.venv/bin/python tools/validate_print_context_pi.py --fixture analysis/reimplementation/print-context/original-02/cases.bin --output analysis/reimplementation/print-context/pi-02
.venv/bin/python analysis/reimplementation/print-context/build_coff.py --output analysis/reimplementation/print-context/coff-02
.venv/bin/python analysis/reimplementation/print-context/package.py --output analysis/reimplementation/print-context/delivery-02
.venv/bin/python analysis/reimplementation/print-context/audit.py --preflight
```

Pi工具使用既有已授权账号和严格SSH主机校验，在新临时目录运行源代码测试，不更改现有服务。审计封存须先提交实现，使用`audit.py --seal`，此后使用不带参数的审计确认哈希。未来源码变化写入新阶段；不要改写已封存证据。
