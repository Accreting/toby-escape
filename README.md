# Toby Escape: Local-First Tab Escape Pod & Obsidian Archiver

> Break free from Toby's 60-tab paywall and cloud data wipe risks. Migrate Toby JSON, OneTab text, and Chrome bookmarks into a clean, 404-free Obsidian vault and an offline instant-search capsule in 30 seconds.

<p align="center">
  <img src="assets/toby_escape_showcase.png" alt="Toby Escape Chrome Side Panel & Local-First Tab Manager" width="100%" />
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> •
  <a href="#core-capabilities">Core Capabilities</a> •
  <a href="#what-you-get">Output Structure</a> •
  <a href="#link-rot-quarantine">Link Rot Quarantine</a> •
  <a href="#why-local-first">Why Local-First</a>
</p>

---

## ⚡ 1-Second Zero-Install Run (via uvx)

No need to clone repositories or manually manage virtual environments. If you have [uv](https://docs.astral.sh/uv/) installed:

```bash
# Ingest Toby JSON export and generate your Obsidian vault
# Install Chrome Extension (No Python required):
# https://chromewebstore.google.com/detail/toby-escape-local-first-t/ejffehphlcgdiajgmddheokbjkgioejn

# Or run CLI locally:
python escape_toby.py ./toby_backup.json --output-dir ./MyVault
python escape_toby.py ./onetab_export.txt --output-dir ./MyVault
python escape_toby.py ./bookmarks.html --output-dir ./MyVault
```

### Standard Local Installation (pip)

```bash
git clone https://github.com/Accreting/toby-escape.git
cd toby-escape
pip install -r requirements.txt

# Run escape
python escape_toby.py ./toby_backup.json
```

---

## 📦 What You Get (Output Structure)

Running Toby Escape against your exported file generates a completely offline, self-contained directory:

```text
MyVault/
├── Obsidian_Vault/                 # Native Obsidian Markdown directory
│   ├── AI & LLMs.md               # Category note with YAML tags & Dataview table
│   ├── Frontend & Design.md       # Color-coded references with direct launch links
│   ├── DevOps & Cloud.md          # Cloud infra bookmarks with domain chips
│   └── Reading.md                 # Articles & research papers
├── dead_links.md                   # Quarantine report of all 404s, 410s & timeouts
└── index.html                      # Zero-dependency offline instant search dashboard
```

### Clean Obsidian Markdown Format

Each Markdown note contains standard YAML frontmatter ready for Obsidian search and Dataview queries:

```markdown
---
title: "AI & LLMs"
category: "AI & LLMs"
total_links: 28
exported_at: 2026-11-22
tags:
  - toby-escape
  - tab-archive
  - category/ai_llms
---

# 📂 AI & LLMs

| Resource Title | Link | Domain |
| :--- | :--- | :--- |
| [OpenAI Platform Documentation](https://platform.openai.com/docs) | [🔗 Open](https://platform.openai.com/docs) | `platform.openai.com` |
| [Anthropic Claude API Reference](https://docs.anthropic.com) | [🔗 Open](https://docs.anthropic.com) | `docs.anthropic.com` |
```

---

## 🛡️ Automated Link Rot & 404 Quarantine Engine

Studies show that 15% to 30% of web bookmarks older than 18 months suffer from silent link rot. Traditional sync extensions blindly dump dead links into your bookmarks.

Toby Escape runs high-speed concurrent HTTP probes (25 concurrent workers with a 4.5-second timeout) to isolate dead pages into `dead_links.md` before populating your vault:

- **Quarantine Guarantee**: Every dead URL is logged with its exact HTTP failure code (`404 Not Found`, `410 Gone`, `Connection Timeout`, `DNS Unresolved`).
- **Pristine Vault**: Zero broken links enter your main notes or knowledge base.

---

## 🎯 Supported Formats

| Format | Source Extension / Browser | Detection |
| :--- | :--- | :--- |
| **Toby JSON** | Toby for Chrome / Edge (`.json` export) | Automatic |
| **OneTab Plain Text** | OneTab (`.txt` export or copy-paste text) | Automatic |
| **Netscape HTML** | Google Chrome / Brave / Edge standard `bookmarks.html` | Automatic |

---

## 🔒 Why Local-First?

1. **No Subscription Taxes**: Toby charges $4.50/month ($54/year) once you exceed 60 tabs. Toby Escape has no tab limits and zero recurring fees.
2. **Immunity from Chrome IndexedDB Corruption**: Browser updates routinely corrupt extension databases, causing catastrophic data loss in OneTab and Toby. Plain Markdown files on your hard drive cannot be wiped by a browser update.
3. **True Data Ownership**: Your bookmarks live as open, readable `.md` files that you can track with Git, edit with any text editor, and keep forever.

---

## 🚀 Pro Roadmap (One-time purchase — Pro License (v1.x) • $9.90)

- [x] Multi-format CLI parser (Toby, OneTab, Chrome Bookmarks)
- [x] Concurrent async 404 dead link isolation
- [x] Obsidian Markdown & offline single-page HTML export
- [x] [**Chrome Web Store Extension**](https://chromewebstore.google.com/detail/toby-escape-local-first-t/ejffehphlcgdiajgmddheokbjkgioejn) (Native Chrome Side Panel, Zero-cloud) • [Official Site](https://toby.tiangoutong.com)
- [ ] Local vector embedding & semantic tab clustering (Ollama / ONNX)
- [ ] Real-time background dead-link watcher with Wayback Machine fallback

---

## License

MIT License. Free and open source for personal research and data archiving.
