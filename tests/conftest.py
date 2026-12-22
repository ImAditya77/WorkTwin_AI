"""Never open the operator's checkpoint database from the test process."""

import os
from tempfile import TemporaryDirectory

_storage = TemporaryDirectory(prefix="worktwin-tests-")
os.environ["WORKTWIN_RUN_DIR"] = _storage.name
