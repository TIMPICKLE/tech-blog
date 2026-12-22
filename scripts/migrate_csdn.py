#!/usr/bin/env python3
"""
CSDN 历史博客一键迁移到 TIMPICKLE/tech-blog 仓库脚本

功能：
1. 自动分页拉取指定 CSDN 用户的全部公开博文清单（支持按年份/起始日期/关键词/数量过滤）
2. 三层抓取策略（自动降级 + Cookie 复用）：
   - 无损作者模式（提供 --cookie-file 或环境变量 CSDN_COOKIE）：优先调用创作中心 API 获取原始 markdowncontent
   - 公开高速模式（默认）：使用 requests 抓取 https://blog.csdn.net/<user>/article/details/<id>
   - 浏览器兜底模式（Playwright）：当遇到 HTTP 521（加速乐 JS 校验）、SSL 异常或未找到正文时，
     自动启动无头 Chromium 完成校验、提取正文，并将校验后的 Cookie 同步回 requests 会话复用
3. 自动处理 CSDN 图片防盗链：携带 Referer 下载图片到 assets/csdn-<articleId>/ 并重写为相对路径
4. 自动按仓库规范写入 posts/csdn/YYYY-MM-DD-csdn-<articleId>-<slug>.md（或扁平写入 posts/），
   并幂等更新根目录 README.md 的「CSDN 历史归档」索引表
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup, Tag
from markdownify import MarkdownConverter

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

ARCHIVE_START = "<!-- CSDN_ARCHIVE_START -->"
ARCHIVE_END = "<!-- CSDN_ARCHIVE_END -->"

MIME_EXT_MAP = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "image/bmp": ".bmp",
}


@dataclass
class ArticleMeta:
    article_id: str
    title: str
    url: str
    post_date: str  # YYYY-MM-DD
    post_time_raw: str
    description: str
    article_type: str
    tags: list[str]
    categories: list[str]


class CSDNMarkdownConverter(MarkdownConverter):
    """针对 CSDN DOM 结构定制的 HTML -> Markdown 转换器。"""

    def convert_pre(self, el: Tag, text: str, parent_tags: set[str] | None = None) -> str:
        lang = ""
        code_el = el.find("code")
        target = code_el if isinstance(code_el, Tag) else el
        classes = target.get("class") or []
        if isinstance(classes, str):
            classes = classes.split()
        for cls in classes:
            m = re.match(r"^(?:language-|lang-)([a-zA-Z0-9_+#.-]+)$", cls)
            if m:
                lang = m.group(1).lower()
                break

        for noise in el.select(".pre-numbering, .hljs-button, .signin, .copy-btn"):
            noise.decompose()

        raw_code = target.get_text() if isinstance(target, Tag) else el.get_text()
        raw_code = raw_code.replace("\r\n", "\n").strip("\n")
        fence = "````" if "```" in raw_code else "```"
        return f"\n\n{fence}{lang}\n{raw_code}\n{fence}\n\n"

    def convert_img(self, el: Tag, text: str, parent_tags: set[str] | None = None) -> str:
        src = el.get("src") or el.get("data-src") or ""
        if not src:
            return ""
        alt = (el.get("alt") or "").replace("\n", " ").strip()
        return f"![{alt}]({src})"


def html_to_markdown(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for sel in [
        "script",
        "style",
        "svg.icon",
        ".hljs-button",
        ".pre-numbering",
        ".toc",
        "#blog_detail_zk_collection",
    ]:
        for node in soup.select(sel):
            node.decompose()

    converter = CSDNMarkdownConverter(heading_style="ATX", bullets="-")
    md = converter.convert_soup(soup)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def sanitize_filename(title: str, max_len: int = 56) -> str:
    s = title.strip()
    s = re.sub(r'[\\/:*?"<>|#\[\]`~^&+%=;!@$,，。！？：；（）()【】《》“”‘’\'"]+', "-", s)
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-._ ")
    if not s:
        s = "post"
    if len(s) > max_len:
        s = s[:max_len].rstrip("-._ ")
    return s


def strip_csdn_watermark(url: str) -> str:
    parsed = urlparse(url)
    if "csdnimg.cn" not in parsed.netloc:
        return url
    qs = parse_qs(parsed.query)
    if "x-oss-process" in qs:
        return urlunparse(parsed._replace(query=""))
    return url


def infer_image_ext(url: str, content_type: str | None) -> str:
    if content_type:
        ct = content_type.split(";")[0].strip().lower()
        if ct in MIME_EXT_MAP:
            return MIME_EXT_MAP[ct]
        guessed = mimetypes.guess_extension(ct)
        if guessed and guessed in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"):
            return ".jpg" if guessed == ".jpe" else guessed

    path = urlparse(url).path.lower()
    for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"):
        if path.endswith(ext):
            return ".jpg" if ext == ".jpeg" else ext
    return ".png"


class PlaywrightFetcher:
    """按需懒加载无头 Chromium，用于自动通过 CSDN 521 加速乐 JS 校验。"""

    def __init__(self, user_agent: str, cookie_str: str | None = None) -> None:
        self.user_agent = user_agent
        self.cookie_str = cookie_str
        self._pw: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None
        self._unavailable = False

    def _ensure_started(self) -> bool:
        if self._unavailable:
            return False
        if self._page is not None:
            return True
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            print("  [提示] 未安装 playwright，无法启用无头浏览器兜底。")
            self._unavailable = True
            return False

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        self._context = self._browser.new_context(
            user_agent=self.user_agent,
            locale="zh-CN",
            viewport={"width": 1280, "height": 800},
        )
        if self.cookie_str:
            cookies = []
            for part in self.cookie_str.split(";"):
                if "=" not in part:
                    continue
                k, v = part.strip().split("=", 1)
                if k:
                    cookies.append(
                        {"name": k.strip(), "value": v.strip(), "domain": ".csdn.net", "path": "/"}
                    )
            if cookies:
                try:
                    self._context.add_cookies(cookies)
                except Exception:
                    pass
        self._page = self._context.new_page()
        return True

    def fetch_html(self, url: str, timeout_ms: int = 25000) -> tuple[str, dict[str, str]]:
        if not self._ensure_started():
            raise RuntimeError("Playwright 不可用")
        page = self._page
        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        # 521 挑战会触发一次自动跳转/reload，这里轮询等待正文容器出现
        try:
            page.wait_for_selector(
                "#content_views, .markdown_views, .htmledit_views",
                timeout=15000,
            )
        except Exception:
            # 某些挑战页需要稍微再等几秒
            time.sleep(3)
            page.wait_for_load_state("domcontentloaded", timeout=10000)

        html = page.content()
        cookies_map: dict[str, str] = {}
        for c in self._context.cookies():
            if "csdn.net" in c.get("domain", ""):
                cookies_map[c["name"]] = c["value"]
        return html, cookies_map

    def close(self) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        finally:
            if self._pw is not None:
                self._pw.stop()
            self._page = None
            self._context = None
            self._browser = None
            self._pw = None


class CSDNMigrator:
    def __init__(
        self,
        username: str,
        repo_root: Path,
        cookie: str | None = None,
        delay: float = 0.6,
        download_images: bool = True,
        strip_watermark: bool = True,
        overwrite: bool = False,
        archive_mode: str = "section",
        use_playwright: bool = True,
        max_consecutive_failures: int = 15,
    ) -> None:
        self.username = username
        self.repo_root = repo_root
        self.cookie = cookie.strip() if cookie else None
        self.delay = delay
        self.download_images = download_images
        self.strip_watermark = strip_watermark
        self.overwrite = overwrite
        self.archive_mode = archive_mode
        self.use_playwright = use_playwright
        self.max_consecutive_failures = max_consecutive_failures

        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": DEFAULT_UA,
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Referer": f"https://blog.csdn.net/{username}",
            }
        )
        if self.cookie:
            self.session.headers["Cookie"] = self.cookie

        self._pw_fetcher = PlaywrightFetcher(DEFAULT_UA, self.cookie) if use_playwright else None

    def _sync_cookies(self, cookies_map: dict[str, str]) -> None:
        for k, v in cookies_map.items():
            self.session.cookies.set(k, v, domain=".csdn.net", path="/")

    def _get_with_retry(
        self, url: str, headers: dict[str, str] | None = None, timeout: int = 20, retries: int = 3
    ) -> requests.Response:
        last_err: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                resp = self.session.get(url, headers=headers, timeout=timeout)
                if resp.status_code == 200:
                    return resp
                # 521 属于加速乐 JS 校验，没必要原地重试 3 次，直接抛给上层切换 Playwright
                if resp.status_code in (521, 403):
                    resp.raise_for_status()
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(self.delay * (2**attempt))
                    continue
                resp.raise_for_status()
            except requests.RequestException as e:
                last_err = e
                if "521" in str(e) or "403" in str(e) or "SSL" in str(e):
                    raise
                time.sleep(self.delay * attempt)
        raise RuntimeError(f"GET failed after {retries} attempts: {url} ({last_err})")

    def fetch_article_list(self) -> list[ArticleMeta]:
        articles: list[ArticleMeta] = []
        page = 1
        page_size = 100
        total: int | None = None

        while True:
            api_url = (
                "https://blog.csdn.net/community/home-api/v1/get-business-list"
                f"?page={page}&size={page_size}&businessType=blog&orderby=&noMore=false"
                f"&year=&month=&username={self.username}"
            )
            resp = self._get_with_retry(api_url)
            payload = resp.json()
            if payload.get("code") != 200:
                raise RuntimeError(f"CSDN list API error: {payload}")
            data = payload.get("data") or {}
            if total is None:
                total = data.get("total")
            items = data.get("list") or []
            if not items:
                break

            for item in items:
                aid = str(item.get("articleId") or "").strip()
                if not aid:
                    continue
                post_raw = str(item.get("postTime") or "").strip()
                m_date = re.match(r"(\d{4}-\d{2}-\d{2})", post_raw)
                post_date = m_date.group(1) if m_date else "1970-01-01"
                raw_type = str(item.get("type") or "").lower()
                # 统一使用 blog.csdn.net 主域名，避免自定义二级域名（如 timpickle.blog.csdn.net）触发 TLS/521 异常
                canonical_url = f"https://blog.csdn.net/{self.username}/article/details/{aid}"
                articles.append(
                    ArticleMeta(
                        article_id=aid,
                        title=str(item.get("title") or f"untitled-{aid}").strip(),
                        url=canonical_url,
                        post_date=post_date,
                        post_time_raw=post_raw,
                        description=str(item.get("description") or "").strip(),
                        article_type=raw_type or "unknown",
                        tags=[],
                        categories=[],
                    )
                )

            print(f"[清单] 第 {page} 页已拉取 {len(items)} 篇（累计 {len(articles)}/{total or '?'}）")
            if (total is not None and len(articles) >= int(total)) or len(items) < page_size:
                break
            page += 1
            time.sleep(self.delay)

        dedup: dict[str, ArticleMeta] = {}
        for a in articles:
            dedup[a.article_id] = a
        return sorted(dedup.values(), key=lambda x: (x.post_date, x.article_id), reverse=True)

    def _parse_article_html(self, html: str) -> tuple[str, list[str], list[str]]:
        soup = BeautifulSoup(html, "lxml")

        tags = [
            a.get_text(strip=True)
            for a in soup.select(".tags-box a.tag-link")
            if a.get_text(strip=True)
        ]
        tags = list(dict.fromkeys(tags))

        categories = [
            span.get_text(strip=True)
            for span in soup.select(".blog-tags-box .tag-link[data-report-click*='column']")
            if span.get_text(strip=True)
        ]
        categories = list(dict.fromkeys(categories))

        content_el = (
            soup.select_one("#content_views")
            or soup.select_one(".markdown_views")
            or soup.select_one(".htmledit_views")
        )
        if content_el is None:
            raise RuntimeError("未在页面中找到 #content_views（可能仍被校验拦截或需要登录权限）")

        return html_to_markdown(str(content_el)), tags, categories

    def fetch_via_console_api(self, article_id: str) -> tuple[str, list[str], list[str]] | None:
        if not self.cookie:
            return None
        url = f"https://blog-console-api.csdn.net/v1/editor/getArticle?id={article_id}"
        try:
            resp = self._get_with_retry(
                url,
                headers={"Referer": "https://editor.csdn.net/", "Origin": "https://editor.csdn.net"},
                retries=2,
            )
            data = resp.json()
            if data.get("code") != 200 or not isinstance(data.get("data"), dict):
                return None
            d = data["data"]
            tags = [t.strip() for t in str(d.get("tags") or "").split(",") if t.strip()]
            cats = [c.strip() for c in str(d.get("categories") or "").split(",") if c.strip()]
            md_raw = (d.get("markdowncontent") or "").strip()
            if md_raw:
                md_raw = re.sub(r"(?m)^\s*@\[toc\]\s*$", "", md_raw).strip()
                return md_raw, tags, cats
            html_raw = (d.get("content") or "").strip()
            if html_raw:
                return html_to_markdown(html_raw), tags, cats
        except Exception as e:
            print(f"  [提示] 创作中心接口获取 {article_id} 失败，回退公开页面：{e}")
        return None

    def fetch_article_content(self, meta: ArticleMeta) -> tuple[str, list[str], list[str], str]:
        # 1) 优先作者无损接口
        res = self.fetch_via_console_api(meta.article_id)
        if res is not None:
            return res[0], res[1], res[2], "console-api"

        # 2) 公开 requests 抓取（最快）
        try:
            resp = self._get_with_retry(meta.url, retries=2)
            md, tags, cats = self._parse_article_html(resp.text)
            return md, tags, cats, "public-html"
        except Exception as req_err:
            if not self._pw_fetcher:
                raise req_err
            print(f"  [降级] requests 受阻 ({req_err.__class__.__name__})，切换 Playwright 过校验...")

        # 3) Playwright 兜底 + Cookie 回灌到 requests.Session
        html, cookies_map = self._pw_fetcher.fetch_html(meta.url)
        if cookies_map:
            self._sync_cookies(cookies_map)
        md, tags, cats = self._parse_article_html(html)
        return md, tags, cats, "playwright"

    def localize_images(
        self, md_text: str, article_id: str, post_path: Path
    ) -> tuple[str, int, int]:
        if not self.download_images:
            return md_text, 0, 0

        asset_dir = self.repo_root / "assets" / f"csdn-{article_id}"
        rel_prefix = os.path.relpath(asset_dir, post_path.parent).replace("\\", "/")

        url_to_local: dict[str, str] = {}
        ok_count = 0
        fail_count = 0
        img_index = 0

        def download_one(raw_url: str) -> str:
            nonlocal ok_count, fail_count, img_index
            clean_url = raw_url.strip().strip("<>")
            if not clean_url or clean_url.startswith(("data:", ".", "/")):
                return raw_url
            if clean_url.startswith("//"):
                clean_url = "https:" + clean_url
            if not clean_url.startswith(("http://", "https://")):
                return raw_url

            if clean_url in url_to_local:
                return url_to_local[clean_url]

            img_index += 1
            asset_dir.mkdir(parents=True, exist_ok=True)

            candidates = [strip_csdn_watermark(clean_url)] if self.strip_watermark else []
            if clean_url not in candidates:
                candidates.append(clean_url)

            img_headers = {
                "User-Agent": DEFAULT_UA,
                "Referer": "https://blog.csdn.net/",
            }
            for cand in candidates:
                try:
                    r = self.session.get(cand, headers=img_headers, timeout=20)
                    if r.status_code == 200 and r.content:
                        ext = infer_image_ext(cand, r.headers.get("Content-Type"))
                        short_hash = hashlib.md5(clean_url.encode("utf-8")).hexdigest()[:8]
                        fname = f"img-{img_index:02d}-{short_hash}{ext}"
                        fpath = asset_dir / fname
                        if not fpath.exists() or self.overwrite:
                            fpath.write_bytes(r.content)
                        rel_path = f"{rel_prefix}/{fname}"
                        url_to_local[clean_url] = rel_path
                        ok_count += 1
                        return rel_path
                except requests.RequestException:
                    continue

            fail_count += 1
            return raw_url

        md_img_pattern = re.compile(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)')

        def replace_md_img(match: re.Match[str]) -> str:
            alt, url, title = match.group(1), match.group(2), match.group(3)
            new_url = download_one(url)
            if title:
                return f'![{alt}]({new_url} "{title}")'
            return f"![{alt}]({new_url})"

        updated = md_img_pattern.sub(replace_md_img, md_text)

        html_img_pattern = re.compile(r'(<img\b[^>]*?\bsrc=["\'])([^"\']+)(["\'][^>]*>)', re.I)

        def replace_html_img(match: re.Match[str]) -> str:
            prefix, url, suffix = match.group(1), match.group(2), match.group(3)
            new_url = download_one(url)
            return f"{prefix}{new_url}{suffix}"

        updated = html_img_pattern.sub(replace_html_img, updated)
        return updated, ok_count, fail_count

    def build_post_path(self, meta: ArticleMeta) -> Path:
        slug = sanitize_filename(meta.title)
        fname = f"{meta.post_date}-csdn-{meta.article_id}-{slug}.md"
        if self.archive_mode == "flat":
            return self.repo_root / "posts" / fname
        return self.repo_root / "posts" / "csdn" / fname

    def render_markdown_document(self, meta: ArticleMeta, body_md: str) -> str:
        lines = [
            f"# {meta.title}",
            "",
            f"- **原文链接**：[{meta.url}]({meta.url})",
            f"- **发布时间**：{meta.post_time_raw or meta.post_date}",
            f"- **来源平台**：CSDN（`{self.username}`）",
        ]
        if meta.categories:
            lines.append(f"- **原专栏**：{' · '.join(meta.categories)}")
        if meta.tags:
            lines.append(f"- **标签**：{' · '.join(meta.tags)}")
        lines.extend(["", body_md.strip(), ""])
        return "\n".join(lines)

    def update_readme(self, migrated_records: list[dict[str, Any]]) -> None:
        readme_path = self.repo_root / "README.md"
        if not readme_path.exists():
            print("[警告] 仓库根目录未找到 README.md，跳过索引更新。")
            return

        content = readme_path.read_text(encoding="utf-8")

        if self.archive_mode == "section":
            all_rows: list[tuple[str, str, str, str]] = []
            csdn_dir = self.repo_root / "posts" / "csdn"
            if csdn_dir.exists():
                for md_file in sorted(csdn_dir.glob("*.md"), reverse=True):
                    text = md_file.read_text(encoding="utf-8", errors="ignore")
                    title_m = re.search(r"^#\s+(.+)$", text, re.M)
                    title = title_m.group(1).strip() if title_m else md_file.stem
                    date_m = re.match(r"(\d{4}-\d{2}-\d{2})", md_file.name)
                    date_str = date_m.group(1) if date_m else ""
                    tags_m = re.search(r"^- \*\*标签\*\*：(.+)$", text, re.M)
                    tags_str = (
                        ", ".join(f"`{t.strip()}`" for t in tags_m.group(1).split("·")[:4])
                        if tags_m
                        else "`CSDN`"
                    )
                    rel_link = f"./posts/csdn/{md_file.name}"
                    safe_title = title.replace("|", "\\|")
                    all_rows.append((date_str, safe_title, rel_link, tags_str))

            table_lines = [
                ARCHIVE_START,
                "",
                f"## CSDN 历史归档（共 {len(all_rows)} 篇）",
                "",
                "| 日期 | 标题 | 标签 |",
                "|---|---|---|",
            ]
            for date_str, safe_title, rel_link, tags_str in all_rows:
                table_lines.append(f"| {date_str} | [{safe_title}]({rel_link}) | {tags_str} |")
            table_lines.extend(["", ARCHIVE_END])
            block = "\n".join(table_lines)

            if ARCHIVE_START in content and ARCHIVE_END in content:
                new_content = re.sub(
                    rf"{re.escape(ARCHIVE_START)}.*?{re.escape(ARCHIVE_END)}",
                    block,
                    content,
                    flags=re.S,
                )
            else:
                new_content = content.rstrip() + "\n\n" + block + "\n"

            readme_path.write_text(new_content, encoding="utf-8")
            print(f"[索引] 已更新 README.md 中的「CSDN 历史归档」（共 {len(all_rows)} 篇）")
        else:
            added = 0
            new_lines = []
            for rec in migrated_records:
                rel_link = f"./posts/{Path(rec['file']).name}"
                if rel_link in content:
                    continue
                safe_title = rec["title"].replace("|", "\\|")
                tags = rec.get("tags") or ["CSDN"]
                tags_str = ", ".join(f"`{t}`" for t in tags[:4])
                new_lines.append(f"| {rec['date']} | [{safe_title}]({rel_link}) | {tags_str} |")
                added += 1
            if new_lines:
                content = content.rstrip() + "\n" + "\n".join(new_lines) + "\n"
                readme_path.write_text(content, encoding="utf-8")
            print(f"[索引] 已在 README.md 表格中新增 {added} 篇记录")

    def run(
        self,
        since: str | None = None,
        keyword: str | None = None,
        limit: int | None = None,
        dry_run: bool = False,
    ) -> None:
        articles = self.fetch_article_list()
        print(f"\n共发现 {len(articles)} 篇公开文章。")

        if since:
            articles = [a for a in articles if a.post_date >= since]
            print(f"按 --since {since} 过滤后剩余 {len(articles)} 篇。")
        if keyword:
            kw = keyword.lower()
            articles = [
                a for a in articles if kw in a.title.lower() or kw in a.description.lower()
            ]
            print(f"按 --keyword '{keyword}' 过滤后剩余 {len(articles)} 篇。")
        if limit is not None and limit > 0:
            articles = articles[:limit]
            print(f"按 --limit {limit} 截取前 {len(articles)} 篇。")

        if dry_run:
            print("\n=== Dry Run 清单预览 ===")
            for i, a in enumerate(articles, 1):
                print(f"{i:>3}. [{a.post_date}] ({a.article_id}) {a.title}")
            return

        migrated: list[dict[str, Any]] = []
        failed: list[dict[str, Any]] = []
        skipped = 0
        consecutive_failures = 0
        total_imgs_ok = 0
        total_imgs_fail = 0

        try:
            for idx, meta in enumerate(articles, 1):
                post_path = self.build_post_path(meta)
                post_path.parent.mkdir(parents=True, exist_ok=True)

                if post_path.exists() and not self.overwrite:
                    print(f"[{idx}/{len(articles)}] 跳过已存在：{post_path.name}")
                    skipped += 1
                    continue

                print(f"[{idx}/{len(articles)}] 正在抓取：{meta.post_date} | {meta.title}")
                try:
                    body_md, tags, cats, source_mode = self.fetch_article_content(meta)
                    meta.tags = tags
                    meta.categories = cats

                    body_md, img_ok, img_fail = self.localize_images(
                        body_md, meta.article_id, post_path
                    )
                    total_imgs_ok += img_ok
                    total_imgs_fail += img_fail

                    final_md = self.render_markdown_document(meta, body_md)
                    post_path.write_text(final_md, encoding="utf-8")

                    migrated.append(
                        {
                            "article_id": meta.article_id,
                            "date": meta.post_date,
                            "title": meta.title,
                            "file": str(post_path.relative_to(self.repo_root)).replace("\\", "/"),
                            "tags": meta.tags,
                            "mode": source_mode,
                            "images_ok": img_ok,
                            "images_fail": img_fail,
                        }
                    )
                    consecutive_failures = 0
                    print(
                        f"    ✓ 完成 ({source_mode}) | 图片成功 {img_ok}, 失败 {img_fail} -> {post_path.name}"
                    )
                except Exception as e:
                    consecutive_failures += 1
                    print(f"    ✗ 失败：{e}")
                    failed.append(
                        {
                            "article_id": meta.article_id,
                            "title": meta.title,
                            "url": meta.url,
                            "error": str(e),
                        }
                    )
                    if (
                        self.max_consecutive_failures > 0
                        and consecutive_failures >= self.max_consecutive_failures
                    ):
                        print(
                            f"\n[熔断] 连续失败已达 {consecutive_failures} 篇，提前终止以节省时间。"
                        )
                        break

                time.sleep(self.delay)
        finally:
            if self._pw_fetcher is not None:
                self._pw_fetcher.close()

        self.update_readme(migrated)

        if failed:
            fail_log = self.repo_root / ".csdn_migrate_failed.json"
            fail_log.write_text(json.dumps(failed, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"\n[注意] 有 {len(failed)} 篇抓取失败，明细已写入 {fail_log}")

        print(
            f"\n=== 迁移汇总 ===\n"
            f"新增成功：{len(migrated)} 篇\n"
            f"跳过已存：{skipped} 篇\n"
            f"失败篇数：{len(failed)} 篇\n"
            f"图片下载：成功 {total_imgs_ok} 张，失败 {total_imgs_fail} 张"
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="将 CSDN 历史博客一键迁移到 tech-blog 仓库")
    parser.add_argument("--username", default="dongnihao", help="CSDN 用户名（默认：dongnihao）")
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parent.parent),
        help="tech-blog 仓库根目录（默认自动定位为 scripts/ 上级目录）",
    )
    parser.add_argument("--cookie-file", default=None, help="可选：存放浏览器 CSDN Cookie 的文件路径")
    parser.add_argument(
        "--archive-mode",
        choices=["section", "flat"],
        default="section",
        help="section: 存入 posts/csdn/ 并在 README 单独建归档区块（默认）；flat: 混入 posts/ 与主表格",
    )
    parser.add_argument("--since", default=None, help="仅迁移该日期及之后的文章，格式 YYYY-MM-DD")
    parser.add_argument("--keyword", default=None, help="仅迁移标题或摘要包含该关键词的文章")
    parser.add_argument("--limit", type=int, default=None, help="最多迁移前 N 篇")
    parser.add_argument("--delay", type=float, default=0.6, help="每次请求间隔秒数（默认 0.6）")
    parser.add_argument("--no-images", action="store_true", help="不下载图片，保留原始外链")
    parser.add_argument("--keep-watermark", action="store_true", help="保留 CSDN 图片水印参数")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已存在的 Markdown 与图片")
    parser.add_argument("--no-playwright", action="store_true", help="禁用 Playwright 浏览器兜底")
    parser.add_argument(
        "--max-consecutive-failures",
        type=int,
        default=15,
        help="连续失败达到多少篇时提前熔断（默认 15，0 为不熔断）",
    )
    parser.add_argument("--dry-run", action="store_true", help="仅拉取并打印文章清单，不写文件")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cookie = os.environ.get("CSDN_COOKIE")
    if args.cookie_file:
        cookie = Path(args.cookie_file).read_text(encoding="utf-8").strip()

    migrator = CSDNMigrator(
        username=args.username,
        repo_root=Path(args.repo_root).resolve(),
        cookie=cookie,
        delay=args.delay,
        download_images=not args.no_images,
        strip_watermark=not args.keep_watermark,
        overwrite=args.overwrite,
        archive_mode=args.archive_mode,
        use_playwright=not args.no_playwright,
        max_consecutive_failures=args.max_consecutive_failures,
    )
    migrator.run(
        since=args.since,
        keyword=args.keyword,
        limit=args.limit,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
