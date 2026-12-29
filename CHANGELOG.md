# Changelog

All notable changes to the pension calculator (**pension.oats.lv**) are
recorded here. Format follows [Keep a Changelog]; versions follow
[SemVer].

[Keep a Changelog]: https://keepachangelog.com/en/1.1.0/
[SemVer]: https://semver.org/

## [Unreleased]

### Removed
- The `tame.oats.lv` site in the Caddyfile. The estimator behind it is
  gone from the server.

### Fixed
- The footer's social icons wrap on a phone instead of running past
  the margin.

### Security
- A failed AI recommendation shows a plain message. The provider's
  error text no longer reaches the visitor, and the log holds only the
  error type and status. The PDF review logs the same way.
- The hourly limit no longer stops working when 10,000 visitors are
  being counted.
- Footer text and links are escaped in `/llms.txt` and the Markdown
  home page.
- Caddy has an IPv6 network, so the limits per visitor see each IPv6
  visitor's own address, counted by its /64 network.
- Fonts are served from `static/fonts/` (the files oatscheck.com
  serves) instead of Google Fonts, so no stylesheet comes from another
  origin and the CSP allows styles and fonts from this site only
  (`style-src 'self'`, no `'unsafe-inline'`).
- `Referrer-Policy` is `same-origin`.
- No contact address in the page source: the publisher block points
  at the contact page, and the saved footer data follows oatscheck.com.

### Added
- `robots.txt` carries the AI crawler rules and the Content-Signal
  line of oatscheck.com.
- `/llms.txt`, and the same Markdown on the home page for a request
  that prefers `text/markdown` (`llms.py`).
- The publisher block has a description, the registered address and a
  contact page.

## [1.0.0] — 2026-07-08

First tagged release. Prior history predates versioning.

### Changed
- Replacement rate is now a true **gross/gross** metric (OECD-style):
  gross pension ÷ gross salary at retirement. The numerator switched
  from a mixed basis (pre-tax P1 + after-tax P2/P3) to all pre-tax —
  P1 (pre-tax) + P2 pre-tax annuity + P3 pre-gains-tax drawdown — sent
  as a new `grossMonthly` field. The denominator was already gross.
  Applied consistently to the report headline, per-scenario cards, and
  the AI-review band so they never diverge. On-screen take-home stays
  net; only the percentage changed (it rises ~5–8 points).

### Notes
- Backward-compatible: falls back to the net total for payloads that
  don't carry `grossMonthly`.
