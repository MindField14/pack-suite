# 无人值守 / 批量生成契约

适用于"用户只给模式与份数，其余全部由 agent 自主完成"的场景（一次 1–20 套，串行）。
四个部分：**顺序契约**（防返工）、**检查点**（防静默跳过）、**产出契约**（防登记错）、**机器校验**（防漏检）。

---

## 一、顺序契约（硬性，不可调换）

```
名称 → MD/name.txt → MD/function.md → 代码 → source-code.txt
     → explanation.txt → technical-documentation.md → docx → pdf
```

- **`MD/function.md` 必须先于任何代码文件落地**。先写代码后补文档，等于让说明书去迁就代码，
  接口表与实现必然对不上，补正时无法自证——这是最容易发生、也最难事后补救的顺序错误。
- **名称一旦确定，立刻写 `MD/name.txt`**（文件内只有一行名称，不含书名号、不含版本号）。
  它是第一个检查点：后续所有产物（页眉、封面、目录）都从这里取名字，不允许中途改名。
- 每套材料一个独立目录 `<workspace>/RZ-YYYYMMDD-NNN/`，编号当日递增、不复用。
  **不复用 dsh/agent 的会话 id**：同一编号重跑必须换新会话，否则会续上旧的错误上下文。

顺序违例的机器判据（由 `verify_deliverables.py --check-order` 执行）：
`MD/function.md` 的创建时间必须早于或等于该目录下**任何**非 MD 文件的创建时间。
`birthtime` 不可用的文件系统（部分 Linux）会退化为 mtime，结果仅供参考。

---

## 二、检查点（每个阶段必须有落盘证据）

| 阶段 | 落盘证据 | 判据 |
|---|---|---|
| 名称 | `MD/name.txt` | 单行、5–30 字、后缀合法、无违禁词 |
| 功能规格 | `MD/function.md` | 模块数 ≥ 3、每个模块有接口与表结构 |
| 代码 | `<项目目录>/*.py` 等 | 能 `python -m py_compile` 或等价语法检查通过 |
| 源程序 | `source-code.txt` | 无空行、无配置文件、行数 ≥ 3000 |
| 说明书 | `MD/explanation.txt` | 八项字段齐全、主要功能约 700 字 |
| 技术文档 | `MD/technical-documentation.md` | 模块章节数 == function.md 模块数 |
| 交付件 | `source-code.pdf`、`technical-documentation.pdf` | 见第四节机器校验 |
| 清单 | `manifest.json` | 下列 schema |

**禁止的行为**：中途向用户提问、等待确认、把"我已生成"当完成而不落文件、
用占位符顶替未生成的文件、把失败步骤写进最终回复的 `done:true`。

**失败即失败**：代码截断（未闭合三引号/字符串）、依赖装不上、服务起不来、
PDF 页数不符、目录未更新 —— 任一发生即该套材料判为 failed，不得降级交付。

---

## 三、产出契约

`manifest.json`（写在材料根目录，全部相对路径、正斜杠）：

```json
{
  "name": "智链农业物联网后端处理平台",
  "mode": "normal",
  "stack": "flask-sqlite",
  "files": [
    "MD/name.txt",
    "MD/function.md",
    "MD/source-code.txt",
    "MD/source-code.docx",
    "MD/source-code.pdf",
    "MD/explanation.txt",
    "MD/technical-documentation.md",
    "MD/technical-documentation.docx",
    "MD/technical-documentation.pdf"
  ]
}
```

- `files` 只列**实际存在**的交付件；生成后逐项 `os.path.exists` 复查，缺一个即视为未完成。
- 兜底：`manifest.json` 缺失时，读 `MD/name.txt` 取名称；两者都缺失才判为无产出。
- 最终回复只输出一行：`{"done":true,"name":"<名称>"}`；失败则 `{"done":false,"error":"<原因>"}`。
  **不要在最终回复里写长篇总结**——编排器只解析这一行，多余内容会被丢弃。

---

## 四、机器校验（一套材料做完必须跑）

```bash
# 完整体检：源程序行数/空行/60 页/页眉名/目录域/docx↔pdf 一致性/技术特点可搜
python scripts/verify_deliverables.py <材料目录> -n "<软件名>" \
       --tech-terms "aes-256-gcm,Ed25519"

# 只要顺序与清单（批量模式下逐套跑，快）
python scripts/verify_deliverables.py <材料目录> --check-order --only-contract
```

- 退出码 `0` = 全部 PASS；`1` = 有 FAIL（**不得交付**）；`2` = 前置缺失（目录/文件不存在）。
- 批量模式下：每套生成完立即跑一次，`FAIL` 的那套标记 failed 但**不中断**其余各套
  （一套材料返工成本远低于整批重跑），最后汇总 N 通过 / M 失败。
- 跨套一致性：同一批次内 `name` 不得重复；品牌词应各自随机（写进排除表）。

---

## 五、批量收尾

- 汇总表：编号 / 名称 / 模式 / 页数 / 校验结果 / 目录。
- 失败套保留目录与日志，不要删——补正/续跑都以目录为锚点。
- 交付前提醒：截图占位处需用户自行补图；`source-code.pdf` 是裁剪版，
  `-full.pdf` 是完整版，两者都要留档。

## 附：profile.yaml 与 application_form.json（2026-12 增补）

- 批量/无人值守生成的每套目录同样适用 `profile.yaml`：`ruanzhu_profile.py init` 会从
  `manifest.json` / `name.txt` / `Explanation.txt` 自动回填全称、版本、著作权人、领域、源程序量与标签；
  `apply` 幂等生成 `01-交付件/application_form.json` 并刷新 manifest（含 `profile_hash`）。
- 收尾快检可加 `--profile <套>/profile.yaml`，一次覆盖交付件、源程序 PDF 体检、技术栈取证与表单限长。
