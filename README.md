# DOHIB Community Boards · DOHIB 社区榜单

社区榜单由社区通过 GitHub PR 投递。站长合并即表示审核通过，合并后的数据随 DOHIB 静态快照发布，不会实时更新。**社区投递，未经 DOHIB 验证；不纳入 DOHIB 指数。** CI 通过仅说明格式合规，不代表数据或授权已获认可。

## 投递步骤

1. Fork 本仓库，复制 [模板](templates/board.json) 到 `boards/<id>.json`，替换所有占位内容。为同一榜单更新期次时编辑原 ID 文件，另起榜单时用新 ID。一份文件一个榜单。
2. 按 [数据 schema v1](schema/board.schema.json) 填写，并任选图表白名单中的图表。数据和说明以 UTF-8 JSON 提交，单个文件至多 2 MiB。
3. 本地执行 `python -m pip install -r scripts/requirements.txt` 和 `python scripts/validate.py`，然后向 `main` 提 PR，填写来源、方法、授权声明。投稿 PR 只修改 `boards/*.json`；格式、CI 或站规建议请先开 Issue 或 Discussion。
4. 提交者须有权再分发数据，附授权出处及所需署名；只提供来源链接不等于已获授权。请勿提交敏感数据、密钥或个人信息。

| 字段 | 要求 |
| --- | --- |
| `id`、`title`、`topic`、`submitter` | 唯一小写短标识（与文件名一致）、榜单名、主题、投递者署名 |
| `schemaVersion`、`period`、`updatedAt` | 格式版本 1、期次或数据覆盖时段、最后更新时间（UTC 公历日期 `YYYY-MM-DD`） |
| `methodology`、`sources`、`license` | 评分方法及局限、可追溯 HTTPS 来源、许可证标识/链接/授权声明 |
| `unit`、`rankingDirection` | 分数单位；高分优先或低分优先 |
| `rows` | 排名、模型名/版本和数值分数；可选 `modelId`（若有 DOHIB 模型 ID，可用于候选关联）与多维度数值 |
| `dimensions` | 可选。维度键映射到标签与单位；每行只填写实际有数据的维度，不把缺失当作 0 |
| `charts` | 一至四项，仅支持下列类型及维度映射；`score` 是保留的总分键 |

排名从 1 起，分数相同必须并列，下一名跳过相应名次，例如 1、1、3；行顺序必须符合声明的评分方向。分数为有限数值，不加百分号等单位字符串。模型缺数据时，不报那项维度；主站不能为缺测项补造数值。

| 图表 | 类型 | 维度映射 |
| --- | --- | --- |
| 柱状图 | `bar` | `metric` 指向总分或一个维度 |
| 帕累托图 | `pareto` | `metric` 指向非负且可加的量；已填数值至少有一项为正 |
| 雷达图 | `radar` | `metrics` 列出 3–8 个具有可比较量纲的不同指标 |
| 散点图 | `scatter` | `x` 和 `y` 指向两个不同指标 |

主站统一渲染和配色。只接受结构化数据和上表的图表配置；不接受自定义 CSS、JS、HTML、图片榜单，也不接受脚本或外链图片作为渲染配置。方法与标签都是普通文本。

## Synthetic example

[示例榜单](examples/synthetic-example.json) 的两个模型和数值均为虚构：Example Model A 固定赋值 70 分，Example Model B 固定赋值 60 分，按分数降序排为第 1、2 名，仅演示格式，不在 `boards/` 发布。示例数据为 CC0 1.0，不含第三方评测结果。

## Maintainers

`community-board/trusted-validation` is the required commit status for `main`. The default-branch gate independently reads PR blobs and applies the trusted validator; it never checks out or executes PR code. Changes to CI or the schema cannot pass as data-only submissions.

Routine submissions must stay data-only. To update the schema or validation policy, the site owner must review an isolated maintenance change and explicitly manage the protected status requirement for that change, restoring the requirement immediately afterward. Never grant ordinary contributors an exemption.
