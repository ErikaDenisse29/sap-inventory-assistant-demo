import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data.generate_synthetic_sap import build  # noqa: E402

TODAY = "2026-06-15"


@pytest.fixture(scope="session")
def db(tmp_path_factory):
    from datetime import date
    return build(tmp_path_factory.mktemp("sap") / "sap_test.db", seed=1, today=date.fromisoformat(TODAY))


@pytest.fixture(scope="session")
def assistant(db):
    from assistant import InventoryAssistant
    return InventoryAssistant(db_path=db, encoder="tfidf", use_llm=False, today=TODAY)
