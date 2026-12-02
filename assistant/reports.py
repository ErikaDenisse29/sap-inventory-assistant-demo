"""Excel report with the query result and a bar chart."""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .engine import Answer

_HEADER = PatternFill("solid", fgColor="1F4E78")


def to_excel(answer: Answer) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Reporte"
    ws["A1"] = answer.title
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Consulta: {answer.question}"
    ws["A3"] = f"Consulta verificada: {answer.query}  ·  Decisión: {answer.decision.method}"

    df = answer.data
    start = 5
    for c, col in enumerate(df.columns, start=1):
        cell = ws.cell(row=start, column=c, value=col)
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), _HEADER
        ws.column_dimensions[get_column_letter(c)].width = max(12, min(45, len(str(col)) + 4))
    for r, row in enumerate(df.itertuples(index=False), start=start + 1):
        for c, value in enumerate(row, start=1):
            ws.cell(row=r, column=c, value=value.item() if hasattr(value, "item") else value)

    numeric = [i for i, t in enumerate(df.dtypes, start=1) if t.kind in "if"]
    if len(df) and numeric:
        label_col = 3 if "articulo" in df.columns else 1
        chart = BarChart()
        chart.title = answer.title
        chart.add_data(Reference(ws, min_col=numeric[-1], min_row=start,
                                 max_row=start + min(len(df), 15)), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=label_col, min_row=start + 1,
                                       max_row=start + min(len(df), 15)))
        chart.width, chart.height = 22, 10
        ws.add_chart(chart, f"{get_column_letter(len(df.columns) + 2)}{start}")

    trace = wb.create_sheet("Trazabilidad")
    for i, line in enumerate(answer.decision.trace, start=1):
        trace.cell(row=i, column=1, value=line)
    trace.column_dimensions["A"].width = 110

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
