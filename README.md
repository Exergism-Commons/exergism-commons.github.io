# www.exergism.org

Public-facing website for **Exergism Commons**.

This repository serves `https://www.exergism.org/` through GitHub Pages. It is a presentation layer only: canonical philosophical, legal, semantic, funding, governance, and registry authority remains in the repositories and adopted artifacts that own those layers.

## Web architecture

- `www.exergism.org` — public/institutional website and ecosystem entry point (this repository)
- `exergism.org` — intended apex redirect to `www.exergism.org`
- `governance.exergism.org` — human-facing guide to Exergism Commons governance; the governance repository and valid adoption records remain authoritative
- `funding.exergism.org` — public funding intelligence, strategy, opportunities, and funding-governance presentation
- `id.exergism.org` — persistent semantic identifier resolution and vocabulary/ontology access
- project repositories — canonical source, version history, machine-readable records, and domain-specific authority

The website must not become a second source of truth for Exergism, ECL, ECL-PL, Funding, Governance, or persistent identifiers.

The intended separation is:

```text
www.exergism.org
  public presentation / ecosystem navigation

governance.exergism.org
  how Exergism Commons is governed

funding.exergism.org
  how Exergism Commons builds and governs institutional funding capacity

id.exergism.org
  persistent identifiers and dereferenceable semantic resources

GitHub repositories
  canonical source, history, records, validators and domain authority
```

## Brand assets

The public site uses the maintained Exergism Commons and Exergism symbols under `assets/brand/` rather than generated placeholder marks. Their use here is presentational and does not alter project-specific authority, licensing, or semantic identity.

- `commons-symbol.webp` — compact Exergism Commons mark for navigation and small surfaces.
- `commons-crest.webp` — institutional Exergism Commons crest for prominent presentation and social previews.
- `exergism-symbol.webp` — Exergism project symbol used to identify the canonical framework.

## Implementation

The site is intentionally static and dependency-free:

- semantic HTML;
- plain CSS;
- minimal progressive JavaScript;
- no framework or build step;
- GitHub Pages deployment from the default branch.

This keeps the public site replaceable without coupling persistent identifiers or canonical artifacts to a web framework.

## Maintenance automation

- **Publication synchronization** runs daily on GitHub Actions. It checks version-specific Zenodo DOIs and discovers additional open scholarly records associated with the author ORCID and the canonical Exergism repository. Existing cards are preserved unless the deposited version changes. New or revised cards use verified metadata, deposited PDF file names and an excerpt of the published abstract. The job validates the static site before committing presentation changes and requests a GitHub Pages build explicitly.
- **Public portal health** checks HTTPS redirects, the four active public portals, ID content negotiation, verified TLS 1.3 with hybrid X25519MLKEM768 and classical X25519, and upstream Go/Caddy releases against the reviewed ID versions.
- **Dependabot** opens dependency update pull requests for GitHub Actions and the CI-only Pillow dependency.

All three run on GitHub infrastructure without a local machine or an AI agent. The public website remains static HTML, CSS and JavaScript. Git history retains publication updates and CI verifies the generated presentation.
