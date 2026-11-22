"""Builds small EPUB files for tests, so parser tests don't depend on downloaded books."""

import zipfile
from pathlib import Path

CONTAINER_XML = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>"""

OPF_TEMPLATE = """<?xml version="1.0"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>{title}</dc:title>
    <dc:creator>{author}</dc:creator>
  </metadata>
  <manifest>{items}</manifest>
  <spine>{itemrefs}</spine>
</package>"""

XHTML_TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title></head>
<body>{body}</body></html>"""


def make_epub(
    path: Path,
    documents: list[str],
    title: str = "Frankenstein; Or, The Modern Prometheus",
    author: str = "Shelley, Mary Wollstonecraft",
) -> Path:
    """Write an EPUB whose spine is `documents` (XHTML body fragments) in the given order.

    The manifest lists the files in reverse, so tests also check that reading
    order comes from the spine, not the manifest.
    """
    ids = [f"doc{i}" for i in range(len(documents))]
    items = "".join(
        f'<item id="{i}" href="text/{i}.html" media-type="application/xhtml+xml"/>'
        for i in reversed(ids)
    )
    itemrefs = "".join(f'<itemref idref="{i}"/>' for i in ids)
    with zipfile.ZipFile(path, "w") as epub:
        epub.writestr("mimetype", "application/epub+zip")
        epub.writestr("META-INF/container.xml", CONTAINER_XML)
        epub.writestr(
            "OEBPS/content.opf",
            OPF_TEMPLATE.format(title=title, author=author, items=items, itemrefs=itemrefs),
        )
        for doc_id, body in zip(ids, documents, strict=True):
            epub.writestr(f"OEBPS/text/{doc_id}.html", XHTML_TEMPLATE.format(body=body))
    return path
