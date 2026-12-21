---
name: slidep-pptx-render-verify
description: 用 slidep 生成/迭代 PPTX 后，绕过 LibreOffice「源文件无法加载」并把整份作品渲染成图片做视觉复检。当需要 slidep 出稿后验证排版、逐页截图核对、或排查 lint 全绿但实际版式错乱（元素互相遮挡、文字溢出卡片）时使用。也涵盖 slidep CLI 的正确子命令与参数形式。
agent_created: true
---

# slidep PPTX 渲染验证工作流

slidep 生成 PPTX 之后，**lint 通过 ≠ 版式正确**。本 skill 解决两件事：
(A) 让 LibreOffice 能转换 slidep 产出的 PPTX；
(B) 把整份作品渲染成图片做逐页视觉复检。

---

## 1. slidep CLI 速查（实测，与官方文档有出入）

CLI 路径（bash 里先加 PATH）：
```bash
export PATH="$PATH:/c/Users/<user>/.workbuddy/binaries/node/versions/22.22.2-3"
```

| 子命令 | 正确形式 | 说明 |
|---|---|---|
| `lint` | `slidep lint <目标.pptx> --dsl-file <页面.slide>` | **没有 `--project` 参数**；第一个位置参数是 pptx（仅作输出上下文） |
| `upsert-dsl` | `slidep upsert-dsl <pptx> --page-index N --dsl-file <页面.slide>` | `--page-index` 0-based **替换**该页；**不带则追加到末尾** |
| `create` | `slidep create <pptx>` | 新建空 deck |

**没有 `export` 子命令。** 不要尝试 `slidep export`。

**必须在项目目录内执行**：`cd 项目目录 && slidep ...`，否则相对路径解析失败。
**路径不要用 `/tmp`**：Windows 下 Node 会解析成 `E:\tmp`，用绝对路径。

`lint` 输出 `{"ok":true,...,"diagnostics":[]}` 表示通过。

---

## 2. 让 LibreOffice 能转换（核心坑）

**症状**：`soffice --convert-to pdf` 对 slidep 生成的 PPTX 一律报
`source file could not be loaded`，但对其他来源的 pptx 正常。

**根因**：slidep 在根组形状上输出
`<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/>`，
`chExt` 为 0 会让 LibreOffice 判定文件损坏。

**解法**：把 chExt 改写成幻灯片实际尺寸 `12192000 × 6858000` EMU。

**铁律**：只对**渲染副本**执行，**绝不改工作稿**。工作稿保持 slidep 原样。

脚本见 `scripts/fix_chext.py`，用法：
```bash
python scripts/fix_chext.py style_preview/render_src.pptx
# 输出: patched 16 slide(s): ...
```
**soffice 不在 PATH**，真实路径 `/c/Program Files/LibreOffice/program/soffice.exe`。

**Git Bash 路径坑**：调用 Python 脚本时不要用 `/c/Users/...` 形式——Python 会把它
解析成 `E:\c\Users\...` 报 `No such file or directory`。用 `C:/Users/...` 形式。

---

## 3. 完整渲染流程

**推荐：直接用封装好的一键脚本** `scripts/render_pptx.py`（自动完成下面全部四步）：
```bash
cd "<项目目录>"
python "C:/Users/<用户名>/.workbuddy/skills/slidep-pptx-render-verify/scripts/render_pptx.py" \
  作品.pptx -o "<项目目录>/style_preview"
```

输出：
```
[1/4] chExt patched on 16 slide(s)
[2/4] converting with C:\Program Files\LibreOffice\program\soffice.exe
[3/4] rendered 16 page(s) -> ...\style_preview\png
[4/4] contact sheet -> ...\style_preview\contact_all.png
```

也可手动分步执行（原理相同，便于排查）：

```bash
cd "<项目目录>"
mkdir -p style_preview
cp 作品.pptx style_preview/render_src.pptx
python scripts/fix_chext.py style_preview/render_src.pptx

cd style_preview
"/c/Program Files/LibreOffice/program/soffice.exe" \
  --headless --norestore --convert-to pdf --outdir out render_src.pptx

python -c "
import pymupdf, os
os.makedirs('png', exist_ok=True)
d = pymupdf.open('out/render_src.pdf')
print('pages =', d.page_count)
for i, p in enumerate(d):
    p.get_pixmap(dpi=110).save(f'png/{i+1:02d}.png')
"
```

用 `pymupdf`（新）而非 `fitz`（已弃用）。dpi 110 足够看清排版细节。

---

## 4. 视觉复检：先 contact sheet，再逐页

**第一步**——拼 4×N 联系表，一眼扫全局一致性（配色、骨架、密度）：
```bash
python -c "
from PIL import Image; import glob, math
files = sorted(glob.glob('png/*.png'))
W, H, P = 534, 300, 10
cols = 4
rows = math.ceil(len(files)/cols)
sheet = Image.new('RGB', (cols*W+(cols+1)*P, rows*H+(rows+1)*P), '#1a1a1a')
for i, f in enumerate(files):
    im = Image.open(f).resize((W, H))
    r, c = divmod(i, cols)
    sheet.paste(im, (P+c*(W+P), P+r*(H+P)))
sheet.save('contact_all.png')
print(sheet.size)
"
```

**第二步**——逐页用 Read 工具看图，重点排查下面 lint 查不到的问题。

---

## 5. lint 的两个盲区（必看，本次真实踩坑）

### 盲区 A：绝对定位的**兄弟节点**互相遮挡
lint 只校验「父容器是否包含子元素」，**不校验两个 `position:'absolute'` 兄弟是否压在一起**。

> 实例：13 页「荣誉汇总」深色卡（`left:776, width:400`）整个压在宽 748 的证书墙上，
> 遮掉右侧 2 张证书，黄底标题栏文字被覆盖不可读。**lint 输出全绿。**

**排查手法**：把每页里所有 `position:'absolute'` 的块列出 `(left, top, width, height)`，
两两做矩形相交判断，相交即人工确认是否遮挡。

### 盲区 B：文字实际换行高度 ≠ fontSize×lineHeight 估算
lint 按字号和 lineHeight 估算高度，**含图片或长文本的块会低估**。

> 实例：11 页左侧深色卡底部锚点（绝对定位 `bottom:24`）与第三条 bullet 文字重叠。
> 调了三次数值仍压字，最后**直接删掉该锚点块**才干净。

**应对**：内容块高度有不确定性时，避免在其下方放绝对定位元素；
或改成分隔线分栏的等距列表，让内容自然填满卡片。

### 其他注意
- `flexWrap:'wrap'` 容器里 lint **测不出**子项真实换行位置。
- 子元素设 `height` 不一定被渲染器遵从，别依赖它对齐。
- 固定 `height` 容器放超大字号（如 82px）可能报 `child-containment`，容器要留足（≈ 字号 × 1.25）。

### 盲区 C：letterSpacing 拉丁文本尾部字符被裁（LibreOffice 渲染）
`letterSpacing` 较大时，文本实际渲染宽度超过 slidep 分配的形状宽度，**尾部字符被裁掉**
（实测：目录页 `CONTENTS` + `letterSpacing:6` 只渲染出 `CONTE`，PDF 内容流里只有 5 个字母）。
CJK 小字号（如 16px + spacing 2.4）会退化为**末字被裁成细条**（效→"："）。

**排查手法**：用 pymupdf 提取 `page.get_text('words')`，letter-spaced 文本会按单字母成词；
把区间内字母拼起来对比源字符串，缺字母即被裁。

**修复**：不用 `letterSpacing`，把间距写成真实空格（`C O N T E N T S` + spacing 0）；
CJK 小字直接去掉 letterSpacing。修复后必须重渲染并重新提取字母序列验证。

**注意**：并非所有 letter-spaced 文本都会裁（药丸 Box 内的 `THANKS FOR LISTENING` 完整），
与容器上下文有关——不能凭"别的没裁"推断"这个也没裁"，逐个提取验证。

### 盲区 D：图片"身份"错配（文件名与内容对不上）
从原图重新裁切素材时，**并行 Read 两张图后凭记忆归因极易把内容张冠李戴**
（本次：dev_agent/dev_app 两张截图的身份整整排查了一轮，最终发现是最初裁切时就把
源文件对应关系弄反了，而 lint、md5 校验、渲染全部"正确"——错的是语义配对）。

**排查手法**：把「渲染结果 + 所有候选素材」拼到**一张带文字标签的画布**上
（PIL ImageDraw 写标签），一次 Read 对照——标签画进图里就不会被交叉归因。
同时用 md5 对账 `ppt/slides/media/` 内嵌文件与本地 assets，确认 upsert 真的嵌入了新内容。

---

## 6. 结构化自检（不依赖渲染）

```bash
python -c "
import re, zipfile
z = zipfile.ZipFile('作品.pptx')
names = sorted([n for n in z.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', n)],
               key=lambda x: int(re.search(r'(\d+)', x.split('/')[-1]).group(1)))
print('页数 =', len(names))

# 页码连续性（读 <a:t> 拼文本找 n/N）
for i, n in enumerate(names, 1):
    txt = ''.join(re.findall(r'<a:t>([^<]*)</a:t>', z.read(n).decode('utf-8')))
    m = re.search(r'(\d{1,2})\s*/\s*(\d{1,2})', txt)
    print(f'  slide{i:2d}: {m.group(0) if m else \"封面无页码\"}')

# 形状越界（注意：负偏移柔光装饰会误报，属 overflow:hidden 的刻意出血）
W, H = 12192000, 6858000
for i, n in enumerate(names, 1):
    for m in re.finditer(r'<a:off x=\"(-?\d+)\" y=\"(-?\d+)\"/><a:ext cx=\"(\d+)\" cy=\"(\d+)\"',
                         z.read(n).decode('utf-8')):
        x, y, cx, cy = map(int, m.groups())
        if x+cx > W+60000 or y+cy > H+60000:
            print(f'  slide{i}: 下={y+cy} 右={x+cx}')
"
```

**校验 chExt**（确认工作稿未被误改）：
```bash
python -c "
import zipfile
z = zipfile.ZipFile('作品.pptx')
n = sum(1 for f in z.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', f)
        and 'chExt cx=\"0\" cy=\"0\"' in z.read(f).decode('utf-8'))
print('chExt 为 0 的页数 =', n)
"
```
工作稿应等于总页数（保持 slidep 原样）；渲染副本应等于 0。

---

## 7. 单页迭代循环（推荐节奏）

1. 写/改 `slides/NN.slide`
2. `slidep lint 作品.pptx --dsl-file slides/NN.slide` → 修到 `ok:true`
3. `slidep upsert-dsl 作品.pptx --page-index <NN-1> --dsl-file slides/NN.slide`
4. 按 §3 重渲染 → 看图
5. **看图发现问题 → 回到第 1 步**（lint 全绿不代表版式正确）

改单页用 `--page-index` 替换，**不要重复追加**（同页重复 upsert 会真的多出一页）。
每次 upsert 后用 zipfile 数 `ppt/slides/slideN.xml` 核对总页数没变。

---

## 8. 交付前清单

- [ ] 总页数正确（zipfile 数 slideN.xml）
- [ ] 逐页看过渲染图，无遮挡 / 无溢出 / 无空块
- [ ] 页码连续且与实际页序一致
- [ ] 兄弟块（尤其 absolute 定位）无相互遮挡
- [ ] 同一组的卡片基线对齐、间距一致
- [ ] 所有 `assets/` 引用文件存在（正则扫 `src="assets/..."` 逐个 os.path.exists）
- [ ] letter-spaced 拉丁文本：PDF 提取字母序列，确认无尾部裁字
- [ ] 图片与文字标签语义配对正确（带标签的拼图画布逐对核对）
- [ ] 工作稿 chExt 未被误改
- [ ] `present_files` 呈现最终 pptx
