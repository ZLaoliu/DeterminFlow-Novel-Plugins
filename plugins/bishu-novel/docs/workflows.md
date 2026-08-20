# ZLaoliu Novel Workflows

本插件交付 13 条生产 Workflow。它们使用包内本地 ID，加载时由 DeterminFlow Core 的
Resource Resolver（资源解析器）映射为最终 ID；插件代码不拼接资源前缀。

| Workflow | 主要阶段 | 主要落盘内容 |
|---|---|---|
| `build` | 创作简报校准、核心引擎、五模块并行、逐模块校验、世界圣经整合 | `world/world_bible.json`、`world/modules/` 与 `meta/world_foundation.md` |
| `character` | 角色骨架、信念、深层维度、声音 | 角色 JSON 与角色档案 |
| `story-plan` | 故事宏观规则契约、目标与节奏边界校验 | `cache/story_plan/story_plan.json`、`meta/story_plan.md` |
| `style` | 用户指定风格、授权文风 Skill 抽象与题材边界 | `cache/style/style_profile.json`、`meta/style_profile.md` |
| `master-outline` | 全书故事导演、长期路线、节奏和读者承诺 | `cache/master_outline/master_outline.json`、`outline/master_outline.md` |
| `volume-outline` | 本卷故事导演、卷内阶段和卷末落点 | `cache/volume_outline/volume_outline.json`、`outline/volume_outline_v2.md` |
| `near-outline` | 卷内故事导演、小 arc 和章节事件链 | `cache/near_outline/near_outline.json`、`outline/near_term_outline_v2.md` |
| `chapter-outline` | 本章故事导演、连续事件链和章末压力 | `story/<章节>/chapter_outline.json`、`story/<章节>/chapter_outline.md` |
| `narrative-assets` | 本章叙事资产登记、去重、编号与快照 | `archive/assets.json`、`archive/asset_events.json`、`story/<章节>/asset_plan.json` |
| `narrative-revision` | 单卡抽卡与跨卡综合修改，版本校验后同步资料 | `cache/revision/`、`archive/revision_events.json` |
| `outline` | 旧版卷纲、近纲兼容入口 | `outline/volume_outline.md`、`outline/near_term_outline.md` |
| `mvp` | 世界状态、导演、角色状态、写手、整合 | 章节正文与中间状态 |
| `post-hoc` | 章节观察、裁决、状态回写 | 世界/角色差异、伏笔与债务 |
| `polish` | 自审、两阶段润色 | 新的章节正文版本 |

新书建议按 `build` → `character` → `story-plan` → `style` → `master-outline` → `volume-outline` → `near-outline` → `chapter-outline` 建立生产前置。单章循环建议按
`chapter-outline` → `narrative-assets` → `mvp` → 可选 `polish` → `post-hoc` 执行，再进入下一章。若先做 `post-hoc`、后续润色又
改变了情节事实，应重新运行该章 `post-hoc`，避免连续性状态与最终正文不一致。

## 资源边界

- `resources/agents.json` 与 `resources/prompts.json` 只包含以上 Workflow 实际引用的资源。
- `resources/script-library/` 只包含生产流程使用的确定性脚本。
- Workflow Node 类型由 Core 提供，Plugin 只组合现有 Node。

## 世界观重构契约

`build` 不再从一句题材创意直接扩写百科式世界观。Main 必须先确认十二项 `creative_brief`
字段，缺项时追问用户，不能自行采用题材默认值。核心引擎通过后，阶段地图、势力资源、因果
历史、生命代价、信息秘密五个模块并行生成；每个模块由独立脚本校验，失败只打回对应 Agent。

`world/modules/*.json` 是可追溯草案。整合 Agent 负责消除模块冲突并产出
`world/world_bible.json`，该文件和渲染后的 `meta/world_foundation.md` 才是下游权威输入。

`story-plan` 只定义全书叙事限制，不写具体卷章事件、章节号、场景或正文风格；`style` 只定义基调、叙述人格、参考系和创作边界，不得改写世界事实与故事契约。用户提供的文风 Skill 只能作为抽象风格输入，禁止复制原作者的具体表达。

## 运行前置

为同一本书运行不同 Workflow 时，必须填写相同的 `workspace_override`。本地存档脚本会
检查前置文件、构建章节上下文并保存结构化索引，不连接数据库，也不需要书籍 ID。

Agent Definition 不声明模型，Workflow 也不设置 `model_override`，因此所有 Agent Node
继承 Core `agents_config.json` 中的 `main.model`。每个 Agent Node 仍使用独立会话、
模型参数和工具权限，脚本节点负责确定性转换与本地落盘。

## Chat Main 协作

插件随包提供 `writing-assistant` Skill，安装后有效 ID 通常为
`bishu-novel-writing-assistant`；若安装时覆盖了资源 Prefix，应以 `get_skills` 返回的
实际 ID 为准。该 Skill 默认加入 Core `default` 组并开启自动注入；用户可以在 Skill
页面覆盖这一默认值。它要求 Main 在操作前读取实际 Workflow 定义，并以写作助手和工作流
主管的身份帮助用户选择流程、收集必要创作输入、监督 Task 和核验文件结果。

Chat Main 的 `create_and_attach_task` 不直接接收 `workspace_override`。为了让八条 Workflow
共享同一本书，同一 Main 会话内应使用 `workspace_mode=named_shared`，并为这本书的每个
Task 复用相同 `workspace_ref`。`named_shared` 以 Main 会话隔离，新会话不能只凭同名
`workspace_ref` 连接旧目录；跨会话使用应继续原会话，或由 Web/API 复用同一个
`workspace_override`。
