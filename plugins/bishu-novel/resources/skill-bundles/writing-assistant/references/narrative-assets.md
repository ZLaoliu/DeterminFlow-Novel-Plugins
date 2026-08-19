# 叙事资产注册与连续性管线

## 目标与边界

长篇写作中，伏笔、承诺、道具、能力、资源、地点、势力、关系和未解决问题不能只存在于正文或某一次 Agent 回复中。本管线把这些内容作为可追踪的“叙事资产”管理，保证它们能从总纲一路传递到正文，并在章节后验后得到事实确认。

本管线只负责资产登记、计划、状态变更、冲突记录和快照渲染，不负责决定全书主题、卷章事件或写作风格：故事导演提交计划，章节生产读取快照，后验根据正文证据裁决实际变化，唯一存档脚本原子写入权威索引。

## 资产分类

`archive/assets.json` 是唯一权威索引。每条记录必须有稳定 `id`，不能用显示名称作为引用。

| 类型 | 用途 | 典型状态 |
|---|---|---|
| `hook` | 伏笔、悬念、秘密线索、章节钩子 | `planned`、`active`、`resolved` |
| `debt` | 已向读者或角色作出的承诺、未解决问题 | `planned`、`active`、`resolved` |
| `item` | 物品、道具、装备、关键材料 | `planned`、`active`、`spent`、`lost` |
| `ability` | 能力、技能、金手指子能力及其限制 | `planned`、`active`、`depleted`、`retired` |
| `resource` | 货币、名额、材料、情报额度等可消耗资源 | `active`、`depleted` |
| `knowledge` | 角色知道或不知道的事实、身份和秘密 | `planned`、`known`、`sealed`、`invalidated` |
| `location` | 会反复影响剧情的地点及其状态 | `active`、`sealed`、`destroyed` |
| `faction` | 势力、组织、阵营及其目标 | `active`、`weakened`、`disbanded` |
| `relationship` | 角色、角色与势力之间的关系状态 | `active`、`broken`、`transformed` |
| `promise` | 核心卖点对应的读者承诺和主线目标 | `active`、`fulfilled`、`violated` |
| `risk` | 尚未解决且会产生后果的风险 | `active`、`resolved`、`expired` |
| `rule` | 临时规则、限制、冷却或特殊条件 | `active`、`expired` |

重要性分为 `core`、`major`、`supporting`、`minor`。核心和主要资产必须有计划动作与回收窗口；阶段性资产可以只保留最小接口，但不得没有来源和退出条件。

## 权威数据与文件

```text
archive/
  assets.json                  # 全部资产的权威当前状态
  asset_events.json            # 所有状态变化的追加日志
  hooks.json                   # 旧版兼容投影
  debts.json                   # 旧版兼容投影
meta/
  narrative_assets.md          # 全量可读快照
  active_assets.md             # 供 Agent 阅读的活跃资产
  chapter_asset_brief.md       # 当前章裁剪上下文
story/<chapter>/
  asset_plan.json              # 章纲计划动作
  asset_candidates.json        # 正文/Observer 提取的候选变化
  asset_reconciliation.json    # 后验裁决结果
  asset_snapshot.md            # 本章结束状态快照
```

文件名是逻辑角色的默认路径，不是不可变协议。若用户自定义文件名，工作区元数据必须记录“逻辑角色 → 实际相对路径”映射；Workflow 和脚本读取逻辑角色。JSON 是机器权威源，Markdown 只是渲染结果，不能只编辑 Markdown。

## 最小字段契约

```json
{
  "id": "asset_hook_0001",
  "type": "hook",
  "subtype": "identity_mystery",
  "name": "旧钥匙的来历",
  "description": "主角得到一把暂时无法使用的旧钥匙",
  "status": "active",
  "importance": "core",
  "scope": "book",
  "source": {"workflow": "chapter-outline", "chapter": "0003", "path": "story/0003/chapter_outline.json"},
  "planned": {"plant_range": ["0003", "0005"], "payoff_range": ["0015", "0020"]},
  "actual": {"plant_chapter": "0003", "payoff_chapter": null},
  "owner_ids": ["char_protagonist"],
  "related_asset_ids": [],
  "single_use": false,
  "uses_total": null,
  "uses_remaining": null,
  "last_updated_chapter": "0003",
  "evidence": [],
  "version": 1,
  "user_locked_fields": []
}
```

计划字段不能直接改变实际状态。`planned` 表示导演希望发生，`actual` 只能由后验根据正文证据填写。资产不能物理删除；结束后转为 `resolved`、`spent`、`depleted`、`retired` 或 `archived`，以便追溯和防止重复注册。

## 生命周期与动作

统一动作：`register` 注册、`plant` 埋设/首次展示、`reveal` 揭示、`use` 使用、`upgrade` 升级、`transfer` 转移、`consume` 消耗、`deplete` 耗尽、`resolve` 回收/兑现、`invalidate` 失效、`retire` 注销、`conflict` 冲突。

每个事件记录 `event_id`、`asset_id`、`chapter`、`action`、`before`、`after`、`evidence`、`source` 和 `confidence`。事件追加写入，提交前按 `event_id` 去重，并按“读取旧索引 → 校验版本 → 原子替换 → 渲染快照”执行，避免并行节点覆盖。

一次性道具设置 `single_use=true`，章纲只提出 `use` 计划；正文确实使用后，后验才标为 `spent`。有次数能力或资源记录 `uses_total`、`uses_remaining`、`cooldown` 和限制条件，后验确认实际使用次数后再扣减。非一次性资产版本化更新持有者、位置、损耗、冷却、强度或立场。伏笔、债务、承诺回收后保留历史并变为 `resolved`，不能静默删除。

## 各阶段职责与顺序

```text
总纲/卷纲 → 长期资产计划
近纲       → 阶段窗口与动作计划
章纲       → story/<chapter>/asset_plan.json
资产管线   → 注册、编号、去重、生成裁剪快照
mvp        → 读取快照和本章动作，生成正文
post-hoc   → 提取候选、裁决事实、提交事件
下一章     → 读取后验后的新快照
```

1. **总纲和卷纲**：登记贯穿全书的核心伏笔、主线承诺、核心能力、关键道具、长期势力和终局回收窗口，只写方向和范围，不强行填具体章号。
2. **近纲**：把核心资产分配到阶段，明确埋设、升级、使用、转移和回收区间；检查每个阶段是否有资产推进。
3. **章纲**：引用已有 `asset_id`，输出本章动作、位置、预期结果、失败分支和是否一次性；新内容作为注册候选，不能直接写全局索引。
4. **资产管线**：在 `mvp` 前合并计划、分配稳定 ID、去重并生成 `chapter_asset_brief.md`；同名但语义不确定时标为 `conflict`。
5. **章节生产**：所有导演和写手读取同一裁剪快照，只能执行批准动作；正文中出现的变化先作为候选，不直接改权威文件。
6. **后验**：Observer 提取候选，Arbiter 综合正文、章纲、世界和角色差异作最终裁决，写入 `asset_reconciliation.json`，更新索引、事件日志、兼容 hooks/debts 投影和快照。
7. **下一章门禁**：没有本章后验或资产快照时，不允许生成下一章章纲；冲突资产必须显式处理或交用户确认。

## 防遗漏与质量门禁

- 核心/主要资产必须有稳定 ID、来源、状态、后续动作或退出条件。
- `planned` 不能被当作正文既成事实；`active` 必须有正文或后验证据。
- 章纲动作必须引用存在的 ID；未知 ID、负剩余次数、同章重复消耗、超出限制、循环引用和正文冲突直接退回。
- 回收窗口已过仍为 `active` 的内容列入逾期报告；不能为了消除报告而删除资产。
- Agent 只能提交结构化候选，唯一写入口是资产存档脚本；所有提交按事件 ID 和版本号幂等，可按章节重放。

## 旧索引与抽卡修改

旧版 `hooks.json`、`debts.json` 保留为投影，不能反向覆盖 `assets.json`。抽卡修改按 `asset_id` 和目标字段定位单字段，必须经 `narrative-revision` 的版本校验后通过同一资产事件链同步 JSON、Markdown、计划和受影响章节上下文；不得直接补丁资产账本。

## 推荐实施顺序

1. 扩展 `local_archive`：资产索引、事件日志、幂等合并、投影和快照渲染。
2. 使用已提供的 `narrative-assets` Workflow，接收总纲/卷纲/近纲/章纲的资产计划。
3. `chapter-outline` 产出中的 hook/foreshadowing 作为资产候选来源，由资产管线生成并校验 `asset_plan.json`；`mvp` 读取裁剪快照输入。
4. 扩展 `post-hoc` 的 Observer/Arbiter 输出和正式资产裁决，保留旧 hooks/debts 字段兼容。
5. 最后再把书籍管理页面接到权威索引和事件历史，不做只读 Markdown 的独立编辑入口。
