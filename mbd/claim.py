"""Compare-and-set a single, dedicated line per checkpoint in the bound issue."""
import json
import re

from .multica import UNCERTAIN_WRITE_ERRORS, ReadError
from .session import canonical_uuid


def _slot(description, checkpoint_id):
    if not isinstance(description, str):
        raise ReadError("invalid_description")
    prefix = f"MBD claim v1 {checkpoint_id} "
    matches = list(re.finditer("^" + re.escape(prefix) + r"([^\r\n]*)$", description, re.MULTILINE))
    if len(matches) > 1:
        raise ReadError("ambiguous_claim")
    if not matches:
        return None
    match = matches[0]
    owner = match[1]
    if owner != "available":
        canonical_uuid(owner, "invalid_claim")
    return match


class ClaimStore:
    def __init__(self, api):
        self.api = api

    def _update(self, task, description):
        version = task.get("description_revision")
        if type(version) is not int or version < 0:
            raise ReadError("invalid_description_revision")
        try:
            self.api.update_description(task["id"], version, description)
        except ReadError as exc:
            if str(exc) not in (UNCERTAIN_WRITE_ERRORS | {"conflict"}):
                raise
        # A reply can be lost after commit. Always resolve from authoritative state.
        try:
            return self.api.read_task()
        except ReadError as exc:
            if str(exc) in (UNCERTAIN_WRITE_ERRORS | {"cli_unavailable"}):
                raise ReadError("unknown_outcome") from exc
            raise

    def prepare(self, checkpoint_id):
        checkpoint_id = canonical_uuid(checkpoint_id, "invalid_checkpoint")
        task = self.api.read_task()
        description = task.get("description")
        if _slot(description, checkpoint_id):
            return
        separator = "\n\n" if description else ""
        updated = self._update(task, description + separator + f"MBD claim v1 {checkpoint_id} available")
        if not _slot(updated.get("description"), checkpoint_id):
            raise ReadError("claim_prepare_unconfirmed")

    def acquire(self, checkpoint_id, attempt_id):
        checkpoint_id = canonical_uuid(checkpoint_id, "invalid_checkpoint")
        attempt_id = canonical_uuid(attempt_id, "invalid_attempt")
        task = self.api.read_task()
        description = task.get("description")
        slot = _slot(description, checkpoint_id)
        if not slot:
            raise ReadError("claim_not_prepared")
        if slot[1] == attempt_id:
            return attempt_id
        if slot[1] != "available":
            raise ReadError("claimed_elsewhere")
        new_text = description[:slot.start(1)] + attempt_id + description[slot.end(1):]
        updated = self._update(task, new_text)
        saved = _slot(updated.get("description"), checkpoint_id)
        if saved and saved[1] == attempt_id:
            return attempt_id
        if saved and saved[1] != "available":
            raise ReadError("claimed_elsewhere")
        raise ReadError("unknown_outcome")

    def require_writer(self, task, previous_id, attempt_id, previous_attempt):
        if previous_id is None:
            return
        slot = _slot(task.get("description"), previous_id)
        if not slot:
            for row in self.api.read_roots(task["id"]):
                try:
                    record = json.loads(row.get("content", ""))
                except (ValueError, TypeError):
                    continue
                if (isinstance(record, dict) and record.get("kind") == "mbd.handoff"
                        and record.get("checkpoint_id") == previous_id):
                    raise ReadError("claim_not_prepared")
            if previous_attempt != attempt_id:
                raise ReadError("handoff_required")
            return
        if slot[1] != attempt_id:
            raise ReadError("claim_required" if slot[1] == "available" else "claimed_elsewhere")
