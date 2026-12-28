# 14 电子 CAD、PCB 与机电一体化
先查尺寸与精度.md、制造联查.md。核对[GB/T 4588-2025 单、双面刚性印制板分规范](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=339E3A8037312FBF0CF65D64E6BFC230)与[GB/T 4677-2002 印制板测试方法](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=04E8099F6574BE838957CF552EECDBD2)。多层、柔性、绝缘、安规、EMC 及产品要求另查。不得把钻孔间距当作电气间隙或爬电距离。
- E01–E04 核实原理图网络、器件极性、封装与 BOM、线宽间距及板厂能力。pcb 读 KiCad 导出 JSON，要求 source 对应 erc_source/drc_source 且 kicad_version 非空，ERC sheets[].violations、DRC violations/unconnected_items/schematic_parity 清零。不同格式先人工核实转换，核查被排除规则和报告生成版本。组件 ref 唯一，footprint 与 bom 一致，side 为 F/B，xy 为中心点。另查封装外廓、焊盘和铜箔。
- E05–E07 按层签收 Gerber、钻孔、坐标、装配方向、版本和制造说明。gerber 按工层名给出文件，程序只筛查毫米制格式头、尾及摘要，须另核缺层、钻孔、图形和镜像。板框 file 限单个闭合 LWPOLYLINE 加 CIRCLE 安装孔，mounts 为机壳同坐标 [x,y,孔径] 列表，edge 是最小孔边距。长槽、异形、拼板另核。
- E08–E10 对照支柱、板厚、螺钉、接插件插拔、线束弯曲、装配顺序和爆炸图，另行核实电气、热与制造签审。示例仅合成，未运行真实 EDA 项目。
