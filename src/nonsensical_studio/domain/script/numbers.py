"""Numbers and years: spoken as words, shown as digits."""

import re

from nonsensical_studio.models.script.word import Word


def merge_split_numbers(words: list[Word]) -> list[Word]:
    """Speech-to-text splits numbers and hyphenated words.

    "20" ",000" -> "20,000"; "mother" "-in" "-law" -> "mother-in-law".
    """
    out: list[Word] = []
    for w in words:
        if out and re.match(r"^([,.]\d|-\w)", w.text):
            out[-1] = Word(out[-1].text + w.text, out[-1].start, w.end)
        else:
            out.append(w)
    return out


_ONES = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
_TENS = ["_", "_", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _two_digits(n: int) -> str:
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return _TENS[tens] + ("-" + _ONES[ones] if ones else "")


def year_words(year: int) -> str:
    """How a narrator says a year: 1917 -> "nineteen seventeen", 1905 -> "nineteen oh five", 1900 -> "nineteen hundred".

    The voice model reads digits ambiguously (the owner heard "1917" as "1970"), so years are spoken as words.
    """
    high, low = divmod(year, 100)
    if low == 0:
        return f"{_two_digits(high)} hundred"
    return f"{_two_digits(high)} {'oh ' + _ONES[low] if low < 10 else _two_digits(low)}"


_YEAR = re.compile(r"\b(1[0-9]{3})\b")


def speak_years(text: str) -> str:
    """Years 1000-1999 in a script, written as the narrator should say them."""
    return _YEAR.sub(lambda m: year_words(int(m.group(1))), text)


def merge_spoken_years(words: list[Word]) -> list[Word]:
    """Speech-to-text may write a spoken year as words: put it back as digits for captions and matching.

    "nineteen" "seventeen," -> "1917,"; punctuation on the last word is kept.
    """
    by_words = {year_words(y).replace("-", " "): y for y in range(1000, 2000)}
    out: list[Word] = []
    i = 0
    while i < len(words):
        for span in (4, 3, 2):
            chunk = words[i : i + span]
            if len(chunk) < span:
                continue
            spoken = " ".join(re.sub(r"[^a-z\- ]", "", w.text.lower()) for w in chunk).replace("-", " ")
            if spoken in by_words:
                tail = re.sub(r"^.*?([.,!?;:]*)$", r"\1", chunk[-1].text)
                out.append(Word(f"{by_words[spoken]}{tail}", chunk[0].start, chunk[-1].end))
                i += span
                break
        else:
            out.append(words[i])
            i += 1
    return out
