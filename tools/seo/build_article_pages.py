#!/usr/bin/env python3
"""Build static, crawlable D-LOG article pages and refresh sitemap.xml.

article.html?slug=... renders articles in the browser from api/articles.json,
so search engines see one page titled "D-LOG Article". This script writes one
server-rendered page per article to articles/<slug>.html (unique title, meta
description, self canonical, OG/Twitter tags, NewsArticle JSON-LD, GA4) and
adds every article page to sitemap.xml with a lastmod.

Stdlib only. Run from anywhere:

    python3 tools/seo/build_article_pages.py

It is also run by .github/workflows/static.yml before each Pages deploy, so
articles added to api/articles.json (tools/research/synthesize_daily.py in the
UnverifiedFile repo writes there) get static pages without a manual step.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARTICLES_JSON = ROOT / "api" / "articles.json"
OUT_DIR = ROOT / "articles"
SITEMAP = ROOT / "sitemap.xml"

SITE = "https://unverifiedfile.com"
SITE_NAME = "The Unverified File"
GA_ID = "G-5115VTJEF0"
YOUTUBE = "https://www.youtube.com/channel/UCL37JaB7QLNubrW4s3xRzJQ"
YOUTUBE_SUB = YOUTUBE + "?sub_confirmation=1"
SUPPORT = "https://buymeacoffee.com/nullrecords"
LOGO = f"{SITE}/logo.png"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,200}$")
SM_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


def esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def safe_url(value: str) -> str:
    value = str(value or "").strip()
    return value if re.match(r"^https?://", value, re.I) else ""


def inline_md(text: str) -> str:
    out = esc(text)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return out


def markdown_to_html(markdown: str) -> str:
    """Python port of markdownToHtml() in article.html, so output matches."""
    out: list[str] = []
    list_type = None

    def close_list():
        nonlocal list_type
        if list_type:
            out.append(f"</{list_type}>")
        list_type = None

    for raw in str(markdown or "").replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            close_list()
            continue
        if re.match(r"^HEADLINE:", line, re.I) or re.match(r"^BODY:$", line, re.I):
            continue
        m = re.match(r"^LEDE:\s*(.+)$", line, re.I)
        if m:
            close_list()
            out.append(f'<p class="article-deck lede-line">{inline_md(m.group(1))}</p>')
            continue
        m = re.match(r"^(EVIDENCE QUALITY|INVESTIGATION GAPS|SOURCES):\s*(.*)$", line, re.I)
        if m:
            close_list()
            out.append(f"<h2>{esc(m.group(1).title())}</h2>")
            if m.group(2):
                out.append(f"<p>{inline_md(m.group(2))}</p>")
            continue
        m = re.match(r"^\*\*([^*]+)\*\*$", line)
        if m:
            close_list()
            out.append(f"<h2>{esc(m.group(1))}</h2>")
            continue
        m = re.match(r"^(#{1,3})\s+(.+)$", line)
        if m:
            close_list()
            level = min(3, len(m.group(1)) + 1)
            out.append(f"<h{level}>{inline_md(m.group(2))}</h{level}>")
            continue
        un = re.match(r"^[-*]\s+(.+)$", line)
        ol = re.match(r"^\d+[.)]\s+(.+)$", line)
        if un or ol:
            wanted = "ul" if un else "ol"
            if list_type != wanted:
                close_list()
                list_type = wanted
                out.append(f"<{wanted}>")
            out.append(f"<li>{inline_md((un or ol).group(1))}</li>")
            continue
        close_list()
        out.append(f"<p>{inline_md(line)}</p>")
    close_list()
    return "\n".join(out)


def plain(text: str) -> str:
    text = re.sub(r"[*`#]", "", str(text or ""))
    return re.sub(r"\s+", " ", text).strip()


def describe(article: dict, limit: int = 155) -> str:
    text = plain(article.get("excerpt") or article.get("ai_summary") or article.get("title"))
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:.")
    return cut + "…"


def iso_date(value) -> str:
    value = str(value or "")[:10]
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return ""


def human_date(value: str) -> str:
    try:
        d = date.fromisoformat(value)
        return f"{d.strftime('%B')} {d.day}, {d.year}"
    except ValueError:
        return value


def host_of(url: str) -> str:
    host = re.sub(r"^https?://([^/?#]+).*$", r"\1", url)
    return re.sub(r"^www\.", "", host)


def page_url(slug: str) -> str:
    return f"{SITE}/articles/{slug}.html"


def json_ld(data: dict) -> str:
    raw = json.dumps(data, ensure_ascii=False, indent=2)
    return raw.replace("</", "<\\/")


GA_SNIPPET = f"""    <!-- Google tag (gtag.js) -->
    <script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>
    <script>
      window.dataLayer = window.dataLayer || [];
      function gtag() {{ dataLayer.push(arguments); }}
      gtag("js", new Date());
      gtag("config", "{GA_ID}");
    </script>"""

STYLE = """    <style>
      html body { padding-top: 0 !important; }
      .article-title { font-family: "Source Serif 4", Georgia, serif; text-wrap: balance; }
      .article-deck { font-family: Inter, system-ui, sans-serif; }
      .article-reading-column { max-width: 780px; margin-inline: auto; }
      .article-hero { position: relative; overflow: hidden; padding: 4.5rem 1rem 3.5rem; text-align: center; }
      .article-hero-bg { position: absolute; inset: 0; z-index: 0; }
      .article-hero-bg img { width: 100%; height: 100%; object-fit: cover; }
      .article-hero-bg::after { content: ""; position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,.82), rgba(15,15,15,.78) 55%, rgba(26,26,26,.96)); }
      .article-hero-inner { position: relative; z-index: 1; max-width: 960px; margin: 0 auto; }
      .article-hero h1 { color: #fff; font-size: clamp(2rem, 1.4rem + 3vw, 3.6rem); line-height: 1.1; margin: 1rem 0 1.4rem; }
      .article-meta { display: flex; flex-wrap: wrap; gap: 1.25rem; justify-content: center; color: #d1d5db; font-size: .9rem; }
      .editorial-body { color: #e5e7eb; font-family: "Source Serif 4", Georgia, serif; font-size: clamp(1.08rem, 1rem + .28vw, 1.25rem); line-height: 1.82; letter-spacing: .005em; }
      .editorial-body p { margin: 0 0 1.45em; }
      .editorial-body h2 { color: #f8fafc; font-family: Inter, system-ui, sans-serif; font-size: clamp(1.45rem, 1.2rem + .8vw, 2rem); font-weight: 700; line-height: 1.25; margin: 2.2em 0 .7em; }
      .editorial-body h3 { color: #b7f7d3; font-family: Inter, system-ui, sans-serif; font-size: 1.18rem; font-weight: 700; margin: 1.8em 0 .55em; }
      .editorial-body strong { color: #fff; font-weight: 700; }
      .editorial-body em { color: #d1fae5; }
      .editorial-body ul, .editorial-body ol { margin: 0 0 1.5em 1.4em; }
      .editorial-body ul { list-style: disc; }
      .editorial-body ol { list-style: decimal; }
      .editorial-body li { margin-bottom: .55em; padding-left: .25em; }
      .lede-line { font-size: 1.25rem; color: #e5e7eb; border-left: 4px solid #00cc66; padding-left: 1.25rem; }
      .article-kicker { font-family: "JetBrains Mono", monospace; letter-spacing: .12em; text-transform: uppercase; }
      .pill { display: inline-block; padding: .45rem 1rem; border: 1px solid #00cc66; color: #00cc66; background: rgba(0,204,102,.15); border-radius: 999px; font-size: .75rem; font-weight: 600; }
      .article-card { background: rgba(15,15,15,.7); border: 1px solid rgba(255,255,255,.05); border-radius: .75rem; padding: clamp(1.35rem, 4vw, 3rem); }
      .summary-panel { background: linear-gradient(135deg, rgba(0,204,102,.12), rgba(15,15,15,.92)); border: 1px solid rgba(0,204,102,.38); border-radius: .75rem; padding: 1.5rem 2rem; margin-bottom: 2.5rem; }
      .summary-panel p, .summary-panel li { font-family: Inter, system-ui, sans-serif; }
      .summary-panel ul { list-style: none; margin: 0; padding: 0; }
      .summary-panel li { position: relative; padding-left: 1.25rem; margin-bottom: .75rem; color: #e5e7eb; }
      .summary-panel li::before { content: ""; position: absolute; left: 0; top: .62em; width: .42rem; height: .42rem; border-radius: 999px; background: #00cc66; }
      .article-media { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); gap: 1rem; margin: 2.5rem 0; }
      .article-media figure { background: #0b0f0d; border: 1px solid rgba(0,204,102,.22); border-radius: .75rem; overflow: hidden; margin: 0; }
      .article-media img { width: 100%; aspect-ratio: 16/9; object-fit: cover; background: #111; }
      .article-media figcaption { padding: .85rem 1rem 1rem; color: #cbd5e1; font: .84rem/1.55 Inter, sans-serif; }
      .connection-card { background: rgba(15,15,15,.78); border: 1px solid rgba(148,163,184,.2); border-left: 3px solid #00cc66; border-radius: .5rem; padding: 1.25rem; margin-bottom: 1rem; }
      .source-list a { overflow-wrap: anywhere; }
      .source-list ol { list-style: decimal; margin-left: 1.25rem; }
      .cta-box { border: 1px solid rgba(0,204,102,.38); border-radius: .75rem; padding: 1.5rem 2rem; margin: 2.5rem auto; max-width: 780px; background: rgba(0,0,0,.35); text-align: center; }
      .cta-row { display: flex; flex-wrap: wrap; gap: .75rem; justify-content: center; margin-top: 1rem; }
      .cta-btn { display: inline-block; padding: .75rem 1.4rem; border-radius: .5rem; font-weight: 700; font-family: Inter, system-ui, sans-serif; text-decoration: none; }
      .cta-yt { background: #ff0055; color: #fff; }
      .cta-sub { border: 2px solid #00cc66; color: #00cc66; }
      .cta-support { background: #ffd700; color: #1a1a1a; }
      .static-nav { display: flex; flex-wrap: wrap; gap: 1rem; align-items: center; padding: .75rem 1rem; border-bottom: 1px solid rgba(0,204,102,.3); background: rgba(26,26,26,.95); font-family: Inter, system-ui, sans-serif; }
      .static-nav a { color: #d1d5db; }
      .static-nav .brand { color: #00cc66; font-weight: 700; margin-right: auto; }
      .back-row { display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; align-items: center; }
    </style>"""


def render_page(article: dict, prev_next: tuple[dict | None, dict | None]) -> str:
    slug = article["slug"]
    title = plain(article.get("title")) or slug
    url = page_url(slug)
    desc = describe(article)
    published = iso_date(article.get("date"))
    modified = iso_date(article.get("updated_at")) or published
    category = plain(article.get("category")) or "D-LOG"
    images = [i for i in (article.get("images") or []) if isinstance(i, dict) and safe_url(i.get("src"))]
    image = safe_url(images[0]["src"]) if images else ""
    share_image = image or LOGO
    hero_image = image or "/splash.webp"
    author = plain(article.get("author")) or SITE_NAME

    ld = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": title[:110],
        "description": desc,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "url": url,
        "datePublished": published,
        "dateModified": modified,
        "articleSection": category,
        "author": {"@type": "Organization", "name": SITE_NAME, "url": SITE + "/"},
        "publisher": {
            "@type": "Organization",
            "name": SITE_NAME,
            "url": SITE + "/",
            "logo": {"@type": "ImageObject", "url": LOGO},
        },
    }
    if image:
        ld["image"] = [image]
    if not published:
        ld.pop("datePublished")
        ld.pop("dateModified")
    if article.get("source_urls"):
        ld["citation"] = [u for u in article["source_urls"] if safe_url(u)][:20]

    breadcrumbs = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Briefing", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "D-LOG Archive", "item": SITE + "/archive.html"},
            {"@type": "ListItem", "position": 3, "name": title, "item": url},
        ],
    }

    findings = [plain(f) for f in (article.get("ai_key_findings") or []) if plain(f)]
    summary_html = ""
    summary_text = plain(article.get("ai_summary") or article.get("excerpt"))
    if summary_text:
        items = "".join(f"<li>{esc(f)}</li>" for f in findings)
        summary_html = f"""
            <aside class="summary-panel" aria-labelledby="ai-summary-title">
              <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
                <h2 id="ai-summary-title" class="text-2xl font-bold text-white article-deck">AI Briefing</h2>
                <span class="article-kicker text-xs text-matrix-green border border-matrix-green/40 rounded-full px-3 py-1">{esc(article.get("ai_confidence") or "Preliminary")} confidence</span>
              </div>
              <p class="text-lg leading-8 text-gray-100 mb-5">{esc(summary_text)}</p>
              {f'<ul>{items}</ul>' if items else ''}
              <p class="text-xs text-gray-400 mt-5 article-deck">Machine-generated research aid. Claims still require source review and editorial verification.</p>
            </aside>"""

    media_html = ""
    if images:
        figs = []
        for img in images:
            src = safe_url(img.get("src"))
            source = safe_url(img.get("source_url")) or src
            figs.append(
                f"""
              <figure>
                <a href="{esc(source)}" target="_blank" rel="noopener noreferrer"><img src="{esc(src)}" alt="{esc(img.get('alt') or title)}" loading="lazy" referrerpolicy="no-referrer" onerror="this.onerror=null;this.src='/splash.webp'"></a>
                <figcaption>{esc(img.get('caption'))} <a href="{esc(source)}" target="_blank" rel="noopener noreferrer" class="text-matrix-green">Credit: {esc(img.get('credit') or 'source')}</a></figcaption>
              </figure>"""
            )
        media_html = f'<section class="article-media" aria-label="Related source imagery">{"".join(figs)}\n            </section>'

    connections = [c for c in (article.get("connections") or []) if isinstance(c, dict) and c.get("match_name")]
    conn_html = ""
    if connections or article.get("connection_overview"):
        cards = "".join(
            f"""
              <div class="connection-card">
                <h3 class="text-lg font-semibold text-white article-deck">{esc(c.get('match_name'))} <span class="article-kicker text-xs text-matrix-green">{esc(c.get('strength') or 'Low')}</span></h3>
                <p class="text-gray-300 leading-7 article-deck">{esc(c.get('reason'))}</p>
              </div>"""
            for c in connections
        )
        conn_html = f"""
          <section class="article-reading-column mt-10" aria-labelledby="connections-title">
            <p class="article-kicker text-xs text-matrix-green mb-3">Relationship scan</p>
            <h2 id="connections-title" class="article-title text-3xl font-bold text-white mb-4">Connections and points of interest</h2>
            <p class="article-deck text-gray-300 leading-8 mb-6">{esc(article.get('connection_overview'))}</p>{cards}
            <p class="article-deck text-sm mt-4"><a class="text-matrix-green" href="/article.html?slug={esc(slug)}#article-connections">Open the interactive connection map</a></p>
          </section>"""

    sources = [u for u in (article.get("source_urls") or []) if safe_url(u)]
    sources_html = ""
    if sources:
        lis = "".join(
            f'<li class="pl-2 text-gray-500"><a href="{esc(u)}" target="_blank" rel="noopener noreferrer" class="article-deck text-sm text-gray-300">[{n}] {esc(host_of(u))}</a></li>'
            for n, u in enumerate(sources, 1)
        )
        sources_html = f"""
          <hr class="border-matrix-green/30 my-8">
          <section class="article-reading-column source-list mb-6" aria-labelledby="sources-title">
            <h2 id="sources-title" class="article-kicker text-xs text-matrix-green mb-4">Source articles</h2>
            <ol class="space-y-3">{lis}</ol>
          </section>"""

    prev_a, next_a = prev_next
    more = []
    if prev_a:
        more.append(f'<a class="text-matrix-green" href="/articles/{esc(prev_a["slug"])}.html">&larr; Newer: {esc(plain(prev_a.get("title")))}</a>')
    if next_a:
        more.append(f'<a class="text-matrix-green" href="/articles/{esc(next_a["slug"])}.html">Older: {esc(plain(next_a.get("title")))} &rarr;</a>')
    more_html = f'<nav class="article-reading-column article-deck back-row mt-8 text-sm" aria-label="More D-LOG reports">{"".join(more)}</nav>' if more else ""

    body_html = markdown_to_html(article.get("body") or article.get("content") or "")
    meta_bits = [f'<span><i class="fas fa-calendar"></i> <time datetime="{published}">{esc(human_date(published))}</time></span>' if published else ""]
    meta_bits.append(f"<span><i class=\"fas fa-user\"></i> {esc(author)}</span>")
    if article.get("readTime"):
        meta_bits.append(f'<span><i class="fas fa-clock"></i> {esc(article["readTime"])}</span>')

    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <base href="/" />
    <title>{esc(title)} | {SITE_NAME}</title>
    <meta name="description" content="{esc(desc)}" />
    <meta name="author" content="{SITE_NAME}" />
    <meta name="robots" content="index, follow, max-image-preview:large" />
    <link rel="canonical" href="{url}" />

    <!-- Open Graph -->
    <meta property="og:type" content="article" />
    <meta property="og:site_name" content="{SITE_NAME}" />
    <meta property="og:url" content="{url}" />
    <meta property="og:title" content="{esc(title)}" />
    <meta property="og:description" content="{esc(desc)}" />
    <meta property="og:image" content="{esc(share_image)}" />
    {f'<meta property="article:published_time" content="{published}" />' if published else ''}
    {f'<meta property="article:modified_time" content="{modified}" />' if modified else ''}
    <meta property="article:section" content="{esc(category)}" />

    <!-- Twitter -->
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:url" content="{url}" />
    <meta name="twitter:title" content="{esc(title)}" />
    <meta name="twitter:description" content="{esc(desc)}" />
    <meta name="twitter:image" content="{esc(share_image)}" />

    <script type="application/ld+json">
{json_ld(ld)}
    </script>
    <script type="application/ld+json">
{json_ld(breadcrumbs)}
    </script>

{GA_SNIPPET}

    <script src="https://cdn.tailwindcss.com"></script>
    <script>
      tailwind.config = {{ theme: {{ extend: {{
        colors: {{ "matrix-green": "#00cc66", "terminal-green": "#0a9461", "cyber-red": "#ff0055", charcoal: "#1a1a1a", "dark-charcoal": "#0f0f0f", "cyber-yellow": "#ffd700" }},
        fontFamily: {{ orbitron: ["Orbitron", "monospace"], mono: ["JetBrains Mono", "Courier New", "monospace"] }} }} }} }};
    </script>
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Orbitron:wght@500;700&family=JetBrains+Mono:wght@400;500;700&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600;8..60,700&display=swap" rel="stylesheet" />
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" />
    <link href="/styles.css" rel="stylesheet" />
    <link href="/community.css" rel="stylesheet" />
{STYLE}
  </head>

  <body class="text-gray-100">
    <!-- Site navigation: js/header.js replaces this fallback when JS runs -->
    <div id="header-container">
      <nav class="static-nav" aria-label="Primary navigation">
        <a class="brand" href="/">THE UNVERIFIED FILE</a>
        <a href="/case-files.html">Case Files</a>
        <a href="/blog.html">Evidence Desk</a>
        <a href="/archive.html">D-LOG Archive</a>
        <a href="/broadcasts.html">Broadcasts</a>
        <a href="/methodology.html">Methodology</a>
        <a href="/about.html">About</a>
      </nav>
    </div>

    <main id="main">
      <header class="article-hero">
        <div class="article-hero-bg"><img src="{esc(hero_image)}" alt="" referrerpolicy="no-referrer" onerror="this.onerror=null;this.src='/splash.webp'"></div>
        <div class="article-hero-inner">
          <span class="pill article-kicker">{esc(category)}</span>
          <h1 class="article-title font-bold">{esc(title)}</h1>
          <div class="article-meta article-deck">{"".join(meta_bits)}</div>
        </div>
      </header>

      <section class="bg-charcoal/80 py-12">
        <div class="container mx-auto px-4 max-w-4xl">
          <article class="article-card">
            <div class="article-reading-column">{summary_html}
            {media_html}
              <div class="editorial-body">
{body_html}
              </div>
            </div>
{sources_html}
{conn_html}

            <aside class="cta-box" aria-labelledby="cta-title">
              <h2 id="cta-title" class="font-orbitron font-bold text-matrix-green text-xl">Watch the show on YouTube</h2>
              <p class="article-deck text-gray-300 mt-2">The Unverified File breaks down cases like this one on video, with the sources on screen. Join the investigation.</p>
              <div class="cta-row">
                <a class="cta-btn cta-yt" href="{YOUTUBE}" target="_blank" rel="noopener noreferrer"><i class="fab fa-youtube"></i> Watch the show on YouTube</a>
                <a class="cta-btn cta-sub" href="{YOUTUBE_SUB}" target="_blank" rel="noopener noreferrer">Subscribe &amp; join</a>
                <a class="cta-btn cta-support" href="{SUPPORT}" target="_blank" rel="noopener noreferrer"><i class="fas fa-mug-hot"></i> Support us</a>
              </div>
            </aside>

            <hr class="border-matrix-green/30 my-8">
            <div class="article-reading-column back-row article-deck">
              <a href="/archive.html" class="inline-block px-6 py-3 bg-charcoal border-2 border-matrix-green text-matrix-green font-semibold rounded-lg">&larr; Back to the D-LOG Archive</a>
              <a href="/case-files.html" class="text-gray-400">All case files</a>
            </div>
            {more_html}
          </article>
          <div id="article-community"></div>
        </div>
      </section>
    </main>

    <div id="footer-container"></div>

    <script src="/js/header.js?v=20260723-labs1"></script>
    <script src="/js/footer.js?v=20260723-labs1"></script>
    <script src="/js/navigation.js"></script>
    <script src="/js/community.js?v=20260724-community1"></script>
    <script>
      if (window.UnverifiedCommunity) {{
        UnverifiedCommunity.mount({{ host: "#article-community", type: "case", id: {json.dumps("article-" + slug)} }});
      }}
    </script>
  </body>
</html>
"""


# ---------------------------------------------------------------- sitemap


_GIT: dict = {}


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def git_lastmod(path: Path) -> str:
    """Last commit date of path; today if it has uncommitted changes (it ships with the next push)."""
    if not _GIT:
        _GIT["dirty"] = {line[3:].strip().strip('"') for line in _git("status", "--porcelain", "-uall").splitlines()}
        _GIT["shallow"] = _git("rev-parse", "--is-shallow-repository").strip() == "true"
    rel = path.resolve().relative_to(ROOT).as_posix()
    if rel in _GIT["dirty"]:
        return date.today().isoformat()
    if _GIT["shallow"]:
        return ""  # CI checkout: every file would get the last commit's date
    out = _git("log", "-1", "--format=%cs", "--", rel).strip()
    return out if re.match(r"^\d{4}-\d{2}-\d{2}$", out) else ""


def file_for_loc(loc: str) -> Path | None:
    path = loc.replace(SITE, "", 1).split("?", 1)[0].split("#", 1)[0]
    if path in ("", "/"):
        return ROOT / "index.html"
    if path.endswith("/"):
        path += "index.html"
    candidate = ROOT / path.lstrip("/")
    return candidate if candidate.exists() else None


def update_sitemap(articles: list[dict]) -> int:
    ET.register_namespace("", SM_NS)
    ns = {"sm": SM_NS}
    entries: list[dict] = []
    if SITEMAP.exists():
        tree = ET.parse(SITEMAP)
        for url in tree.getroot().findall("sm:url", ns):
            entry = {child.tag.split("}")[1]: (child.text or "").strip() for child in url}
            if entry.get("loc", "").startswith(f"{SITE}/articles/"):
                continue  # rebuilt below from api/articles.json
            entries.append(entry)

    for entry in entries:
        target = file_for_loc(entry["loc"])
        if "case.html?slug=" in entry["loc"]:
            target = ROOT / "api" / "cases.json"
        if target is not None:
            # never move a stored lastmod backwards (CI checkouts are shallow, so git dates there are "today")
            lm = git_lastmod(target)
            if lm and lm > entry.get("lastmod", ""):
                entry["lastmod"] = lm

    for a in articles:
        lastmod = iso_date(a.get("updated_at")) or iso_date(a.get("date"))
        e = {"loc": page_url(a["slug"]), "changefreq": "monthly", "priority": "0.8"}
        if lastmod:
            e["lastmod"] = lastmod
        entries.append(e)

    lines = ['<?xml version="1.0" encoding="UTF-8"?>', f'<urlset xmlns="{SM_NS}">']
    for e in entries:
        parts = [f"<loc>{html.escape(e['loc'], quote=False)}</loc>"]
        for key in ("lastmod", "changefreq", "priority"):
            if e.get(key):
                parts.append(f"<{key}>{html.escape(e[key], quote=False)}</{key}>")
        lines.append(f"  <url>{''.join(parts)}</url>")
    lines.append("</urlset>")
    SITEMAP.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(entries)


def load_articles() -> list[dict]:
    data = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("articles") or []
    seen, out = set(), []
    for a in data:
        slug = str((a or {}).get("slug") or "")
        if not SLUG_RE.match(slug) or slug in seen:
            print(f"skip: bad or duplicate slug {slug!r}", file=sys.stderr)
            continue
        seen.add(slug)
        out.append(a)
    out.sort(key=lambda a: str(a.get("date") or ""), reverse=True)
    return out


def main() -> int:
    articles = load_articles()
    OUT_DIR.mkdir(exist_ok=True)
    for i, article in enumerate(articles):
        newer = articles[i - 1] if i > 0 else None
        older = articles[i + 1] if i + 1 < len(articles) else None
        (OUT_DIR / f"{article['slug']}.html").write_text(
            render_page(article, (newer, older)), encoding="utf-8"
        )
    total = update_sitemap(articles)
    print(f"Wrote {len(articles)} article pages to {OUT_DIR.relative_to(ROOT)}/ and {total} URLs to sitemap.xml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
