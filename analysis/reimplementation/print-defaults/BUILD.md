# 复现

从项目根目录运行，输出目录必须不存在。原入口观察需要现有`.venv`中的pefile/unicorn和本地已取得DLL；源码包/本机/Pi测试仅使用新源码及合成夹具。

```sh
.venv/bin/python analysis/reimplementation/print-defaults/reference.py --output analysis/reimplementation/print-defaults/original-03
.venv/bin/python analysis/reimplementation/print-defaults/validate.py --output analysis/reimplementation/print-defaults/host-02
.venv/bin/python tools/validate_print_defaults_pi.py --fixture analysis/reimplementation/print-defaults/original-02/cases.bin --output analysis/reimplementation/print-defaults/pi-02
.venv/bin/python analysis/reimplementation/print-defaults/build_coff.py --output analysis/reimplementation/print-defaults/coff-02
.venv/bin/python analysis/reimplementation/print-defaults/package.py --output analysis/reimplementation/print-defaults/delivery-02
.venv/bin/python analysis/reimplementation/print-defaults/audit.py --preflight
```

使用新的输出编号保留重跑结果。Pi使用既有授权账号、严格SSH主机校验与独立临时目录，不修改服务。实现提交且工作区干净后执行`audit.py --seal`；之后直接执行审计确认封存哈希。后续源码变化使用新阶段，不改写历史证据。
