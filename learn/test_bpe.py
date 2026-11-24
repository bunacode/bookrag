"""Tests for the BPE exercise. Run: uv run pytest learn/test_bpe.py -v

They're ordered the way you'll build things: count_pairs, then merge_pair,
then train, then encode_word.
"""

from collections import Counter

from learn.bpe import count_pairs, encode_word, merge_pair, pretokenize, train

TOY_TEXT = "low low low lower lower newest newest newest"


# --- count_pairs ---


def test_count_pairs_counts_each_neighbour_pair() -> None:
    assert count_pairs(Counter({("a", "b", "c"): 1})) == {("a", "b"): 1, ("b", "c"): 1}


def test_count_pairs_weights_by_word_count() -> None:
    assert count_pairs(Counter({("a", "b", "a", "b"): 2})) == {("a", "b"): 4, ("b", "a"): 2}


def test_count_pairs_ignores_single_symbol_words() -> None:
    assert count_pairs(Counter({(".",): 10})) == {}


# --- merge_pair ---


def test_merge_pair_joins_every_occurrence() -> None:
    words = Counter({("a", "b", "c", "a", "b"): 1})

    assert merge_pair(words, ("a", "b")) == {("ab", "c", "ab"): 1}


def test_merge_pair_keeps_counts_and_other_words() -> None:
    words = Counter({("a", "b"): 3, ("c", "d"): 2})

    assert merge_pair(words, ("a", "b")) == {("ab",): 3, ("c", "d"): 2}


def test_merge_pair_does_not_overlap() -> None:
    # "aaa" holds the pair (a, a) twice, overlapping. Only the first is merged.
    assert merge_pair(Counter({("a", "a", "a"): 1}), ("a", "a")) == {("aa", "a"): 1}


# --- train ---


def test_first_merges_on_the_worked_example() -> None:
    merges = train(TOY_TEXT, num_merges=4)

    # See the worked example in bpe.py for why these come first.
    assert merges == [("l", "o"), ("lo", "w"), ("Ġ", "low"), ("e", "s")]


def test_training_stops_when_nothing_is_left_to_merge() -> None:
    merges = train("ab ab", num_merges=100)

    assert merges == [("a", "b"), ("Ġ", "ab")]


def test_training_is_deterministic() -> None:
    assert train(TOY_TEXT, 10) == train(TOY_TEXT, 10)


# --- encode_word ---


def test_encode_reproduces_learned_words() -> None:
    merges = train(TOY_TEXT, num_merges=20)

    assert encode_word("Ġlow", merges) == ["Ġlow"]
    assert encode_word("Ġnewest", merges) == ["Ġnewest"]


def test_unseen_word_is_built_from_known_pieces() -> None:
    merges = train(TOY_TEXT, num_merges=20)

    # "lowest" and "widest" never appeared, but "Ġlow" and "est" did.
    assert encode_word("Ġlowest", merges) == ["Ġlow", "est"]
    assert encode_word("Ġwidest", merges) == ["Ġ", "w", "i", "d", "est"]


def test_unknown_characters_stay_as_characters() -> None:
    assert encode_word("Ġxyz", merges=[]) == ["Ġ", "x", "y", "z"]


def test_encoding_never_loses_characters() -> None:
    merges = train(TOY_TEXT, num_merges=20)

    for word in ["Ġlower", "Ġnewer", "Ġwidest", "Ġzebra"]:
        assert "".join(encode_word(word, merges)) == word


# --- pretokenize (given, but worth reading) ---


def test_pretokenize_marks_words_and_separates_punctuation() -> None:
    assert pretokenize("low low lower.") == {
        ("Ġ", "l", "o", "w"): 2,
        ("Ġ", "l", "o", "w", "e", "r"): 1,
        (".",): 1,
    }
