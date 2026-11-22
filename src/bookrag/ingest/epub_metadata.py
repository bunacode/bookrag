"""Reads an EPUB's title and authors from its package (OPF) file.

An EPUB is a zip file. META-INF/container.xml points at the OPF file, whose
<metadata> section holds Dublin Core fields such as dc:title and dc:creator.
"""

import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

CONTAINER_PATH = "META-INF/container.xml"
CONTAINER_NS = {"c": "urn:oasis:names:tc:opendocument:xmlns:container"}
DUBLIN_CORE_NS = {"dc": "http://purl.org/dc/elements/1.1/"}


@dataclass(frozen=True)
class EpubMetadata:
    title: str
    authors: list[str]


def read_epub_metadata(path: Path) -> EpubMetadata:
    with zipfile.ZipFile(path) as epub:
        opf_path = _find_opf_path(epub)
        opf = ElementTree.fromstring(epub.read(opf_path))
    titles = [_text(el) for el in opf.iterfind(".//dc:title", DUBLIN_CORE_NS)]
    authors = [_text(el) for el in opf.iterfind(".//dc:creator", DUBLIN_CORE_NS)]
    return EpubMetadata(title=next(iter(titles), ""), authors=[a for a in authors if a])


def _find_opf_path(epub: zipfile.ZipFile) -> str:
    container = ElementTree.fromstring(epub.read(CONTAINER_PATH))
    rootfile = container.find(".//c:rootfile", CONTAINER_NS)
    if rootfile is None or not rootfile.get("full-path"):
        raise ValueError("EPUB container.xml does not name a package (OPF) file")
    return rootfile.get("full-path", "")


def _text(element: ElementTree.Element) -> str:
    return " ".join("".join(element.itertext()).split())
