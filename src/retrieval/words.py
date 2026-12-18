"""Słowa treści wspólne dla wyszukiwania i sprawdzenia odpowiedzi."""

import re

# Słowa, które nie niosą faktu. Inaczej „jest” albo „oraz” wyglądają jak brakujące źródło.
_STOPWORDS = frozenset(
    {
        "albo",
        "ale",
        "czy",
        "czyli",
        "dla",
        "ich",
        "jego",
        "jest",
        "jej",
        "lub",
        "nie",
        "oraz",
        "przy",
        "się",
        "tak",
        "ten",
        "tej",
        "tego",
        "tylko",
        "tym",
        "więc",
    }
)
_TOKEN = re.compile(r"\w+")


def content_words(text: str) -> list[str]:
    """Słowa od trzech znaków, bez słów pospolitych. Wielkość liter nie ma znaczenia."""

    return [
        word
        for word in _TOKEN.findall(text.casefold())
        if len(word) >= 3 and word not in _STOPWORDS
    ]


def same_stem(left: str, right: str) -> bool:
    """„baza” i „bazy” mają wspólny rdzeń. Krótkie „nie” i „niej” już nie."""

    if left == right:
        return True
    common = 0
    for char_a, char_b in zip(left, right, strict=False):
        if char_a != char_b:
            break
        common += 1
    shorter = min(len(left), len(right))
    if common >= 4:
        return True
    return common >= 3 and shorter >= 4 and common == shorter - 1


def stem_overlap(question: str, text: str) -> int:
    """Ile słów pytania ma rdzeń w tekście. Każde słowo pytania liczy się raz."""

    source = content_words(text)
    count = 0
    for word in dict.fromkeys(content_words(question)):
        if any(same_stem(word, other) for other in source):
            count += 1
    return count
