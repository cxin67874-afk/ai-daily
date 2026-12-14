#!/usr/bin/env python3
"""每日早报：抓取 RSS，生成 digests/YYYY-MM-DD.md（北京时间）。仅用标准库。"""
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

SECTIONS = [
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
             "trial", "lawsuit", "IPO", "acquire", "regulation"]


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


def main():
    now = datetime.datetime.now(BEIJING)
    seen = set()
    out = [f"# 每日早报 · {now:%Y-%m-%d}（北京时间）", ""]
    total = 0
    ok_feeds = 0
    feed_count = sum(len(f) for _, f in SECTIONS)

    sections_md = []
    for section, feeds in SECTIONS:
        lines = [f"## {section}", ""]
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
        for it in picked[:8]:
            when = fmt(it["dt"])
            suffix = f" · {when}" if when else ""
            link = it["link"] or "#"
            lines.append(f"- [{it['title']}]({link}) — {it['source']}{suffix}")
            total += 1
        sections_md.append("\n".join(lines))

    out.append(f"> 自动抓取自 {ok_feeds}/{feed_count} 个信源，共 {total} 条。")
    out.append("")
    out.extend(sections_md)
    out.append("")

    hot = []
    for w in HOT_WORDS:
        n = sum(1 for line in "\n".join(sections_md).lower().splitlines() if w.lower() in line)
        if n >= 2 and w not in hot:
            hot.append(w)
    if hot:
        out.append("## 今日热词")
        out.append("")
        out.append("、".join(hot))
        out.append("")

    out.append("---")
    out.append("")
    out.append("趋势解读：在对话里说「分析早报」，我会结合这几天的内容给出走向判断。")

    path = Path("digests") / f"{now:%Y-%m-%d}.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    print(f"written {path} ({total} items, {ok_feeds} feeds ok)")


if __name__ == "__main__":
    main()
