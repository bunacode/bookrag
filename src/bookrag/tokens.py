"""Counting tokens the way the embedding model does, for the chunk budget."""

from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from bookrag.chunking import TokenCounter
from bookrag.config import ModelsConfig


def load_token_counter(models: ModelsConfig) -> TokenCounter:
    """Return a function giving the embedding model's token count for a piece of text.

    Downloads only the tokenizer file (a few MB), not the model. Special tokens are left
    out, because the chunker counts pieces of text that are later joined.
    """
    path = hf_hub_download(models.embedding, "tokenizer.json", cache_dir=models.cache_dir)
    tokenizer = Tokenizer.from_file(path)

    def count_tokens(text: str) -> int:
        return len(tokenizer.encode(text, add_special_tokens=False).ids)

    return count_tokens
