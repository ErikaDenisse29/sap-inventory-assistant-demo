"""Ask the assistant from the terminal.

    python cli.py "dame lo faltante en Juárez"
    python cli.py --encoder tfidf --no-llm "qué vence esta semana en Chihuahua"
    python cli.py --excel reporte.xlsx "diferencias de lácteos"
"""
from __future__ import annotations

import argparse
from pathlib import Path

from assistant import InventoryAssistant
from assistant.reports import to_excel


def main() -> None:
    ap = argparse.ArgumentParser(description="Neuro-symbolic inventory assistant (demo)")
    ap.add_argument("question")
    ap.add_argument("--encoder", default="auto", choices=["auto", "st", "tfidf"])
    ap.add_argument("--no-llm", action="store_true", help="do not call the Ollama arbiter")
    ap.add_argument("--excel", type=Path, help="also save the result as an Excel report")
    args = ap.parse_args()

    assistant = InventoryAssistant(encoder=args.encoder, use_llm=not args.no_llm)
    ans = assistant.ask(args.question)
    print("\n".join(f"  · {line}" for line in ans.decision.trace))
    if not ans.ok:
        print("\n" + ans.clarification())
        return
    print(f"\n{ans.title} ({len(ans.data)} renglones)\n")
    print(ans.data.head(20).to_string(index=False))
    if args.excel:
        args.excel.write_bytes(to_excel(ans))
        print(f"\nReporte guardado en {args.excel}")


if __name__ == "__main__":
    main()
