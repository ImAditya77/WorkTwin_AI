"""Never open the operator's checkpoint database from the test process."""

import os
from tempfile import TemporaryDirectory

_storage = TemporaryDirectory(prefix="worktwin-tests-")
os.environ["WORKTWIN_RUN_DIR"] = _storage.name

# Tests must opt in to their own stub provider.
for key in ("WORKTWIN_MODEL", "WORKTWIN_MODEL_URL", "WORKTWIN_MODEL_KEY"):
    os.environ.pop(key, None)
