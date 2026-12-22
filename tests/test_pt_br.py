from datetime import datetime

import pytest

from mixi.planning_core.pt_br import parse_capture
from mixi.scan_pipeline.pt_br import EXTRACTION_INSTRUCTIONS, matching_text
from mixi.shared.pt_br import error_message


def capture(text, zone="America/Sao_Paulo", source="text", **overrides):
    request = dict(text=text, locale="pt-BR", capture_source=source,
                   reference_time="2027-05-04T03:30:00Z", timezone=zone)
    return parse_capture(**(request | overrides), default_reminder_minutes=30)


def test_typed_appointment():
    result = capture("Dentista na próxima sexta-feira às 15h.")
    assert result == {"parsed": True, "draft": {
        "kind": "appointment", "title": "Dentista",
        "starts_at": "2027-05-07T15:00:00-03:00",
        "time_zone": "America/Sao_Paulo", "reminder_minutes": 30,
    }}


def test_transcribed_task():
    assert capture("Fazer compras até sábado.", source="voice_transcript") == {
        "parsed": True, "draft": {"kind": "task", "title": "Fazer compras",
                                  "due_date": "2027-05-08", "local_scheduled_time": None}}


@pytest.mark.parametrize(("zone", "day"), [
    ("America/Manaus", "2027-05-04"), ("America/Sao_Paulo", "2027-05-05"),
])
def test_local_tomorrow(zone, day):
    draft = capture("Reunião com João amanhã às 9h30", zone)["draft"]
    assert draft["title"] == "Reunião com João"
    assert datetime.fromisoformat(draft["starts_at"]).date().isoformat() == day
    assert "T09:30:" in draft["starts_at"]


@pytest.mark.parametrize(("text", "day", "clock"), [
    ("Entregar o trabalho sexta-feira às 17h.", "2027-05-07", "17:00"),
    ("Entregar o trabalho em 04/05/2027 às 08:05", "2027-05-04", "08:05"),
    ("Entregar o trabalho às 17h", None, "17:00"),
    ("Entregar o trabalho", None, None),
])
def test_task_dates_stay_separate(text, day, clock):
    assert capture(text)["draft"] == dict(kind="task", title="Entregar o trabalho",
                                          due_date=day, local_scheduled_time=clock)


@pytest.mark.parametrize("text", ["", "...", "às 14h", "Dentista em 31/02/2027 às 9h",
                                  "Ligar 04/05", "Ligar hoje às 25h", "Ligar amanhã às 9h75",
                                  "Ligar hoje ou amanhã", "Ligar 05/18/2027", "Ligar às 15:70"])
def test_unresolved_input_is_safe(text):
    result = capture(text)
    assert result["parsed"] is False and "draft" not in result
    assert result["failure_reason"] in {"UNRECOGNIZED_INPUT", "CHECK_SCHEDULE"}


@pytest.mark.parametrize("bad", [dict(locale="en-US"), dict(reference_time="2027-05-04"),
                                 dict(timezone="Invalid/Zone"), dict(capture_source="audio")])
def test_invalid_request(bad):
    with pytest.raises(ValueError, match="VALIDATION_ERROR"):
        capture("Consulta amanhã às 9h", **bad)


def test_planner_text_preserved():
    title = "Enviar résumé a Joa\u0303o"
    assert capture(title)["draft"]["title"] == title
    assert matching_text(title) == matching_text("Enviar résumé a João")
    assert matching_text("Avó") != matching_text("Avô")
    for cue in ("pt-BR", "DD/MM", "15h30", "2h antes", "ambiguous"):
        assert cue in EXTRACTION_INSTRUCTIONS


def test_safe_errors():
    assert error_message("END_BEFORE_START") == "O término deve ser depois do início."
    assert error_message("secret provider payload") == "Não foi possível concluir a ação."


@pytest.mark.parametrize("text", ["Pedir segunda via do cartão", "Ler a quarta edição",
                                  "Agendar segunda dose", "Comprar presente de aniversário para a mãe"])
def test_ordinals_are_not_deadlines(text):
    draft = capture(text)["draft"]
    assert draft["title"] == text
    assert draft["due_date"] is None


@pytest.mark.parametrize("text", [
    "Reunião dia 04/05/2027 às 15 horas",
    "Reunião em 04/05/2027 às 3 da tarde",
    "Reunião hoje às 15h",
])
def test_time_variants(text):
    draft = capture(text, source="voice_transcript")["draft"]
    assert draft["title"] == "Reunião"
    assert draft["starts_at"] == "2027-05-04T15:00:00-03:00"


def test_next_same_weekday():
    draft = capture("Ligar para José na próxima terça-feira")["draft"]
    assert draft["due_date"] == "2027-05-11"
    assert draft["title"] == "Ligar para José"


def test_clock_change_requires_correction():
    assert not capture("Consulta em 04/11/2018 às 00:30")["parsed"]
