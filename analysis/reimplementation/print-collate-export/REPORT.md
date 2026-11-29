# PGM 多页逐份整理导出

基线为 `26c3e7f`。离线命令行增加 `--collate`，接受按页序提供的 P5/255 输入。配合 `--copies 2` 时，先编码一套页面，再在一个 PJL/ZJS 作业内复用压缩记录。三页两份输出为 1、2、3、1、2、3，每页设备份数为 1。默认 `--copies` 继续使用逐页设备份数。

```sh
python3 -m driver_reimplementation.print_export one.pgm two.pgm three.pgm \
  --output-dir collated-bundle --width 4800 --height 6827 \
  --resolution-x 600 --resolution-y 600 --paper 9 --source 7 --media 0 \
  --toner-save 0 --codec two-line-tp --stripe-height 128 \
  --method threshold --threshold 128 --copies 2 --collate
```

清单中的 `pages` 仍按输入文件逐页保存，每份原始 PGM 和渲染 PBM 各保存一次。逐份清单增加 `collated_sets` 和 `zjs_page_count`。逐份作业累计画布上限为 128Mi 像素，可处理三个全尺寸 A4 页面。每页上限与默认模式一致。复用页面前检查完整文件字节数及 ZJS 记录数，超预算时导出失败。

实际命令行使用三张合成 PGM 和 4800×6827 的 A4 画布，在恰好 2483 字节的限制内生成了与既有 Pi 作业完全相同的文件。独立 JBIG 解码复核六页布局，SHA-256 为 `be44bb34e385d3ab0efe07640d2a26d388a993e8f6489c9f29d25420bb6fe69d`。已有 Pi 实机作业记录显示设备接收这些字节并报告页数增加六。本轮导出仅写本地文件，纸面顺序和通用队列验收继续开放。[Pi 实机报告](../print-collate-pi/REPORT.md)

主机 126 项相关测试通过，包含旧默认作业、原有公开 JBIG 参考、逐份序列、恰好足够与少一字节的容量、极大份数拒绝以及清单内容。Pi 的独立源码目录运行全部 7 项份数和命令行测试，逐份和默认两份导出的摘要均与主机一致。
