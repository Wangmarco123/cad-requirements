# 电机及减速器成套检查

接电动机、带传动、减速器或驱动底座时，制图前逐个实例建表。读本页及传动标准、vbelt、assembly_details、fasteners，执行对应专项。禁止拿装配能打开、无干涉或零件数量代替本检查。
1. 按指定厂家型号和安装代号对照选型表与外形图。区分最大包络与实物尺寸，统一轴向、跨脚方向和安装面。查端盖、风罩进风、散热筋、接线盒朝向与引线、吊点、底脚孔与扳手空间。外购件只按约定深度建模。记录轴肩至首排孔、轴伸端、键槽起止，平键独立性按清单。实测带轮槽共面、根数、中心距、张紧行程、键有效接触、轮毂止挡与机架安装面。
2. 每根轴两端及每个轮毂孔两端独立记录。先读局部尺寸，再读未注要求及说明书。分开孔口、轮缘、齿端、腹板、键槽口、轴肩圆角与退刀槽。测剖面两边退距和角度，验证圆角避让、端面压紧。不得统一套用某件倒角。
3. 挡油环按明细序号、各处轴向剖面分别核唇边朝向、外径、厚度、内孔、回油间隙及接触端面。隔套另列。窥视孔盖核啮合区可视性、凸台、开口、外廓、孔距、厚度、转角、垫片压紧带、通气器接口及螺钉。
4. 对每个地脚孔、沉孔、工具让位槽和盲孔检查最终布尔实体，沿孔轴及最薄处剖切，量到内腔最小剩余壁厚，检查内外连通。螺栓与实体不碰也可能穿腔。通孔、锪平、锥沉孔、柱沉孔、六角头沉孔按配套头型和原图分别选择，不自动加沉头。
5. 按产品标准版本和规格表逐件查头高、对边、顶面倒角、支承面、端部、螺距与螺纹长度、螺母厚度和两口、垫圈系列、露扣与有效旋合。双头螺柱不得套螺栓标准。原图错号、旧版与正文冲突单列，不能静默换型。二维按表示法，要求真实牙时另测三维牙形。
6. scripts/motor_drive.py 输入 UTF-8 JSON，expected 为从独立资料建立的类别→实例号→字段值，actual 为同结构的同版实测。字段可加，长度 mm，数值默认精确，可用 [下限,上限] 表示允许范围。每件来源和证据填可定位的图号、视图、文件或测量记录。无该类时 excluded 按类别写依据。实测缺项或多件即拦截。脚本仅对账，实际覆盖范围、标准表值、原软件剖视和同版证据需人工复核。修后重开原生装配，同步爆炸图、标注、截图和预览。

## 国家标准目录
2026-12-24 核对国家标准全文公开系统目录。设计按项目日期与产品范围复查条文，目录不替代尺寸表。定额、安装、尺寸、键、二维表示、孔型、倒角、带传动及标准件分别选用。
- [GB/T 4772.1-2025 旋转电机尺寸和输出功率等级 第1部分:机座号56～400和凸缘号55～1080](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=F73B9C003AF65924C8F2F37F58CC42A5)
- [GB/T 997-2022 旋转电机结构型式、安装型式及接线盒位置的分类（IM代码）](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=9F6D1F4CDE85B8D6EE045E5C30B6F212)
- [GB/T 755-2025 旋转电机 定额与性能](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=1F2ED3D9FB8DA52B3A5B2E5D5A0C1076)
- [GB/T 1096-2003 普通型 平键](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=AF989792A444C725A4F3FFB90F183772)
- [GB/T 1095-2003 平键 键槽的剖面尺寸](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=1F90F0327081018E769B4DC30FE7E7AA)
- [GB/T 4459.1-1995 机械制图 螺纹及螺纹紧固件表示法](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=026B5C6659F37FBE052E85E8C4C9D83E&refer=outter)
- [GB/T 4459.2-2003 机械制图 齿轮表示法](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=DB37A333DC65C632DE6538C6DAD74E44)
- [GB/T 152.4-1988 紧固件 六角头螺栓和六角螺母用沉孔](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=FBF7F6F2E5FBD9E3BC181D6A730EBEA0)
- [GB/T 152.2-2014 紧固件 沉头螺钉用沉孔](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=BDD6BF5044871D29A0081E5D634C6767)
- [GB/T 152.3-1988 紧固件 圆柱头用沉孔](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=9959F71ECC47D1E24E0FF3B19CF53CE8)
- [GB/T 6403.4-2008 零件倒圆与倒角](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=997B7465B0D3FB9FA5365C1E86BFC521&refer=outter)
- [GB/T 13575.1-2022 普通和窄V带传动 第1部分：基准宽度制](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=2B71982E20F5956F0EA8795C83C41ED6)
- [GB/T 10412-2025 带传动 普通和窄V带轮（基准宽度制）](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=A852A36643D78CBAED88071815C5381A)
- [GB/T 5783-2025 紧固件 六角头螺栓 全螺纹](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=01F5A0044F83A172F91B138098BEEBA0)
- [GB/T 5782-2025 紧固件 六角头螺栓](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=5606A1174F2C9E19408EB30FB323B25E)
- [GB/T 6170-2015 1型六角螺母](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=BDDE5AF77AC2FBC2D194289F10C69A4B)
- [GB/T 5277-1985 紧固件 螺栓和螺钉通孔](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=7C6B6039F8E5FB5FD8F318E06BAFB0B5)
- [GB/T 97.1-2002 平垫圈 A级](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=199E0585386FDF8B9CACF6225BA5F924&refer=outter)
- [GB/T 193-2003 普通螺纹 直径与螺距系列](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=2C17754B6D36AC9F46877E92221A3166)
- [GB/T 196-2025 普通螺纹 基本尺寸](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=7923264EF5B418EA786AAEACA4835708)
- [GB/T 197-2018 普通螺纹 公差](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=4B9C1010476FF8385A59AD3076EC3A68)
