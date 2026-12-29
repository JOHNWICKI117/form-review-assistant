# Form Review Assistant

**双语表单字段审核器** · Python 3.11+ · 仅标准库

A local review planner for Chinese and English forms. It explains which fields match, which need review and which should stay untouched. It does not open a browser or submit a form.

一个招聘表单把标签写成 `Email`，字段名却是 `phone`。只取最高分就可能误填。这个版本把冲突送回人工审核，默认报告只输出字段编号、规则键、分数和原因。

## 运行示例 / Quick start

```bash
python review.py examples/fields.json examples/sample-profile.json
python -m unittest -v
```

两份样本均为虚构数据。九个字段中，四项建议映射、两项需要复核、三项跳过。

| 序号 | 输入信息 | 结果 | 原因 |
|---:|---|---|---|
| 0 | 姓名 | suggest | 标签匹配 `personal.full_name` |
| 3 | Emergency contact phone | review | 不是申请人本人的信息 |
| 4 | 毕业院校，已有内容 | skip | 保留现有值 |
| 5 | 标签 Email、字段名 phone | review | 两个直接信号冲突 |
| 8 | 提交按钮 | skip | 禁止操作 |

## 数据如何流动

1. [review.py](review.py) 接收与 [示例](examples/fields.json) 同形的 JSON 数组，保留原始字段顺序，先排除不可编辑、已有值和受保护的控件。
2. [field_mapper.py](field_mapper.py) 根据标签、无障碍名称、占位符、控件名称与邻近文字进行匹配。只接受唯一的完整下拉选项，避免把 York 匹配成 New York。
3. 多个候选字段相互冲突、资料缺失或分数过低时交给人审核。权重是启发式规则，不是统计概率。用 `--threshold 0.95` 提高建议门槛。

## Privacy and scope

Use exported field metadata with the same keys as the sample. Keep private profiles outside this repository. The CLI never returns profile values or page contents. Its internal Python mapper can access values, so avoid logging its raw objects. Protection rules are conservative heuristics and may miss unusual labels. Review every suggestion before acting.

This release extracts and hardens the mapping logic from a desktop workflow. Site-specific adapters, browser state, live submission and private records are excluded. [Regression tests](test_review.py) cover bilingual labels, third parties, prefilled controls, conflicting evidence, unique options and redacted reports. AI-assisted development.
