# Tokens

Language models don't read letters or words. They read tokens: pieces of text from a fixed
vocabulary, each with a number. A common word is usually one token, a rare word is split into
several, and a space is often glued to the start of the next word. Qwen3-Embedding, the model
bookrag uses for search, has a vocabulary of 151,669 tokens.

Every limit a model has is counted in tokens, not characters. That's why bookrag measures
chunk sizes in Qwen tokens: a chunk of "at most 512 tokens" is a promise about what the
embedding model will see, while 512 characters or words would be only a rough guess.

## Byte-pair encoding

Most current tokenizers, Qwen's included, are built with byte-pair encoding (BPE). Training
starts with every text split into single bytes, so any text can be represented. Then it
repeats one step many thousands of times:

1. Count every pair of neighbouring symbols across the training text.
2. Take the most frequent pair, say `l` followed by `o`, and make it a new symbol `lo`.
3. Replace every occurrence of that pair with the new symbol.

On a tiny corpus of "low" ×5, "lot" ×3 and "newer" ×2, the most frequent pair is `l o`
(8 times), ahead of `o w` (5) and `o t` (3). Merging it turns "low" into `lo w` and "lot"
into `lo t`. Now `lo w` occurs 5 times and `o w` 0 times, because every `o` that was followed
by `w` is now inside `lo`. That's why the counts have to be redone
(or updated) after every merge. After enough merges, frequent words become single symbols
and rare words stay split into familiar parts.

Encoding new text replays the learned merges in the order they were learned. The list of
merges, not the vocabulary alone, defines the tokenizer.

## One thing worth measuring

Is the token count of two paragraphs joined together just the sum of their counts? On
Pride and Prejudice, joining neighbouring paragraphs with a blank line almost always costs
one token *less* than counting the parts separately, because the separator merges with
neighbouring whitespace. It's never more. So summing paragraph counts gives a safe upper
bound, which a faster chunker could use.

## In bookrag

`load_token_counter` in `src/bookrag/tokens.py` loads only Qwen3-Embedding's
`tokenizer.json` (a few MB) from the Hugging Face cache, not the model itself, and returns a
function from text to token count. The chunker takes that function as an argument, so tests
can use a simple word count instead.
