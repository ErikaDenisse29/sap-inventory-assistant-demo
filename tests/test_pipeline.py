import pytest

from assistant.arbiter import validate
from assistant.classifier import Prediction
from assistant.consensus import decide
from assistant.entities import extract, mask

DESC = {"faltantes": "", "sobrantes": "", "existencias": ""}


@pytest.mark.parametrize("question, intent, params", [
    ("dame lo faltante en Juárez", "faltantes", {"whs": "JRZ"}),
    ("diferencias de la marca Valle Dorado en Juárez", "diferencias_conteo",
     {"brand": "Valle Dorado", "whs": "JRZ"}),
    ("qué vence en las próximas 2 semanas en Chihuahua", "por_caducar", {"whs": "CHI", "days": 14}),
    ("top 5 de lo más vendido de lácteos", "mas_vendidos", {"line": "Lácteos", "top_n": 5}),
    ("cuánto hay del código JU0001", "existencias", {"item": "JU0001", "whs": None}),
])
def test_end_to_end(assistant, question, intent, params):
    ans = assistant.ask(question)
    assert ans.decision.intent == intent
    for k, v in params.items():
        assert ans.params[k] == v
    assert ans.ok


def test_out_of_scope_asks_for_clarification(assistant):
    ans = assistant.ask("oye, ¿cómo va a estar el clima mañana?")
    assert ans.decision.method == "clarify" and not ans.ok


def test_masking_hides_entities(assistant):
    masked = mask("faltantes de Sol del Norte en Juárez código LA0001", assistant.gazetteer)
    assert masked == "faltantes de _marca_ en _sucursal_ codigo _codigo_"


def test_entities_only_from_gazetteer(assistant):
    params = extract("faltantes de la marca Inventada en Monterrey", assistant.gazetteer, {})
    assert params["brand"] is None and params["whs"] is None


def test_llm_output_outside_candidates_is_rejected():
    cands = {"faltantes": "x", "sobrantes": "y"}
    assert validate('{"intent": "faltantes"}', cands) == "faltantes"
    assert validate('{"intent": "SELECT * FROM OITM"}', cands) is None
    assert validate("not json", cands) is None


class FakeArbiter:
    name = "fake"

    def __init__(self, answer):
        self.answer = answer

    def available(self):
        return True

    def choose(self, question, candidates):
        return (self.answer if self.answer in candidates else None), self.answer


def low_confidence():
    return Prediction("existencias", 0.10, [("existencias", 0.10), ("faltantes", 0.09), ("sobrantes", 0.05)])


def test_arbiter_used_when_neural_unsure():
    d = decide(low_confidence(), [], 0.35, DESC, FakeArbiter("faltantes"))
    assert (d.intent, d.method) == ("faltantes", "llm-arbiter")


def test_invalid_arbiter_answer_falls_back_to_clarify():
    d = decide(low_confidence(), [], 0.35, DESC, FakeArbiter("DROP TABLE"))
    assert d.method == "clarify" and d.intent is None


def test_confident_neural_agreeing_with_rules():
    p = Prediction("faltantes", 0.9, [("faltantes", 0.9), ("sobrantes", 0.2), ("existencias", 0.1)])
    d = decide(p, ["faltantes"], 0.35, DESC)
    assert (d.intent, d.method) == ("faltantes", "neural+rules")
