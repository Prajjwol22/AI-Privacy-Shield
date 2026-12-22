"""Narrow normalization for structured identifiers with original offsets.

This is not general Unicode spoof detection. Do not normalize the user's output.
"""

import unicodedata

# Only common zero-width formatting characters used to split identifiers.
INVISIBLE = frozenset("\u200b\u200c\u200d\u2060\ufeff\u00ad")
PUNCTUATION = dict.fromkeys("\u2010\u2011\u2012\u2013\u2212", "-")
PUNCTUATION.update(dict.fromkeys("\u00a0\u2007\u202f", " "))


def structured_view(text):
    chars, offsets = [], []
    for i, char in enumerate(text):
        if char in INVISIBLE:
            continue
        code = ord(char)
        if 0xFF01 <= code <= 0xFF5E or code == 0x3000:
            char = unicodedata.normalize("NFKC", char)
        elif char in PUNCTUATION:
            char = PUNCTUATION[char]
        elif char.isdecimal() and not char.isascii():
            char = str(unicodedata.decimal(char))
        chars.append(char)
        offsets.append(i)
    return "".join(chars), offsets
