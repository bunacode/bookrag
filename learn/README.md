# Learn: build the pieces yourself

The main project (`src/bookrag/`) uses real libraries. This folder holds short lessons where you
rebuild the key ideas from scratch, so you understand what those libraries do.

Each lesson is **targeted**: it teaches only the Python you need for one function, with
runnable examples, small exercises that check themselves, and hints you can open when stuck.
No prior Python is assumed. Start at lesson 0.

| Lesson | You write | Python you learn |
|---|---|---|
| [00 Python basics](00_python_basics.ipynb) | small warm-up functions | values, names, `==`, `if`/`else`, `def`/`return`, `import` |
| [01 Counting pairs](01_bpe_count_pairs.ipynb) | `count_pairs` | tuples, indexing, `len`, `for`, `range`, `Counter`, `.items()` |
| [02 Merging a pair](02_bpe_merge_pair.ipynb) | `merge_pair` | lists vs tuples, `while`, slicing |

Lessons 01 and onward build a BPE tokenizer, the algorithm that turns text into the tokens a
language model reads. Your finished functions go into `bpe.py`, and `test_bpe.py` checks them.

## Setup (once)

1. Install [uv](https://docs.astral.sh/uv/), then run `uv sync` in the repo root.
2. Open the repo in VS Code (`code .`) and install the **Jupyter** extension.
3. Open a lesson, click **Select Kernel** (top right) → **Python Environments** → `.venv`.

## How each lesson works

1. Run the cells top to bottom with **Shift+Enter**. Change the examples and run them again.
2. Do the **Your turn** cells. They print ✅ or ❌. Some cells fail on purpose, so read the last line of the error.
3. **Predict** on paper before writing the main function.
4. Write the function from the recipe. A skeleton with blanks is hidden under **Stuck?**.
5. Run the check cell until it says OK, then copy your function into `bpe.py` and run the tests.
6. Open **Other ways to write it** to compare your version with other approaches.

Run all the BPE tests from the repo root with `uv run pytest learn/test_bpe.py -v`.
