# 复现

从项目根目录运行。输出目录必须不存在；使用新编号保留每次结果。原入口执行需要本地已取得的SU/GC/SD DLL和`.venv`内pefile/unicorn；其余验证只使用独立源码和合成参考数据。

```sh
.venv/bin/python analysis/reimplementation/print-mode-packaging/reference.py --output analysis/reimplementation/print-mode-packaging/original-04
.venv/bin/python analysis/reimplementation/print-mode-packaging/validate.py --output analysis/reimplementation/print-mode-packaging/host-02
.venv/bin/python tools/validate_print_packaging_pi.py --fixture analysis/reimplementation/print-mode-packaging/original-03/cases.bin --output analysis/reimplementation/print-mode-packaging/pi-02
.venv/bin/python analysis/reimplementation/print-mode-packaging/build_coff.py --output analysis/reimplementation/print-mode-packaging/coff-02
.venv/bin/python analysis/reimplementation/print-mode-packaging/package.py --output analysis/reimplementation/print-mode-packaging/delivery-02
.venv/bin/python analysis/reimplementation/print-mode-packaging/audit.py --preflight
```

本机验证和源码包默认取本阶段固定的`original-03/cases.bin`。Pi使用已授权普通账号、严格SSH主机校验和新的临时目录，执行合成C对照，不访问设备或修改服务。COFF仅交叉编译，不是Windows执行。实现提交且工作区干净后执行`audit.py --seal`，后续直接运行审计核对封存；后续源码工作另建阶段，不修改历史证据。
