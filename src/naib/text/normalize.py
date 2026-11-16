"""Arabic text normalization.

One function, ``normalize``, used everywhere: indexing, search and the citation gate.
The order of the steps is part of the contract:

1. NFKC, because judgment PDFs extract as Arabic presentation forms (U+FB50-U+FEFF).
2. Remove tatweel and diacritics.
3. Fold alef forms to bare alef, alef maqsura to yeh, teh marbuta to heh.
4. Convert Arabic-Indic and Eastern Arabic-Indic digits to ASCII.
5. Collapse whitespace and trim.

Every step is idempotent, so ``normalize(normalize(text)) == normalize(text)``.
"""

import re
import unicodedata

_TATWEEL = "\u0640"
_DIACRITICS = re.compile("[\u064b-\u0652\u0670]")
_ALEF_FORMS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"})
_ALEF_MAQSURA = str.maketrans({"ى": "ي"})
_TEH_MARBUTA = str.maketrans({"ة": "ه"})
_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)
_WHITESPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Return the canonical form of ``text`` used for indexing, search and citation checks."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace(_TATWEEL, "")
    text = _DIACRITICS.sub("", text)
    text = text.translate(_ALEF_FORMS)
    text = text.translate(_ALEF_MAQSURA)
    text = text.translate(_TEH_MARBUTA)
    text = text.translate(_DIGITS)
    return _WHITESPACE.sub(" ", text).strip()
