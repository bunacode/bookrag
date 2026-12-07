"""Loads config.toml (plus an optional config.local.toml) into typed settings."""

import os
import tomllib
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, model_validator

CONFIG_FILENAME = "config.toml"
LOCAL_CONFIG_FILENAME = "config.local.toml"
CONFIG_PATH_ENV_VAR = "BOOKRAG_CONFIG"


class CorpusConfig(BaseModel):
    """A collection of books. Either listed in a manifest (downloaded) or read from a folder."""

    manifest: Path | None = None
    source_dir: Path | None = None
    public: bool = False

    @model_validator(mode="after")
    def exactly_one_source(self) -> Self:
        if (self.manifest is None) == (self.source_dir is None):
            raise ValueError("a corpus needs exactly one of `manifest` or `source_dir`")
        return self


class DownloadConfig(BaseModel):
    url_template: str
    delay_seconds: float = 2.0
    user_agent: str = "bookrag-downloader/0.1"


class ChunkingConfig(BaseModel):
    max_tokens: int = 512
    overlap_tokens: int = 0


class ModelsConfig(BaseModel):
    # Hugging Face download cache. Kept inside the project because ~/.cache isn't writable here.
    cache_dir: Path = Path("data/hf/hub")
    # The chunk budget is counted in this model's tokens, since its embeddings are what chunks feed.
    embedding: str = "Qwen/Qwen3-Embedding-0.6B"


class OllamaConfig(BaseModel):
    url: str = "http://127.0.0.1:11434"
    # Same model as [models] embedding, packaged for Ollama (fp16, so no quantisation loss).
    embedding_model: str = "qwen3-embedding:0.6b-fp16"
    chat_model: str = "gemma4:12b-it-qat"


class Settings(BaseModel):
    root: Path
    data_dir: Path
    corpora: dict[str, CorpusConfig]
    download: DownloadConfig
    chunking: ChunkingConfig = ChunkingConfig()
    models: ModelsConfig = ModelsConfig()
    ollama: OllamaConfig = OllamaConfig()

    def corpus(self, name: str) -> CorpusConfig:
        if name not in self.corpora:
            known = ", ".join(sorted(self.corpora)) or "none"
            raise KeyError(f"unknown corpus {name!r} (configured corpora: {known})")
        return self.corpora[name]

    def corpus_data_dir(self, name: str) -> Path:
        """Where everything generated for this corpus is stored."""
        self.corpus(name)
        return self.data_dir / name

    def books_dir(self, name: str) -> Path:
        """Where this corpus's book files are: the download folder, or the user's own folder."""
        corpus = self.corpus(name)
        if corpus.source_dir is not None:
            return corpus.source_dir
        return self.corpus_data_dir(name) / "books"


def load_settings(config_path: Path | None = None) -> Settings:
    path = config_path or _find_config_file()
    raw = _read_toml(path)
    local_path = path.with_name(LOCAL_CONFIG_FILENAME)
    if local_path.exists():
        raw = deep_merge(raw, _read_toml(local_path))
    return _settings_from_raw(raw, root=path.parent.resolve())


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Return `base` with `override` merged in; nested tables merge, other values replace."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _settings_from_raw(raw: dict[str, Any], root: Path) -> Settings:
    settings = Settings.model_validate({**raw, "root": root})
    settings.data_dir = _resolve(settings.data_dir, root)
    settings.models.cache_dir = _resolve(settings.models.cache_dir, root)
    for corpus in settings.corpora.values():
        if corpus.manifest is not None:
            corpus.manifest = _resolve(corpus.manifest, root)
        if corpus.source_dir is not None:
            corpus.source_dir = _resolve(corpus.source_dir, root)
    return settings


def _resolve(path: Path, root: Path) -> Path:
    path = path.expanduser()
    return path if path.is_absolute() else root / path


def _find_config_file() -> Path:
    if env_path := os.environ.get(CONFIG_PATH_ENV_VAR):
        return Path(env_path)
    for directory in [Path.cwd(), *Path.cwd().parents]:
        candidate = directory / CONFIG_FILENAME
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        f"no {CONFIG_FILENAME} found in the current directory or its parents "
        f"(or set {CONFIG_PATH_ENV_VAR})"
    )


def _read_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as f:
        return tomllib.load(f)
