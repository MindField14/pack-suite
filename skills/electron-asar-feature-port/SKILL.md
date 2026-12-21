---
name: electron-asar-feature-port
description: 在两个已打包的 Electron 应用（代码封装在 resources/app.asar 内、无源码仓库）之间移植某个功能模块。当用户要求"把 A 版本的 X 功能同步/移植/添加到 B 版本"、"按 A 添加 X 功能，前后端同步"，且两个目标都是 Electron 打包产物目录（含 app.asar）时使用。覆盖：解包对比 → 定位功能差异 → 精确迁移（避免误同步破解/版本差异）→ 重新打包 → 校验。
agent_created: true
---

# Electron asar 应用间功能模块移植

## 适用场景

用户有两个已打包的 Electron 应用目录（如 `AppA/`、`AppB/`），代码都在 `resources/app.asar` 内，没有源码仓库。要求把 A 的某个功能搬到 B。

**核心难点**：两个版本间往往存在几十个文件的差异，其中混杂着
- 目标功能的改动（要迁移）
- 版本演进改动（B 更新，不能回退）
- **破解/授权绕过改动**（A 可能被破解过，绝不能同步）

必须精确甄别，不能整目录覆盖。

## 工作流

### 0. 只读侦察（比解包快得多，先做）

任务只是「分析架构 / 看组成 / 找关键文件」时，**不要解包**——直接读 asar 头部 JSON，零依赖：

```js
const fs = require('fs');
const FILE = 'AppA/resources/app.asar';
const fd = fs.openSync(FILE, 'r');
const b = Buffer.alloc(16); fs.readSync(fd, b, 0, 16, 0);
const hs = b.readUInt32LE(12);                 // 头部 JSON 长度（未对齐）
const hb = Buffer.alloc(hs); fs.readSync(fd, hb, 0, hs, 16);
const J = JSON.parse(hb.toString('utf8'));     // 整棵树
const base = 8 + b.readUInt32LE(4);            // ⚠️ 文件数据区起点（勿写 16 + hs，会差 1~3 字节）
// 读单个文件（未 unpacked 时）：
//   const n = J.files.src.files['main.js'];
//   fs.readSync(fd, buf, 0, n.size, base + parseInt(n.offset));
```

> **`base` 必须用 `8 + readUInt32LE(4)`**：`readUInt32LE(12)` 给出的是**未做 4 字节对齐的** JSON 长度，`16 + hs` 只在长度恰好是 4 的倍数时才对。偏移错 1 字节不会报错，只会让**每个解包出来的文件整体错位**，症状是脚本首行变成 `)#!/usr/bin/env python`、末行 `main(` 缺括号，语法检查才报 `'(' was never closed` —— 见文末踩坑。

`headerSize` 超过 500KB 属正常（Mrite 是 599415），说明文件多。头部解析比 `npx asar` 快一个数量级，
且不受沙箱无网络、`npx` 下载失败影响。

**⚠️ 体积统计陷阱**：头部里每个条目的 `size` 字段**包含 unpacked 文件的原始大小**，
直接累加会远超 asar 实际体积（Mrite 累加得 ~410MB，实际 asar 只有 149MB）。
判断是否 unpacked 看条目**有没有 `offset` 字段**——没有 `offset` 的走 `app.asar.unpacked/`。
做体积分析必须把 `app.asar` 与 `app.asar.unpacked/`、以及 exe 同级的实体运行时目录分开统计。

**只需读源码时**，按扩展名抽一层比全量解包省事（跳过大体积二进制）：

```js
const want = new Set(['.js','.mjs','.json','.md','.html','.css','.txt','.yml']);
if (!want.has(ext) || n.size > 3*1024*1024 || n.offset === undefined) continue; // 跳二进制/unpacked/超大
```

抽到临时目录后就能用 Grep/Glob 正常检索，比在 asar 里一个个 read 高效得多。

### 1. 解包对比

```bash
mkdir -p _sync/extA _sync/extB
npx --yes asar extract "AppA/resources/app.asar" _sync/extA
npx --yes asar extract "AppB/resources/app.asar" _sync/extB
```

**先做文件列表差异**（快，能立刻看出新增了哪些文件）：

```bash
diff <(cd extA && find . -type f | sort) <(cd extB && find . -type f | sort) | grep -E '^[<>]'
```

**再做内容差异**（慢，Windows 上 2500+ 文件约 20 分钟，**务必后台跑**）：

```bash
for f in $(cd extA && find . -type f | sort); do
  if [ -f "extB/$f" ] && ! diff -q "extA/$f" "extB/$f" >/dev/null 2>&1; then echo "$f"; fi
done > _diffs.txt
grep -v node_modules _diffs.txt
```

> 大目录 diff 在 Windows 上极慢，前台会超时自动转后台。不要在前台死等。

### 2. 定位功能边界（关键）

用 grep 定位该功能的**所有注册点**，不要只看新增文件：

```bash
grep -n "<keyword>" extA/src/ipc/index.js        # IPC 注册
grep -n "<keyword>" extA/preload.js              # 前端 API 暴露
grep -rn "<keyword>" extA/src extA/renderer      # 其他引用
```

对 `_diffs.txt` 里每个文件，比较两版本的关键字命中数，快速判断哪些差异与功能相关：

```bash
for f in $(cat _diffs.txt); do
  a=$(grep -ic "kw1\|kw2" "extA/$f"); b=$(grep -ic "kw1\|kw2" "extB/$f")
  [ "$a" != "$b" ] && echo "值得关注: $f [A:$a B:$b]"
done
```

### 3. 甄别：哪些差异绝不能同步

对每个差异文件逐个 `diff` 查看，**按类别决策**：

| 差异类型 | 决策 |
|---|---|
| 目标功能的注册点/新文件 | ✅ 迁移 |
| A 被破解（如 `var _devBypass = true`、注释含"破解"、授权校验被短路） | ❌ 保留 B 的正常校验 |
| B 有更新的功能改进（A 是旧版） | ❌ 保留 B |
| B 独有的新文件 | ❌ 保留，勿删 |

只需迁移差异中的**部分行**时，用 Edit 精确改，不要整文件覆盖。

### 4. 检查磁盘侧目录（易漏！）

打包版的 Electron 常从 `resources/` 下的实体目录加载资源，**而不读 asar 内**的副本。务必检查：

```bash
find AppA/resources/extensions -maxdepth 3
find AppB/resources/extensions -maxdepth 3
```

若 A 的 `resources/extensions/...` 有该功能目录而 B 没有，必须同时复制过去，否则功能不生效。
（同理适用于 `resources/rules-library/`、`resources/assets/` 等）

### 5. 重新打包

```js
const { createPackageWithOptions } = require('<asar路径>');
const unpackDir = '{native,node_modules/@anthropic-ai,node_modules/@img,node_modules/@napi-rs,node_modules/better-sqlite3}';
createPackageWithOptions(srcDir, destAsar, { unpackDir });
```

**要点**：
- `unpackDir` 必须是 **glob 格式**（花括号逗号分隔），写纯路径会静默失败导致原生模块加载不了
- 先 `copyFileSync` 备份原包为 `app.asar.bak`
- 沙箱内 `rmSync` 删旧 asar 常报 EPERM，但 `createPackageWithOptions` 能直接覆盖写入，**该报错可忽略**
- 重打包后体积可能变化（如 89MB → 83.5MB），只要文件数对得上就正常——原生模块被正确移出到 `.unpacked` 了

确定哪些目录该 unpack：看原 `app.asar.unpacked/` 下的顶层项，通常含 `.node`/`.dll` 的包。

### 6. 验证

**最省事且可靠的读法：`extractAll` 到临时目录再读文件。** `asar.extractAll(archive, outDir)` 是**同步的**（返回 `undefined`，不要 `.then()`），把整棵树铺开后再用 `fs.readFileSync(path.join(outDir, 'src/services/x.js'))` 断言，完全绕开 `extractFile` 的路径分隔符/嵌套路径歧义问题：

```js
const asar = require('<本地安装路径>/@electron/asar/lib/asar.js');
const OUT = 'E:/proj/_sync/_verify';
fs.rmSync(OUT, { recursive: true, force: true });
asar.extractAll(ARCHIVE, OUT);          // 同步，无返回值
const g = p => { try { return fs.readFileSync(path.join(OUT, p), 'utf8'); } catch { return '!!MISSING'; } };
```

> `extractFile` 的两个真实症状（2026-09 实测）：① 传正斜杠 `'rules-library/paper/rules.md'` 直接抛 `"…" was not found in this archive` ——归档内的键是**反斜杠**分隔（`listPackage` 输出可见 `\rules-library\paper\rules.md`），得写成 `path.split('/').join('\\')`；② 在 `node -e "…"` 里写 `'a\\b'` 会被 shell 先吃一层转义，变成 `rules-librarypaperules.md`。→ 结论：**要读单个文件就写成 .cjs 脚本文件再 `node xxx.cjs`**，或干脆用上面的 `extractAll` 铺开读，别在命令行里内联反斜杠。

写一个校验脚本，检查：
1. 新增文件存在
2. 注册点改动生效（require/register/API 暴露）
3. **IPC 通道双向对接**：后端 `ipcMain.handle('x')` 与前端 `ipcRenderer.invoke('x')` 都存在
4. 前端占位/重复项已清理
5. 原生模块在 `.unpacked` 下
6. **B 自身功能未被回退**（列出 B 独有的关键标记，断言仍存在）
7. 磁盘侧目录已同步

#### ⚠️ 两个致命盲区，必须补专用扫描（真实翻车过）

| 盲区 | 症状 | 检查手段 |
|---|---|---|
| `node --check` **只做语法解析** | `if (!outPath) {}`（变量从未声明）语法完全合法，`node --check` 必过；运行时 `ReferenceError` 把整个函数打挂 → 用户反馈「点了按钮没反应」 | 未声明标识符扫描（见下） |
| preload 与 renderer 的 API 面不一致 | renderer 调 `electronAPI.foo()` 但 preload 没暴露 → 运行时 `not a function` | 提取 preload 的 `^\s{2,}(\w+)\s*:` 集合，与 renderer 的 `electronAPI\.(\w+)` 集合求差集 |

**未声明标识符扫描实现**（判断「某处改动是否引入变量但忘了声明」）：

```js
// 1) 剥离注释 / 字符串 / 正则字面量（否则正则里的词会被当成标识符，噪声 500+）
// 2) 收集声明：var|let|const 后首个标识符、逗号连写（两种：`, b =` 与 `, b,`）、
//    解构 `const {a, b:c} = x` / `for (const [k,v] of m)`、function/class 名、
//    所有参数串、catch 名
// 3) 只在高置信「读取裸标识符」的位置找差集：`!x` `= x` `f(x,` `x &&` `x ?` `x ==`
// 4) 白名单：浏览器/Node 全局 + 项目全局（Mrite、CodeMirror 等）
```

**做完扫描器一定要做灵敏度自测**：故意把一处 `var x` 注释掉，看它能否报出 `x`。报不出就是假的「0 问题」。

再做**文件清单对比**，确认无丢失：

```js
// 新增应恰好等于预期，丢失必须为 0
```

**纯 Node 的 service 层可直接 require 跑真实数据测试**——这是验证后端逻辑最有效的手段，无需启动 GUI。

### 7. 交付说明

- **沙箱无 GPU，Electron 起不来**（`GPU process isn't usable`），渲染验证必须交给用户本机双击 exe
- 告知用户：备份位置、临时解包目录（`_sync/`，常 1.7GB+）需手动清理、测试副产物

## asar 文件读取参考实现

```js
const fs = require('fs');
function hdr(asarPath) {
  const b = fs.readFileSync(asarPath);
  const i = b.indexOf('{"files"');
  const l = b.readUInt32LE(i - 4);
  return JSON.parse(b.toString('utf-8', i, i + l));
}
function readFromAsar(asarPath, filePath) {
  const b = fs.readFileSync(asarPath);
  let node = hdr(asarPath);
  for (const part of filePath.split('/')) {
    if (!node.files || !node.files[part]) return null;
    node = node.files[part];
  }
  if (node.unpacked) {
    const p = require('path').join(asarPath + '.unpacked', filePath);
    return fs.existsSync(p) ? fs.readFileSync(p) : null;
  }
  const offset = parseInt(node.offset, 10);
  const P = b.readUInt32LE(4);
  return b.slice(8 + P + offset, 8 + P + offset + node.size);
}
function listFiles(node, prefix, out = []) {
  if (!node.files) return out;
  for (const [k, v] of Object.entries(node.files)) {
    const p = prefix ? prefix + '/' + k : k;
    v.files ? listFiles(v, p, out) : out.push(p);
  }
  return out;
}
```

## 用 mock 环境跑真实代码（关键手法，比静态检查强得多）

沙箱无 GPU 起不了 GUI，但**不必只做字符串匹配**。用 mock 加载真实模块跑端到端：

### 后端：mock electron 跑 IPC handler

```js
const Module = require('module');
const handlers = {};
const mockElectron = { ipcMain: { handle: (ch, fn) => { handlers[ch] = fn; } }, app: { getPath: () => '<userData路径>' } };
const origLoad = Module._load;
Module._load = function (request, ...rest) {
  if (request === 'electron') return mockElectron;
  if (request === 'http' || request === 'https') return mockHttpMod;  // 需要验证外部请求时
  return origLoad.call(this, request, ...rest);
};
require('<root>/src/ipc/xxx.js').register(ctx);
// 之后直接 await handlers['channel-name'](null, ...args) 逐个调用
```
可验证：handler 是否注册、返回结构、业务逻辑数值（如加权计算）、落库与重读、错误分支不抛异常。

### 前端：vm + 极简 DOM stub 跑扩展 activate

用 `vm.createContext(sandbox)` 加载渲染层脚本。**关键：浏览器语义 `window === globalThis`**，
必须 `sandbox.window = sandbox; sandbox.globalThis = sandbox;`，否则脚本里的裸标识符
（如 `Mrite._showToast`，不写 `window.` 前缀）会 `ReferenceError`。

DOM stub 只需实现脚本用到的 API；**stub 不解析 innerHTML**，所以骨架里通过
`getElementById` 定位的子节点要**预注册**到 registry，否则渲染函数会因取到 null 而静默早退。

可验证：样式注入、容器挂载、生成的 HTML（卡片数/分数/维度数/无 NaN/undefined）、
Windows 路径在 onclick 里的反斜杠转义、失败降级是否给 toast 并复位按钮。

### 外部 HTTP 调用：mock http/https 模块

拦截 `require('http'/'https')`，捕获 `request(opts, cb)` 的 opts 与 body，用
`setImmediate` 触发 `data`/`end` 事件回吐可控响应。可验证 URL 归一化、请求头、
body 结构、两种 API 格式分支、4xx 错误解析、空内容/非 JSON 响应不崩溃。

## 修复类任务：先读真实运行数据，再改代码

用户报"功能不对/产出不对"时，**不要急着改代码**。打包应用的运行痕迹都在磁盘上，先取证：

1. **运行日志**：`%APPDATA%\<AppName>\logs\<app>-YYYY-MM-DD-HH.log`
   —— 能直接确认：用的是哪个模型、走的是哪个环境路径、任务是被 abort 还是正常结束、有没有反复重试。
2. **产物目录**：`%APPDATA%\<AppName>\workspace\<项目名>\`（或用户的输出目录）
   —— 拿**最近一次**产出与**刚装配的模板**做 `diff -rq`，一眼看出"agent 到底改没改文件"。
3. **数据库**：`%APPDATA%\<AppName>\data\*.db`（用自带 Python 的 `sqlite3` 只读打开）
   —— 拿真实配置值定位"显示异常"类问题（例：`licensePermanent=false` 直接解释了界面恒显"未激活"）。
4. **文件哈希**：`md5sum` 产物目录 —— 能发现"复制粘贴凑数"（本例中两张不同名字的图 md5 完全相同）。

**用对照组标定阈值，别拍脑袋。** 找到"坏的样本"和"好的样本"，各量化一个指标，取两者之间的分界：

| 样本 | 指标 A | 指标 B |
|---|---|---|
| 未完成的 3 次运行 | 183 | 13–15 KB |
| 正常完成的那次 | 0 | 108 KB |

→ 阈值取 `>20` / `<20000`，分离度极大，不会误伤。**这个数值直接写进校验代码的注释里**，后人一看就知道为什么是这个数。

**判定器改完要写独立测试**：把逻辑复刻成 `test*-validator.cjs`（不依赖 Electron），拿磁盘上的真实工作区跑断言——既要验"坏的被识别"，也要验"好的不误判"，后者更容易被忽略。

## 踩坑清单

- **⚠️ 同一文件绝不要在一条消息里并行发两个 Edit**：Edit 是「读文件→改→写回」，并行两笔针对同一文件会互相覆盖，**后一笔会把前一笔的改动整体冲掉，且两笔都回报成功**。本轮 `settings.js` 的一处改动就这样悄无声息地丢了，直到重打包后跑定点断言才发现。**同文件多改必须串行**；改完务必用 `grep -c "<改动标志字符串>"` 在**源树**确认，再重打包。
- **`@electron/asar` 包只有 `exports` 没有 `main`**：`require('.../node_modules/@electron/asar')`（目录形式）会抛错，必须 `require('.../node_modules/@electron/asar/lib/asar.js')`。
- **`npx` 缓存目录（`~/.npm-cache/_npx/<hash>`）会被系统清理**，脚本里硬编码那条路径迟早失效。应在项目内 `.asartool/` 下本地装一份（`npm_config_cache="$PWD/.npmc" npm install @electron/asar@x --no-save`），脚本 require 本地路径。
- **重打包前先确认 app 没在运行**：`tasklist | grep -i <exe名>`，运行中文件被占用会写失败。
- 大目录 diff 必须后台跑，前台会超时
- 正则校验"是否移除某数组项"时，注意**注释行里可能残留同样的文本**——用 `^[ \t]*\{[ \t]*id:\s*'xxx'/m` 锚定真实代码行，别匹配到 `// { id: 'xxx' ... }`
- **断言位置要放对**：后端通常只做通用 I/O（如原样返回模型文本），清洗/解析在前端做。断言写错层会误报 FAIL，此时应修正测试而非改代码
- 前端测试报 `Xxx is not defined` 时，先怀疑 sandbox 的 window/globalThis 语义，而不是改业务代码
- 前端「占位卡片」与「真实扩展」会重复渲染：新增真实扩展后记得从占位注册表移除对应项
- 迁移后务必 `node --check` 所有改动过的 JS
- **验证"改动是否已落进新 asar"时优先用 `extractAll`**（见"6. 验证"）。只有当 `extractAll` 不可用时，才退回手动解析 header 树：`buf.indexOf('{"files"')` 定位头部，`readUInt32LE(idx-4)` 拿 JSON 长度，`dataStart = idx+hs+(4-(hs%4))%4`，再 `buf.slice(dataStart+Number(node.offset), ...)`（注意 `offset` 在头部里是**字符串**要 `Number()`）
- **重打包 `rmSync(旧asar)` 沙箱内常报 EPERM**，但 `createPackageWithOptions` 能直接覆盖写入，该报错可忽略；用上面的手动抽取法核验新包内容即可
- **⚠️ 移植「必填项 / 前置门禁」时不要照抄硬 `return`**：源版本里「没配 X 就不让运行」，移植到目标版本后一旦前端没读到配置值（键名不同、回显没跑到、库里没值），用户看到的就是**按钮点了完全没反应**。改为「提示 + 照常执行」，让缺失配置只影响附加行为（如导出），不影响主流程。
- **⚠️ `node --check` 通过 ≠ 能跑**：它只解析语法。改完渲染层代码必须跑未声明标识符扫描 + preload/renderer API 面比对，这两类问题都只在运行时报错，且症状都是「点了没反应」——最容易被误判成「功能没生效」而不是「代码崩了」。**排障第一步永远是看日志里有没有 `renderer-ERR`。**
- **写扫描/分析脚本时，正则字面量绝不能写在 `while` 条件里**：`while ((m = /x/g.exec(s)))` 里正则字面量每轮重新求值、`lastIndex` 归零 → **死循环**（本项目实测把 2 分钟的前台超时跑满）。必须先 `const RE = /x/g;` 再在循环里复用。
- **校验断言别和实现文案绑死**：断言 `T('门禁存在', /请先在…配置/.test(src))` 这种写法，在实现从硬门禁改成软提示后会**误报 FAIL**，把真问题淹没。断言应盯着「行为/结构」（如 `var outPath = ` 存在、`if (outPath) {` 保护存在），而不是某句提示文案。
- **⚠️ 改「约束口径」（页数 / 图数 / 字数等数字）前，先全量扫同一约束的所有注入点**：这类数字往往同时写在 ① 系统提示词构建器（`src/services/task/prompt.js` 铁律） ② 公共主引导（`rules-library/common/主引导.md`） ③ 求解方案 modules（`modules/1-约束规则.md`、`3-绘图方法.md`、`2-代码模板.md`、`求解计划模板.md`） ④ 论文写作规范与章节 `.tex` 顶部 `%` 注释 ⑤ 设置项默认值（`renderer/ui/settings.html` placeholder） ⑥ 写进 `CLAUDE.md` 的量化约束标签（`src/services/task/index.js`）。只改一处，模型会同时看到两套数字，等于都没约束力。定位命令：`grep -rn "<数字特征>" --include=*.md --include=*.js --include=*.html --include=*.tex . | grep -v node_modules`（记得排除 `vendor/`）。
- **口径的「地面真值」通常在评分/校验模块，不在提示词里**：本项目用 `src/services/score.js` 与评审扩展 `extensions/builtin/review/main.js` 判分，提示词却写了个和它相反的数字（要求「正文 30 页以上」而评分把 `>30` 判超限）。**整理口径时第一步应去读评分模块，以它为准改提示词**，而不是反过来改评分逻辑。
- **多个求解方案共存时（如 `Mrite内置` / `Mrite绘图专精`）口径要同步**：`rules-library/solve/<方案>/` 各有一整套 modules，只改默认方案会让切换方案的用户拿到旧口径。改前先 `ls rules-library/solve/` 列出全部方案。
- **⚠️ 用户报「产出数量/质量不对」时，先查「生成端 → 消费端」的交接断点，别急着改约束数字**：实测用户以为「页数限制把论文压到 24 页」，真因是**求解画了 24 张图、论文只插进去 1 张**（图=版面，24 张约占 12–15 页）。诊断手法：把同一批工作区排成表，统计 `生成产物数` vs `被下游引用数` vs `最终产物规模`（本项目是 `求解/问题X/图片/*.png` 数 vs 论文 `includegraphics` 去重数 vs xelatex log 的 `Output written (N pages)`）。引用率只有个位数时，问题一定在交接而不在约束。
- **交接断点的两类修法（缺一不可）**：① **喂给消费端**——把上游产物清单在 prompt 里直接注入（本项目新增 `scanImageInventory()`，此前索引只在「修改模式」注入，首次求解/写作流程根本没有）；② **卡住完成判定**——校验函数必须检查「产物是否真被消费」，否则 PDF 一生成就 `return ''` 判成功（本项目 `checkTaskCompletion` 原只看「PDF>5KB 且非骨架」，现加 `paperFigureUsage()` 引用率 <90% 即打回并列出漏了哪几张）。
- **⚠️ 解除数字约束要「删数字 + 换定性判据」，只调数字是治标**：把「正文 ≥30 页」调成「26–32 页」后模型照样压页数（本项目第二轮实测：图已 24/24 全插、PDF 30 页，但 tex 文字量只有改造前的 1/4——版面靠图撑，每问论述仅 800–1500 字）。真凶**不是**约束键的值（`enableQc=false`、`qcPagesMin` 为空、工作区 `CLAUDE.md` 干净），而是**无条件注入**的 `rules-library/paper/rules.md` 目标行与 `prompt.js` 铁律 15。只要提示词里还有具体数字区间，弱模型就会朝它靠——要解除就整段删掉，换成「内容完备」的定性判据（每问要写透的固定环节 + 每张图表必须有解读段落）。
- **⚠️ 主进程里加一次性迁移，必须确认它在所有提前 return 之前**：本项目 `src/core/database.js: migrateIfNeeded()` 开头有 `if (getSetting('db_migrated_v1.8') === '1') return;`，老用户该键早已为 `1` → 写在 return **之后**的迁移**永不执行**（上一轮加的页数迁移标记至今没写进库，旧死键 `qcPageMin/qcPageMax` 一直没清，排查时极具误导性）。修法：把迁移块移到 return 之前（参照同文件里 `db_renamed_workspace_extend` 的写法与它自己的注释警告）。**断言要看位置、不看存在**：`db.indexOf(迁移key) < db.indexOf('if (getSetting(migratedKey) === \'1\') return;')`——只断言 key 存在会完整漏掉这个 bug。
- **「不计入统计的部分」（如附录页）若仍要保留，必须给出可执行的剥离算法**：只写「附录不计入正文页数」没有用——模型会把附录代码页一起算进去，误判"已经够了"（本项目实测）。要写成能照着算的公式：`正文页数 = 附录起始页 − 1`（摘要占第 1 页）。
- **⚠️ Git Bash/MSYS 下 `/tmp` 传给 node 会被解析成「当前盘根」**：`node /tmp/x/asar.js` 报 `Cannot find module 'e:\tmp\x\asar.js'`（工作目录在 E: 时），而 `ls /tmp/x/` 又确实能看到文件。**写分析脚本一律用 Windows 绝对路径**（`node "C:/Users/<user>/AppData/Local/Temp/x/asar.js"`），或把脚本落在项目内。注意 `$TEMP` 在 bash 里可能就是字面量 `/tmp`，别据此拼路径。
- **⚠️ 解析 asar 头部：数据区起点是 `8 + readUInt32LE(4)`，不是 `16 + readUInt32LE(12)`**（2026-09-19 实测证伪）。`readUInt32LE(12)` = 未对齐的 JSON 长度；Pickle 布局是 `[0..3]=4`、`[4..7]=payloadSize`、`[8..11]`、`[12..15]=JSON 长度`，数据区紧跟 `8 + payloadSize`。用 `16 + hs` 在 hs 恰为 4 的倍数时侥幸正确，否则**整体偏移 1~3 字节且不报任何错**——所有解包文件看起来都"差不多对"，只有语法检查/字节比对才能发现。**校验手法：解包后立刻 `python -m py_compile`（或 `node --check`）所有脚本，并抽查首尾字节**。另注意：头部里 `offset` 是**字符串**，用前要 `parseInt`/`Number`。
- **解包后的"1 字节错位"长这样**：Python 文件首行变 `)#!/usr/bin/env python`（多一个 `)`）、末行变 `    main(`（少一个 `)`），`py_compile` 报 `SyntaxError: '(' was never closed`；或者首行多一个换行、末行少一个换行。**这不是文件被破坏，是数据区起点算错了**，改 base 重解即可，不要手工修补文件。

## 从打包应用中提取内置 Skill 包（2026-09-19 实战）

有些 Electron 应用把能力封装成 **Agent Skill 包**（`scripts/` + `references/` 目录，符合 Anthropic Skill 约定），藏在 asar 里作为可复用模块。用户说"提取它核心的 X skill"时就是找这个。

### 识别信号

asar 文件清单里出现 `xxx/references/*.md` + `xxx/scripts/*.py` 的**平行目录对**（如 `gen/ruanzhu/`、`gen/existing/`），且同目录还有 `gen/*.jsc`（V8 字节码）与 `gen/templates/*.prompt.enc`（AES 模板）。references 里通常是规范文档（命名规则、输出格式、领域清单），scripts 是工具链（格式转换、源码收集）。

### 提取流程

1. 用正确的 base 解包（见开头），**先 `py_compile` / `node --check` 全量语法自检**——这一步能立刻暴露 base 错误。
2. 抽出 `references/` + `scripts/`，这就是「skill 的躯体」。
3. **SKILL.md 通常不存在**（真正的编排逻辑被编译进 `.jsc` 或加密进 `.prompt.enc`）→ 必须从字节码还原后补写。

### 从 V8 字节码 (.jsc) 还原编排逻辑（不反编译也能拿到 80%）

`.jsc` 里的字符串常量有**两条通路**，必须分别提取后合并：

| 内容 | 提取方式 |
|---|---|
| ASCII 标识符（函数名、常量名、路径、模板占位） | 按 **UTF-8** 读 → 正则 `[\x20-\x7E]{6,}` |
| 中文提示词（prompt 正文） | 按 **UTF-16LE** 读 → 正则 `[\u4e00-\u9fff...]{4,}` |

```js
const b = fs.readFileSync('gen/engine.jsc');
const cn  = [...new Set(b.toString('utf16le').match(/[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef！-～]{4,}/g) || [])];
const asc = [...new Set(b.toString('utf8').match(/[\x20-\x7E]{6,}/g) || [])].filter(s => /[a-zA-Z]{4,}/.test(s));
```

- **ASCII 通路给出函数名单 = 完整流程骨架**。本次提取到 `genFunctionMd / genBackendCode / buildSourceCode / genExplanation / genTechDoc / convertToDocx / convertToPdf / collectSourceCode / sourceToPdf` 等 80 余个函数名，直接还原出「生成功能规格 → 写代码 → 汇总源程序 → 写文档 → 转 docx/pdf」的流水线，以及「从零生成 / 存量项目补正」两条分支。
- **UTF-16LE 通路给出 prompt 原文**，能拿到真实的硬约束（如"接口必须来自真实源码、严禁虚构"）。
- 注意事项：同一次 `toString('utf8')` 会把中文打乱、`toString('utf16le')` 会把纯 ASCII 打成 `攀瑄慲瑣獊湯` 这类 byte-swap 乱码——**两边都用正则过滤，乱码不会影响正确的那一半**。
- 字符串常量表很大（单个 `.jsc` 可提取 400+ 条），先按长度排序看长串（>20 字的多半是 prompt 正文）。

### 加密模板 (.prompt.enc)

`AES-256-GCM` + 密钥服务端下发的模板**本地拿不到**，不要浪费时间爆破。此时靠 `.jsc` 里残留的 prompt 片段重建即可（引擎内往往同时存在一份明文 prompt，加密模板只是云端可更新的覆盖层）。

### 交付要求

补写的 SKILL.md 必须包含：触发场景、交付物规格、**领域池/枚举清单**（从 `.jsc` 里挖，可能与 `references/` 里的旧版本不一致——**以字节码里的为准**，本次就发现 references 写 10 个领域、引擎实际用 15 个）、硬性约束（页数/格式/禁令）、脚本调用示例、以及转换环节的踩坑记录。最后**跑一次端到端实测**（造输入 → 跑脚本 → 校验产物结构），别只做静态整理。
