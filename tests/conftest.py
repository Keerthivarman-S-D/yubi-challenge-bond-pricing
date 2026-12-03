import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bondengine.bond import Bond          # noqa: E402
from bondengine.daycount import DayCount  # noqa: E402


@pytest.fixture
def settle() -> date:
    return date(2026, 12, 3)


@pytest.fixture
def bond10y() -> Bond:
    return Bond("T10", date(2024, 1, 15), date(2034, 1, 15), D("0.06"),
                frequency=2, day_count=DayCount.ACT_ACT_ISMA)
