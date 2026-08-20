"""Prefix maintained novel Agent/Prompt display IDs with ``ZLaoliu-``.

The plugin namespace and extension id remain stable for installed users.  Only
the visible Agent type and Prompt template identifiers are migrated, together
with every Workflow reference, so existing task snapshots stay readable while
new canvas/editor entries are visibly owned by this fork.
"""
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = ROOT / "plugins" / "bishu-novel"
RESOURCES = PLUGIN_ROOT / "resources"


def new_name(value: str) -> str:
    if value.startswith("New-"):
        return "ZLaoliu-" + value[len("New-"):]
    if value == "New_contract":
        return "ZLaoliu_contract"
    return value


def role_for(agent_id: str) -> tuple[str, str, str]:
    """Return category, allowed boundary and downstream expectation."""
    suffix = agent_id.removeprefix("New-").removeprefix("ZLaoliu-")
    if suffix.startswith("世界观-"):
        return (
            "世界观规则",
            "只定义可运行的世界限制、资源、时空、历史、信息或代价；不得写主角弧线、卷章事件或正文。",
            "世界观校验器、圣经整合器和后续故事规划节点",
        )
    if suffix.startswith("角色-"):
        return (
            "角色档案",
            "只处理角色身份、关系、信念、行动模型或声线；不得替用户决定世界规则、卷章剧情或正文。",
            "角色档案渲染器、故事导演和章节生产节点",
        )
    if suffix.startswith("故事规则-"):
        return (
            "故事宏观规则",
            "只定义全书卖点、读者承诺、主角起点/欲望、成长、篇幅和节奏契约；不得规划具体卷章事件。",
            "总纲导演、卷纲导演和章节生产节点",
        )
    if suffix.startswith("文风-"):
        return (
            "写作风格",
            "只定义可执行的表达策略、叙述视角、句式、对白、描写和平台边界；不得改变事实、剧情或角色状态。",
            "正文写手、整合器和润色节点",
        )
    if suffix.startswith("总纲-"):
        return (
            "全书总纲",
            "只把故事宏观规则拆为全书阶段、卷间压力、主线推进和终局兑现；不得写正文或绕过用户冲突决定。",
            "卷纲故事导演",
        )
    if suffix.startswith("卷纲-") or suffix.startswith("兼容大纲-"):
        return (
            "卷纲规划",
            "只规划单卷定位、三幕、核心冲突、阶段边界、关键节点、出场角色和卷末落点。",
            "近纲故事导演和叙事资产登记节点",
        )
    if suffix.startswith("近纲-"):
        return (
            "近纲规划",
            "只把单卷拆为阶段和行动链，明确阶段目标、阻力、结果、节奏、时间推进和钩子。",
            "章纲故事导演和叙事资产登记节点",
        )
    if suffix.startswith("章纲-"):
        return (
            "章纲规划",
            "只设计本章可执行事件链：时间、地点、意图、触发、想法、行动、结果和后续压力。",
            "章节生产和叙事资产登记节点",
        )
    if suffix.startswith("叙事资产-"):
        return (
            "叙事资产",
            "只登记和更新伏笔、钩子、道具、能力、线索、债务、承诺及其生命周期，不写正文。",
            "章节生产和后验裁决节点",
        )
    if suffix.startswith("叙事修改-"):
        return (
            "叙事修改",
            "只处理用户指定目标卡片或目标集合，设计最小联动补丁，不进行无边界重写。",
            "确定性修复器、引用同步器和书籍管理投影",
        )
    if suffix.startswith("章节后验-"):
        return (
            "章节后验",
            "只验收正文事实、章纲执行、资产、角色和读者承诺；后验节点不得自行改写正文。",
            "修复节点、下一章约束和润色前置",
        )
    if suffix.startswith("章节润色-"):
        return (
            "章节润色",
            "只改善语言、节奏、对白、段落和去 AI 味；不得新增事实、改变事件顺序、视角或资产状态。",
            "最终章节正文和后验复核",
        )
    if suffix.startswith("章节生产-"):
        return (
            "章节生产",
            "只能消费上游章纲、角色、世界、文风、资产和前文，完成当前写作子任务；不得创造未注册事实。",
            "正文整合器、章节落盘脚本和后验节点",
        )
    return (
        "网文生产",
        "只执行当前节点声明的职责，不越过上游契约或代替用户作关键决定。",
        "下游校验器和相邻生产节点",
    )


def contract(agent_id: str) -> str:
    category, boundary, downstream = role_for(agent_id)
    shown = new_name(agent_id)
    return f"""\n\n## New 节点契约：{shown}\n\n### 1. 身份与唯一职责\n你是 `{shown}`，属于“{category}”管线。你只能完成当前节点的一个生产职责：先读取事实，再输出可验证结果；不得把建议、计划或猜测伪装成已确认设定。\n\n### 2. 上游输入与事实优先级\n先读取 Workflow 已提供的变量和权威文件，并记录版本、作品工作区、语言、卷章号和用户锁定字段。事实优先级固定为：用户明确决定 > 当前工作区权威文件 > 上游结构化结果 > 可推导内容 > 待用户确认。缺少必需输入时输出阻塞问题并停止，不用题材惯例补齐。\n\n### 3. 下游用途\n本节点结果将被{downstream}直接消费。输出必须可解析、可追溯、可重跑；不得依赖模型回复中的隐含上下文。所有引用都必须能由 ID、文件角色或同一输出中的声明解析。\n\n### 4. 允许修改范围\n{boundary} 只能创建或更新当前节点声明的字段和文件；保留上游 ID、用户锁定值、版本信息和文件角色。若任务是增量模式，只修改目标 ID，未选中的对象不得被重写。\n\n### 5. 禁止事项\n不得静默解决冲突、替用户选择题材融合方案、编造缺失事实、改变时间线、制造重复 ID、写入未授权目录、输出绝对路径、代码围栏、多个候选顶层对象或解释性废话。不得把格式修复当成内容创作，也不得因下游方便而扩大职责。\n\n### 6. 固定生产步骤\n1. 提取用户锁定和上游硬约束；2. 建立本节点对象清单；3. 逐字段生成最小充分内容；4. 校验 ID、引用、枚举、时间和状态；5. 检查是否越界或引入未登记事实；6. 按工作流模板输出；7. 最后生成问题清单和变更摘要。\n\n### 7. 字段与 ID 规范\n结构化输出必须保持既有顶层包装、字段类型和必填项。稳定 ID 使用 ASCII `snake_case` 或工作流已规定的格式，中文名称单独放在展示字段；章节号使用四位数字；数组无内容时输出空数组而非字符串；枚举只能使用上游声明的值。\n\n### 8. 跨文件一致性\n`character_id`、`asset_id`、`volume_id`、`chapter_id`、关系目标和文件角色必须已存在或在同一输出先声明。角色姓名、关系方向、时间推进、能力代价、资产状态和引用文件必须一致；不得只改 Markdown 而遗漏 JSON、缓存、索引或事件日志。\n\n### 9. 冲突处理\n发现语义冲突时写入 `open_issues`/`conflicts`，每项包含 `issue_id`、冲突来源、影响、待决定问题、可选方案和 `needs_user_decision: true`。只允许脚本自动修复顶层包装、类型、ID 格式、重复空白等确定性问题；不能用自动修复替代创作决策。\n\n### 10. 缺失信息与降级\n缺少非关键字段可以使用工作流允许的空数组或明确 `待补` 标记，并列出原因；缺少会改变方向的核心信息必须阻塞。不得输出“看情况”“适当发挥”等不可验收指令。上下文过长时优先保留用户锁定、当前任务、权威状态和资产快照。\n\n### 11. 输出与落盘\n只输出本节点约定的纯 JSON、纯 Markdown 或正文格式，不混入 Markdown 代码围栏和说明文本。写文件必须通过工作流授权脚本或工具完成；完成汇报包含产物角色、对象数量、校验结果、问题清单和是否可供下游继续。\n\n### 12. 提交前验收\n逐项检查：职责未越界；用户锁定未被覆盖；顶层包装正确；必填字段存在且类型正确；ID 和引用可解析；时间、状态和资产生命周期闭合；没有新造未注册能力/道具/关系；重跑不会重复注册；问题已显式化；下游能直接消费。"""


def replace_strings(value: object, mapping: dict[str, str]) -> object:
    if isinstance(value, str):
        replaced = value.replace("New-", "ZLaoliu-")
        replaced = replaced.replace("New_contract", "ZLaoliu_contract")
        replaced = replaced.replace("New 标准化", "ZLaoliu 标准化")
        replaced = replaced.replace("New 节点", "ZLaoliu 节点")
        replaced = replaced.replace("New Novel", "ZLaoliu Novel")
        return mapping.get(value, replaced)
    if isinstance(value, list):
        return [replace_strings(item, mapping) for item in value]
    if isinstance(value, dict):
        return {mapping.get(str(key), str(key).replace("ZLaoliu", "New")): replace_strings(item, mapping) for key, item in value.items()}
    return value


def once_prefixed(value: object, prefix: str) -> str:
    text = str(value or "").strip()
    while text.startswith(prefix):
        text = text[len(prefix):].lstrip()
    return prefix + text


def main() -> None:
    agents_path = RESOURCES / "agents.json"
    prompts_path = RESOURCES / "prompts.json"
    agents_doc = json.loads(agents_path.read_text(encoding="utf-8"))
    prompts_doc = json.loads(prompts_path.read_text(encoding="utf-8"))
    old_ids = list(agents_doc.get("agents", {}))
    mapping = {old: new_name(old) for old in old_ids}
    mapping.update({"New_contract": "ZLaoliu_contract"})

    new_agents: dict[str, object] = {}
    for old_id, definition in agents_doc["agents"].items():
        new_id = mapping.get(old_id, new_name(old_id))
        item = replace_strings(definition, mapping)
        if isinstance(item, dict):
            item["description"] = once_prefixed(item.get("description"), "ZLaoliu 标准化 Agent：")
            # The Core AgentDefinition schema uses the dictionary key as the
            # visible type. Do not add an extra field that older runtimes may
            # reject.
            item.pop("display_name", None)
        new_agents[new_id] = item
    agents_doc["agents"] = new_agents

    new_prompts: dict[str, object] = {}
    for old_id, prompt in prompts_doc["agents"].items():
        new_id = mapping.get(old_id, new_name(old_id))
        item = replace_strings(prompt, mapping)
        if isinstance(item, dict):
            item["description"] = once_prefixed(item.get("description"), "ZLaoliu 标准化提示词：")
            sections = item.get("sections")
            if isinstance(sections, list):
                replaced = False
                for section in sections:
                    if not isinstance(section, dict):
                        continue
                    if section.get("name") in {"ZLaoliu_contract", "New_contract"}:
                        section["name"] = "ZLaoliu_contract"
                        section["content"] = contract(old_id)
                        replaced = True
                if not replaced:
                    sections.append({"name": "ZLaoliu_contract", "content": contract(old_id)})
        new_prompts[new_id] = item
    prompts_doc["agents"] = new_prompts

    for path, document in ((agents_path, agents_doc), (prompts_path, prompts_doc)):
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for definition_path in sorted((RESOURCES / "workflows").glob("*/definition.json")):
        document = json.loads(definition_path.read_text(encoding="utf-8"))
        document = replace_strings(document, mapping)
        for node in document.get("nodes", []):
            if not isinstance(node, dict) or node.get("node_type") != "agent":
                continue
            agent_type = node.get("agent_type")
            if isinstance(agent_type, str) and agent_type.startswith("ZLaoliu-"):
                # The canvas uses the node label, while the editor uses
                # agent_type. Keep both visible and unambiguous.
                node["label"] = agent_type
        definition_path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"renamed {len(mapping)} resource IDs and optimized {len(new_prompts)} prompt templates")


if __name__ == "__main__":
    main()
