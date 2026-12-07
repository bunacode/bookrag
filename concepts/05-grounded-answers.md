# Grounded answers

Retrieval-augmented generation (RAG) answers a question in two steps: search for the few
passages most likely to contain the answer, then give those passages and the question to a
language model. Without the passages, a model can only answer from what it memorised in
training, it can't say where an answer came from, and it will make things up with confidence.

The second step is mostly about writing the prompt so that the model stays inside the text.

## What bookrag's prompt asks for

- **Only the passages.** The system prompt says to answer only from the numbered passages
  given, and the passages are the whole of the evidence.
- **Citations after each claim.** Passages are numbered, and the model has to cite them like
  `[2]` or `[2, 5]`. The page turns those into links, so a reader can check every claim
  against the passage it came from.
- **A fixed refusal.** If the passages don't contain the answer, the model must reply exactly
  "The passages don't say." A fixed sentence is easy to detect, so the page can offer to
  search more widely instead of showing a guess.
- **Plain text.** No Markdown, so the answer reads the same wherever it is shown.

## What retrieval can't fix

The question page logs every question, and the log showed two kinds of failure:

- **Questions about the collection.** "How many books are there?" or "What would you
  recommend?" match no passage in any book. So whenever the page searches (one book or all of them),
  the prompt also carries the catalogue of all 43 titles and authors. The model may answer
  those questions from it, and for a recommendation it says which part isn't from the
  passages.
- **Questions no passage answers.** "What are the best quotes?" asks for a judgement over a
  whole book. No 8 passages can support it, and the refusal is the right answer.

## Cost of a long prompt

With Gemma 4 12B on an RTX 4070, a prompt of 8 passages (about 4,000 tokens) is read at
roughly 2,700 tokens a second, and the answer is written at 55 to 62 tokens a second. A
typical cited answer takes about 3 seconds. The first request after the model loads takes
about 35 seconds.

## In bookrag

The prompts are `SYSTEM_LIBRARY` and `SYSTEM_CHAPTER` in `scripts/ask_ui/index.html`, and
`scripts/ask_ui/server.py` relays them to Ollama. Start it with `scripts/serve.sh`.
