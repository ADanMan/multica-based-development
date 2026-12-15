"""Compare explicitly identified, single-line criteria across design revisions."""
import hashlib
import json
import re


LINE = re.compile(r"^- \[([A-Za-z][A-Za-z0-9_-]{0,63})\] (\S.*)$")


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()


def _parts(content):
    shared, criteria = [], {}
    for line in content.splitlines():
        if line.startswith((" ", "\t")) or line.lstrip().startswith(("```", "~~~")):
            return None
        match = LINE.fullmatch(line)
        if not match:
            shared.append(line)
            continue
        key, text = match.groups()
        if key in criteria:
            return None
        criteria[key] = (len(shared), text)
    return (shared, criteria) if criteria else None


def index_design(content):
    parts = _parts(content)
    if not parts:
        return None
    shared, criteria = parts
    return {"version": 1, "shared": digest(shared),
            "criteria": {key: digest(value) for key, value in criteria.items()}}


def affected_criteria(old_index, current_text, referenced):
    new = index_design(current_text)
    known = set(referenced)
    if isinstance(old_index, dict) and isinstance(old_index.get("criteria"), dict):
        known.update(old_index["criteria"])
    if new:
        known.update(new["criteria"])
    review = set(known)
    scope = "unknown"
    if (new and isinstance(old_index, dict) and old_index.get("version") == 1
            and isinstance(old_index.get("criteria"), dict) and old_index.get("shared")):
        scope = "shared" if old_index["shared"] != new["shared"] else "criteria"
        if scope == "criteria":
            review = {key for key in known if key not in new["criteria"] or
                      old_index["criteria"].get(key) != new["criteria"][key]}
    texts = _parts(current_text)
    return {"scope": scope, "review": sorted(review), "unchanged": sorted(known - review),
            "current_text": {key: value[1] for key, value in texts[1].items() if key in review} if texts else {}}


def main(argv=None):
    import argparse
    from pathlib import Path
    import sys
    from .contract import Binding
    from .multica import MulticaReader, ReadError

    parser = argparse.ArgumentParser(description="Update a design linked to the specified Multica task.")
    for name in ("profile", "instance", "workspace", "project", "issue"):
        parser.add_argument("--" + name, required=True)
    write = parser.add_subparsers(dest="command", required=True).add_parser("write-design")
    write.add_argument("--document-key", required=True)
    write.add_argument("--document-id", required=True)
    write.add_argument("--base-revision", required=True, type=int)
    write.add_argument("--file", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        api = MulticaReader(args.profile, Binding(args.instance, args.workspace, args.project, args.issue))
        content = args.file.read_text(encoding="utf-8")
        result = api.write_design(args.document_key, args.document_id, args.base_revision, content)
    except (OSError, UnicodeError, ReadError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0
