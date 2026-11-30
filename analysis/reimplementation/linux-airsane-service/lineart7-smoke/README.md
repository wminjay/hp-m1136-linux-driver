# AirSane lineart7 隔离验收

使用已构建的 lineart7 `airsaned`。本夹具对应提交 `c219f3e`，原 AirSane v0.4.16 归档的 SHA-256 为 `0cc662c39978daefa8cfcaa6627054afcb17de166614a0119be4230ad10f1f86`，`exact-document-v0.4.16.patch` 的 SHA-256 为 `f1ec9546626c19594639b8667e02dcd66fc35eb4606990ff0d4e6244834c79b8`。用原构建窗口记录的候选程序摘要作为输入。两份夹具源文件置于同一目录。[严格图像补丁](../exact-document-v0.4.16.patch) · [构建与验收记录](../REPORT.md#平板图像核对后再发送-nextdocument)

在 Linux 上以普通用户运行，需要 Python 3.11 或更高版本、C 编译器及 SANE 开发头文件。将变量设为已构建的程序、其摘要和夹具源目录。

```sh
scratch=$(mktemp -d /var/tmp/m1136-lineart7-smoke.XXXXXX)
python3 -u "$fixture/run.py" "$candidate" "$digest" "$scratch/evidence"
```

只编译夹具 C 文件。候选进程使用独立的 SANE 配置，唯一后端为 `m1136smoke`，仅通过新目录里的 Unix socket 提供 HTTP。关闭 Bonjour、网络热插拔和 Web 界面。脚本仅终止它启动的子进程。候选和原构建树保留。[夹具后端](fixture.c) · [验收器](run.py)

成功要求缺整行、缺部分行、多整行、多部分行和零进展均返回空的 HTTP 503，状态为 `Aborted/0`。RGB 与一位线稿 PNG 核对 CRC、所有可见像素和 Content-Length，状态为 `Completed/1`，重复取图返回 404。模拟延迟要求一个或多个 HTTP 102 后返回完整图像。证据目录保留候选日志、能力 XML 与三份合成 PNG。

## 整幅彩色文档

`full-size.py` 以实际 M1136 SANE 源码编译整幅候选，临时修改其工作进程路径以输入 5100 × 7014 的合成 RGB。它验证 eSCL 的显式 600 dpi 选区到 SANE 工作进程参数，使用 curl 将响应存盘，再用 libpng 分行解码并比对全部源像素的 SHA-256。响应必须有准确的 Content-Length，只有一页可取。本测试另需 curl、pkg-config 和 libpng 开发头文件。输出含完整合成 PNG 和 HTTP 响应头。

```sh
scratch=$(mktemp -d /var/tmp/m1136-full-escl.XXXXXX)
python3 -u "$fixture/full-size.py" "$candidate" "$digest" \
  driver_reimplementation/native/sane_m1136.c "$scratch/evidence"
```
