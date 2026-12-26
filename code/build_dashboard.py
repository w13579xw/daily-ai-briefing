#!/usr/bin/env python3
"""扫描 news/ 与 weekly/ 目录，生成带全量实时搜索与归档导航的总体看板 index.htm。"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path

WEEKDAYS_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


def _clean(text: str) -> str:
    no_tags = re.sub(r"<[^>]+>", "", text or "")
    return html.unescape(re.sub(r"\s+", " ", no_tags)).strip()


def parse_daily_html(htm_path: Path, root_dir: Path) -> dict:
    raw = htm_path.read_text(encoding="utf-8", errors="ignore")
    m_date = re.search(r"(\d{8})", htm_path.name)
    if m_date:
        d_obj = dt.datetime.strptime(m_date.group(1), "%Y%m%d").date()
        date_iso = d_obj.isoformat()
        weekday = WEEKDAYS_CN[d_obj.weekday()]
    else:
        date_iso = htm_path.stem
        weekday = ""

    m_lead = re.search(r'<p class="summary-lead">(.*?)</p>', raw, re.S)
    lead = _clean(m_lead.group(1)) if m_lead else ""

    articles: list[dict] = []

    # 1. 解析中文科研公众号板块（media-row）
    for row_m in re.finditer(r'<div class="media-row[^>]*>(.*?)</div>\s*</div>\s*</div>', raw, re.S):
        row_html = row_m.group(1)
        m_media = re.search(r'<div class="media-name">(.*?)</div>', row_html, re.S)
        media = _clean(m_media.group(1)) if m_media else "科研公众号"

        for card_m in re.finditer(r'<article class="wechat-card"[^>]*>(.*?)</article>', row_html, re.S):
            card_html = card_m.group(1)
            m_title = re.search(r'<h3 class="wechat-title">(.*?)</h3>', card_html, re.S)
            m_sum = re.search(r'<p class="wechat-summary">(.*?)</p>', card_html, re.S)
            m_time = re.search(r'<span class="time-pill">(.*?)</span>', card_html, re.S)
            m_link = re.search(r'<a class="(?:wx-btn|link-btn)"[^>]*href="([^"]+)"', card_html, re.S)

            resources = []
            for rm in re.finditer(
                r'<a class="resource-btn"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', card_html, re.S
            ):
                resources.append({"url": html.unescape(rm.group(1)), "label": _clean(rm.group(2)).rstrip(" ↗")})

            title = _clean(m_title.group(1)) if m_title else ""
            if title:
                articles.append(
                    {
                        "section": "wechat",
                        "tag": media,
                        "source": media,
                        "date": date_iso,
                        "published_at": _clean(m_time.group(1)).replace("🕒", "").strip() if m_time else date_iso,
                        "title": title,
                        "summary": _clean(m_sum.group(1)) if m_sum else "",
                        "url": html.unescape(m_link.group(1)) if m_link else "#",
                        "resources": resources,
                    }
                )

    # 2. 解析前沿动态与 GitHub 热门板块（<main> 内的 .card）
    m_main = re.search(r"<main[^>]*>(.*?)</main>", raw, re.S)
    main_html = m_main.group(1) if m_main else raw
    for card_m in re.finditer(r'<article class="card"[^>]*>(.*?)</article>', main_html, re.S):
        card_html = card_m.group(1)
        m_tag = re.search(r'<span class="tag[^"]*">(.*?)</span>', card_html, re.S)
        m_src = re.search(r'<span class="source-label">(.*?)</span>', card_html, re.S)
        m_title = re.search(r'<h[23] class="card-title">(.*?)</h[23]>', card_html, re.S)
        m_texts = re.findall(r'<p class="section-text">(.*?)</p>', card_html, re.S)
        m_link = re.search(r'<a class="link-btn"[^>]*href="([^"]+)"', card_html, re.S)

        title = _clean(m_title.group(1)) if m_title else ""
        summary = " ".join(_clean(t) for t in m_texts[:2])
        if title:
            articles.append(
                {
                    "section": "frontier",
                    "tag": _clean(m_tag.group(1)) if m_tag else "前沿动态",
                    "source": _clean(m_src.group(1)) if m_src else "",
                    "date": date_iso,
                    "published_at": date_iso,
                    "title": title,
                    "summary": summary,
                    "url": html.unescape(m_link.group(1)) if m_link else "#",
                    "resources": [],
                }
            )

    rel_path = htm_path.relative_to(root_dir).as_posix()
    return {
        "date": date_iso,
        "weekday": weekday,
        "filename": htm_path.name,
        "rel_path": rel_path,
        "lead": lead,
        "count": len(articles),
        "articles": articles,
    }


def parse_weekly_html(htm_path: Path, root_dir: Path) -> dict:
    raw = htm_path.read_text(encoding="utf-8", errors="ignore")
    m_h1 = re.search(r"<h1>(.*?)</h1>", raw, re.S)
    m_range = re.search(r'<span class="range-badge">(.*?)</span>', raw, re.S)
    m_lead = re.search(r'<p class="summary-lead">(.*?)</p>', raw, re.S)
    m_count = re.findall(r'<article class="card">', raw)
    return {
        "title": _clean(m_h1.group(1)) if m_h1 else htm_path.stem,
        "range": _clean(m_range.group(1)) if m_range else "",
        "lead": _clean(m_lead.group(1)) if m_lead else "",
        "count": len(m_count),
        "rel_path": htm_path.relative_to(root_dir).as_posix(),
        "filename": htm_path.name,
    }


DASHBOARD_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <title>AI 情报总看板 · 早报与周报索引</title>
  <style>
    :root {
      --bg: #f4f6fb;
      --surface: rgba(255, 255, 255, 0.92);
      --surface-solid: #ffffff;
      --surface-subtle: #f8fafc;
      --text-primary: #0f172a;
      --text-secondary: #475569;
      --text-muted: #64748b;
      --border: rgba(148, 163, 184, 0.25);
      --accent: #2563eb;
      --accent-soft: #eff6ff;
      --purple: #7c3aed;
      --purple-soft: #f5f3ff;
      --shadow-sm: 0 2px 8px rgba(15, 23, 42, 0.04);
      --shadow-md: 0 10px 26px rgba(15, 23, 42, 0.08);
      --radius-lg: 16px;
      --radius-pill: 999px;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB",
        "Microsoft YaHei", "Segoe UI", Roboto, sans-serif;
      background-color: var(--bg);
      background-image:
        radial-gradient(ellipse 75% 42% at 15% -5%, rgba(99, 102, 241, 0.14), transparent 60%),
        radial-gradient(ellipse 65% 40% at 88% 0%, rgba(14, 165, 233, 0.13), transparent 58%),
        radial-gradient(rgba(148, 163, 184, 0.22) 1px, transparent 1px);
      background-size: 100% 100%, 100% 100%, 22px 22px;
      color: var(--text-primary);
      line-height: 1.55;
      padding: 20px 20px 44px;
      min-height: 100vh;
      overflow-x: hidden;
      -webkit-tap-highlight-color: transparent;
    }

    .container { max-width: 1280px; margin: 0 auto; }

    .hero {
      position: relative;
      overflow: hidden;
      background: rgba(255, 255, 255, 0.88);
      backdrop-filter: blur(14px);
      border: 1px solid rgba(255, 255, 255, 0.92);
      border-radius: 20px;
      padding: 22px 26px 20px;
      box-shadow: 0 8px 28px rgba(15, 23, 42, 0.06);
      margin-bottom: 18px;
    }

    .hero::before {
      content: "";
      position: absolute;
      top: 0; left: 0; right: 0; height: 3.5px;
      background: linear-gradient(90deg, #4f46e5, #06b6d4, #10b981, #f59e0b, #7c3aed);
    }

    .hero-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 14px;
    }

    .brand { display: flex; align-items: center; gap: 10px; }

    .brand-dot {
      width: 12px; height: 12px; border-radius: 50%;
      background: linear-gradient(135deg, #4f46e5, #06b6d4);
      box-shadow: 0 0 0 4px rgba(79, 70, 229, 0.16);
    }

    h1 { font-size: 23px; font-weight: 800; letter-spacing: -0.02em; }

    .stats { display: flex; flex-wrap: wrap; gap: 8px; }

    .stat-pill {
      font-size: 12px; color: var(--text-muted);
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      padding: 4px 12px; border-radius: var(--radius-pill);
    }

    .stat-pill strong { color: var(--text-primary); font-weight: 700; }

    /* 搜索与筛选栏 */
    .search-row {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      margin-bottom: 12px;
    }

    .search-input-wrap {
      position: relative;
      flex: 1;
      min-width: 260px;
    }

    .search-input {
      width: 100%;
      padding: 11px 40px 11px 16px;
      font-size: 14px;
      border-radius: 12px;
      border: 1.5px solid rgba(148, 163, 184, 0.35);
      background: #ffffff;
      color: var(--text-primary);
      outline: none;
      transition: border-color 0.16s ease, box-shadow 0.16s ease;
    }

    .search-input:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 4px rgba(37, 99, 235, 0.12);
    }

    .clear-btn {
      position: absolute;
      right: 10px; top: 50%; transform: translateY(-50%);
      border: none; background: transparent; color: var(--text-muted);
      cursor: pointer; font-size: 16px; padding: 4px 6px;
      display: none;
    }

    .clear-btn.show { display: block; }

    .mode-switch {
      display: inline-flex;
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 3px;
      gap: 3px;
    }

    .mode-btn {
      border: none;
      background: transparent;
      color: var(--text-secondary);
      font-size: 13px;
      font-weight: 600;
      padding: 7px 14px;
      border-radius: 9px;
      cursor: pointer;
    }

    .mode-btn.active {
      background: #0f172a;
      color: #ffffff;
    }

    .filter-bar { display: flex; flex-wrap: wrap; gap: 6px; }

    .filter-btn {
      border: 1px solid var(--border);
      background: #ffffff;
      color: var(--text-secondary);
      font-size: 12px;
      font-weight: 500;
      padding: 4px 11px;
      border-radius: var(--radius-pill);
      cursor: pointer;
      transition: all 0.15s ease;
    }

    .filter-btn.active {
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
    }

    .section-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin: 18px 0 11px;
    }

    .section-title { display: flex; align-items: center; gap: 8px; }
    .bar-accent { width: 4px; height: 16px; border-radius: 4px; background: linear-gradient(180deg, #4f46e5, #06b6d4); }
    .bar-purple { background: linear-gradient(180deg, #7c3aed, #f59e0b); }
    .section-bar h2 { font-size: 16.5px; font-weight: 700; }
    .result-hint { font-size: 12.5px; color: var(--text-muted); }

    /* 周报横栏 */
    .weekly-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
    }

    .weekly-card {
      background: linear-gradient(145deg, rgba(255,255,255,0.96), rgba(245,243,255,0.9));
      border: 1px solid rgba(124, 58, 237, 0.22);
      border-radius: var(--radius-lg);
      padding: 15px 17px;
      text-decoration: none;
      color: inherit;
      display: flex;
      flex-direction: column;
      gap: 7px;
      box-shadow: var(--shadow-sm);
      transition: transform 0.18s ease, box-shadow 0.18s ease;
    }

    .weekly-card:hover { transform: translateY(-2px); box-shadow: var(--shadow-md); }

    .weekly-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .weekly-pill {
      font-size: 11px; font-weight: 700; color: #ffffff;
      background: linear-gradient(135deg, #7c3aed, #ec4899);
      padding: 2px 9px; border-radius: var(--radius-pill);
    }

    /* 每日早报归档墙 */
    .daily-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
    }

    .daily-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      padding: 14px 16px;
      text-decoration: none;
      color: inherit;
      display: flex;
      flex-direction: column;
      gap: 7px;
      box-shadow: var(--shadow-sm);
      transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
    }

    .daily-card:hover {
      transform: translateY(-2px);
      box-shadow: var(--shadow-md);
      border-color: rgba(37, 99, 235, 0.4);
    }

    .daily-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .daily-date { font-size: 15px; font-weight: 800; color: var(--text-primary); }
    .daily-count {
      font-size: 11.5px; font-weight: 600; color: var(--accent);
      background: var(--accent-soft); padding: 2px 9px; border-radius: var(--radius-pill);
    }
    .daily-lead {
      font-size: 12.5px; color: var(--text-secondary); line-height: 1.55;
      display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
    }

    /* 全量检索结果 */
    .article-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }

    .article-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 7px;
      box-shadow: var(--shadow-sm);
    }

    .article-meta { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .tag {
      font-size: 11px; font-weight: 600; padding: 2px 8px;
      border-radius: var(--radius-pill); background: var(--accent-soft); color: var(--accent);
    }
    .tag-xzy { background: #eef2ff; color: #4338ca; }
    .tag-qbit { background: #ecfdf5; color: #047857; }
    .tag-jqzx { background: #fff7ed; color: #c2410c; }
    .tag-gh { background: #fef3c7; color: #b45309; }

    .article-date { font-size: 11.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
    .article-title { font-size: 14.5px; font-weight: 700; line-height: 1.4; }
    .article-sum { font-size: 12.5px; color: var(--text-secondary); line-height: 1.55; flex: 1; }
    .article-foot {
      display: flex; gap: 7px; flex-wrap: wrap; padding-top: 8px;
      border-top: 1px dashed rgba(148, 163, 184, 0.32);
    }

    .btn-primary {
      font-size: 12px; font-weight: 600; color: var(--accent);
      background: var(--accent-soft); padding: 4px 10px; border-radius: 7px; text-decoration: none;
    }
    .btn-ghost {
      font-size: 12px; font-weight: 500; color: var(--text-secondary);
      background: var(--surface-subtle); border: 1px solid var(--border);
      padding: 3.5px 10px; border-radius: 7px; text-decoration: none;
    }

    mark {
      background: #fef08a;
      color: #0f172a;
      padding: 0 2px;
      border-radius: 3px;
    }

    .empty-state {
      text-align: center;
      padding: 36px 20px;
      color: var(--text-muted);
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: var(--radius-lg);
    }

    .hidden { display: none !important; }

    @media (max-width: 960px) {
      .weekly-grid, .daily-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 680px) {
      body { padding: 12px 12px 32px; }
      .hero { padding: 16px 14px 14px; border-radius: 16px; }
      h1 { font-size: 20px; }
      .search-input { font-size: 16px; padding: 10px 36px 10px 14px; }
      .mode-switch { width: 100%; }
      .mode-btn { flex: 1; text-align: center; padding: 8px 10px; }
      .filter-bar { flex-wrap: nowrap; overflow-x: auto; padding-bottom: 4px; -webkit-overflow-scrolling: touch; }
      .filter-btn { flex-shrink: 0; padding: 6px 12px; font-size: 12.5px; }
      .weekly-grid, .daily-grid, .article-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="container">
    <header class="hero">
      <div class="hero-top">
        <div class="brand">
          <span class="brand-dot"></span>
          <h1>AI 情报总看板</h1>
        </div>
        <div class="stats">
          <span class="stat-pill">早报归档 <strong id="stat-daily">0</strong> 期</span>
          <span class="stat-pill">周报归档 <strong id="stat-weekly">0</strong> 期</span>
          <span class="stat-pill">可检索文章 <strong id="stat-articles">0</strong> 篇</span>
          <span class="stat-pill">更新于 <strong>__UPDATED_AT__</strong></span>
        </div>
      </div>

      <div class="search-row">
        <div class="search-input-wrap">
          <input id="search-input" class="search-input" type="text" placeholder="全局搜索历史早报与周报（支持空格多词，如：DeepMind 量子 / GitHub Agent / 开源）..." />
          <button id="clear-btn" class="clear-btn" type="button" title="清空">×</button>
        </div>
        <div class="mode-switch">
          <button class="mode-btn active" data-mode="archive" type="button">按期归档</button>
          <button class="mode-btn" data-mode="articles" type="button">全量检索</button>
        </div>
      </div>

      <div class="filter-bar" id="filter-bar"></div>
    </header>

    <section id="weekly-section">
      <div class="section-bar">
        <div class="section-title">
          <span class="bar-accent bar-purple"></span>
          <h2>每周一热点周报</h2>
        </div>
      </div>
      <div class="weekly-grid" id="weekly-grid"></div>
    </section>

    <section id="archive-section">
      <div class="section-bar">
        <div class="section-title">
          <span class="bar-accent"></span>
          <h2>每日早报归档</h2>
        </div>
        <span class="result-hint" id="archive-hint"></span>
      </div>
      <div class="daily-grid" id="daily-grid"></div>
    </section>

    <section id="articles-section" class="hidden">
      <div class="section-bar">
        <div class="section-title">
          <span class="bar-accent"></span>
          <h2>全量文章检索结果</h2>
        </div>
        <span class="result-hint" id="articles-hint"></span>
      </div>
      <div class="article-grid" id="article-grid"></div>
    </section>
  </div>

  <script>
    const DATA = __DASHBOARD_JSON__;

    const searchInput = document.getElementById('search-input');
    const clearBtn = document.getElementById('clear-btn');
    const filterBar = document.getElementById('filter-bar');
    const weeklySection = document.getElementById('weekly-section');
    const weeklyGrid = document.getElementById('weekly-grid');
    const archiveSection = document.getElementById('archive-section');
    const dailyGrid = document.getElementById('daily-grid');
    const archiveHint = document.getElementById('archive-hint');
    const articlesSection = document.getElementById('articles-section');
    const articleGrid = document.getElementById('article-grid');
    const articlesHint = document.getElementById('articles-hint');
    const modeBtns = document.querySelectorAll('.mode-btn');

    document.getElementById('stat-daily').textContent = DATA.dailies.length;
    document.getElementById('stat-weekly').textContent = DATA.weeklies.length;
    document.getElementById('stat-articles').textContent = DATA.articles.length;

    let currentMode = 'archive';
    let currentTag = 'all';

    function esc(str) {
      return (str || '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }

    function highlightText(text, terms) {
      let safe = esc(text);
      terms.forEach((t) => {
        if (!t) return;
        const reg = new RegExp('(' + t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'gi');
        safe = safe.replace(reg, '<mark>$1</mark>');
      });
      return safe;
    }

    function tagClass(tag) {
      if (tag === '新智元') return 'tag tag-xzy';
      if (tag === '量子位') return 'tag tag-qbit';
      if (tag === '机器之心') return 'tag tag-jqzx';
      if (tag.includes('GitHub') || tag === '开源项目') return 'tag tag-gh';
      return 'tag';
    }

    // 渲染快捷筛选按钮
    const presetTags = ['全部', '新智元', '量子位', '机器之心', 'GitHub 热门', '行业动态', '开源模型', '技术突破'];
    presetTags.forEach((label) => {
      const val = label === '全部' ? 'all' : label;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'filter-btn' + (val === 'all' ? ' active' : '');
      btn.textContent = label;
      btn.addEventListener('click', () => {
        currentTag = val;
        filterBar.querySelectorAll('.filter-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        if (val !== 'all') setMode('articles');
        render();
      });
      filterBar.appendChild(btn);
    });

    function setMode(mode) {
      currentMode = mode;
      modeBtns.forEach((b) => b.classList.toggle('active', b.dataset.mode === mode));
    }

    modeBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        setMode(btn.dataset.mode);
        render();
      });
    });

    // 渲染周报
    if (DATA.weeklies.length === 0) {
      weeklySection.classList.add('hidden');
    } else {
      weeklyGrid.innerHTML = DATA.weeklies.map((w) => `
        <a class="weekly-card" href="${encodeURI(w.rel_path)}">
          <div class="weekly-top">
            <span class="weekly-pill">每周精选 · TOP ${w.count}</span>
            <span class="article-date">${esc(w.range)}</span>
          </div>
          <div class="daily-date">${esc(w.title)}</div>
          <div class="daily-lead">${esc(w.lead)}</div>
        </a>
      `).join('');
    }

    function render() {
      const q = searchInput.value.trim();
      clearBtn.classList.toggle('show', q.length > 0);
      const terms = q ? q.toLowerCase().split(/\s+/).filter(Boolean) : [];

      const showArticles = currentMode === 'articles' || terms.length > 0 || currentTag !== 'all';

      if (!showArticles) {
        archiveSection.classList.remove('hidden');
        articlesSection.classList.add('hidden');
        archiveHint.textContent = `共 ${DATA.dailies.length} 期，点击卡片打开当日完整早报`;
        dailyGrid.innerHTML = DATA.dailies.map((d) => `
          <a class="daily-card" href="${encodeURI(d.rel_path)}">
            <div class="daily-head">
              <span class="daily-date">${esc(d.date)} ${esc(d.weekday)}</span>
              <span class="daily-count">${d.count} 篇</span>
            </div>
            <p class="daily-lead">${esc(d.lead || '点击查看当日完整 AI 早报')}</p>
          </a>
        `).join('');
      } else {
        archiveSection.classList.add('hidden');
        articlesSection.classList.remove('hidden');

        const matched = DATA.articles.filter((a) => {
          if (currentTag !== 'all' && a.tag !== currentTag) return false;
          if (terms.length === 0) return true;
          const hay = `${a.title} ${a.summary} ${a.tag} ${a.source} ${a.date}`.toLowerCase();
          return terms.every((t) => hay.includes(t));
        });

        articlesHint.textContent = `匹配 ${matched.length} / ${DATA.articles.length} 篇`;
        if (matched.length === 0) {
          articleGrid.innerHTML = '<div class="empty-state" style="grid-column: 1 / -1;">未找到匹配的历史文章，请尝试更换关键词。</div>';
          return;
        }

        articleGrid.innerHTML = matched.slice(0, 120).map((a) => `
          <article class="article-card">
            <div class="article-meta">
              <span class="${tagClass(a.tag)}">${esc(a.tag)}</span>
              <span class="article-date">${esc(a.published_at || a.date)}</span>
            </div>
            <h3 class="article-title">${highlightText(a.title, terms)}</h3>
            <p class="article-sum">${highlightText(a.summary, terms)}</p>
            <div class="article-foot">
              <a class="btn-primary" href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">阅读原文 ↗</a>
              <a class="btn-ghost" href="${encodeURI(a.daily_rel)}">打开 ${esc(a.date)} 早报</a>
            </div>
          </article>
        `).join('');
      }
    }

    searchInput.addEventListener('input', render);
    clearBtn.addEventListener('click', () => {
      searchInput.value = '';
      render();
      searchInput.focus();
    });

    render();
  </script>
</body>
</html>
"""


def build_dashboard(root_dir: Path) -> Path:
    news_dir = root_dir / "news"
    weekly_dir = root_dir / "weekly"

    dailies: list[dict] = []
    all_articles: list[dict] = []

    if news_dir.exists():
        for htm_file in sorted(news_dir.glob("AI早报-*.htm"), reverse=True):
            parsed = parse_daily_html(htm_file, root_dir)
            dailies.append(
                {
                    "date": parsed["date"],
                    "weekday": parsed["weekday"],
                    "rel_path": parsed["rel_path"],
                    "lead": parsed["lead"],
                    "count": parsed["count"],
                }
            )
            for art in parsed["articles"]:
                art_entry = dict(art)
                art_entry["daily_rel"] = parsed["rel_path"]
                all_articles.append(art_entry)

    weeklies: list[dict] = []
    if weekly_dir.exists():
        for w_file in sorted(weekly_dir.glob("AI周报-*.htm"), reverse=True):
            weeklies.append(parse_weekly_html(w_file, root_dir))

    payload = {
        "dailies": dailies,
        "weeklies": weeklies,
        "articles": all_articles,
    }
    json_str = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    rendered = (
        DASHBOARD_TEMPLATE.replace("__DASHBOARD_JSON__", json_str).replace("__UPDATED_AT__", now_str)
    )

    index_path = root_dir / "index.html"
    index_path.write_text(rendered, encoding="utf-8")
    return index_path


def main() -> None:
    root_dir = Path(__file__).resolve().parent.parent
    out = build_dashboard(root_dir)
    print(f"已刷新总体看板: {out}")


if __name__ == "__main__":
    main()
