"""LLM arbiter (Mistral 7B served locally by Ollama).

The LLM is only asked to pick ONE intent name from a closed list of candidates. It never
writes SQL. Its answer is validated against the catalog; anything else is discarded.
If Ollama is not running, the arbiter reports itself as unavailable and the system asks the
user to clarify instead of guessing.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

PROMPT = """Eres un clasificador de consultas de inventario. Responde SOLO con JSON
de la forma {{"intent": "<nombre>"}} usando exactamente uno de estos nombres, o
{{"intent": "ninguna"}} si ninguno aplica.

Intenciones:
{options}

Consulta del usuario: "{question}"
"""


class OllamaArbiter:
    def __init__(self, model: str = "mistral", url: str = "http://localhost:11434",
                 timeout: float = 60.0) -> None:
        self.model, self.url, self.timeout = model, url.rstrip("/"), timeout
        self.name = f"ollama:{model}"

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/api/tags", timeout=2):
                return True
        except (urllib.error.URLError, OSError):
            return False

    def choose(self, question: str, candidates: dict[str, str]) -> tuple[str | None, str]:
        """Return (intent or None, raw model output)."""
        options = "\n".join(f"- {name}: {desc}" for name, desc in candidates.items())
        body = json.dumps({
            "model": self.model, "stream": False, "format": "json",
            "options": {"temperature": 0},
            "prompt": PROMPT.format(options=options, question=question),
        }).encode()
        req = urllib.request.Request(f"{self.url}/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = json.loads(resp.read())["response"]
        except (urllib.error.URLError, OSError, KeyError, json.JSONDecodeError) as exc:
            return None, f"error: {exc}"
        return validate(raw, candidates), raw


def validate(raw: str, candidates: dict[str, str]) -> str | None:
    """Accept the LLM answer only if it is exactly one of the candidate intents."""
    try:
        intent = json.loads(raw).get("intent")
    except (json.JSONDecodeError, AttributeError):
        return None
    return intent if intent in candidates else None
