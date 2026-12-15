import json
from pathlib import Path
import unittest

from mbd.contract import ContractError, decode_checkpoint, encode_checkpoint

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/csv_task.json"


def fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class ContractTests(unittest.TestCase):
    def test_roundtrip(self):
        data = fixture()["checkpoint"]
        point = decode_checkpoint(data)
        self.assertEqual(encode_checkpoint(point), data)
        self.assertEqual(decode_checkpoint(encode_checkpoint(point)), point)

    def test_invalid_and_unknown(self):
        for key, value, code in [("schema_version", 2, "unsupported_schema"),
                                 ("schema_version", True, "invalid_input"),
                                 ("binding", {}, "invalid_input"),
                                 ("evidence", [{}], "invalid_input")]:
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ContractError, code):
                decode_checkpoint(dict(fixture()["checkpoint"], **{key: value}))
        data = fixture()["checkpoint"]
        del data["step"]
        with self.assertRaisesRegex(ContractError, "invalid_input"):
            decode_checkpoint(data)
