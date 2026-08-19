#!/usr/bin/env python3
"""润色后处理：保存版本、校验并安全写回章节正文。"""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path


SLOT_RE = re.compile(r"\[[A-Z][A-Z0-9_]*\]")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_body(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict):
        body = data.get("body", "")
    else:
        body = data
    if not isinstance(body, str) or not body.strip():
        raise ValueError("润色 Agent 未返回非空 body")
    return body


def _validate(source: str, polished: str) -> dict:
    source_len = len(source)
    polished_len = len(polished)
    ratio = polished_len / source_len if source_len else 0
    issues = []
    if source_len and not 0.60 <= ratio <= 1.40:
        issues.append({
            "code": "length_drift",
            "severity": "blocking",
            "detail": f"正文长度比例为 {ratio:.3f}，允许范围为 0.60-1.40",
        })
    slots = sorted(set(SLOT_RE.findall(polished)))
    if slots:
        issues.append({
            "code": "unfilled_slot",
            "severity": "blocking",
            "detail": "润色结果仍包含未填充占位符: " + ", ".join(slots),
        })
    if "——" in polished:
        issues.append({
            "code": "fullwidth_dash",
            "severity": "warning",
            "detail": "正文仍含全角破折号，交由风格策略决定是否替换",
        })
    return {
        "valid": not any(item["severity"] == "blocking" for item in issues),
        "issues": issues,
        "source_chars": source_len,
        "polished_chars": polished_len,
        "length_ratio": round(ratio, 4) if source_len else 0,
        "source_sha256": _sha256(source),
        "polished_sha256": _sha256(polished),
    }


def main():
    parser = argparse.ArgumentParser(description="PP JSON → chapter.md")
    parser.add_argument("--body-json", required=True, help="PP 产出的 body.json")
    parser.add_argument("--output", required=True, help="输出 chapter.md 路径")
    parser.add_argument("--source", default="", help="润色前正文，用于版本保护与校验")
    parser.add_argument("--manifest", default="", help="写入润色清单 JSON")
    args = parser.parse_args()

    body = _read_body(args.body_json)
    source_path = args.source or args.output
    source = ""
    if os.path.isfile(source_path):
        with open(source_path, "r", encoding="utf-8") as handle:
            source = handle.read()
    validation = _validate(source, body) if source else {
        "valid": True,
        "issues": [],
        "source_chars": 0,
        "polished_chars": len(body),
        "length_ratio": None,
        "source_sha256": "",
        "polished_sha256": _sha256(body),
    }

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    output_path = Path(args.output)
    if source and os.path.abspath(source_path) == os.path.abspath(args.output):
        backup = output_path.with_name(output_path.stem + ".before_polish" + output_path.suffix)
        if not backup.exists():
            backup.write_text(source, encoding="utf-8")
    if not validation["valid"]:
        if args.manifest:
            Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
            Path(args.manifest).write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        raise ValueError("润色结果未通过硬校验，已保留原正文: " + json.dumps(validation["issues"], ensure_ascii=False))
    output_path.write_text(body, encoding="utf-8")
    validation["output"] = args.output
    validation["body_json"] = args.body_json
    if args.manifest:
        Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
        Path(args.manifest).write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"[OK] {args.body_json} → {args.output} ({len(body)} chars; ratio={validation['length_ratio']})")


if __name__ == "__main__":
    main()
