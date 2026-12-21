"""Matching spreadsheet headers written in Arabic or English, with spelling slips."""

import re
import unicodedata

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# one spelling for letters Arabic writers interchange
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي"})  # noqa: RUF001


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).lower().translate(_ARABIC_DIGITS).translate(_LETTERS)
    text = re.sub(r"[\u0610-\u061a\u064b-\u065f\u0670\u0640ء]", "", text)
    text = re.sub(r"[^\w\s.]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def _tolerance(length: int) -> int:
    if length <= 2:
        return 0
    if length <= 4:
        return 1
    return 2 if length <= 8 else 3


def _without_article(word: str) -> str:
    return re.sub(r"^(وال|بال|لل|ال)", "", word)


def word_similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    sa, sb = _without_article(a), _without_article(b)
    if sa == sb and len(sa) >= 2:
        return 0.95
    distance = edit_distance(sa, sb)
    if distance > _tolerance(max(len(sa), len(sb))):
        return 0.0
    return 1 - distance / max(len(sa), len(sb), 1)


def similarity(query: str, text: str) -> float:
    q, t = query.split(), text.split()
    if not q or not t:
        return 0.0
    weighted = weights = 0.0
    for word in q:
        best = max(word_similarity(word, candidate) for candidate in t)
        weight = max(len(word), 2)
        weighted += best * weight
        weights += weight
    return weighted / weights
