# reader-workflow

> 由 scripts/consolidate_nature_shared.py 从 nature-* 家族现有正文逐句抽取生成，
> 出处逐条标注。**只在原文存在的情况下成文**，缺的部分明写缺，不补造。
> 母本改这里；各技能 static/shared/core/ 下的副本由脚本物化。
> 生成时间 2026-10-18 01:39

## 从本库提取的规则

- The 5-step reader question sequence (relevance / novelty / trust / reuse / meaning) is the reference; it is materialised locally as `static/shared/core/reader-workflow.md` (loaded via manifest `always_load`). Polishing should help the paper answer those questions in order.
  - 出处：`nature-polishing/static/core/stance.md`
- Primary reader: who the draft is optimized for, and which of the five reader questions it leads with (relevance / novelty / trust / reuse / meaning). Getting the lead question wrong is a common silent cause of "this is not what I meant".
  - 出处：`nature-polishing/static/shared/core/reader-workflow.md`
- 五个问题只在本库以名字出现（relevance / novelty / trust / reuse / meaning），上游对每个问题的展开说明不在任何一份拷贝里。脚本不代拟这些定义。
  - 出处：`nature-polishing/static/shared/core/reader-workflow.md`

## 本库缺失（明写，不做臆测）

- 五个问题只在本库以名字出现（relevance / novelty / trust / reuse / meaning），上游对每个问题的展开说明不在任何一份拷贝里。脚本不代拟这些定义。
