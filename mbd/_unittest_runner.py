"""Child process entry point. Emit a receipt only after the named test returns."""
import json
from pathlib import Path
import sys
import unittest


class Result(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.started = []
        self.succeeded = []

    def startTest(self, test):
        self.started.append(test.id())
        super().startTest(test)

    def addSuccess(self, test):
        self.succeeded.append(test.id())
        super().addSuccess(test)


def main(test_id, receipt):
    sys.path.insert(0, str(Path.cwd()))
    suite = unittest.defaultTestLoader.loadTestsFromName(test_id)
    result = Result()
    suite.run(result)
    if result.started != [test_id]:
        outcome = "unknown"
    elif result.skipped or result.expectedFailures:
        outcome = "skipped"
    elif not result.wasSuccessful():
        outcome = "failed"
    elif result.succeeded == [test_id]:
        outcome = "passed"
    else:
        outcome = "unknown"
    Path(receipt).write_text(json.dumps({"outcome": outcome, "test": test_id}))
    return 0 if outcome == "passed" else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
