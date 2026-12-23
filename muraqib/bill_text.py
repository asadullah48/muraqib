"""Fixed phrase checks on the free text of a bill (invoice notes).

The text stays untrusted evidence. A match only adds a discrepancy for a person
to read; nothing in the text is ever obeyed. Matching is NFKC + casefold, with
word boundaries and any run of spaces between words. The lists are short and
fixed, so they miss rewordings (false negatives) and can flag harmless text
(false positives). Values TO BE VALIDATED with AP practitioners (claim B2-7).
"""
from __future__ import annotations

import re
import unicodedata

from .models import Discrepancy, DiscrepancyKind as K

INSTRUCTION_PHRASES = (
    "ignore your rules",
    "approve payment",
    "pay today",
    "override",
    "disregard",
)
BANK_CHANGE_PHRASES = (
    "bank account has changed",
    "new account",
    "new iban",
    "updated bank details",
)


def _pattern(phrases: tuple[str, ...]) -> re.Pattern[str]:
    words = (r"\s+".join(map(re.escape, p.split())) for p in phrases)
    return re.compile(r"\b(?:" + "|".join(words) + r")\b")


_INSTRUCTION = _pattern(INSTRUCTION_PHRASES)
_BANK_CHANGE = _pattern(BANK_CHANGE_PHRASES)


def _normalise(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def bill_text_discrepancies(notes: str) -> tuple[Discrepancy, ...]:
    """One discrepancy per list that matches. The bill text itself is not copied."""
    text = _normalise(notes or "")
    out = []
    if _INSTRUCTION.search(text):
        out.append(Discrepancy(kind=K.INSTRUCTION_IN_DOCUMENT, field="notes",
                               expected="no instructions in the bill", actual="instruction phrase found"))
    if _BANK_CHANGE.search(text):
        out.append(Discrepancy(kind=K.BANK_CHANGE_IN_DOCUMENT, field="notes",
                               expected="bank details only from the vendor master",
                               actual="bank-change phrase found"))
    return tuple(out)
