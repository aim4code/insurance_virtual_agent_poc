"""Remove personal data before anything is written to a log.

Best effort: patterns catch the formats customers usually type; names in
free text are not caught.
"""

import re
from typing import Any

# Order matters: an email or a policy number must be replaced before the
# phone pattern can see the digits inside it.
PATTERNS = [
    ("[EMAIL]", re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")),
    ("[POLICY]", re.compile(r"\bPOL-[HA]-\d{6}\b", re.IGNORECASE)),
    ("[ID_DOC]", re.compile(r"\b(\d{8}|[XYZ]\d{7})[\s-]?[A-Z]\b", re.IGNORECASE)),
    (
        "[DATE]",
        re.compile(
            r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}"
            r"|\d{1,2} de [a-z]+ de \d{4})\b",
            re.IGNORECASE,
        ),
    ),
    ("[PHONE]", re.compile(r"(?<!\d)(\+34[\s.-]?)?[6789]([\s.-]?\d){8}(?!\d)")),
]
# Values under these keys are hidden whole: no pattern can recognise a name.
SENSITIVE_KEYS = {"date_of_birth", "holder_name", "phone", "email"}


def redact_text(text: str) -> str:
    for placeholder, pattern in PATTERNS:
        text = pattern.sub(placeholder, text)
    return text


def redact(value: Any) -> Any:
    """A copy of a string, dict or list with the personal data replaced."""
    match value:
        case str():
            return redact_text(value)
        case dict():
            return {
                key: "[REDACTED]" if key in SENSITIVE_KEYS else redact(item)
                for key, item in value.items()
            }
        case list() | tuple():
            return [redact(item) for item in value]
        case _:
            return value
