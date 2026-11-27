"""
escape_toby.py - Local-First 浏览器标签页逃生舱与 Obsidian 归档器
兼容 Toby JSON / OneTab / Chrome 书签，并发剔除死链，秒转 Obsidian 知识库与离线检索页。
代码量严格遵守全局红线 <= 300 行。
"""
import os, sys, json, re, asyncio
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Tuple, Any
from urllib.parse import urlparse
import httpx
from bs4 import BeautifulSoup

CATEGORY_RULES = {
    "AI Tools": ["openai", "anthropic", "claude", "chatgpt", "huggingface", "midjourney", "gemini", "perplexity", "replicate", "deepseek", "ollama", "mistral"],
    "Development": ["github", "gitlab", "stackoverflow", "npmjs", "pypi", "python", "rust-lang", "dev.to", "api", "docker", "kubernetes", "vercel", "supa", "git"],
    "Design": ["figma", "dribbble", "behance", "unsplash", "pexels", "icon", "font", "color", "palette", "ui", "ux", "css", "svg", "tailwind"],
    "Reading": ["medium", "substack", "blog", "news", "hackernews", "arxiv", "paper", "techcrunch", "theverge", "wiki", "youtube", "infoworld"],
    "Productivity": ["notion", "obsidian", "linear", "trello", "asana", "slack", "calendar", "mail", "gmail", "docs", "sheet", "workspace"]
}

def classify(url: str, title: str, cur_cat: str) -> str:
    if cur_cat and cur_cat not in ("Imported Bookmarks", "OneTab Imports", "Uncategorized", "General", "Bookmarks bar", "Other bookmarks"):
        return cur_cat
    target = f"{url.lower()} {title.lower()}"
    for cat, kws in CATEGORY_RULES.items():
        if any(kw in target for kw in kws):
            return cat
    return "General"

def detect_format(content: str) -> str:
    stripped = content.strip()
    if stripped.startswith(("{", "[")):
        try:
            json.loads(stripped)
            return "toby_json"
        except Exception:
            pass
    if any(k in content for k in ("<!DOCTYPE NETSCAPE", "<H3", "<DL>")):
        return "bookmarks_html"
    return "onetab_text"

def parse_toby_json(data: Any) -> Dict[str, List[Dict[str, str]]]:
    cats: Dict[str, List[Dict[str, str]]] = {}
    lists = data.get("lists") or data.get("collections") or ([data] if "cards" in data else []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    for lst in lists:
        list_name = lst.get("title") or lst.get("name") or "Uncategorized"
        for card in (lst.get("cards") or lst.get("tabs") or []):
            url = (card.get("url") or card.get("link") or "").strip()
            if url:
                t = (card.get("customTitle") or card.get("title") or card.get("name") or url).strip()
                cat = classify(url, t, list_name.strip())
                cats.setdefault(cat, []).append({"title": t or url, "url": url, "desc": (card.get("description") or card.get("note") or "").strip(), "category": cat})
    return cats

def parse_bookmarks_html(content: str) -> Dict[str, List[Dict[str, str]]]:
    cats: Dict[str, List[Dict[str, str]]] = {}
    soup = BeautifulSoup(content, "html.parser")
    for h3 in soup.find_all("h3"):
        cat_name = h3.get_text().strip() or "Imported Bookmarks"
        dl = h3.find_next_sibling("dl") or (h3.parent.find("dl") if h3.parent else None)
        if dl:
            for a in dl.find_all("a"):
                url = a.get("href", "").strip()
                if url.startswith(("http://", "https://")):
                    t = a.get_text().strip() or url
                    final_cat = classify(url, t, cat_name)
                    cats.setdefault(final_cat, []).append({"title": t, "url": url, "desc": "", "category": final_cat})
    if not cats:
        for a in soup.find_all("a"):
            url = a.get("href", "").strip()
            if url.startswith(("http://", "https://")):
                t = a.get_text().strip() or url
                final_cat = classify(url, t, "General")
                cats.setdefault(final_cat, []).append({"title": t, "url": url, "desc": "", "category": final_cat})
    return cats

def parse_onetab_text(content: str) -> Dict[str, List[Dict[str, str]]]:
    cats: Dict[str, List[Dict[str, str]]] = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"): continue
        parts = line.split(" | ", 1) if " | " in line else line.split(" ", 1)
        url = parts[0].strip()
        title = parts[1].strip() if len(parts) > 1 else url
        if url.startswith(("http://", "https://")):
            cat = classify(url, title, "OneTab Imports")
            cats.setdefault(cat, []).append({"title": title or url, "url": url, "desc": "", "category": cat})
    return cats

async def check_url(client: httpx.AsyncClient, item: Dict[str, str], sem: asyncio.Semaphore) -> Tuple[Dict[str, str], bool, str]:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
    async with sem:
        try:
            resp = await client.head(item["url"], headers=headers, follow_redirects=True, timeout=4.5)
            if resp.status_code < 400 or resp.status_code in (401, 403):
                return item, True, f"{resp.status_code} Alive"
            if resp.status_code in (404, 410):
                return item, False, f"HTTP {resp.status_code} Not Found"
            resp_get = await client.get(item["url"], headers=headers, follow_redirects=True, timeout=4.5)
            if resp_get.status_code < 400 or resp_get.status_code in (401, 403):
                return item, True, f"{resp_get.status_code} Alive"
            return item, False, f"HTTP {resp_get.status_code}"
        except httpx.ConnectTimeout:
            return item, False, "Connection Timeout"
        except httpx.ConnectError:
            return item, False, "DNS/Connection Error"
        except Exception as e:
            return item, False, f"Failed: {type(e).__name__}"

async def audit_links(items: List[Dict[str, str]], concurrency: int = 25) -> Tuple[List[Dict[str, str]], List[Tuple[Dict[str, str], str]]]:
    sem = asyncio.Semaphore(concurrency)
    limits = httpx.Limits(max_keepalive_connections=concurrency, max_connections=concurrency)
    async with httpx.AsyncClient(limits=limits, verify=False) as client:
        results = await asyncio.gather(*[check_url(client, it, sem) for it in items])
    alive = [it for it, ok, _ in results if ok]
    dead = [(it, err) for it, ok, err in results if not ok]
    return alive, dead

def export_obsidian_vault(categories: Dict[str, List[Dict[str, str]]], out_dir: Path):
    vault = out_dir / "Obsidian_Vault"
    vault.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d")
    for cat, links in categories.items():
        if not links: continue
        safe = re.sub(r'[\\/*?:"<>|]', "_", cat).strip()
        slug = re.sub(r'[^a-zA-Z0-9_\u4e00-\u9fa5]', '_', cat).lower()
        content = f"---\ntitle: \"{cat}\"\ncategory: \"{cat}\"\ntotal_links: {len(links)}\nexported_at: {today}\ntags:\n  - toby-escape\n  - tab-archive\n  - category/{slug}\n---\n\n# 📂 {cat}\n\n> 本分类已完成 Local-First 归档与 404 死链剥离。共收录 **{len(links)}** 个存活链接。\n\n| 网站标题 | 链接直达 | 域名 |\n| :--- | :--- | :--- |\n"
        for it in links:
            dom = urlparse(it["url"]).netloc or "web"
            desc = f" - *{it['desc']}*" if it["desc"] else ""
            t_clean = it["title"].replace("|", " - ").strip()
            content += f"| [{t_clean}]({it['url']}){desc} | [🔗 打开]({it['url']}) | `{dom}` |\n"
        (vault / f"{safe}.md").write_text(content, encoding="utf-8")

def export_dead_report(dead: List[Tuple[Dict[str, str], str]], out_dir: Path):
    today = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    report = f"# ⚠️ Toby Escape - 404 死链与失效链接清理报告\n\n- **清理时间**：{today}\n- **死链总数**：{len(dead)}\n- **状态**：已从 Obsidian 知识库中自动隔离，未污染本地笔记。\n\n| 原始分类 | 网页标题 | 失效 URL | 探测失败原因 |\n| :--- | :--- | :--- | :--- |\n"
    for it, err in dead:
        report += f"| {it['category']} | {it['title']} | `{it['url']}` | 🔴 **{err}** |\n"
    (out_dir / "dead_links.md").write_text(report, encoding="utf-8")

def export_html_index(categories: Dict[str, List[Dict[str, str]]], out_dir: Path):
    items = [{"title": it["title"], "url": it["url"], "category": c, "domain": urlparse(it["url"]).netloc} for c, its in categories.items() for it in its]
    json_str = json.dumps(items, ensure_ascii=False)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Toby Escape - Offline Tab Pod</title>
<style>
  :root {{ --bg: #0b0f19; --card: #151e32; --border: #24324f; --text: #f1f5f9; --muted: #94a3b8; --accent: #38bdf8; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); padding: 32px 20px; }}
  .wrap {{ max-width: 1100px; margin: 0 auto; }}
  header {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 1px solid var(--border); padding-bottom: 16px; margin-bottom: 24px; }}
  h1 {{ font-size: 24px; font-weight: 700; color: #fff; }}
  .meta {{ color: var(--muted); font-size: 13px; }}
  .search {{ width: 100%; padding: 14px 18px; border-radius: 10px; border: 1px solid var(--border); background: var(--card); color: #fff; font-size: 16px; margin-bottom: 18px; outline: none; }}
  .search:focus {{ border-color: var(--accent); }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 22px; }}
  .pill {{ padding: 6px 14px; border-radius: 20px; font-size: 13px; background: var(--card); border: 1px solid var(--border); cursor: pointer; color: var(--muted); }}
  .pill.active, .pill:hover {{ background: var(--accent); color: #000; font-weight: 700; border-color: var(--accent); }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }}
  .c-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; display: flex; flex-direction: column; justify-content: space-between; text-decoration: none; color: inherit; transition: 0.15s; }}
  .c-card:hover {{ border-color: var(--accent); transform: translateY(-2px); }}
  .c-tag {{ font-size: 11px; text-transform: uppercase; color: var(--accent); font-weight: 700; margin-bottom: 6px; }}
  .c-title {{ font-size: 15px; font-weight: 600; line-height: 1.4; margin-bottom: 8px; color: #fff; }}
  .c-dom {{ font-size: 12px; color: var(--muted); }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div><h1>🚀 Toby Escape 本地检索舱</h1><p class="meta">Local-First · 零云端依赖 · 自动剥离 404 死链</p></div>
    <div class="meta" id="stat-count">{len(items)} 存活标签</div>
  </header>
  <input type="text" id="q" class="search" placeholder="🔍 快速搜索书签、分类或域名..." autofocus>
  <div class="pills" id="filters"><button class="pill active" data-c="all">全部 ({len(items)})</button></div>
  <div class="grid" id="grid"></div>
</div>
<script>
  const D = {json_str}; let cur = 'all';
  const g = document.getElementById('grid'), q = document.getElementById('q'), fl = document.getElementById('filters'), st = document.getElementById('stat-count');
  const counts = {{}}; D.forEach(x => counts[x.category] = (counts[x.category] || 0) + 1);
  Object.keys(counts).forEach(c => {{
    const b = document.createElement('button'); b.className = 'pill'; b.textContent = `${{c}} (${{counts[c]}})`;
    b.onclick = () => {{ document.querySelectorAll('.pill').forEach(p => p.classList.remove('active')); b.classList.add('active'); cur = c; render(); }};
    fl.appendChild(b);
  }});
  function render() {{
    const s = q.value.toLowerCase().trim();
    const list = D.filter(x => (cur === 'all' || x.category === cur) && (!s || x.title.toLowerCase().includes(s) || x.domain.toLowerCase().includes(s) || x.category.toLowerCase().includes(s)));
    st.textContent = `展示 ${{list.length}} / ${{D.length}} 标签`;
    g.innerHTML = list.map(x => `<a href="${{x.url}}" target="_blank" class="c-card" rel="noopener"><div><div class="c-tag">${{x.category}}</div><div class="c-title">${{x.title}}</div></div><div class="c-dom">🔗 ${{x.domain}}</div></a>`).join('');
  }}
  q.oninput = render; render();
</script>
</body>
</html>"""
    (out_dir / "index.html").write_text(html, encoding="utf-8")

async def main():
    if len(sys.argv) < 2:
        print("Usage: python escape_toby.py <input_file> [--output-dir <dir>] [--skip-audit]")
        print("Supported formats: Toby JSON, OneTab text, Chrome bookmarks.html")
        sys.exit(1)
    inp = Path(sys.argv[1])
    if not inp.exists():
        print(f"Error: {inp} not found."); sys.exit(1)
    out_idx = sys.argv.index("--output-dir") if "--output-dir" in sys.argv else -1
    out_dir = Path(sys.argv[out_idx + 1]) if out_idx != -1 and out_idx + 1 < len(sys.argv) else inp.parent / f"{inp.stem}_escaped"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = inp.read_text(encoding="utf-8", errors="ignore")
    fmt = detect_format(raw)
    print(f"[*] Input: {inp.name} | Detected: [{fmt}]")
    cats = parse_toby_json(json.loads(raw)) if fmt == "toby_json" else (parse_bookmarks_html(raw) if fmt == "bookmarks_html" else parse_onetab_text(raw))
    total = sum(len(its) for its in cats.values())
    print(f"[+] Loaded {total} bookmarks across {len(cats)} categories.")
    all_items = [it for its in cats.values() for it in its]
    alive_cats, dead = cats, []
    if "--skip-audit" not in sys.argv:
        print(f"[*] Probing {total} URLs for 404/timeouts (concurrency=35)...")
        t0 = datetime.now()
        alive, dead = await audit_links(all_items, concurrency=35)
        print(f"[+] Audit in {(datetime.now()-t0).total_seconds():.2f}s: {len(alive)} alive, {len(dead)} quarantined.")
        alive_cats = {}
        for it in alive: alive_cats.setdefault(it["category"], []).append(it)
    export_obsidian_vault(alive_cats, out_dir)
    if dead: export_dead_report(dead, out_dir)
    export_html_index(alive_cats, out_dir)
    print(f"🎉 Escape completed -> {out_dir.resolve()}\n   ├─ Obsidian_Vault/ ({len(alive_cats)} categories)\n   ├─ dead_links.md ({len(dead)} dead links)\n   └─ index.html (offline search)")

if __name__ == "__main__":
    asyncio.run(main())
