# 分镜格式与动效

根对象含 place、english、sources 和 shots。UTF-8 JSON，示例取一镜。

```json
{
  "cn": "西湖·龙井",
  "en": "LONGJING TEA",
  "file": "plates/11.png",
  "effect": "pour",
  "ink": "light",
  "arc": [0.4, 0.16],
  "visual": "A wide celadon cup of translucent tea with flat green leaves, no stream"
}
```

- file 为相对工程目录的图片路径。请保留在工程内部。crop 可选，格式 [左,上,右,下]，均以原图宽高为单位。上下两格的下格为 [0,0.5,1,1]。底片尽量接近 16:9。程序的 caustics 镜头可保留一个未占用的路径。
- arc 仅用于下表微距效果，表示裁切后图像中物体的 [中心顶部高度,两侧比中心低的高度]。例如中心高 0.34，侧缘高 0.58，则设 [0.34,0.24]。GPU 将轮廓映射到共同的抛物线上，弧顶约为画高 44%，两侧约 68%。用 proof 看相邻轮廓有没有跳动。避免把建筑、人物套进曲面。没有 arc 的广角镜头靠构图本身匹配。
- ink 可取 light 或 dark。可选 dx 为字幕水平偏移画宽的比例，范围 ±0.22。horizon 为从上往下的归一化水线，供 lake、water、skyline 等使用。水面上有桥墩时水线放到桥墩之下。无水时设 1。首尾整条记录相同，推荐 lake 或 flight。其他长镜也可用持续取样的 rain、snow、sunlight、skyline。
- visual 是生成用的具体美术描述。可自行补充各镜的拍摄焦段与色彩。blueprint 和 lights 共享实景图与裁切。为需要复用的图写好第一条提示。每个效果有自己的时序，不能通过改标签把动作移到不匹配的物体上。

## GPU 动作词典

| 微距，需要 arc | 底片与动作 |
|---|---|
| terraces, cap, basket, feathers, lacquer | 茶垄带薄雾，其余为旋转曲面与反光，适合茶饼、竹编、羽毛和漆器。 |
| mineral, stitch, gem, glint | 斜扫矿面、刺绣反光、宝石折光、固定露珠高光。露珠靠近中心偏右。 |
| pollen, dew, blossom, pastry, spice | 颗粒飘动、右侧水滴坠落、花心、糕饼、香料颗粒。blossom 的弧顶较低。 |
| steam, noodles, silk, petals | 热气翻涌、面条升雾、织物起伏、粉色花瓣下落。 |
| pour, honey, milk, surf | 琥珀色茶流打在 (0.67,0.765)，蜂蜜在 (0.68,0.56)，乳白液体漾开，水花漫过弧面。底片不要自带液柱。 |

| 广角或程序镜，无 arc | 底片与动作 |
|---|---|
| lake, flight, water, skyline | 鸟群飞过中央景物、水面，独立飞鸟、波纹或天际线亮灯。lake 的中心为受保护的静物区。 |
| rain, snow, embers, fireflies, sunlight | 斜雨、雪、上升火星、暖色光粒、穿林光线。默认没有水面。 |
| blueprint, lights | 从真实街景提取蓝图线条，依次点亮暖灯。紧邻使用同一底片。 |
| ridge, peak, mist, eaves, shoot | 移动云雾、山头晨光、屋檐粒子、嫩芽闪光。 |
| bridge, moon, lotus, city | 针对桥下水面、月下江面、湖中蜻蜓、交会河流的固定轮廓。普通水景优先 water。 |
| cast, caustics | 前者需要画底约 10% 为水、无船的日出底片，渔夫及撒网由程序绘制。后者整镜为水下焦散。 |
| pagoda, lion, leap | 梧州特制。白塔居中，两眼位于 (0.38,0.62) 和 (0.62,0.62) 的正面醒狮，浅色天空与高桩狮。仅用于匹配这些位置的底片。 |

CPU 保留基本运镜、排版、部分粒子、水纹、蓝图、鸟群、渔网和液柱，曲面、局部遮罩、醒狮关节与二次调色会简化。若必须保留这些动作，使用 --engine gl 验证支持情况。
