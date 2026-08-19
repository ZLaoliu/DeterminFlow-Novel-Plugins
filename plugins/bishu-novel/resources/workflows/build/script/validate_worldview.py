"""Validate worldbuilding contracts and request a targeted module retry."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


SCHEMAS = {
    "core_engine": {
        "root": "core_engine",
        "required": ["essence", "creative_contract", "world_rules", "world_pressure_points", "writer_constraints"],
        "lists": ["world_pressure_points", "writer_constraints"],
    },
    "stage_map": {
        "root": "stage_map",
        "required": ["essence", "starting_stage", "stage_ladder", "key_locations", "mobility_rules", "environment_texture"],
        "lists": ["stage_ladder", "key_locations", "mobility_rules"],
    },
    "factions_resources": {
        "root": "factions_resources",
        "required": ["essence", "status_ladder", "forces", "resource_economy", "advancement_channels", "conflict_matrix", "daily_pressure"],
        "lists": ["status_ladder", "forces", "resource_economy", "advancement_channels", "conflict_matrix"],
    },
    "history_culture": {
        "root": "history_culture",
        "required": ["essence", "causal_history", "living_customs", "value_conflicts", "economy_context", "everyday_slice", "optional_modules"],
        "lists": ["causal_history", "living_customs", "value_conflicts", "optional_modules"],
        "allow_empty": ["optional_modules"],
    },
    "life_costs": {
        "root": "life_costs",
        "required": ["essence", "cost_model", "injury_and_recovery", "death_rules", "scarcity", "failure_consequences", "stakes_ladder", "optional_biology"],
        "lists": ["cost_model", "scarcity", "failure_consequences", "stakes_ladder", "optional_biology"],
        "allow_empty": ["optional_biology"],
    },
    "information_mysteries": {
        "root": "information_mysteries",
        "required": ["essence", "mystery_layers", "information_channels", "information_barriers", "verification_rules", "rumor_rules", "reveal_rules", "suspense_loops"],
        "lists": ["mystery_layers", "information_channels", "information_barriers", "verification_rules", "reveal_rules", "suspense_loops"],
    },
    "world_bible": {
        "root": "world_bible",
        "required": ["essence", "creative_contract", "world_rules", "stage_map", "factions_resources", "history_culture", "life_costs", "information_mysteries", "cross_module_rules", "world_pressure_points", "integration_notes"],
        "lists": ["cross_module_rules", "world_pressure_points", "integration_notes"],
    },
}

PLACEHOLDERS = {"待定", "未知", "未填写", "暂无", "todo", "tbd", "unknown", "string", "null"}
BRIEF_FIELDS = [
    "core_selling_point", "reader_promise", "protagonist_start", "core_desire",
    "initial_predicament", "golden_finger_cycle", "growth_route", "power_ceiling",
    "target_length", "platform_tendency", "pace_density", "story_drive",
]
ITEM_FIELDS = {
    "core_engine": {
        "world_pressure_points": ["source", "pressure", "choice_space", "consequence"],
    },
    "stage_map": {
        "stage_ladder": ["stage", "entry_threshold", "main_resources", "dominant_forces", "conflict_type", "visual_identity", "exit_condition"],
        "key_locations": ["name", "stage", "function", "opportunity", "risk", "controlling_force"],
        "mobility_rules": ["route", "time_cost", "resource_cost", "restriction"],
    },
    "factions_resources": {
        "status_ladder": ["level", "privilege", "burden", "entry_gate"],
        "forces": ["name", "goal", "base_of_power", "resources", "entry_gate", "opportunity_for_protagonist", "threat_to_protagonist"],
        "resource_economy": ["resource", "source", "use", "scarcity", "competition"],
        "advancement_channels": ["channel", "requirements", "price", "who_blocks_it"],
        "conflict_matrix": ["side_a", "side_b", "incompatible_interest", "escalation_trigger"],
    },
    "history_culture": {
        "causal_history": ["event", "cause", "current_effect", "beneficiaries", "victims"],
        "living_customs": ["custom", "who_follows", "social_consequence", "conflict_value"],
        "value_conflicts": ["value_a", "value_b", "social_fault_line"],
        "optional_modules": ["module", "relevance", "content", "story_use"],
    },
    "life_costs": {
        "cost_model": ["action", "immediate_cost", "accumulated_cost", "recovery", "hard_limit"],
        "scarcity": ["scarce_item", "why_scarce", "who_controls_it", "conflict_created"],
        "failure_consequences": ["failure", "personal_cost", "social_cost", "future_pressure"],
        "stakes_ladder": ["level", "at_risk", "credible_loss"],
        "optional_biology": ["rule", "difference_from_reality", "story_use"],
    },
    "information_mysteries": {
        "mystery_layers": ["question", "public_belief", "hidden_truth", "who_knows", "reveal_boundary", "false_leads", "cost_of_knowing"],
        "information_channels": ["channel", "speed", "reach", "distortion"],
        "information_barriers": ["barrier", "beneficiary", "bypass_cost"],
        "verification_rules": ["claim_type", "verification_method", "cost"],
        "reveal_rules": ["rule", "fair_clue", "forbidden_shortcut"],
        "suspense_loops": ["loop", "question_refresh", "payoff_type"],
    },
    "world_bible": {
        "world_pressure_points": ["source", "pressure", "choice_space", "consequence"],
    },
}


def is_empty(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        normalized = value.strip().lower()
        return not normalized or normalized in PLACEHOLDERS
    if isinstance(value, (list, dict)):
        return not value
    return False


def _normalise_document(path: Path, schema_name: str) -> list[str]:
    """Repair only deterministic JSON shape mistakes before validating.

    Agents occasionally add a prose wrapper or put the root object beside
    metadata.  Moving the known document body into the required root is safe;
    this function never invents missing world facts.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, dict):
        return []
    root = SCHEMAS[schema_name]["root"]
    changed = False
    body = data.get(root)
    if isinstance(body, dict):
        extras = {k: v for k, v in data.items() if k != root}
        if extras:
            # Preserve useful schema fields accidentally emitted at top level.
            for key, value in extras.items():
                if key in SCHEMAS[schema_name]["required"] or key in SCHEMAS[schema_name]["lists"]:
                    body.setdefault(key, value)
            data = {root: body}
            changed = True
    elif root not in data:
        # Some models emit the body directly and omit the wrapper.
        known = set(SCHEMAS[schema_name]["required"]) | set(SCHEMAS[schema_name]["lists"])
        if known.intersection(data):
            data = {root: data}
            changed = True
    if changed:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return ["已自动归一化 JSON 顶层结构"]
    return []


def validate(path: Path, schema_name: str) -> list[str]:
    if not path.is_file():
        return [f"缺少文件 {path.as_posix()}"]
    _normalise_document(path, schema_name)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"JSON 无法读取: {exc}"]

    errors: list[str] = []
    schema = SCHEMAS[schema_name]
    if not isinstance(data, dict) or set(data) != {schema["root"]}:
        return [f"顶层必须且只能包含 {schema['root']}"]
    body = data[schema["root"]]
    if not isinstance(body, dict):
        return [f"{schema['root']} 必须是对象"]
    for key in schema["required"]:
        if key not in body:
            errors.append(f"缺少字段 {key}")
        elif key not in schema.get("allow_empty", []) and is_empty(body[key]):
            errors.append(f"字段 {key} 为空或仍是占位词")
    for key in schema["lists"]:
        if key in body and not isinstance(body[key], list):
            errors.append(f"字段 {key} 必须是数组")
    for key, fields in ITEM_FIELDS.get(schema_name, {}).items():
        items = body.get(key)
        if not isinstance(items, list):
            continue
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                errors.append(f"{key}[{index}] 必须是对象")
                continue
            missing = [field for field in fields if field not in item or is_empty(item[field])]
            if missing:
                errors.append(f"{key}[{index}] 缺少非空字段: {', '.join(missing)}")
    if schema_name == "core_engine":
        contract = body.get("creative_contract", {})
        if not isinstance(contract, dict):
            errors.append("creative_contract 必须是对象")
        else:
            for key in BRIEF_FIELDS:
                if key not in contract or is_empty(contract[key]):
                    errors.append(f"创作简报缺少已确认字段 {key}")
        rules = body.get("world_rules")
        if not isinstance(rules, dict):
            errors.append("world_rules 必须是对象")
        else:
            for key in ("power_system", "enforcement", "protagonist_access", "scarce_resources"):
                if key not in rules or is_empty(rules[key]):
                    errors.append(f"world_rules 缺少非空字段 {key}")
            if "scarce_resources" in rules and not isinstance(rules["scarce_resources"], list):
                errors.append("world_rules.scarce_resources 必须是数组")
            elif isinstance(rules.get("scarce_resources"), list):
                for index, item in enumerate(rules["scarce_resources"], start=1):
                    if not isinstance(item, dict):
                        errors.append(f"world_rules.scarce_resources[{index}] 必须是对象")
                    else:
                        missing = [field for field in ("resource", "source", "use", "scarcity", "controller") if field not in item or is_empty(item[field])]
                        if missing:
                            errors.append(f"world_rules.scarce_resources[{index}] 缺少非空字段: {', '.join(missing)}")
    if schema_name == "stage_map" and isinstance(body.get("stage_ladder"), list) and len(body["stage_ladder"]) < 2:
        errors.append("stage_ladder 至少需要开篇阶段和一个后续阶段")
    if schema_name == "world_bible":
        contract = body.get("creative_contract")
        if not isinstance(contract, dict):
            errors.append("世界圣经未保留创作契约")
        else:
            for key in BRIEF_FIELDS:
                if key not in contract or is_empty(contract[key]):
                    errors.append(f"世界圣经创作契约缺少 {key}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--schema", choices=sorted(SCHEMAS), required=True)
    parser.add_argument("--reject-target", required=True)
    args = parser.parse_args()

    errors = validate(Path(args.file), args.schema)
    if errors:
        reason = "[schema_invalid] " + "；".join(errors[:12])
        print(f'<WF_REJECT_UPSTREAM target="{args.reject_target}">{reason}</WF_REJECT_UPSTREAM>')
        return
    print(f"validated {args.file} as {args.schema}")


if __name__ == "__main__":
    main()
