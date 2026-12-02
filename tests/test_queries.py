import sqlite3

import pytest

from assistant.queries import CATALOG, connect_readonly, run
from tests.conftest import TODAY


@pytest.mark.parametrize("name", sorted(CATALOG))
def test_every_verified_query_runs(db, name):
    df = run(db, name, {"today": TODAY})
    assert df is not None


def test_shortages_are_below_minimum(db):
    df = run(db, "shortages", {"today": TODAY})
    assert len(df) > 0
    assert (df["existencia"] < df["minimo"]).all()


def test_filters_restrict_results(db):
    df = run(db, "stock_on_hand", {"today": TODAY, "whs": "JRZ", "brand": "Frescura"})
    assert len(df) > 0
    assert set(df["sucursal"]) == {"JRZ"} and set(df["marca"]) == {"Frescura"}


def test_expiring_window(db):
    df = run(db, "expiring_soon", {"today": TODAY, "days": 7})
    assert ((df["dias_restantes"] >= 0) & (df["dias_restantes"] <= 7)).all()


def test_unknown_query_is_rejected(db):
    with pytest.raises(KeyError):
        run(db, "DROP TABLE OITM", {})


def test_connection_is_read_only(db):
    with connect_readonly(db) as con, pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM OITW")
