"""JSON contract for a durable handoff checkpoint."""
from dataclasses import asdict, dataclass
import re


class ContractError(ValueError):
    pass


def require(condition, field):
    if not condition:
        raise ContractError(f"invalid_input: {field}")


def object_fields(data, names):
    require(isinstance(data, dict) and set(data) == set(names), ", ".join(names))


def string(value):
    require(isinstance(value, str) and value.strip(), "nonempty string")
    return value


def strings(values):
    require(isinstance(values, list), "array")
    return [string(value) for value in values]


def commit(value):
    require(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", string(value)), "full commit")
    return value


@dataclass(frozen=True)
class Binding:
    instance: str
    workspace: str
    project: str
    issue: str


@dataclass(frozen=True)
class DesignRef:
    id: str
    revision: int


@dataclass(frozen=True)
class GitState:
    repository: str
    commit: str
    local_changes: list[str]


@dataclass(frozen=True)
class Evidence:
    criterion: str
    check: str
    commit: str
    outcome: str
    source: str


@dataclass(frozen=True)
class Checkpoint:
    schema_version: int
    binding: Binding
    operation_id: str
    previous_id: str | None
    attempt_id: str
    design_ref: DesignRef
    step: str
    git_state: GitState
    evidence: list[Evidence]
    blocker: str | None
    next_action: str


def decode_checkpoint(data: dict) -> Checkpoint:
    require(isinstance(data, dict) and type(data.get("schema_version")) is int, "schema_version")
    if data["schema_version"] != 1:
        raise ContractError("unsupported_schema")
    object_fields(data, Checkpoint.__dataclass_fields__)
    binding = data["binding"]
    object_fields(binding, Binding.__dataclass_fields__)
    design = data["design_ref"]
    object_fields(design, DesignRef.__dataclass_fields__)
    require(type(design["revision"]) is int and design["revision"] > 0, "revision")
    git = data["git_state"]
    object_fields(git, GitState.__dataclass_fields__)
    evidence = []
    require(isinstance(data["evidence"], list), "evidence")
    for item in data["evidence"]:
        object_fields(item, Evidence.__dataclass_fields__)
        commit(item["commit"])
        require(item["outcome"] in ("passed", "failed", "skipped", "unknown"), "outcome")
        evidence.append(Evidence(**{k: string(v) for k, v in item.items()}))
    for key in ("previous_id", "blocker"):
        if data[key] is not None:
            string(data[key])
    return Checkpoint(
        schema_version=1, binding=Binding(**{k: string(v) for k, v in binding.items()}),
        operation_id=string(data["operation_id"]), previous_id=data["previous_id"],
        attempt_id=string(data["attempt_id"]), design_ref=DesignRef(string(design["id"]), design["revision"]),
        step=string(data["step"]), git_state=GitState(string(git["repository"]), commit(git["commit"]), strings(git["local_changes"])),
        evidence=evidence, blocker=data["blocker"], next_action=string(data["next_action"]),
    )


def encode_checkpoint(point: Checkpoint) -> dict:
    data = asdict(point)
    decode_checkpoint(data)
    return data
