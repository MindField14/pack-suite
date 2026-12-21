---
name: npm12-embedded-runtime-install
description: 排查「Electron / Node 应用内嵌 npm 安装离线运行时」在 npm 12 下的失败：EALLOWSCRIPTS（allow-scripts 出现在 CLI/env 层）、EBADPLATFORM（把平台专用 tarball 当根依赖传入）、以及 prefix 被祖先目录 package.json/node_modules 劫持导致装错位置。当应用日志出现 npm error code EALLOWSCRIPTS / EBADPLATFORM，或「本机终端能装、从应用里装就失败」「装完找不到 CLI 入口」时使用。
agent_created: true
---

# npm 12 内嵌运行时安装失败排查

## 症状 → 根因速查

| 症状 | 根因 | 修法 |
| --- | --- | --- |
| `npm error code EALLOWSCRIPTS` / `--allow-scripts is not allowed in project-scoped installs` | `allow-scripts` 出现在 **cli 或 env** 层（继承来的 `npm_config_allow_scripts`），npm 12 在项目作用域直接拒收 | 子进程 env 里把 `npm_config_allow_scripts*` **置为空串** |
| `npm error code EBADPLATFORM`（darwin/linux 专用包） | 离线快照把「别人的 optionalDependencies」当**根依赖**逐个传入，可选语义丢失 | 安装前按 tarball 内 `os`/`cpu` 字段过滤 |
| 装完 `node_modules` 里没有目标包 / CLI 入口不存在 / 装到了用户主目录 | npm 的 prefix 探测**沿父目录回溯**，祖先目录有 `package.json` 或 `node_modules` 就把 prefix 劫持走，本目录 `.npmrc` 也被忽略 | 安装根目录**自带 `package.json`** 锚定 prefix |
| `EALLOWSCRIPTS` 偶发「某个终端能装、应用装不了」 | 宿主终端 / `npm run` / CI 残留 `npm_config_allow_scripts` 被继承 | 同第 1 行 |

## 定位手法（关键证据都在 npm debug log）

日志：`<npm cache>/_logs/<时间>-debug-0.log`（缓存目录见 `npm config get cache`）。

1. **看 argv**：`grep 'verbose argv'`。
   - argv 里**没有** `--allow-scripts` 却报 EALLOWSCRIPTS ⇒ 来源必是 **env** 层（继承的 `npm_config_allow_scripts`），不是代码里传的 flag。
2. **看配置加载**：`grep 'config load:file'`。
   - 缺少项目 `.npmrc` 那一行 ⇒ 项目 `.npmrc` 根本没被读取，八成是 prefix 被劫持。
3. **确认 prefix 劫持**：在安装目录执行 `npm prefix`。结果不是该目录本身而是某个祖先目录，即命中。
   ```bash
   # 逐级检查祖先目录
   for d in <安装目录> <父> <祖父> ...; do ls -d "$d/package.json" "$d/node_modules" 2>/dev/null; done
   ```
   Windows 上常见元凶：用户主目录被调试残留写入过 `package.json` + `node_modules`。
4. **确认 env 污染**：`npm_config_allow_scripts=x npm install ./a.tgz --ignore-scripts` 必现 EALLOWSCRIPTS ⇒ 机制成立。

## 修复模板（spawn npm 之前）

```ts
// 1) 空串屏蔽：npm 的 loadEnv 对空值直接 continue（envVal === ''），等价于彻底屏蔽
const NPM_ENV_SCRUB = {
  npm_config_allow_scripts: "",
  npm_config_allow_scripts_pending: "",
  npm_config_strict_allow_scripts: "",
};

// 2) 安装根目录写 package.json：锚定 prefix + 唯一的合法 allow-scripts 声明位
//    已存在则保留原字段（npm 会把依赖写进去，覆盖会丢依赖表）
pkg.allowScripts = { ...(pkg.allowScripts || {}), "*": true };
fs.writeFileSync(pkgFile, JSON.stringify(pkg, null, 2) + "\n");
// 第二层兜底：.npmrc
fs.writeFileSync(path.join(root, ".npmrc"), "allow-scripts=*\nignore-scripts=true\n");

// 3) 过滤平台不符的 tarball（手工解析 tar 头，见下）
const tarballs = applicableTarballs(listTarballs());

// 4) spawn 时显式带上清理后的 env（Windows 需 shell:true + 参数加引号）
spawn("npm", args, { cwd: root, shell: true, env: { ...process.env, ...NPM_ENV_SCRUB } });
```

要点：
- **不要**在 args 里传 `--allow-scripts`（项目作用域必报错）；`--ignore-scripts` 照传，白名单只用于过预检。
- 空串 env 能穿透 `shell: true`（实测 Windows cmd：子进程读到 `""` 且 key 存在），不必改用 delete。
- `package.json#allowScripts` 只解决「无策略」问题，**挡不住 env 层的非空 allow-scripts**（`EALLOWSCRIPTS` 仍会抛），env 屏蔽是必需项。

## 手工读 tarball 的 os/cpu（零依赖）

npm 打包的 tgz 内 `package/package.json` 通常是首个条目，gunzip 后按 512 字节块走 tar 头即可：

```ts
const buf = zlib.gunzipSync(fs.readFileSync(file));
let off = 0;
while (off + 512 <= buf.length) {
  const name = buf.subarray(off, off + 100).toString("utf8").replace(/\0[\s\S]*$/, "");
  if (!name) break;
  const size = parseInt(buf.subarray(off + 124, off + 136).toString("ascii").replace(/\0[\s\S]*$/, "").trim(), 8) || 0;
  if (name === "package/package.json") return JSON.parse(buf.subarray(off + 512, off + 512 + size).toString("utf8"));
  off += 512 + Math.ceil(size / 512) * 512;
}
```

平台匹配需支持 `"!"` 取反写法：先看 negatives，再看 positives（空 positives 视为通配）。

## 验证套路

用一次性 node 脚本，**完整复制主进程逻辑**并故意注入敌意环境，跑真实安装目录：

```bash
npm_config_allow_scripts=bogus npm_config_allow_scripts_pending=1 node verify-install.mjs
# 期望：exit 0、npm prefix 指向安装目录、目标 CLI 入口文件存在
# 断言 CLI 入口：node_modules/@<scope>/<cli>/lib/bin.js
```

- 加 `--offline` 跑一遍可验证「离线快照是否真的自洽」；若报 `ENOTCACHED/ENOTFOUND`，说明快照缺包，需补进 tgz 目录（例：`@types/node` 依赖的 `undici-types` 常被漏打）。
- 安装成功后应用侧 `isRuntimeReady()` 为真，下次启动不会再触发安装 —— 修复与预热可一次完成。

## 附：npm 12 的 allow-scripts 分层优先级（RFC npm/rfcs#868）

1. CLI flag `--allow-scripts` + env `npm_config_allow_scripts`（**项目作用域下直接报 EALLOWSCRIPTS**）
2. 项目 `package.json#allowScripts`
3. `.npmrc` 级联（project → user → global → builtin）

第一层有值时下面两层被忽略；只有第 2/3 层是项目作用域的合法声明位置。
