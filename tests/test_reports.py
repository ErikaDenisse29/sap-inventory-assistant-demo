import io

from openpyxl import load_workbook

from assistant.reports import to_excel


def test_excel_report_has_data_and_trace(assistant):
    ans = assistant.ask("dame lo faltante en Juárez")
    wb = load_workbook(io.BytesIO(to_excel(ans)))
    assert wb.sheetnames == ["Reporte", "Trazabilidad"]
    assert wb["Reporte"].max_row >= 5 + len(ans.data)
    assert wb["Reporte"]._charts
    assert any("consensus" in str(c.value) for c in wb["Trazabilidad"]["A"])
