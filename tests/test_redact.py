import pytest

from agent.redact import redact, redact_text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mi póliza es POL-H-100001", "Mi póliza es [POLICY]"),
        ("es la pol-a-200015", "es la [POLICY]"),
        ("Llamadme al 612 345 678", "Llamadme al [PHONE]"),
        ("o al +34 612345678", "o al [PHONE]"),
        ("mejor al 912 34 56 78", "mejor al [PHONE]"),
        ("Nací el 1985-03-14", "Nací el [DATE]"),
        ("Nací el 14/03/1985", "Nací el [DATE]"),
        ("Nací el 14 de marzo de 1985", "Nací el [DATE]"),
        ("Mi DNI es 12345678Z", "Mi DNI es [ID_DOC]"),
        ("mi NIE es X1234567-L", "mi NIE es [ID_DOC]"),
        ("Escribid a ana.lopez+seguros@example.com", "Escribid a [EMAIL]"),
    ],
)
def test_redact_text_replaces_personal_data(text: str, expected: str) -> None:
    assert redact_text(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Las joyas, hasta 3.000 € en total [hogar-robo].",
        "Tu caso es el HO-0001 y la llamada el CB-0001.",
        "La franja de tarde es de 15:00 a 20:00.",
        "Tienes una franquicia de 300 € y 600 € para daños por agua.",
    ],
)
def test_redact_text_keeps_ordinary_text(text: str) -> None:
    assert redact_text(text) == text


def test_redact_walks_nested_values_and_hides_sensitive_keys() -> None:
    record = {
        "role": "tool",
        "arguments": {"policy_number": "POL-H-100001", "date_of_birth": "1985-03-14"},
        "output": {"policy": {"holder_name": "Ana López", "deductible_eur": 300}},
        "tool_calls": ("search_kb", "get_policy_status"),
    }

    assert redact(record) == {
        "role": "tool",
        "arguments": {"policy_number": "[POLICY]", "date_of_birth": "[REDACTED]"},
        "output": {"policy": {"holder_name": "[REDACTED]", "deductible_eur": 300}},
        "tool_calls": ["search_kb", "get_policy_status"],
    }


def test_redact_does_not_change_the_original() -> None:
    record = {"phone": "612 345 678"}

    redact(record)

    assert record == {"phone": "612 345 678"}
