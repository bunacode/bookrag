"""Exercise: build a byte-pair-encoding (BPE) tokenizer from scratch.

THE IDEA
--------
Start with every word split into single characters. Then, again and again:
  1. count every pair of neighbouring symbols, across all words
  2. merge the most frequent pair into one new symbol
  3. record that merge
The ordered list of merges *is* the tokenizer. To tokenize a new word, split it
into characters and replay the merges in the same order.

A WORKED EXAMPLE (this is exactly what test_bpe.py checks)
------------------------------------------------------------
Text: "low low low lower lower newest newest newest"

`pretokenize` gives word counts, each word split into characters:
    ('Ġ','l','o','w')          x3      ("Ġ" marks the space before a word,
    ('Ġ','l','o','w','e','r')  x2       like in Qwen's tokenizer)
    ('Ġ','n','e','w','e','s','t') x3

Pair counts (each pair counted once per occurrence, times the word's count):
    ('Ġ','l'): 5   ('l','o'): 5   ('o','w'): 5   ('w','e'): 5   ('Ġ','n'): 3 ...
Four pairs tie at 5. Ties are broken by picking the smallest pair in normal
Python ordering. Python compares strings by Unicode code point, and 'Ġ' (288)
sorts *after* every plain letter ('l' is 108). So the smallest is ('l','o'),
and the first merge is ('l','o') -> 'lo'.

After that merge the words are:
    ('Ġ','lo','w') x3   ('Ġ','lo','w','e','r') x2   ('Ġ','n','e','w','e','s','t') x3
and the next round counts pairs again on these. The first four merges turn
out to be ('l','o'), ('lo','w'), ('Ġ','low'), ('e','s').

WHAT YOU WRITE
--------------
The four functions marked TODO. `pretokenize` is given, because splitting text
into words isn't the interesting part.

Run the tests with:   uv run pytest learn/test_bpe.py -v

A NOTE ON BYTES
---------------
Real tokenizers start from the 256 possible *bytes*, not characters, so any text
at all (emoji, Chinese, a typo) can always be encoded. We start from characters
because they're easier to read. The algorithm is the same.
"""

import re
from collections import Counter

# A word is a tuple of symbols, e.g. ('Ġ', 'l', 'o', 'w') or, after merges, ('Ġlow',).
Word = tuple[str, ...]
Pair = tuple[str, str]

SPACE_MARKER = "Ġ"


def pretokenize(text: str) -> Counter[Word]:
    """Split text into words, attach a space marker, and count each word.

    "low low lower." -> {('Ġ','l','o','w'): 2, ('Ġ','l','o','w','e','r'): 1, ('.',): 1}
    Punctuation becomes its own word, so a merge never glues a word to a comma.
    """
    pieces = re.findall(r"\w+|[^\w\s]", text)
    return Counter(tuple(SPACE_MARKER + piece) if piece[0].isalnum() else tuple(piece)
                   for piece in pieces)  # fmt: skip


def count_pairs(words: Counter[Word]) -> Counter[Pair]:
    """Count every pair of neighbouring symbols, weighted by how often each word occurs.

    {('a','b','a','b'): 2} -> {('a','b'): 4, ('b','a'): 2}
    """
    # TODO: for each word and its count, walk over neighbouring symbols
    # (word[i], word[i + 1]) and add `count` to that pair.
    pair_counts = Counter()
    for word, count in words.items():
        for i in range(len(word) - 1):
            pair = (word[i], word[i+1])
            pair_counts[pair] += count
    return pair_counts


def merge_pair(words: Counter[Word], pair: Pair) -> Counter[Word]:
    """Return new word counts with every occurrence of `pair` joined into one symbol.

    merge_pair({('a','b','c','a','b'): 1}, ('a','b')) -> {('ab','c','ab'): 1}

    Scan each word left to right. Where the next two symbols equal `pair`, emit
    them joined and skip ahead two; otherwise emit one symbol and move on.
    """
    # TODO
    raise NotImplementedError


def train(text: str, num_merges: int) -> list[Pair]:
    """Learn up to `num_merges` merges from `text`, in the order they were learned.

    Each round: count pairs, pick the most frequent one (ties: the smallest pair),
    merge it everywhere, record it. Stop early if no pairs are left.

    Hint: `max(counts, key=lambda pair: (counts[pair], ...))` can express "most
    frequent, then smallest". Or sort. Either is fine.
    """
    # TODO: start from pretokenize(text), then loop.
    raise NotImplementedError


def encode_word(word: str, merges: list[Pair]) -> list[str]:
    """Tokenize one word (with its space marker, e.g. 'Ġlowest') using learned merges.

    Start from single characters and apply each merge, in the order learned.
    A word made of pieces never seen together just stays split into smaller
    pieces, down to single characters. Nothing is ever "unknown".

    Hint: you can reuse merge_pair by wrapping the word in a Counter of one.
    """
    # TODO
    raise NotImplementedError
