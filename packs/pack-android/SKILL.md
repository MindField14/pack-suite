---
name: pack-android
description: 安卓应用一条龙：需求→架构→Compose 界面→编码→测试→签名打包→真机验证 · 触发：安卓、Android、Kotlin、Compose、APK、Gradle、手机App、移动端、adb
---

# 安卓应用一条龙（从需求到真机可装）

## 这个包怎么用（执行契约）

1. 按下面的表**从头到尾连续走**，不要每一步都停下来问我。
2. 每步做完只回一句：产出是什么、落在哪个文件、判据过没过，然后进下一步。
3. 缺依赖、缺 key、文件不存在 —— **停下并说清缺什么**；不许跳过、不许用假数据顶、不许把"没验证"说成"没问题"。
4. 只有两种情况需要我拍板：要花钱或要对外发布（上架）；或者两条路都合理、需要我选一条。
5. 走完给一张总账：做了什么、产物路径、跳过的与原因。
6. **先出界面概念图给我看再铺开**；判据一律是"命令跑过 + 产物在盘"，不接受"看代码像对的"。

## 一、需求与架构

| 步骤 | 命令 | 产出 / 判据 |
|---|---|---|
| 需求澄清 | `/grilling` → `/to-prd` → `/to-issues` | PRD 每条可验收，issue 纵切可独立交付 |
| 分层与模块 | `/android-architecture`（Clean Architecture + Hilt + 模块化） | 模块边界清楚，依赖方向单一 |
| 数据层 | `/android-data-layer`（Repository / 本地与远端数据源） | 数据流单向，缓存策略写明 |
| 状态与 ViewModel | `/android-viewmodel` | UI state 单一来源，事件不回流 |
| 术语一致 | `/ubiquitous-language` + `/domain-modeling` | CONTEXT.md 落盘 |

## 二、并发、网络与构建

| 步骤 | 命令 | 产出 / 判据 |
|---|---|---|
| 协程与 Flow | `/android-coroutines` + `/kotlin-concurrency-expert` | 作用域正确，无 GlobalScope，取消可传播 |
| 网络层 | `/android-retrofit` | 接口定义、错误映射、超时与重试明确 |
| Gradle 约定 | `/android-gradle-logic`（convention plugins、版本目录） | 构建逻辑不散落在各模块 |
| 构建提速 | `/gradle-build-performance` | 配置缓存/并行生效，耗时对比有记录 |
| 老代码迁移 | `/xml-to-compose-migration`、`/rxjava-to-coroutines-migration` | 分步迁移，每步可回滚 |

## 三、界面（Compose）

| 步骤 | 命令 | 产出 / 判据 |
|---|---|---|
| 界面概念 | `/imagegen-frontend-mobile`（每屏一张概念图 + 流程屏） | 先给我看，定稿再写 |
| 设计规范 | `/design-system`（令牌）+ `/ui-design`（配色间距） | 令牌落 resources，深色模式有值 |
| Compose 基础 | `/compose-ui` | 组件拆分合理，状态提升到调用方 |
| 导航 | `/navigation3` | 路由类型安全，返回栈可预期 |
| 图片加载 | `/coil-compose` | 占位/错误态齐全，列表不抖动 |
| 可访问性 | `/android-accessibility` | 语义标签、焦点顺序、触控目标 ≥48dp |

## 四、性能（Compose 专项，按需取用）

| 症状 | 命令 |
|---|---|
| 不知道慢在哪，先体检 | `/compose-performance-audit` → `/auditing-compose-performance` |
| 重组次数异常、卡顿 | `/debugging-recompositions` |
| 类型不稳定导致整树重组 | `/understanding-stability-inference` → `/stabilizing-compose-types` |
| 强跳过没生效 | `/using-strong-skipping-correctly` |
| 长列表掉帧 | `/optimizing-lazy-layouts` |
| 启动慢、要基线 | `/generating-baseline-profiles` |
| 包体大、R8 规则乱 | `/configuring-r8-for-compose` |

## 五、测试、打包与真机

| 步骤 | 命令 / 动作 | 判据 |
|---|---|---|
| 测试 | `/tdd` + `/android-testing`（JVM 单测 + Compose UI test） | 先失败后通过，报告在盘 |
| 模拟器 | `/android-emulator-skill`（创建/启动/快照） | 冷启动一次成功 |
| 调试 | `/diagnosing-bugs` + `adb logcat -d` | 崩溃栈有根因 |
| 审查 | `/code-review`（规范 + 需求双轴） | 结论落文件 |
| 打包 | `./gradlew assembleRelease` 或 `bundleRelease` | APK/AAB 在 `app/build/outputs/` |
| 真机 | `adb devices` → `adb install -r` → `adb shell am start -n` | 真机起得来，主流程走通 |
| 视觉验证 | `adb exec-out screencap -p > shot.png` | 截图在盘，逐屏看 |
| 交接 | `/handoff` | 产物路径 + 判据 + 跳过项 |

## 六、本机约定与坑

- **本机当前没有 Android SDK**（2026-12-02 实测：`ANDROID_HOME` 未设、`adb` 不在 PATH、也无 `sdkmanager`）。开工第一步先装 command-line tools + platform-tools 到 **D 盘**，再把 `ANDROID_HOME` 与 `adb` 加进 PATH；否则 `assembleRelease` / `adb install` 全部走不通。`mobile-mcp` 也依赖 adb，没装 SDK 之前不要接。
- **JAVA_HOME 当前是 jdk-26**。AGP 8.x 通常要求 JDK 17/21，jdk-26 很可能报 `Unsupported class file major version` → 装独立 JDK 21，在 `gradle.properties` 设 `org.gradle.java.home`，别改全局 JAVA_HOME。
- Android SDK / Gradle 缓存**不装 C 盘**：`ANDROID_HOME` 与 `GRADLE_USER_HOME` 指到 D 盘。
- Gradle 依赖走阿里云镜像（`maven.aliyun.com/repository/public|google|gradle-plugin`）。
- 签名：keystore 与密码**不入库**，用 `~/.gradle/gradle.properties` 或环境变量注入。
- 判断进程用 PowerShell `Get-Process`；**绝不 `taskkill /F /IM java.exe`**，只按 PID 终止并核对 CommandLine。
- 模拟器吃内存，优先真机；多设备时命令必须带 `-s <serial>`。

## 七、验收

`assembleRelease` 出包 → `adb install -r` 装上 → 冷启动一次 → 主流程走一条 → `screencap` 截图逐屏看 → `logcat` 无 FATAL/ANR。

## 与相邻包的分工

| 你真正要的 | 去哪个包 |
|---|---|
| 安卓 App 开发 | 本包 `/pack-android` |
| 拆 APK、脱壳、Frida hook、看别人的实现 | `/pack-reverse`（`/android-reverse-engineering`、`/frida-mobile-security`、`/dex-mem-dump`、`/vmp-analysis`） |
| 网页/Web 应用 | `/pack-web` |
| 桌面客户端 | `/pack-desktop` |
| 视频成片 | `/pack-cut` |

> 上架（Google Play / 国内商店）属于对外发布，必须先问我，不在本包自动执行。
