"""Assemble a context from an already scoped task snapshot."""
from copy import deepcopy
from typing import TypedDict

from .contract import ContractError, decode_checkpoint, encode_checkpoint, require, string, strings


class TaskState(TypedDict):
    checkpoint: dict
    plan: dict[str, list[str]]
    constraints: list[str]
    approval_ref: str
    criteria: list[dict]


class Context(TypedDict):
    checkpoint: dict
    design_ref: dict
    plan: dict
    constraints: list[str]
    approval_ref: str
    step: str
    criteria: list[dict[str, str]]


def build_context(task: TaskState, step: str) -> Context:
    point = encode_checkpoint(decode_checkpoint(task["checkpoint"]))
    plan = task["plan"]
    require(isinstance(plan, dict) and step in plan, "plan step")
    ids = strings(plan[step])
    criteria = {}
    for row in task["criteria"]:
        if (row["binding"] == point["binding"] and row["design_ref"] == point["design_ref"]
                and row["id"] in ids):
            if row["id"] in criteria:
                raise ContractError("ambiguous_criterion")
            criteria[row["id"]] = string(row["text"])
    if set(ids) != criteria.keys():
        raise ContractError("missing_criterion")
    return Context(checkpoint=point, design_ref=point["design_ref"], plan=deepcopy(plan),
                   constraints=strings(task["constraints"]), approval_ref=string(task["approval_ref"]),
                   step=step, criteria=[{"id": key, "text": criteria[key]} for key in ids])


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("step")
    args = parser.parse_args()
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    print(json.dumps(build_context(snapshot, args.step), ensure_ascii=False, indent=2))
