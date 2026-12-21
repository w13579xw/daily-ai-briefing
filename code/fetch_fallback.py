#!/usr/bin/env python3
"""零 Token 兜底抓取脚本：当 AI 额度用完时，不消耗任何 LLM Token 自动从公开免费源生成当日 AI 早报。"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

from build_dashboard import build_dashboard
from generate_briefing import render_briefing

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"


def fetch_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace")


def strip_html(text: str, max_len: int = 140) -> str:
    clean = re.sub(r"<[^>]+>", "", text or "")
    clean = html.unescape(re.sub(r"\s+", " ", clean)).strip()
    if len(clean) > max_len:
        return clean[: max_len - 1].rstrip() + "…"
    return clean


def fetch_github_trending_ai(limit: int = 3) -> list[dict]:
    """通过 GitHub 免费 Search API 抓取近期高增速 AI / Agent 开源项目。"""
    since = (dt.date.today() - dt.timedelta(days=14)).isoformat()
    q = urllib.parse.quote(f"(ai OR llm OR agent OR mcp) created:>{since}")
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={limit + 3}"
    items: list[dict] = []
    try:
        data = json.loads(fetch_text(url))
        for repo in data.get("items", []):
            desc = (repo.get("description") or "热门 AI 开源项目").strip()
            stars = repo.get("stargazers_count", 0)
            lang = repo.get("language") or "Open Source"
            full_name = repo.get("full_name", "")
            items.append(
                {
                    "category": "GitHub 热门",
                    "source": full_name,
                    "title": f"{full_name}（★ {stars:,}）：{desc[:52]}",
                    "highlight": f"近期 GitHub 高热度 {lang} 开源项目，累计获得 {stars:,} Stars。项目简介：{desc}",
                    "value": "零 Token 兜底模式自动抓取自 GitHub 趋势接口，建议点击仓库主页查看最新 README 与架构实现。",
                    "domain": f"github.com/{full_name}",
                    "url": repo.get("html_url", "https://github.com/trending"),
                    "score": stars,
                }
            )
            if len(items) >= limit:
                break
    except Exception as exc:
        print(f"[warn] GitHub 抓取失败: {exc}")
    return items


def fetch_hn_ai_news(limit: int = 2) -> list[dict]:
    """通过 Hacker News Algolia 免费 API 抓取过去 24 小时高热度 AI 讨论。"""
    since_ts = int((dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=36)).timestamp())
    url = (
        "https://hn.algolia.com/api/v1/search?"
        f"query=AI%20OR%20LLM%20OR%20OpenAI%20OR%20Anthropic%20OR%20DeepMind&tags=story"
        f"&numericFilters=created_at_i>{since_ts},points>80&hitsPerPage={limit + 4}"
    )
    items: list[dict] = []
    try:
        data = json.loads(fetch_text(url))
        hits = sorted(data.get("hits", []), key=lambda x: x.get("points") or 0, reverse=True)
        for hit in hits:
            title = (hit.get("title") or "").strip()
            link = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            points = hit.get("points") or 0
            comments = hit.get("num_comments") or 0
            if not title:
                continue
            items.append(
                {
                    "category": "行业动态",
                    "source": f"Hacker News ({points}↑)",
                    "title": title,
                    "highlight": f"过去 24 小时 Hacker News 开发者社区高热议题，获得 {points} 赞与 {comments} 条技术讨论。",
                    "value": "来自一线工程师社区的自然高分筛选，过滤了营销软文，适合快速跟踪海外技术风向。",
                    "domain": urllib.parse.urlparse(link).netloc,
                    "url": link,
                    "score": points,
                }
            )
            if len(items) >= limit:
                break
    except Exception as exc:
        print(f"[warn] Hacker News 抓取失败: {exc}")
    return items


def fetch_rss_media(feed_url: str, media_name: str, limit: int = 5) -> list[dict]:
    """抓取公开 RSS 源（如量子位）作为中文科研媒体零 Token 兜底。"""
    results: list[dict] = []
    try:
        xml_text = fetch_text(feed_url)
        root = ET.fromstring(xml_text)
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = strip_html(item.findtext("description") or "", max_len=110)
            pub_raw = (item.findtext("pubDate") or "").strip()
            pub_fmt = dt.date.today().isoformat()
            if pub_raw:
                try:
                    dt_obj = parsedate_to_datetime(pub_raw)
                    pub_fmt = dt_obj.strftime("%Y-%m-%d %H:%M")
                except Exception:
                    pass
            if title and link:
                results.append(
                    {
                        "media": media_name,
                        "published_at": pub_fmt,
                        "title": title,
                        "summary": desc or "点击下方阅读原文查看完整报道。",
                        "article_url": link,
                        "resources": [],
                    }
                )
    except Exception as exc:
        print(f"[warn] {media_name} RSS 抓取失败: {exc}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="零 Token 兜底抓取并生成当日 AI 早报")
    parser.add_argument(
        "--if-missing",
        action="store_true",
        help="仅当今日早报尚未生成时才执行兜底抓取（适合定时兜底任务）",
    )
    parser.add_argument("--date", default=dt.date.today().isoformat(), help="日期 YYYY-MM-DD")
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parent.parent
    date_compact = args.date.replace("-", "")
    output_path = root_dir / "news" / f"AI早报-{date_compact}.htm"

    if args.if_missing and output_path.exists():
        print(f"[skip] 今日早报已存在（无需零 Token 兜底）: {output_path}")
        return

    print("[info] 启动零 Token 兜底抓取（GitHub + Hacker News + 公开 RSS）...")
    hn_items = fetch_hn_ai_news(limit=2)
    gh_items = fetch_github_trending_ai(limit=3)
    main_items = hn_items + gh_items

    wechat_items = fetch_rss_media("https://www.qbitai.com/feed", "量子位", limit=5)

    payload = {
        "date": args.date,
        "summary_lead": "（零 Token 兜底自动生成）聚合过去 24 小时 GitHub 高增速 AI 开源项目、Hacker News 高分技术热帖与中文媒体公开 RSS 最新动态。",
        "items": main_items,
        "wechat_items": wechat_items,
    }

    data_dir = root_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / f"{date_compact}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    render_briefing(payload, Path(__file__).with_name("template.htm"), output_path)
    print(f"[ok] 零 Token 兜底早报已生成: {output_path}")

    dashboard_path = build_dashboard(root_dir)
    print(f"[ok] 总看板已同步更新: {dashboard_path}")


if __name__ == "__main__":
    main()
