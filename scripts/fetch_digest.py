#!/usr/bin/env python3
"""每日早报：抓取 RSS，生成 digests/YYYY-MM-DD.md 和 index.html（北京时间）。仅用标准库。"""
import datetime
import email.utils
import html
import json
import re
import time
import urllib.parse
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

CHINESE_SECTIONS = {"中文速览"}
CACHE_PATH = Path("translate_cache.json")


def cjk_ratio(text):
    if not text:
        return 0.0
    return sum(1 for ch in text if "一" <= ch <= "鿿") / len(text)


def translate(text, cache):
    if text in cache:
        return cache[text]
    if cjk_ratio(text) > 0.2:  # 已是中文
        return text
    try:
        q = urllib.parse.urlencode({"q": text[:480], "langpair": "en|zh-CN"})
        req = urllib.request.Request(
            f"https://api.mymemory.translated.net/get?{q}", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        out = html.unescape(data.get("responseData", {}).get("translatedText") or "").strip()
        if out and "MYMEMORY WARNING" not in out.upper() and out.lower() != text.lower():
            cache[text] = out
            return out
    except Exception as exc:  # noqa: BLE001 - 翻译失败保留原文
        print(f"[warn] translate: {exc}", flush=True)
    return text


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
:root{--bg:#f7f7f5;--card:#ffffff;--ink:#1c1c1e;--muted:#8a8a8e;--line:#ececee;--accent:#2f5d8a}
*{box-sizing:border-box}
html{-webkit-font-smoothing:antialiased}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.8 -apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}
main{max-width:780px;margin:0 auto;padding:56px 28px 72px}
.masthead{padding-bottom:26px;border-bottom:1px solid var(--line);margin-bottom:4px}
.kicker{font-size:12px;letter-spacing:.26em;color:var(--accent);text-transform:uppercase;margin:0 0 10px;font-weight:600}
h1{font-family:"Songti SC","Noto Serif SC","STSong",serif;font-size:34px;font-weight:700;letter-spacing:.02em;margin:0 0 10px;line-height:1.3}
.meta-line{color:var(--muted);margin:0;font-size:13.5px}
section.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:6px 28px 14px;margin-top:24px;box-shadow:0 1px 2px rgba(0,0,0,.03),0 10px 30px rgba(0,0,0,.045)}
h2{font-size:16px;font-weight:600;letter-spacing:.1em;margin:22px 0 4px;color:var(--ink);display:flex;align-items:center;gap:10px}
h2::before{content:"";width:3px;height:15px;background:var(--accent);border-radius:2px;display:inline-block}
ul{list-style:none;padding:0;margin:0}
li{padding:14px 0;border-bottom:1px solid var(--line)}
li:last-child{border-bottom:none}
li a{color:var(--ink);text-decoration:none;font-size:15.5px;line-height:1.65;transition:color .15s}
li a:hover{color:var(--accent)}
.meta{display:block;color:var(--muted);font-size:12.5px;margin-top:5px;letter-spacing:.02em}
.hot span{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:3px 14px;margin:4px 8px 4px 0;font-size:13px;color:#555}
.hot p{margin:8px 0 10px}
footer{color:var(--muted);font-size:12.5px;margin-top:44px;text-align:center;line-height:2}
footer a{color:var(--muted);text-decoration:none;border-bottom:1px solid #d8d8dc}
footer a:hover{color:var(--accent);border-color:var(--accent)}
@media (max-width:640px){
  main{padding:32px 16px 48px}
  h1{font-size:26px}
  section.card{padding:4px 18px 10px;border-radius:12px}
}
</style>
</head>
<body><main>
<header class="masthead">
<p class="kicker">Daily Briefing</p>
<h1>每日早报 · @@DATE@@</h1>
<p class="meta-line">@@SUMMARY@@</p>
</header>
@@SECTIONS@@
@@HOT@@
<footer>数据源 RSS 自动抓取 · <a href="@@REPO@@">GitHub 仓库</a><br>往期：@@ARCHIVE@@</footer>
</main></body></html>
"""


def render_html(now, ok_feeds, feed_count, total, rendered, hot):
    parts = []
    for section, items in rendered:
        parts.append(f'<section class="card"><h2>{html.escape(section)}</h2><ul>')
        for it in items:
            display = it.get("title_zh") or it["title"]
            title = html.escape(display)
            orig_attr = html.escape(it["title"], quote=True)
            link = html.escape(it["link"] or "#", quote=True)
            src = html.escape(it["source"])
            when = fmt(it["dt"])
            meta = f"{src} · {when}" if when else src
            parts.append(
                f'<li><a href="{link}" target="_blank" rel="noopener" title="{orig_attr}">{title}</a>'
                f'<span class="meta">{meta}</span></li>'
            )
        parts.append("</ul></section>")
    hot_html = ""
    if hot:
        chips = "".join(f"<span>{html.escape(w)}</span>" for w in hot)
        hot_html = f'<section class="card hot"><h2>今日热词</h2><p>{chips}</p></section>'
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

    cache = {}
    if CACHE_PATH.exists():
        try:
            cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {}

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
        items = picked[:8]
        if section not in CHINESE_SECTIONS:
            for it in items:
                size = len(cache)
                it["title_zh"] = translate(it["title"], cache)
                if len(cache) > size:  # 新翻译过，放缓避免触发限流
                    time.sleep(0.25)
        rendered.append((section, items))
        total += len(items)

    out = [f"# 每日早报 · {now:%Y-%m-%d}（北京时间）", ""]
    out.append(f"> 自动抓取自 {ok_feeds}/{feed_count} 个信源，共 {total} 条。")
    out.append("")
    for section, items in rendered:
        out.append(f"## {section}")
        out.append("")
        for it in items:
            when = fmt(it["dt"])
            suffix = f" · {when}" if when else ""
            display = it.get("title_zh") or it["title"]
            out.append(f"- [{display}]({it['link'] or '#'}) — {it['source']}{suffix}")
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
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"written {path} + index.html ({total} items, {ok_feeds} feeds ok, {len(cache)} cached translations)")


if __name__ == "__main__":
    main()
