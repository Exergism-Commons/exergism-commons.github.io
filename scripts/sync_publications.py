"""Synchronize verified, publicly deposited Exergism papers into the static site."""

from __future__ import annotations

import argparse
from datetime import date
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
ORCID = "0009-0001-6172-9343"
ZENODO = "https://zenodo.org"
DOI_PATTERN = re.compile(r'https://doi\.org/10\.5281/zenodo\.(\d+)')
SECTION = re.compile(r'<section id="research"[^>]*>.*?</section>', re.DOTALL)
PANEL = re.compile(
    r'^      <article class="contribute-panel publication-panel" aria-labelledby="([^\"]+)">.*?^      </article>',
    re.MULTILINE | re.DOTALL,
)
PAPER_TYPES = {"preprint", "article", "conferencepaper", "workingpaper", "report"}
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


class PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"p", "br", "div", "li"}:
            self.parts.append(" ")


def plain_text(markup: str) -> str:
    parser = PlainText()
    parser.feed(markup)
    return " ".join("".join(parser.parts).split())


def api_json(path: str) -> dict:
    url = ZENODO + path if path.startswith("/") else path
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "zenodo.org" or not parsed.path.startswith("/api/records"):
        raise ValueError(f"unexpected Zenodo API URL: {url}")
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "Exergism-Commons-publications/1.0"})
    with urlopen(request, timeout=30) as response:
        if urlsplit(response.geturl()).netloc != "zenodo.org":
            raise ValueError("Zenodo API redirected outside zenodo.org")
        return json.load(response)


def discovery(get_json=api_json) -> list[dict]:
    query = urlencode({"q": f'creators.orcid:"{ORCID}"', "size": 25, "sort": "mostrecent"})
    url = f"/api/records?{query}"
    records: list[dict] = []
    pages: set[str] = set()
    while url:
        if url in pages:
            raise ValueError("Zenodo returned a repeated search page")
        pages.add(url)
        page = get_json(url)
        records.extend(page["hits"]["hits"])
        url = page.get("links", {}).get("next")
    return records


def is_exergism_paper(record: dict) -> bool:
    metadata = record["metadata"]
    resource = metadata.get("resource_type", {})
    author_matches = any(creator.get("orcid") == ORCID for creator in metadata.get("creators", []))
    provenance_matches = any(
        reference.get("relation", "").lower() == "isderivedfrom"
        and (identifier := urlsplit(reference.get("identifier", ""))).scheme == "https"
        and identifier.netloc == "github.com"
        and identifier.path.rstrip("/").lower().split("/")[1:3] == ["exergism-commons", "exergism"]
        for reference in metadata.get("related_identifiers", [])
    )
    return (
        author_matches
        and provenance_matches
        and resource.get("type") == "publication"
        and resource.get("subtype") in PAPER_TYPES
        and metadata.get("access_right") == "open"
    )


def record_id(record: dict) -> str:
    identifier = str(record["id"])
    if not identifier.isascii() or not identifier.isdecimal() or record["doi"] != f"10.5281/zenodo.{identifier}":
        raise ValueError("published record does not have a matching version-specific Zenodo DOI")
    return identifier


def pdf_names(record: dict) -> list[str]:
    names = sorted(file["key"] for file in record["files"] if file["key"].lower().endswith(".pdf"))
    if not names or len(set(names)) != len(names):
        raise ValueError(f"record {record['id']} needs distinct PDF files")
    if any("/" in name or "\\" in name or name in {".", ".."} for name in names):
        raise ValueError(f"record {record['id']} has an unexpected PDF file name")
    return names


def abstract_excerpt(description: str) -> str:
    words = plain_text(description).split()
    excerpt = " ".join(words[:80])
    return escape(excerpt + ("…" if len(words) > 80 else ""))


def render_card(record: dict, title_id: str, previous: str | None = None) -> str:
    identifier = record_id(record)
    metadata = record["metadata"]
    published = date.fromisoformat(metadata["publication_date"])
    date_text = f"{published.day} {MONTH_NAMES[published.month - 1]} {published.year}"
    version = str(metadata.get("version") or "").removeprefix("v")
    version_text = f" · v{escape(version)}" if version else ""
    updated = "Updated " if previous is not None else ""
    resource = escape(metadata["resource_type"].get("title") or "Publication")
    title = escape(metadata["title"])
    summary = abstract_excerpt(metadata.get("description", ""))
    summary_html = f'<p class="publication-summary">Abstract excerpt: {summary}</p>' if summary else '<p class="publication-summary">See the publication record for the abstract and bibliographic details.</p>'
    record_url = f"{ZENODO}/records/{identifier}"
    doi = f"10.5281/zenodo.{identifier}"
    links = [
        f'          <a class="button button-primary" href="https://doi.org/{doi}">Read the {"preprint" if resource.lower() == "preprint" else "paper"}</a>',
        f'          <a class="button button-secondary" href="{record_url}">Zenodo record</a>',
    ]
    names = pdf_names(record)
    for name in names:
        # A labelled Spanish translation is identifiable from the deposited filename.
        spanish = bool(re.search(r"(?:[-_.]es|[-_.]spa|[-_.]spanish)\.pdf$", name, re.IGNORECASE))
        label = "PDF" if len(names) == 1 else f"PDF ({name})"
        if spanish:
            label = "PDF (Español)"
        elif len(names) == 2 and any(re.search(r"(?:[-_.]es|[-_.]spa|[-_.]spanish)\.pdf$", other, re.IGNORECASE) for other in names):
            label = "PDF (English)"
        links.append(f'          <a class="button button-secondary" href="{record_url}/files/{quote(name)}?download=1">{escape(label)}</a>')
    links.append(f"          <code>{doi}</code>")
    return "\n".join([
        f'      <article class="contribute-panel publication-panel" aria-labelledby="{escape(title_id)}">',
        '        <div class="publication-heading">',
        f'          <p class="eyebrow">{resource}{version_text} · {updated}{date_text}</p>',
        f'          <h2 id="{escape(title_id)}">{title}</h2>',
        "        </div>",
        f"        {summary_html}",
        '        <div class="contribute-actions">',
        *links,
        "        </div>",
        "      </article>",
    ])


def synchronize(html: str, get_json=api_json) -> str:
    sections = list(SECTION.finditer(html))
    if len(sections) != 1:
        raise ValueError("expected exactly one research section")
    section = sections[0].group()
    panels = list(PANEL.finditer(section))
    if not panels:
        raise ValueError("no existing publication cards found")

    known_latest: set[str] = set()
    replacements: list[tuple[str, str]] = []
    for panel in panels:
        existing = panel.group()
        dois = DOI_PATTERN.findall(existing)
        if len(dois) != 1:
            raise ValueError("each card must have one version-specific DOI link")
        latest = get_json(f"/api/records/{dois[0]}/versions/latest")
        identifier = record_id(latest)
        if not is_exergism_paper(latest) or identifier in known_latest:
            raise ValueError(f"unexpected or duplicate latest publication for Zenodo {dois[0]}")
        known_latest.add(identifier)
        if identifier != dois[0]:
            replacements.append((existing, render_card(latest, panel.group(1), previous=existing)))

    new_records: list[dict] = []
    for record in discovery(get_json):
        if not is_exergism_paper(record):
            continue
        identifier = record_id(record)
        if identifier in known_latest:
            continue
        latest = get_json(f"/api/records/{identifier}/versions/latest")
        identifier = record_id(latest)
        if not is_exergism_paper(latest):
            raise ValueError(f"unexpected latest version for discovered Zenodo record {record['id']}")
        if identifier not in known_latest:
            new_records.append(latest)
            known_latest.add(identifier)

    for previous, replacement in replacements:
        section = section.replace(previous, replacement, 1)
    if new_records:
        new_records.sort(key=lambda record: (record["metadata"]["publication_date"], int(record["id"])), reverse=True)
        cards = "\n\n".join(render_card(record, f"zenodo-{record_id(record)}-title") for record in new_records)
        first_card = PANEL.search(section)
        assert first_card is not None
        section = section[:first_card.start()] + cards + "\n\n" + section[first_card.start():]
    return html[:sections[0].start()] + section + html[sections[0].end():]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check for updates without writing the website")
    args = parser.parse_args()
    path = ROOT / "index.html"
    original = path.read_text(encoding="utf-8")
    updated = synchronize(original)
    if updated == original:
        print("Research publications are current")
        return 0
    if args.check:
        print("Research publication updates are available")
        return 1
    path.write_text(updated, encoding="utf-8", newline="\n")
    print("Updated research publications from Zenodo")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
