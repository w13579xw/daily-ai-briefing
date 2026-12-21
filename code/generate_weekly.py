#!/usr/bin/env python3
"""每周一聚合上一周早报中热度最高的精选文章，生成 AI 周报 HTML 并刷新总看板。"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
from pathlib import Path

from build_dashboard import build_dashboard, parse_daily_html


def score_article(art: dict) -> int:
    """当无 AI 手动排序时，使用启发式权重评估文章热度，支持零 Token 聚合周报。"""
    score = 50
    cat = art.get("tag", "")
    if cat in ("模型发布", "技术突破", "开源模型"):
        score += 25
    elif cat in ("GitHub 热门", "开源项目"):
        score += 22
    elif cat in ("新智元", "量子位", "机器之心"):
        score += 18
    if art.get("resources"):
        score += 12 * min(len(art["resources"]), 2)
    title = art.get("title", "")
    for kw in ("开源", "发布", "突破", "Claude", "OpenAI", "DeepMind", "Gemini", "GLM", "文心", "GitHub"):
        if kw.lower() in title.lower():
            score += 6
    return score


def render_weekly(
    week_label: str,
    date_range: str,
    summary_lead: str,
    top_items: list[dict],
    source_days: int,
    template_path: Path,
    output_path: Path,
) -> None:
    cards: list[str] = []
    for idx, item in enumerate(top_items, start=1):
        title = item.get("title", "")
        tag = item.get("tag") or item.get("category") or item.get("media") or "热点"
        date_str = item.get("date") or item.get("published_at") or ""
        desc = item.get("summary") or item.get("highlight") or ""
        url = item.get("url") or item.get("article_url") or "#"
        daily_rel = item.get("daily_rel", "")

        extra_btns: list[str] = []
        if daily_rel:
            extra_btns.append(
                f'          <a class="resource-btn" href="../{html.escape(daily_rel)}">查看当日早报</a>'
            )
        for res in item.get("resources", []):
            extra_btns.append(
                f'          <a class="resource-btn" href="{html.escape(res.get("url", "#"))}" target="_blank" rel="noopener noreferrer">{html.escape(res.get("label", "资料"))} ↗</a>'
            )

        card = f"""      <article class="card">
        <div class="card-meta">
          <div class="meta-left">
            <span class="rank-badge">TOP {idx}</span>
            <span class="tag">{html.escape(tag)}</span>
          </div>
          <span class="date-tag">{html.escape(date_str)}</span>
        </div>
        <h3 class="card-title">{html.escape(title)}</h3>
        <p class="card-desc">{html.escape(desc)}</p>
        <div class="card-footer">
          <div class="link-group">
            <a class="link-btn" href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">阅读原文 ↗</a>
{chr(10).join(extra_btns)}
          </div>
        </div>
      </article>"""
        cards.append(card)

    tpl = template_path.read_text(encoding="utf-8")
    rendered = (
        tpl.replace("{{WEEK_LABEL}}", html.escape(week_label))
        .replace("{{DATE_RANGE}}", html.escape(date_range))
        .replace("{{SUMMARY_LEAD}}", html.escape(summary_lead))
        .replace("{{TOP_COUNT}}", str(len(top_items)))
        .replace("{{SOURCE_DAYS}}", str(source_days))
        .replace("{{CARDS_HTML}}", "\n\n".join(cards))
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")


def generate_weekly_from_news(
    root_dir: Path,
    top_n: int = 8,
    days_window: int | None = None,
    week_label: str | None = None,
) -> Path:
    news_dir = root_dir / "news"
    all_files = sorted(news_dir.glob("AI早报-*.htm"), reverse=True)
    if days_window:
        cutoff = dt.date.today() - dt.timedelta(days=days_window)
        selected_files = []
        for f in all_files:
            m = re.search(r"(\d{8})", f.name)
            if m:
                d = dt.datetime.strptime(m.group(1), "%Y%m%d").date()
                if d >= cutoff:
                    selected_files.append(f)
        if not selected_files:
            selected_files = all_files[:7]
    else:
        selected_files = all_files[:7]

    seen_titles: set[str] = set()
    pool: list[dict] = []
    dates: list[str] = []

    for f in selected_files:
        parsed = parse_daily_html(f, root_dir)
        dates.append(parsed["date"])
        for art in parsed["articles"]:
            key = re.sub(r"\s+", "", art["title"])[:24]
            if key in seen_titles:
                continue
            seen_titles.add(key)
            art_copy = dict(art)
            art_copy["daily_rel"] = parsed["rel_path"]
            art_copy["_score"] = score_article(art_copy)
            pool.append(art_copy)

    pool.sort(key=lambda x: (x["_score"], x.get("date", "")), reverse=True)
    top_items = pool[:top_n]

    today = dt.date.today()
    iso_year, iso_week, _ = (today - dt.timedelta(days=1)).isocalendar()
    label = week_label or f"{iso_year}W{iso_week:02d}"
    date_range = f"{min(dates)} ~ {max(dates)}" if dates else today.isoformat()
    lead = f"汇总 {date_range} 期间 {len(selected_files)} 期早报，精选热度与技术含金量最高的 {len(top_items)} 条核心动态与开源项目。"

    out_path = root_dir / "weekly" / f"AI周报-{label}.htm"
    render_weekly(
        week_label=label,
        date_range=date_range,
        summary_lead=lead,
        top_items=top_items,
        source_days=len(selected_files),
        template_path=Path(__file__).with_name("weekly_template.htm"),
        output_path=out_path,
    )
    build_dashboard(root_dir)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="生成每周 AI 热点周报")
    parser.add_argument("--input-json", type=Path, help="可选：自定义周报 JSON 文件")
    parser.add_argument("--top", type=int, default=8, help="自动聚合时保留的 Top 篇数")
    parser.add_argument("--week-label", help="周标识，如 2026W51")
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parent.parent
    if args.input_json:
        data = json.loads(args.input_json.read_text(encoding="utf-8"))
        label = args.week_label or data.get("week_label") or "Weekly"
        out_path = root_dir / "weekly" / f"AI周报-{label}.htm"
        render_weekly(
            week_label=label,
            date_range=data.get("date_range", ""),
            summary_lead=data.get("summary_lead", ""),
            top_items=data.get("items", []),
            source_days=data.get("source_days", 7),
            template_path=Path(__file__).with_name("weekly_template.htm"),
            output_path=out_path,
        )
        build_dashboard(root_dir)
    else:
        out_path = generate_weekly_from_news(root_dir, top_n=args.top, week_label=args.week_label)
    print(f"已生成周报: {out_path}")


if __name__ == "__main__":
    main()
