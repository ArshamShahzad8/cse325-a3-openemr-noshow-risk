"""TC-35..TC-39: not executable in this prototype yet (kept so the TC ids stay visible)."""

import pytest

NO_UI = "Not run - no UI in prototype"
BLOCKED = "Blocked - needs Member 1's eval/evaluate.py, which is still a placeholder"


@pytest.mark.skip(reason=NO_UI)
def test_tc35_ui():
    pass


@pytest.mark.skip(reason=NO_UI)
def test_tc36_ui():
    pass


@pytest.mark.skip(reason=NO_UI)
def test_tc37_ui():
    pass


@pytest.mark.skip(reason=BLOCKED)
def test_tc38_model_evaluation():
    pass


@pytest.mark.skip(reason=BLOCKED)
def test_tc39_model_evaluation():
    pass
