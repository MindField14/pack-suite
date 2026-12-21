# router-contract

> 由 scripts/consolidate_nature_shared.py 从 nature-* 家族现有正文逐句抽取生成，
> 出处逐条标注。**只在原文存在的情况下成文**，缺的部分明写缺，不补造。
> 母本改这里；各技能 static/shared/core/ 下的副本由脚本物化。
> 生成时间 2026-10-18 01:39

## 从本库提取的规则

- Do not try to apply the search logic from memory or from this router. Always load fragments from disk as described below.
  - 出处：`nature-academic-search/SKILL.md`
- Follow these five steps every time the skill is invoked.
  - 出处：`nature-academic-search/SKILL.md`
- Load the manifest and the core layer
  - 出处：`nature-academic-search/SKILL.md`
- Also read every file listed under `always_load`
  - 出处：`nature-academic-search/SKILL.md`
- The router itself is short on purpose. Update fragments and references, not this file, when adding scope.
  - 出处：`nature-academic-search/SKILL.md`
- Do not try to apply the citation logic from memory or from this router. Always load fragments from disk as described below.
  - 出处：`nature-citation/SKILL.md`
- Follow these four steps every time the skill is invoked.
  - 出处：`nature-citation/SKILL.md`
- Do not try to apply the data-availability logic from memory or from this router. Always load fragments from disk as described below.
  - 出处：`nature-data/SKILL.md`
- Do not try to apply the figure logic from memory or from this router. Always load fragments from disk as described below.
  - 出处：`nature-figure/SKILL.md`
- Also read every file listed under `always_load` (`static/core/contract.md` and `static/core/stance.md`). These hold the figure contract, the backend gate, the missing-runtime rule, the privacy rule, and the default operating stance that apply to every figure job.
  - 出处：`nature-figure/SKILL.md`
- Do not try to apply the deck-building logic from memory or from this router. Always load fragments from disk as described below.
  - 出处：`nature-paper2ppt/SKILL.md`
- Also read every file listed under `always_load`. These hold the purpose and core principle, the lean operating mode and toolchain policy, the 9-step workflow spine, and the output/quality rules that apply to every deck, plus the shared Terminology Ledger used to keep technical terms consistent across slides.
  - 出处：`nature-paper2ppt/SKILL.md`
- Read the file mapped for the detected `paper_type`. It gives the presentation arc and how to adapt the default slide structure for this type. Do not read every fragment in `static/`.
  - 出处：`nature-paper2ppt/SKILL.md`
- The router itself is short on purpose. Update fragments, not this file, when adding scope.
  - 出处：`nature-paper2ppt/SKILL.md`
- Do not try to apply the polishing logic from memory or from this router. Always load fragments from disk as described below.
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
- Also read every file listed under `always_load`. These hold the default stance, failure-mode diagnosis, ethics, and output format that apply to every polish job.
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
- Detect the axis values for this request
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
- Do not read every fragment in `static/`. Load only what step 2 selected.
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
- Do not try to apply the reading logic from memory or from this router. Always load fragments from disk as described below.
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
- Also read every file listed under `always_load`. These hold the core principles, the reading workflow, and the output contract that apply to every reading job, plus the shared Terminology Ledger used to build the recurring-term table.
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
- Read the file mapped for the detected `source_format`. Do not read every fragment in `static/`. Load only what step 2 selected.
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
- Do not try to apply the response logic from memory or from this router. Always load fragments from disk as described below.
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
- Do not try to apply the drafting logic from memory or from this router. Always load fragments from disk as described below.
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
- Also read every file listed under `always_load`. These hold the default stance, writing workflow, and output format that apply to every drafting job.
  - 出处：`nature-paper2ppt/static/shared/core/router-contract.md`
