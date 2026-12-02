"""Catalog of verified, parameterized queries.

This is the only SQL the assistant can run. Each entry plays the role of an audited stored
procedure: fixed SQL text, named parameters, and no string concatenation of user input.
The database connection is opened read-only, so even a faulty query cannot modify data.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

# Shared optional filters. A NULL parameter disables its filter.
_FILTERS = """
    (:brand IS NULL OR m.FirmName = :brand)
    AND (:line IS NULL OR g.ItmsGrpNam = :line)
    AND (:item IS NULL OR i.ItemCode = :item)
"""
_WHS = "(:whs IS NULL OR w.WhsCode = :whs)"

_ITEM_JOIN = """
    JOIN OITM i ON i.ItemCode = {alias}.ItemCode
    JOIN OMRC m ON m.FirmCode = i.FirmCode
    JOIN OITB g ON g.ItmsGrpCod = i.ItmsGrpCod
"""


@dataclass(frozen=True)
class VerifiedQuery:
    name: str
    title: str
    sql: str


CATALOG: dict[str, VerifiedQuery] = {
    q.name: q
    for q in [
        VerifiedQuery(
            "stock_on_hand",
            "Existencias",
            f"""
            SELECT w.WhsCode AS sucursal, i.ItemCode AS codigo, i.ItemName AS articulo,
                   m.FirmName AS marca, g.ItmsGrpNam AS linea, w.OnHand AS existencia
            FROM OITW w {_ITEM_JOIN.format(alias='w')}
            WHERE {_FILTERS} AND {_WHS}
            ORDER BY w.WhsCode, i.ItemCode
            """,
        ),
        VerifiedQuery(
            "shortages",
            "Faltantes (debajo del mínimo)",
            f"""
            SELECT w.WhsCode AS sucursal, i.ItemCode AS codigo, i.ItemName AS articulo,
                   m.FirmName AS marca, w.OnHand AS existencia, w.MinStock AS minimo,
                   w.MinStock - w.OnHand AS faltante
            FROM OITW w {_ITEM_JOIN.format(alias='w')}
            WHERE w.OnHand < w.MinStock AND {_FILTERS} AND {_WHS}
            ORDER BY faltante DESC
            """,
        ),
        VerifiedQuery(
            "surplus",
            "Sobrantes (arriba del máximo)",
            f"""
            SELECT w.WhsCode AS sucursal, i.ItemCode AS codigo, i.ItemName AS articulo,
                   m.FirmName AS marca, w.OnHand AS existencia, w.MaxStock AS maximo,
                   w.OnHand - w.MaxStock AS sobrante
            FROM OITW w {_ITEM_JOIN.format(alias='w')}
            WHERE w.OnHand > w.MaxStock AND {_FILTERS} AND {_WHS}
            ORDER BY sobrante DESC
            """,
        ),
        VerifiedQuery(
            "expiring_soon",
            "Lotes próximos a caducar",
            f"""
            SELECT w.WhsCode AS sucursal, i.ItemCode AS codigo, i.ItemName AS articulo,
                   m.FirmName AS marca, b.DistNumber AS lote, b.ExpDate AS caducidad,
                   CAST(julianday(b.ExpDate) - julianday(:today) AS INTEGER) AS dias_restantes,
                   w.Quantity AS cantidad
            FROM OBTQ w JOIN OBTN b ON b.AbsEntry = w.MdAbsEntry {_ITEM_JOIN.format(alias='w')}
            WHERE w.Quantity > 0
              AND b.ExpDate >= :today AND b.ExpDate <= date(:today, '+' || :days || ' days')
              AND {_FILTERS} AND {_WHS}
            ORDER BY b.ExpDate
            """,
        ),
        VerifiedQuery(
            "expired",
            "Lotes caducados con existencia",
            f"""
            SELECT w.WhsCode AS sucursal, i.ItemCode AS codigo, i.ItemName AS articulo,
                   m.FirmName AS marca, b.DistNumber AS lote, b.ExpDate AS caducidad,
                   w.Quantity AS cantidad
            FROM OBTQ w JOIN OBTN b ON b.AbsEntry = w.MdAbsEntry {_ITEM_JOIN.format(alias='w')}
            WHERE w.Quantity > 0 AND b.ExpDate < :today AND {_FILTERS} AND {_WHS}
            ORDER BY b.ExpDate
            """,
        ),
        VerifiedQuery(
            "sales_by_channel",
            "Ventas por canal",
            f"""
            SELECT h.U_Canal AS canal, SUM(w.Quantity) AS unidades,
                   ROUND(SUM(w.LineTotal), 2) AS importe
            FROM INV1 w JOIN OINV h ON h.DocEntry = w.DocEntry {_ITEM_JOIN.format(alias='w')}
            WHERE h.DocDate > date(:today, '-' || :days || ' days') AND h.DocDate <= :today
              AND {_FILTERS} AND {_WHS}
            GROUP BY h.U_Canal
            ORDER BY importe DESC
            """,
        ),
        VerifiedQuery(
            "top_sellers",
            "Productos más vendidos",
            f"""
            SELECT i.ItemCode AS codigo, i.ItemName AS articulo, m.FirmName AS marca,
                   SUM(w.Quantity) AS unidades, ROUND(SUM(w.LineTotal), 2) AS importe
            FROM INV1 w JOIN OINV h ON h.DocEntry = w.DocEntry {_ITEM_JOIN.format(alias='w')}
            WHERE h.DocDate > date(:today, '-' || :days || ' days') AND h.DocDate <= :today
              AND {_FILTERS} AND {_WHS}
            GROUP BY i.ItemCode
            ORDER BY unidades DESC
            LIMIT :top_n
            """,
        ),
        VerifiedQuery(
            "count_differences",
            "Diferencias del último conteo físico",
            f"""
            SELECT w.WhsCode AS sucursal, i.ItemCode AS codigo, i.ItemName AS articulo,
                   m.FirmName AS marca, w.InWhsQty AS sistema, w.CountQty AS fisico,
                   w.CountQty - w.InWhsQty AS diferencia
            FROM INC1 w {_ITEM_JOIN.format(alias='w')}
            WHERE w.DocEntry = (SELECT MAX(DocEntry) FROM OINC)
              AND w.CountQty <> w.InWhsQty AND {_FILTERS} AND {_WHS}
            ORDER BY ABS(w.CountQty - w.InWhsQty) DESC
            """,
        ),
        VerifiedQuery(
            "committed_vs_available",
            "Comprometido contra disponible",
            f"""
            SELECT w.WhsCode AS sucursal, i.ItemCode AS codigo, i.ItemName AS articulo,
                   m.FirmName AS marca, w.OnHand AS existencia, w.IsCommited AS comprometido,
                   w.OnHand - w.IsCommited AS disponible
            FROM OITW w {_ITEM_JOIN.format(alias='w')}
            WHERE w.IsCommited > 0 AND {_FILTERS} AND {_WHS}
            ORDER BY disponible
            """,
        ),
        VerifiedQuery(
            "on_order",
            "Mercancía en tránsito (pedida a proveedor)",
            f"""
            SELECT w.WhsCode AS sucursal, i.ItemCode AS codigo, i.ItemName AS articulo,
                   m.FirmName AS marca, w.OnOrder AS en_transito, w.OnHand AS existencia
            FROM OITW w {_ITEM_JOIN.format(alias='w')}
            WHERE w.OnOrder > 0 AND {_FILTERS} AND {_WHS}
            ORDER BY w.OnOrder DESC
            """,
        ),
    ]
}

PARAM_NAMES = ("brand", "line", "item", "whs", "days", "top_n", "today")


@contextmanager
def connect_readonly(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Open the database in read-only mode (equivalent to a read-only SAP user)."""
    path = Path(db_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run: python data/generate_synthetic_sap.py")
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        yield con
    finally:
        con.close()


def run(db_path: str | Path, query_name: str, params: dict) -> pd.DataFrame:
    """Execute a catalog query. Unknown names are rejected; there is no free-form SQL path."""
    if query_name not in CATALOG:
        raise KeyError(f"'{query_name}' is not a verified query")
    bound = {k: params.get(k) for k in PARAM_NAMES}
    bound["today"] = bound["today"] or date.today().isoformat()
    bound["days"] = int(bound["days"] or 30)
    bound["top_n"] = int(bound["top_n"] or 10)
    with connect_readonly(db_path) as con:
        return pd.read_sql_query(CATALOG[query_name].sql, con, params=bound)
