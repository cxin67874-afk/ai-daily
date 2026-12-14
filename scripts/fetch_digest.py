#!/usr/bin/env python3
"""每日早报：抓取 RSS，生成 digests/YYYY-MM-DD.md 和 index.html（北京时间）。仅用标准库。"""
import datetime
import email.utils
import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

BEIJING = datetime.timezone(datetime.timedelta(hours=8))
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36")
REPO_URL = "https://github.com/cxin67874-afk/ai-daily"

SECTIONS = [
    ("中文速览", [
        ("量子位", "https://www.qbitai.com/feed"),
        ("极客公园", "https://www.geekpark.net/rss"),
        ("爱范儿", "https://www.ifanr.com/feed"),
        ("少数派", "https://sspai.com/feed"),
        ("Solidot", "https://www.solidot.org/index.rss"),
    ]),
    ("AI · 科技", [
        ("Hacker News", "https://news.ycombinator.com/rss"),
        ("TechCrunch", "https://techcrunch.com/feed/"),
        ("The Verge", "https://www.theverge.com/rss/index.xml"),
        ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
        ("MIT Tech Review", "https://www.technologyreview.com/feed/"),
    ]),
    ("AI 好玩 · 搞钱灵感", [
        ("Show HN", "https://hnrss.org/show"),
        ("Product Hunt", "https://www.producthunt.com/feed"),
        ("HN AI 热帖", "https://hnrss.org/newest?q=AI&points=50"),
    ]),
    ("AI 深度观察", [
        ("Import AI", "https://importai.substack.com/feed"),
        ("Simon Willison", "https://simonwillison.net/atom/everything/"),
        ("Hugging Face", "https://huggingface.co/blog/feed.xml"),
    ]),
    ("国际时事", [
        ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
        ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
        ("NPR World", "https://feeds.npr.org/1004/rss.xml"),
    ]),
]

HOT_WORDS = ["OpenAI", "Anthropic", "Google", "Meta", "Nvidia", "Apple",
             "微软", "芯片", "算力", "开源", "监管", "模型", "Agent", "IPO",
             "trial", "lawsuit", "acquire", "regulation"]


def local(tag):
    return tag.rsplit("}", 1)[-1]


def parse_date(text):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        pass
    try:
        return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_feed(data):
    root = ET.fromstring(data)
    items = []
    for node in root.iter():
        if local(node.tag) not in ("item", "entry"):
            continue
        title = link = date = ""
        for child in node:
            name = local(child.tag)
            if name == "title":
                title = "".join(child.itertext()).strip()
            elif name == "link":
                link = child.get("href") or (child.text or "").strip()
            elif name in ("pubDate", "updated", "published") and not date:
                date = (child.text or "").strip()
        if not title:
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", title)).strip()
        items.append({"title": title, "link": link, "dt": parse_date(date)})
    return items


def fetch(url):
    last = None
    for _ in range(2):  # 偶发 TLS 中断，重试一次
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise last


def fmt(dt):
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(BEIJING).strftime("%m-%d %H:%M")


TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>每日早报 · @@DATE@@</title>
<style>
:root{--bg:#1e1e2e;--fg:#cdd6f4;--muted:#a6adc8;--accent:#89b4fa;--card:#313244}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.7 -apple-system,"PingFang SC","Helvetica Neue",sans-serif}
main{max-width:820px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:28px;margin:0 0 8px}
.meta-line{color:var(--muted);margin:0 0 24px;font-size:14px}
h2{font-size:20px;margin:32px 0 12px;border-left:4px solid var(--accent);padding-left:10px}
ul{padding-left:20px;margin:0}
li{margin:10px 0}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
.meta{display:block;color:var(--muted);font-size:13px}
.hot span{display:inline-block;background:var(--card);border-radius:999px;padding:2px 12px;margin:4px 6px 0 0;font-size:14px}
footer{color:var(--muted);font-size:13px;margin-top:48px;border-top:1px solid var(--card);padding-top:16px;line-height:2}
</style>
</head>
<body><main>
<h1>每日早报 · @@DATE@@</h1>
<p class="meta-line">@@SUMMARY@@</p>
@@SECTIONS@@
@@HOT@@
<footer>数据源 RSS 自动抓取 · <a href="@@REPO@@">GitHub 仓库</a><br>往期：@@ARCHIVE@@</footer>
</main></body></html>
"""


def render_html(now, ok_feeds, feed_count, total, rendered, hot):
    parts = []
    for section, items in rendered:
        parts.append(f"<section><h2>{html.escape(section)}</h2><ul>")
        for it in items:
            title = html.escape(it["title"])
            link = html.escape(it["link"] or "#", quote=True)
            src = html.escape(it["source"])
            when = fmt(it["dt"])
            meta = f"{src} · {when}" if when else src
            parts.append(
                f'<li><a href="{link}" target="_blank" rel="noopener">{title}</a>'
                f'<span class="meta">{meta}</span></li>'
            )
        parts.append("</ul></section>")
    hot_html = ""
    if hot:
        chips = "".join(f"<span>{html.escape(w)}</span>" for w in hot)
        hot_html = f'<section class="hot"><h2>今日热词</h2><p>{chips}</p></section>'
    files = sorted(Path("digests").glob("*.md"), reverse=True)[:30]
    archive = " · ".join(
        f'<a href="{REPO_URL}/blob/main/digests/{p.name}">{p.stem}</a>' for p in files
    )
    page = TEMPLATE
    page = page.replace("@@DATE@@", f"{now:%Y-%m-%d}")
    page = page.replace("@@SUMMARY@@",
                        f"自动抓取自 {ok_feeds}/{feed_count} 个信源，共 {total} 条 · 每天 06:30 更新")
    page = page.replace("@@SECTIONS@@", "\n".join(parts))
    page = page.replace("@@HOT@@", hot_html)
    page = page.replace("@@REPO@@", REPO_URL)
    page = page.replace("@@ARCHIVE@@", archive)
    return page


def main():
    now = datetime.datetime.now(BEIJING)
    seen = set()
    total = 0
    ok_feeds = 0
    feed_count = sum(len(f) for _, f in SECTIONS)

    rendered = []
    for section, feeds in SECTIONS:
        picked = []
        for name, url in feeds:
            try:
                items = parse_feed(fetch(url))
                ok_feeds += 1
            except Exception as exc:  # noqa: BLE001 - 单个源失败不影响整体
                print(f"[warn] {name}: {exc}", flush=True)
                continue
            for it in items[:3]:  # 每个源最多 3 条，避免单一博客刷屏
                key = re.sub(r"\W+", "", it["title"].lower())[:60]
                if key in seen:
                    continue
                seen.add(key)
                it["source"] = name
                picked.append(it)
        picked.sort(key=lambda x: x["dt"] or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc), reverse=True)
        rendered.append((section, picked[:8]))
        total += len(picked[:8])

    out = [f"# 每日早报 · {now:%Y-%m-%d}（北京时间）", ""]
    out.append(f"> 自动抓取自 {ok_feeds}/{feed_count} 个信源，共 {total} 条。")
    out.append("")
    for section, items in rendered:
        out.append(f"## {section}")
        out.append("")
        for it in items:
            when = fmt(it["dt"])
            suffix = f" · {when}" if when else ""
            out.append(f"- [{it['title']}]({it['link'] or '#'}) — {it['source']}{suffix}")
        out.append("")

    all_titles = "\n".join(it["title"] for _, items in rendered for it in items).lower()
    hot = []
    for w in HOT_WORDS:
        if w not in hot and sum(1 for line in all_titles.splitlines() if w.lower() in line) >= 2:
            hot.append(w)
    if hot:
        out.append("## 今日热词")
        out.append("")
        out.append("、".join(hot))
        out.append("")
    out.append("---")
    out.append("")
    out.append(f"网站版：https://cxin67874-afk.github.io/ai-daily/")
    out.append("趋势解读：在对话里说「分析早报」，我会结合这几天的内容给出走向判断。")

    path = Path("digests") / f"{now:%Y-%m-%d}.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    Path("index.html").write_text(
        render_html(now, ok_feeds, feed_count, total, rendered, hot), encoding="utf-8"
    )
    print(f"written {path} + index.html ({total} items, {ok_feeds} feeds ok)")


if __name__ == "__main__":
    main()
