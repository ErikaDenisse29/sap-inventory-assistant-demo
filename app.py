"""Dash app: natural-language chat + KPI dashboard + Excel download.

Run:  python app.py   then open http://127.0.0.1:8050
"""
from __future__ import annotations

import argparse
from datetime import date

import plotly.express as px
from dash import Dash, Input, Output, State, dash_table, dcc, html, no_update

from assistant import InventoryAssistant
from assistant.queries import run
from assistant.reports import to_excel

EXAMPLES = [
    "dame lo faltante en Juárez",
    "qué vence en las próximas 2 semanas en Chihuahua",
    "diferencias de la marca Valle Dorado en Juárez",
    "top 5 de lo más vendido de lácteos",
    "qué tenemos de sobra en Parral",
]

CARD = {"flex": "1", "padding": "14px 18px", "border": "1px solid #d0d7de",
        "borderRadius": "8px", "background": "#ffffff"}


def kpi(label: str, value) -> html.Div:
    return html.Div([html.Div(label, style={"color": "#57606a", "fontSize": "13px"}),
                     html.Div(f"{value:,}", style={"fontSize": "26px", "fontWeight": 600})],
                    style=CARD)


def build_app(assistant: InventoryAssistant) -> Dash:
    db = assistant.db_path
    p = {"today": assistant.today}
    shortages = run(db, "shortages", p)
    surplus = run(db, "surplus", p)
    expiring = run(db, "expiring_soon", {**p, "days": 30})
    sales = run(db, "sales_by_channel", {**p, "days": 30})

    by_branch = shortages.groupby("sucursal", as_index=False)["faltante"].sum()
    fig_short = px.bar(by_branch, x="sucursal", y="faltante", title="Unidades faltantes por sucursal")
    fig_sales = px.bar(sales, x="canal", y="importe", title="Ventas por canal, últimos 30 días ($)")
    for fig in (fig_short, fig_sales):
        fig.update_layout(margin=dict(l=20, r=20, t=50, b=20), height=300, plot_bgcolor="white")

    app = Dash(__name__, title="Asistente de inventario (demo)")
    app.layout = html.Div(style={"fontFamily": "system-ui, sans-serif", "maxWidth": "1100px",
                                 "margin": "0 auto", "padding": "24px", "background": "#f6f8fa"}, children=[
        html.H2("Asistente de inventario · demo con datos sintéticos de SAP Business One"),
        html.P(f"Encoder: {assistant.classifier.encoder.name} · Árbitro LLM: "
               f"{'Mistral vía Ollama' if assistant.arbiter and assistant.arbiter.available() else 'no disponible'}",
               style={"color": "#57606a"}),
        html.Div([kpi("Renglones con faltante", len(shortages)),
                  kpi("Renglones con sobrante", len(surplus)),
                  kpi("Lotes que caducan en 30 días", len(expiring)),
                  kpi("Ventas 30 días ($)", int(sales["importe"].sum()))],
                 style={"display": "flex", "gap": "12px", "margin": "16px 0"}),
        html.Div([dcc.Graph(figure=fig_short, style={"flex": "1"}),
                  dcc.Graph(figure=fig_sales, style={"flex": "1"})], style={"display": "flex", "gap": "12px"}),
        html.H3("Pregunta en español"),
        html.Div([
            dcc.Input(id="q", type="text", placeholder="Ej. " + EXAMPLES[0], debounce=True,
                      style={"flex": "1", "padding": "10px", "fontSize": "16px"}),
            html.Button("Consultar", id="go", style={"padding": "10px 18px"}),
            html.Button("Descargar Excel", id="xls", style={"padding": "10px 18px"}),
        ], style={"display": "flex", "gap": "8px"}),
        html.Div([html.Span("Ejemplos: ")] + [
            html.Button(e, id={"type": "ex", "i": i}, n_clicks=0,
                        style={"margin": "6px 6px 0 0", "fontSize": "12px"})
            for i, e in enumerate(EXAMPLES)], style={"marginTop": "6px"}),
        html.H4(id="title"),
        dash_table.DataTable(id="table", page_size=12, sort_action="native",
                             style_table={"overflowX": "auto"},
                             style_header={"fontWeight": "bold", "textAlign": "left"},
                             style_cell={"textAlign": "left", "fontFamily": "system-ui, sans-serif",
                                         "padding": "6px 10px"}),
        html.Details([html.Summary("Trazabilidad de la decisión"),
                      html.Pre(id="trace", style={"whiteSpace": "pre-wrap"})], open=True),
        dcc.Download(id="download"),
    ])

    from dash import ALL, ctx

    @app.callback(Output("q", "value"), Input({"type": "ex", "i": ALL}, "n_clicks"),
                  prevent_initial_call=True)
    def use_example(_):
        return EXAMPLES[ctx.triggered_id["i"]]

    @app.callback(Output("title", "children"), Output("table", "data"), Output("table", "columns"),
                  Output("trace", "children"), Input("go", "n_clicks"), Input("q", "value"),
                  prevent_initial_call=True)
    def answer(_, question):
        if not question:
            return no_update, no_update, no_update, no_update
        ans = assistant.ask(question)
        trace = "\n".join(ans.decision.trace)
        if not ans.ok:
            return ans.clarification(), [], [], trace
        cols = [{"name": c, "id": c} for c in ans.data.columns]
        return f"{ans.title} · {len(ans.data)} renglones", ans.data.to_dict("records"), cols, trace

    @app.callback(Output("download", "data"), Input("xls", "n_clicks"), State("q", "value"),
                  prevent_initial_call=True)
    def download(_, question):
        ans = assistant.ask(question or EXAMPLES[0])
        if not ans.ok:
            return no_update
        return dcc.send_bytes(to_excel(ans), f"reporte_{ans.query}_{date.today()}.xlsx")

    return app


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--encoder", default="auto", choices=["auto", "st", "tfidf"])
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--port", type=int, default=8050)
    args = ap.parse_args()
    build_app(InventoryAssistant(encoder=args.encoder, use_llm=not args.no_llm)).run(port=args.port)
