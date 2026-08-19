# Workflow 顺序与用户输入

本文件记录 `bishu-novel` 0.3.0 的静态摘要。运行时先用 `list_workflows` 和
`get_workflow` 核对实际定义；安装 Prefix 可能变化，有效 ID 不一定以
`bishu-novel-` 开头。

## 总体顺序

| 阶段 | 本地 Workflow ID | 前置 | 主要用户输入 | 主要长期产物 |
|---|---|---|---|---|
| 世界观 | `build` | 新工作区和完整创作简报 | `premise`、`genre`、`creative_brief`、`language` | `world/world_bible.json`、`world/modules/*.json`、`meta/world_foundation.md` |
| 角色 | `character` | 世界观基础 | 同一 `premise`、`genre`、`language` | `meta/character_profiles.md`、`meta/character_voice.md` |
| 故事宏观规则 | `story-plan` | 世界观与角色档案 | 同一 `premise`、`genre`、`creative_brief`、`language` | `cache/story_plan/story_plan.json`、`meta/story_plan.md` |
| 写作风格 | `style` | 世界观与故事宏观规则 | `creative_brief`、`style_direction`（可选）、`style_skill_context`（可选） | `cache/style/style_profile.json`、`meta/style_profile.md` |
| 全书总纲 | `master-outline` | 世界观、角色、故事规划、风格 | `creative_brief`、`premise`、`genre`、`volume_count` | `outline/master_outline.md` |
| 卷纲 | `volume-outline` | 全书总纲与前置资料 | `volume_number`、`latest_chapter`、篇幅 | `outline/volume_outline_v2.md` |
| 近纲 | `near-outline` | 全书总纲、卷纲与连续性状态 | `volume_number`、`start_chapter`、`planning_chapters` | `outline/near_term_outline_v2.md` |
| 章纲 | `chapter-outline` | 全书总纲、卷纲、近纲与上一章状态 | `chapter_number`、`previous_chapter`、`target_word_count` | `story/<章节>/chapter_outline.md` |
| 叙事资产 | `narrative-assets` | 各级大纲的资产计划和上一章后验 | `chapter_number`、资产计划 | `archive/assets.json`、`story/<章节>/asset_plan.json` |
| 章节生产 | `mvp` | 全部建书资料与大纲 | 章节号、上一章号、创作意图、目标字数、写手类型、语言 | `story/<章节>/chapter.md` 及本章状态 |
| 润色 | `polish` | 已有章节正文 | 章节号、语言、执行方案 | 覆盖该章 `chapter.md`，保留自审缓存 |
| 后验 | `post-hoc` | 最终章节正文与本章生产状态 | 章节号、语言 | 本章差异文件及更新后的伏笔、债务索引 |

## 新书前置

### `build`

先由 Main 从用户输入中提取并确认十二项创作定位：核心卖点、读者承诺、主角起点、核心欲望、
初始困局、金手指循环或明确无金手指、成长路线、实力上限、目标篇幅、平台倾向、节奏密度、
情绪与驱动模式。缺少任何一项时必须追问，不能用题材默认值补齐，也不能启动 Task。

完整简报通过 `creative_brief` 传入。流程先生成 `world/modules/core_engine.json`，再并行生成
阶段地图、势力资源、因果历史、生命代价和信息秘密五个专业模块。每个模块都有独立结构校验，
失败只重做对应模块。最终整合 Agent 消除矛盾，产出唯一权威的 `world/world_bible.json`，
并渲染 `meta/world_foundation.md`。下游应以这两个最终产物为准，不直接把模块草案当权威事实。

重跑会覆盖对应世界观文件。已有章节的书若要重建世界观，应先解释连续性风险并备份工作区。

### `character`

沿用 `build` 的故事前提和题材，并读取 `world/world_bible.json`。角色不是等量生产：

- `core`：主角、核心对手、主要 POV 和对全书剧情有巨大贡献的角色，生成完整行动循环、关系、知识边界、弧线和声线。
- `long`：长期盟友、长期对手、导师、阵营代表等，生成中等详细的目标、资源、限制、关系和立场变化条件。
- `phase`：只服务某卷或支线，生成阶段目标、冲突接口、退出和回归条件。
- `scene`：只服务单一场景，生成最小行动接口和生命周期。

角色身份使用稳定的 `character_id`，深层档案保存在 `cache/character/deep/<character_id>.json`，角色改名不会破坏引用。
`character_mode` 支持 `initial_cast`、`add_character`、`refine_character` 和 `regenerate_character`。增量模式传入 `existing_skeleton`、`existing_beliefs` 和 `existing_character_ids`；精修/重生成再传入 `target_character_ids` 与当前角色档案。管线必须保留已有角色和 `user_locked_fields`，新增角色只补入关系图，未选中的角色不进入深度循环。`source`、`locked`、`version` 元数据为未来单字段抽卡修改和跨文件同步预留。

### `story-plan`

沿用同一故事前提和题材，读取世界观与角色档案，只生成宏观故事规则契约。它定义目标链、阻力循环、兑现边界、关系变化边界、信息揭示边界、连载限制和反重复规则，不生成具体卷章事件，也不生成风格档案。

### `style`

在 `story-plan` 完成后独立生成写作风格档案。用户明确的 `style_direction` 优先；若用户提供已授权的 `style_skill_context`，只抽取抽象基调、叙述人格、节奏倾向和禁忌边界，不复制其他作者的具体句子或独特表达。风格管线不得修改世界圣经、故事目标链或其他事实。

### 分层规划管线

分层规划使用四条可以独立重跑的 Workflow：

目标顺序为 `master-outline → volume-outline → near-outline → chapter-outline → narrative-assets → mvp`；`narrative-assets` 是已实现的独立 Workflow，必须通过资源目录中的定义和存档脚本运行。

`narrative-assets` 是叙事资产注册与连续性管线。它不替代任何故事导演，只接收各级大纲提交的资产计划，统一登记伏笔、债务、道具、能力、资源、地点、势力、关系和承诺，生成本章裁剪快照。正文完成后由 `post-hoc` 提交候选变化并裁决，下一章必须读取裁决后的快照。详细字段、状态、幂等规则和自定义文件映射见 `references/narrative-assets.md`。

`narrative-revision` 是书籍管理中的抽卡与综合修改管线。单卡模式只处理用户选中的信息块，综合模式可一次提交多条意见；Agent 只输出带请求编号、目标指纹和文件哈希的最小修改计划，确定性脚本负责路径白名单、版本冲突、源文件与渲染副本配对校验、原子写回和修订日志。叙事资产只能通过版本化 `asset_updates` 更新，不能直接改账本。文件名可自定义时，应在 `meta/file_roles.json` 声明实际相对路径与逻辑角色。

`master-outline` 的故事导演统筹全书“讲什么故事”、阶段节奏、主线和读者承诺；它不写具体卷章事件。
`volume-outline` 的故事导演把全书路线落实成一卷完整的阶段性故事，定义入口状态、出口状态、阶段目标、关键转折和卷末压力。
`near-outline` 的故事导演把一卷拆成多个小 arc 和可执行事件，规划数量由 `planning_chapters` 决定，不再固定为 15 章。每个事件必须带有冲突、选择、代价、结果、伏笔、角色变化、信息变化和 `time_advance`（世界时间推进），否则校验节点会退回重做。
`chapter-outline` 的故事导演把近纲任务拆成本章事件链，逐项写清时间、主角行动、意图、触发、想法、选择、代价、结果和后续动作。

旧的 `outline` 保留用于兼容已有书籍和旧任务；新书和重构后的书优先使用上述分层 Workflow。

### `outline`（兼容入口）

- `volume_number`：目标卷号。公开本地版应显式提供；不要依赖旧说明中的数据库自动查询。
- `estimated_length`：短、中、长。
- `words_per_chapter`：例如 `2000-2500`，决定单章情节密度。
- `latest_chapter`：当前实际完成的最后一章，四位数字；新书为 `0000`。

同一目标卷再次运行属于重写。开始前说明现有卷纲和近纲可能被覆盖。

## 单章生产

### `mvp`

最少核对这些创作参数：

| 参数 | 说明 |
|---|---|
| `chapter_number` | 当前章，四位数字，例如 `0012` |
| `prev_chapter` | 上一章，例如 `0011`；首章为 `0000` |
| `human_intent` | 用户对本章事件、情绪、人物选择或结尾的要求，可空 |
| `world_intent` | 世界级外力，仅在用户明确需要时填写，可空 |
| `target_word_count` | 建议范围，例如 `3000-4000` |
| `writer_type` | `single` 或当前兼容值 `muti` |
| `language` | `中文` 或 `English` |

其余 file 变量和中间变量使用 Workflow 默认值。`mvp` 会读取建书资料、大纲、上一章状态和
上一章后验，生成本章世界状态、单章指导、角色状态、分镜、裁剪上下文和正文。若同章
`chapter.md` 已存在，本次运行会覆盖它。

### `polish`

完整润色包含自审、人文化处理和专业润色，并覆盖原 `chapter.md`。当前定义还提供“仅检查”
执行方案；使用方案前以实际 definition 为准。两种路径都只使用 Core 已配置的模型和本地文件，
不依赖额外的 AI 检测服务。

润色原则上只改表达，不改情节事实。若最终正文的事件、角色状态、伏笔或信息边界发生变化，
后续必须重新做 `post-hoc`。

### `post-hoc`

读取最终章节正文与本章生产状态，观察偏差并裁决世界、故事、角色差异，同时合并伏笔和
叙事债务索引。完成后才能让下一章可靠读取上一章的连续性结果。

## 推进判断

| 已验证状态 | 下一步 |
|---|---|
| 工作区为空 | `build` |
| 有世界观，无角色档案或声音锚 | `character` |
| 有角色，无故事宏观规则 | `story-plan` |
| 有故事宏观规则，无风格档案 | `style` |
| 有故事规划和风格档案，无全书总纲 | `master-outline` |
| 有全书总纲，无目标卷纲 | `volume-outline` |
| 有目标卷纲，无近期阶段规划 | `near-outline` |
| 有近期规划，无目标章章纲 | `chapter-outline` |
| 章纲完成且建书资料完整 | 对目标章运行 `mvp` |
| 章节正文完成，用户需要文字打磨 | 可选 `polish` |
| 最终正文完成，但本章差异文件缺失 | `post-hoc` |
| 本章后验完成 | 下一章 `chapter-outline`；需要新卷时先 `volume-outline` |

文件存在但为空不算完成。Task completed 但关键长期文件缺失也不算完成。
