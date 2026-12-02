"""Generate a synthetic SQLite database that mimics a subset of the SAP Business One schema.

All brands, products, quantities and sales are fictitious. Table and column names follow
SAP Business One conventions (OITM, OITW, OWHS, OMRC, OITB, OBTN/OBTQ, OINV/INV1, OINC/INC1)
so the query layer looks like it would against a real company database, but no real company
data is used or needed.

Usage:
    python data/generate_synthetic_sap.py            # writes data/sap_demo.db
    python data/generate_synthetic_sap.py --out x.db --seed 7
"""
from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

WAREHOUSES = [
    ("JRZ", "Juárez"),
    ("CHI", "Chihuahua"),
    ("DEL", "Delicias"),
    ("PAR", "Parral"),
]

BRANDS = ["Valle Dorado", "Sol del Norte", "La Huerta", "Frescura", "Don Trigo", "Aqua Viva"]

LINES = {
    "Jugos": ["Jugo de naranja 1L", "Jugo de manzana 1L", "Néctar de durazno 500ml", "Jugo de uva 1L"],
    "Lácteos": ["Leche entera 1L", "Yogur natural 1kg", "Queso fresco 400g", "Crema ácida 450ml"],
    "Botanas": ["Papas sal 170g", "Cacahuate enchilado 200g", "Palomitas mantequilla 90g"],
    "Abarrotes": ["Arroz 1kg", "Frijol pinto 1kg", "Aceite vegetal 900ml", "Azúcar estándar 2kg"],
    "Bebidas": ["Agua natural 1.5L", "Agua mineral 600ml", "Té helado limón 500ml"],
    "Panificación": ["Pan blanco grande", "Tortillas de harina 1kg", "Galletas avena 400g"],
}

# Which brands sell which lines (keeps the catalog plausible).
BRAND_LINES = {
    "Valle Dorado": ["Jugos", "Abarrotes"],
    "Sol del Norte": ["Lácteos", "Jugos"],
    "La Huerta": ["Abarrotes", "Botanas"],
    "Frescura": ["Bebidas", "Lácteos"],
    "Don Trigo": ["Panificación", "Botanas"],
    "Aqua Viva": ["Bebidas"],
}

CHANNELS = ["Mayoreo", "Detalle", "Autoservicio", "Institucional"]

PERISHABLE_LINES = {"Jugos", "Lácteos", "Panificación", "Bebidas"}


def build(out: Path, seed: int = 42, today: date | None = None) -> Path:
    rng = random.Random(seed)
    today = today or date.today()
    if out.exists():
        out.unlink()
    con = sqlite3.connect(out)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE OWHS (WhsCode TEXT PRIMARY KEY, WhsName TEXT NOT NULL);
        CREATE TABLE OMRC (FirmCode INTEGER PRIMARY KEY, FirmName TEXT NOT NULL);
        CREATE TABLE OITB (ItmsGrpCod INTEGER PRIMARY KEY, ItmsGrpNam TEXT NOT NULL);
        CREATE TABLE OITM (
            ItemCode TEXT PRIMARY KEY, ItemName TEXT NOT NULL,
            FirmCode INTEGER REFERENCES OMRC, ItmsGrpCod INTEGER REFERENCES OITB,
            ManBtchNum TEXT NOT NULL DEFAULT 'N'
        );
        CREATE TABLE OITW (
            ItemCode TEXT REFERENCES OITM, WhsCode TEXT REFERENCES OWHS,
            OnHand INTEGER, IsCommited INTEGER, OnOrder INTEGER, MinStock INTEGER, MaxStock INTEGER,
            PRIMARY KEY (ItemCode, WhsCode)
        );
        CREATE TABLE OBTN (AbsEntry INTEGER PRIMARY KEY, ItemCode TEXT REFERENCES OITM,
                           DistNumber TEXT, ExpDate TEXT);
        CREATE TABLE OBTQ (MdAbsEntry INTEGER REFERENCES OBTN, ItemCode TEXT, WhsCode TEXT,
                           Quantity INTEGER);
        CREATE TABLE OINV (DocEntry INTEGER PRIMARY KEY, DocDate TEXT, U_Canal TEXT);
        CREATE TABLE INV1 (DocEntry INTEGER REFERENCES OINV, LineNum INTEGER, ItemCode TEXT,
                           WhsCode TEXT, Quantity INTEGER, LineTotal REAL);
        CREATE TABLE OINC (DocEntry INTEGER PRIMARY KEY, CountDate TEXT);
        CREATE TABLE INC1 (DocEntry INTEGER REFERENCES OINC, ItemCode TEXT, WhsCode TEXT,
                           InWhsQty INTEGER, CountQty INTEGER);
        """
    )
    cur.executemany("INSERT INTO OWHS VALUES (?,?)", WAREHOUSES)
    cur.executemany("INSERT INTO OMRC VALUES (?,?)", list(enumerate(BRANDS, start=1)))
    line_codes = {name: i for i, name in enumerate(LINES, start=100)}
    cur.executemany("INSERT INTO OITB VALUES (?,?)", [(c, n) for n, c in line_codes.items()])

    items = []
    prefix = {"Jugos": "JU", "Lácteos": "LA", "Botanas": "BO", "Abarrotes": "AB",
              "Bebidas": "BE", "Panificación": "PA"}
    counters = {k: 0 for k in prefix}
    for firm_code, brand in enumerate(BRANDS, start=1):
        for line in BRAND_LINES[brand]:
            for product in LINES[line]:
                counters[line] += 1
                code = f"{prefix[line]}{counters[line]:04d}"
                batch = "Y" if line in PERISHABLE_LINES else "N"
                items.append((code, f"{product} {brand}", firm_code, line_codes[line], batch, line))
    cur.executemany("INSERT INTO OITM VALUES (?,?,?,?,?)", [i[:5] for i in items])

    batch_id = 0
    for code, _name, _firm, _grp, batch, line in items:
        for whs, _ in WAREHOUSES:
            min_s = rng.choice([20, 40, 60, 80])
            max_s = min_s * rng.choice([3, 4, 5])
            roll = rng.random()
            if roll < 0.18:
                on_hand = rng.randint(0, min_s - 1)              # shortage
            elif roll < 0.33:
                on_hand = rng.randint(max_s + 1, max_s * 2)      # surplus
            else:
                on_hand = rng.randint(min_s, max_s)
            committed = rng.randint(0, max(1, on_hand // 3))
            on_order = rng.choice([0, 0, 0, rng.randint(10, max_s)])
            cur.execute("INSERT INTO OITW VALUES (?,?,?,?,?,?,?)",
                        (code, whs, on_hand, committed, on_order, min_s, max_s))
            if batch == "Y" and on_hand > 0:
                remaining = on_hand
                for _ in range(rng.randint(1, 3)):
                    if remaining <= 0:
                        break
                    qty = rng.randint(1, remaining)
                    remaining -= qty
                    batch_id += 1
                    exp = today + timedelta(days=rng.randint(-20, 120))
                    cur.execute("INSERT INTO OBTN VALUES (?,?,?,?)",
                                (batch_id, code, f"L{today:%y}{batch_id:05d}", exp.isoformat()))
                    cur.execute("INSERT INTO OBTQ VALUES (?,?,?,?)", (batch_id, code, whs, qty))

    doc = 0
    for day in range(90):
        d = today - timedelta(days=day)
        for _ in range(rng.randint(4, 9)):
            doc += 1
            cur.execute("INSERT INTO OINV VALUES (?,?,?)", (doc, d.isoformat(), rng.choice(CHANNELS)))
            for ln in range(rng.randint(1, 5)):
                code = rng.choice(items)[0]
                qty = rng.randint(1, 40)
                cur.execute("INSERT INTO INV1 VALUES (?,?,?,?,?,?)",
                            (doc, ln, code, rng.choice(WAREHOUSES)[0], qty,
                             round(qty * rng.uniform(15, 90), 2)))

    cur.execute("INSERT INTO OINC VALUES (1, ?)", ((today - timedelta(days=7)).isoformat(),))
    for code, *_ in rng.sample(items, k=len(items) // 2):
        whs = rng.choice(WAREHOUSES)[0]
        sys_qty = cur.execute("SELECT OnHand FROM OITW WHERE ItemCode=? AND WhsCode=?",
                              (code, whs)).fetchone()[0]
        delta = rng.choice([0, 0, 0, rng.randint(-8, 8)])
        cur.execute("INSERT INTO INC1 VALUES (1,?,?,?,?)", (code, whs, sys_qty, max(0, sys_qty + delta)))

    con.commit()
    con.close()
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("sap_demo.db"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    path = build(args.out, args.seed)
    print(f"Synthetic SAP B1 database written to {path}")


if __name__ == "__main__":
    main()
