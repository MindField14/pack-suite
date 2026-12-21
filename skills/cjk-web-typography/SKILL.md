---
name: cjk-web-typography
description: 中文网页排版与版式规范，结合 Apple HIG 排版规则（optical sizing、字距随字号、行高与字号成反比、Dynamic Type）与 iOS 27 Liquid Glass 的材质/动效语境。用于新建或调整中文网站、后台、组件的字体、字号、行高、字距、断行、标点、间距、分段控件、浮层菜单，或排查「一字一行、切半字、大标题断得难看、图片撑爆布局、字透过去看不清」等问题。凡涉及中文文本的排版都用它，不要套用拉丁语系的字距规则。
---

# 中文网页排版（CJK Web Typography）

## Overview

一套可直接落地的中文网页排版规则。每条都有出处：要么来自 Apple 的排版/界面规范，
要么来自真实踩坑（症状 → 根因 → 修法见最后一节）。**默认立场：拉丁语系的排版直觉
在中文上是错的**，除非本节明确说可以沿用。

## 先判断，再动手

写样式前先答三个问题，答错后面全白做：

1. **这块内容是中文还是拉丁？** 决定字距、断行、斜体、标点四条规则走哪一栏。
2. **它属于内容层还是控件/导航层？** 决定材质（内容实底，控件才用玻璃）。
3. **最窄要支持多宽？** 中文组件的溢出几乎都在 320–375px 暴露，先按 320 设计。

## 1. 字体栈与授权

顺序即优先级，不要改这个次序：

```css
--font-sans: -apple-system, BlinkMacSystemFont, 'SF Pro Text', 'SF Pro SC',
  'Inter Variable', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei UI',
  'Microsoft YaHei', 'Segoe UI Variable Text', 'Segoe UI', Roboto, sans-serif;
```

- **不要把 SF Pro 的 woff2 放进项目**。Apple 字体授权只允许在 Apple 平台使用，
  网页内嵌分发是违规的。Apple 设备通过 `-apple-system` 拿到的就是真 SF Pro。
- 非 Apple 设备的落点用 **Inter Variable**（SIL OFL，可嵌入，latin 子集约 48KB）。
- 中文落点：苹方（Apple）/ 微软雅黑（Windows）。Inter 不含汉字，中文自然回落，
  不会出现中英两套骨架。
- 开 `font-optical-sizing: auto`（SF 与 Inter 都有 opsz 轴）。
- **汉字不做伪斜体**：`font-synthesis: none` 或干脆不给中文加 `italic`。
  强调用字重、颜色或底纹，不用倾斜。

## 2. 字号与行高

用 iOS 的 Dynamic Type 读数，单位一律 `rem`（根 `font-size: 100%`）。
完整表见 `references/type-scale.md`，可直接粘贴的令牌见 `assets/tokens.css`。

- 正文 17px（1.0625rem）/ 行高 1.3–1.6 倍按密度调；中文正文比英文**需要更宽的行高**
  （汉字方块、无词间空隙，行太密会串行）：正文 1.7–1.85，密集 UI 1.5–1.6。
- 行高与字号成反比：大标题 1.1–1.25，正文 1.7，说明文字 1.6。
- **间距跟着字号走**：布局留白用 `rem`/`em`，不要用固定 px，否则用户放大字号就破版。
- 层级由 **size + weight + leading 三者一起**定，不要只靠字号，也不要靠颜色堆层级。

## 3. 字距（tracking）——最容易做错的一条

| 场景 | 规则 |
| --- | --- |
| 中文，任何字号 | `letter-spacing: 0`。**永远不要给汉字加负字距** |
| 拉丁大标题（≥28px） | 可负，`-0.01em ~ -0.02em` |
| 拉丁正文/小字（≤24px） | `0`（Apple 的表在小字号是略正，别照抄负值） |
| 数字 | `font-variant-numeric: tabular-nums`，表格与计时才对齐 |
| 中英混排 | 以中文为准，取 `0` |

- 英文那套「eyebrow 全大写 + 正字距撑开」在中文里不成立（汉字没有大小写）。
  要做小标签就用**字重 + 弱化色**，不要 `text-transform: uppercase` 和负/正字距。
- 中文标题不要 `word-break: break-all`；要断得体面用 `text-wrap: balance` +
  `word-break: keep-all`，否则会出现「燕京理工学 / 院」这种切法。

## 4. 断行与禁则（中文特有）

- **链接、按钮、导航项、表格单元格一律 `white-space: nowrap`**。
  容器挤压时中文会**一个字一行**竖着排，这是最常见的手机端事故。
- 标点避头尾：`line-break: strict`（中文标点不得出现在行首，行末不留孤标点）。
- 数字+单位不要拆开：`2010 年`、`共 8 项` 这类用 `white-space: nowrap` 包住整段。
- 英文长词断行才用 `hyphens: auto`，且必须标 `lang="en"`；中文不需要。
- 段落首行不缩进（网页排版），段间距靠 `margin` 表达。
- 行长：中文正文 **28–36 个汉字/行**最舒服，用 `max-width: 36ch` 左右约束阅读列。

## 5. 图片、图标与文字对齐

- **图片尺寸必须由 CSS 给死**（`height: 38px; width: auto; max-width: none`）。
  只写 `width`/`height` 属性时，若基础样式有 `img { max-width: 100% }`，
  浏览器会按内在宽度反推高度 → 标志/头像撑爆布局。
- 图标与文字同行用 `display:flex; align-items:center`，不要靠 `vertical-align` 猜。
- 自绘 SVG 图标要**算几何**：例如叉号两笔必须关于中心对称
  （两笔中点相同、长度相同），凭手感写坐标一定歪。
- 横向锁定组合的标志不要硬切成正方形；需要方形图标时整张居中留白派生。

## 6. 组件的排版（iOS 27 语境）

- **分段控件 / 标签行**：`grid-auto-flow: column; grid-auto-columns: minmax(min-content, 1fr)`。
  等分但下限锁在文本最小宽 → 任何屏宽都不会切掉半个汉字；真放不下才
  `overflow-x: auto` + `scroll-snap-type: x proximity` + 段 `scroll-snap-align: center`，
  并把选中项滚到中间。**先量字宽再定策略**（浏览器里用
  `canvas.measureText` 量真实宽度，别按字数估）。
- 触摸目标 ≥ 44px（`min-height`，不是 padding 撑出来的错觉尺寸）。
- 选中态是**一个会滑过去的实体**，不是换一块背景色；弹簧用
  `ω₀ = 2π/response`、`k = ω₀²`、`c = 2ζω₀`，默认 `damping 1.0 / response 0.3–0.4`
  （写错映射会得到"8 秒不收敛"的慢滑块）。
- 材质按**最坏内容**定档：浮在密集中文/大深色标题上的菜单与弹层要接近实心
  （白 97% + blur 40px）；页眉这类底下多为空白的才用轻材质。
  玻璃只给控件与导航层，内容面一律实底 + 发丝线；**玻璃不叠玻璃**。
- 表格：表头 `text-transform: none`、中文不设全大写；行内边距 ≥16px；
  窄屏优先隐藏次要列（ID 之类），保住"这一行是谁"和"能点什么"。
- 状态用「点 + 软色片 + 文字」表达，不整块染色。

## 7. 暗色与对比度

- 中文比英文更吃对比度（笔画密）。正文对背景 **≥ 4.5:1**，大标题 ≥ 3:1，
  弱化文字不要低于 4.5:1（"次要"不等于"看不清"）。
- 深色底上不要用纯白文字（`#fff` 在 OLED 上会光晕），用带色相的浅灰白。

## 8. 验收清单（每条都可测）

- [ ] 320 / 375 / 390 / 1440 四档：无横向溢出、无一字一行、无切半字。
- [ ] 浏览器字号放大到 200%：不破版、不重叠（因为间距用 rem）。
- [ ] 正文与背景对比度 ≥ 4.5:1（实测计算值，不是目测）。
- [ ] `prefers-reduced-motion` 下没有位移类动画；
      `prefers-reduced-transparency` 下所有玻璃退成实心。
- [ ] 每个 `<img>` 的尺寸都由 CSS 决定，删掉 width/height 属性也不塌。
- [ ] 中文标题断行体面（无「燕京理工学/院」式切法）。

## 9. 症状 → 根因 → 修法（真实踩过的）

| 症状 | 根因 | 修法 |
| --- | --- | --- |
| 导航文字竖着一字一行 | flex 挤压 + 允许折行 | `white-space: nowrap`，并检查是谁把容器挤窄了（常是图片撑爆） |
| 标志/头像撑爆页眉 | 只写 `height` 属性 + 基础样式 `img{max-width:100%}` | 尺寸写进 CSS，`max-width: none` |
| 分段控件切掉半个词、滑块溢出圆角 | 每段固定 `padding` 让总宽超容器后溢出 | `minmax(min-content, 1fr)` + 必要时横滚吸附；先 `measureText` |
| 菜单里能看见底下的正文 | 材质按"平均内容"定档，太薄 | 浮层提到 97% 白 + 40px 模糊 |
| 大标题断得难看 | 中文开了 `break-all` 或加了负字距 | `keep-all` + `text-wrap: balance` + 字距 0 |
| 选中态"跳"过去不像 Apple | 用 CSS 过渡或弹簧映射写错 | 真弹簧，`ω₀=2π/response`，damping 1.0 |
| 表格数字对不齐 | 比例数字 | `tabular-nums` |
| 叉号歪 | 两笔坐标不关于中心对称 | 解出两笔中点与长度，令其相等 |

## Resources

- `references/type-scale.md` — iOS Dynamic Type 全表（size/leading/weight）与
  rem 换算、中文行长与字距分档表。
- `assets/tokens.css` — 可直接粘贴的令牌层：字体栈、字号、行高、材质三档、
  分段控件与表格的中文安全默认值。
