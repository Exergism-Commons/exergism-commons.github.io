from pathlib import Path
import unittest

import sync_publications as publications


def record(identifier: str, *, title: str = "Example", related: str = "https://github.com/Exergism-Commons/exergism/tree/main", version: str = "1.0") -> dict:
    return {
        "id": int(identifier),
        "doi": f"10.5281/zenodo.{identifier}",
        "metadata": {
            "title": title,
            "version": version,
            "publication_date": "2026-12-23",
            "description": "<p>A source &amp; a result.</p>",
            "access_right": "open",
            "creators": [{"orcid": publications.ORCID}],
            "resource_type": {"type": "publication", "subtype": "preprint", "title": "Preprint"},
            "related_identifiers": [{"relation": "isDerivedFrom", "identifier": related}],
        },
        "files": [{"key": "paper.pdf"}, {"key": "paper-es.pdf"}],
    }


class PublicationSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
        section = publications.SECTION.search(self.html)
        self.ids = publications.DOI_PATTERN.findall(section.group())
        self.latest = {identifier: record(identifier) for identifier in self.ids}
        self.search_results = list(self.latest.values())

    def get_json(self, path: str) -> dict:
        if path.startswith("/api/records?"):
            return {"hits": {"hits": self.search_results}}
        identifier = path.split("/")[3]
        return self.latest[identifier]

    def test_existing_cards_are_preserved_byte_for_byte(self) -> None:
        self.assertEqual(publications.synchronize(self.html, self.get_json), self.html)

    def test_new_publication_is_added_once_and_escaped(self) -> None:
        new = record("99999991", title='<script>alert("test")</script>')
        self.latest["99999991"] = new
        self.search_results += [new, new, record("99999992", related="https://github.com/Exergism-Commons/exergism-other")]
        updated = publications.synchronize(self.html, self.get_json)
        self.assertIn("&lt;script&gt;", updated)
        self.assertNotIn('<script>alert("test")</script>', updated)
        self.assertNotIn("zenodo.99999992", updated)
        self.assertIn("paper-es.pdf?download=1", updated)
        self.assertEqual(publications.synchronize(updated, self.get_json), updated)

    def test_new_version_replaces_card_and_old_discovery_result_does_not_duplicate_it(self) -> None:
        original_id = self.ids[0]
        new = record("99999993", title="Revised title", version="1.1")
        self.latest[original_id] = new
        self.latest["99999993"] = new
        self.search_results.append(new)
        updated = publications.synchronize(self.html, self.get_json)
        section = publications.SECTION.search(updated).group()
        self.assertEqual(len(publications.PANEL.findall(section)), len(self.ids))
        self.assertNotIn(f"zenodo.{original_id}", section)
        self.assertIn("v1.1 · Updated 23 December 2026", section)
        self.assertEqual(publications.synchronize(updated, self.get_json), updated)

    def test_unrelated_orcid_record_must_not_replace_existing_card(self) -> None:
        self.latest[self.ids[0]] = record(self.ids[0], related="https://example.com/other")
        with self.assertRaises(ValueError):
            publications.synchronize(self.html, self.get_json)

    def test_publication_requires_matching_doi_and_pdf_filename(self) -> None:
        invalid = record("99999994")
        invalid["doi"] = "10.5281/zenodo.123"
        with self.assertRaises(ValueError):
            publications.render_card(invalid, "test-title")
        unsafe = record("99999994")
        unsafe["files"] = [{"key": "../other.pdf"}]
        with self.assertRaises(ValueError):
            publications.render_card(unsafe, "test-title")


if __name__ == "__main__":
    unittest.main()
