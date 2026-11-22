from pathlib import Path

import pytest

from bookrag.config import deep_merge, load_settings

BASE_CONFIG = """
data_dir = "data"

[corpora.gutenberg]
manifest = "corpus/gutenberg.toml"
public = true

[download]
url_template = "https://example.org/{id}.epub"
"""


def write_config(directory: Path, text: str, name: str = "config.toml") -> Path:
    path = directory / name
    path.write_text(text)
    return path


def test_relative_paths_resolve_against_config_directory(tmp_path: Path) -> None:
    settings = load_settings(write_config(tmp_path, BASE_CONFIG))

    assert settings.data_dir == tmp_path / "data"
    assert settings.corpus("gutenberg").manifest == tmp_path / "corpus/gutenberg.toml"


def test_manifest_corpus_downloads_into_its_data_dir(tmp_path: Path) -> None:
    settings = load_settings(write_config(tmp_path, BASE_CONFIG))

    assert settings.books_dir("gutenberg") == tmp_path / "data/gutenberg/books"


def test_local_config_adds_private_corpus(tmp_path: Path) -> None:
    write_config(tmp_path, '[corpora.private]\nsource_dir = "/srv/books"\n', "config.local.toml")
    settings = load_settings(write_config(tmp_path, BASE_CONFIG))

    private = settings.corpus("private")
    assert private.public is False
    assert settings.books_dir("private") == Path("/srv/books")
    assert settings.corpus_data_dir("private") == tmp_path / "data/private"
    # The public corpus from the main file is still there.
    assert settings.corpus("gutenberg").public is True


def test_home_directory_is_expanded(tmp_path: Path) -> None:
    write_config(tmp_path, '[corpora.private]\nsource_dir = "~/books"\n', "config.local.toml")
    settings = load_settings(write_config(tmp_path, BASE_CONFIG))

    assert settings.books_dir("private") == Path.home() / "books"


def test_corpus_needs_exactly_one_source(tmp_path: Path) -> None:
    both = BASE_CONFIG + '\n[corpora.bad]\nmanifest = "m.toml"\nsource_dir = "books"\n'
    with pytest.raises(ValueError, match="exactly one"):
        load_settings(write_config(tmp_path, both))


def test_unknown_corpus_names_the_known_ones(tmp_path: Path) -> None:
    settings = load_settings(write_config(tmp_path, BASE_CONFIG))

    with pytest.raises(KeyError, match="gutenberg"):
        settings.corpus("missing")


def test_repo_config_loads() -> None:
    settings = load_settings(Path(__file__).resolve().parents[1] / "config.toml")

    assert settings.corpus("gutenberg").public is True
    assert settings.chunking.max_tokens == 512


def test_deep_merge_merges_tables_and_replaces_values() -> None:
    base = {"a": {"x": 1, "y": 2}, "b": 1}
    override = {"a": {"y": 3}, "b": 2}

    assert deep_merge(base, override) == {"a": {"x": 1, "y": 3}, "b": 2}
