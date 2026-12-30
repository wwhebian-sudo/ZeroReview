"""GitHub REST API client for CardputerZero/packages with ETag caching & registry sync."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple

from .config import CACHE_PATH, CONFIG_DIR, Config

USER_AGENT = "ZeroReview/1.0 (CardputerZero)"
PORTAL_USER_RE = re.compile(r"\(portal submission by @([A-Za-z0-9-]+)\)", re.IGNORECASE)
PKG_TITLE_RE = re.compile(
    r"(?:publish|add|update|bump|submit|release)?\s*[:\-]?\s*([a-z0-9][a-z0-9._-]{1,36})[\s@v\-_]+(\d+(?:\.\d+)+(?:-[A-Za-z0-9.]+)?)",
    re.IGNORECASE,
)


@dataclass
class CheckItem:
    name: str
    status: str       # "queued" | "in_progress" | "completed"
    conclusion: str   # "success" | "failure" | "neutral" | "cancelled" | "skipped" | ""


@dataclass
class ReviewPR:
    number: int
    title: str
    author: str
    state: str            # "open" | "merged" | "closed"
    draft: bool
    head_sha: str
    updated_at: str       # ISO8601
    labels: List[str] = field(default_factory=list)
    pkg_name: str = ""
    version: str = ""
    ci_state: str = "unknown"   # "pass" | "fail" | "pending" | "unknown"
    checks: List[CheckItem] = field(default_factory=list)
    last_comment_author: str = ""
    last_comment_body: str = ""
    last_comment_at: str = ""
    global_synced: Optional[bool] = None
    cn_synced: Optional[bool] = None

    @property
    def display_pkg(self) -> str:
        return self.pkg_name or self.title[:18]

    @property
    def short_time(self) -> str:
        if not self.updated_at or len(self.updated_at) < 16:
            return "--"
        return self.updated_at[5:16].replace("T", " ")


@dataclass
class FetchResult:
    prs: List[ReviewPR]
    rate_remaining: Optional[int] = None
    rate_limit: Optional[int] = None
    rate_unit: str = "h"          # "h" (core hourly) | "m" (search per-minute)
    from_cache: bool = False
    not_modified: bool = False
    error: str = ""
    fetched_at: float = 0.0


def parse_pkg_and_version(title: str) -> Tuple[str, str]:
    m = PKG_TITLE_RE.search(title)
    if m:
        return m.group(1), m.group(2)
    return "", ""


def parse_author(title: str, login: str) -> str:
    """Resolve real submitter for portal submissions opened by github-actions[bot]."""
    m = PORTAL_USER_RE.search(title)
    if m:
        return m.group(1)
    return login or "unknown"


def _http_get_json(
    url: str,
    token: str = "",
    etag: str = "",
    timeout: float = 10.0,
) -> Tuple[int, Optional[object], Dict[str, str]]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if etag:
        headers["If-None-Match"] = etag
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = resp.status
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            data = json.loads(resp.read().decode("utf-8"))
            return code, data, hdrs
    except urllib.error.HTTPError as e:
        hdrs = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
        if e.code == 304:
            return 304, None, hdrs
        raise RuntimeError(f"HTTP {e.code}: {e.reason}") from e


def _http_head_ok(url: str, timeout: float = 6.0) -> Optional[bool]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        return None
    except Exception:
        return None


def save_cache(prs: List[ReviewPR], rate_remaining: Optional[int], rate_limit: Optional[int]) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    payload = {
        "saved_at": time.time(),
        "rate_remaining": rate_remaining,
        "rate_limit": rate_limit,
        "prs": [asdict(p) for p in prs],
    }
    tmp = CACHE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    os.replace(tmp, CACHE_PATH)


def load_cache() -> FetchResult:
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        prs: List[ReviewPR] = []
        for item in raw.get("prs", []):
            checks = [CheckItem(**c) for c in item.pop("checks", [])]
            prs.append(ReviewPR(**item, checks=checks))
        return FetchResult(
            prs=prs,
            rate_remaining=raw.get("rate_remaining"),
            rate_limit=raw.get("rate_limit"),
            from_cache=True,
            fetched_at=raw.get("saved_at", 0.0),
        )
    except Exception:
        return FetchResult(prs=[], from_cache=True)


def fetch_my_prs(cfg: Config) -> FetchResult:
    """Fetch ALL PRs belonging to cfg.github_user (both direct & portal submissions)."""
    if not cfg.github_user:
        return FetchResult(prs=[], error="No github_user configured")
    q = f'repo:{cfg.repo} is:pr "{cfg.github_user}"'
    url = f"https://api.github.com/search/issues?q={urllib.parse.quote(q)}&sort=updated&order=desc&per_page=100"
    try:
        _, data, hdrs = _http_get_json(url, token=cfg.github_token)
        rem = int(hdrs["x-ratelimit-remaining"]) if "x-ratelimit-remaining" in hdrs else None
        lim = int(hdrs["x-ratelimit-limit"]) if "x-ratelimit-limit" in hdrs else None
        target = cfg.github_user.lower()
        prs: List[ReviewPR] = []
        for row in ((data or {}).get("items") or []):
            title = row.get("title", "")
            author = parse_author(title, (row.get("user") or {}).get("login", "unknown"))
            if author.lower() != target:
                continue
            pr_info = row.get("pull_request") or {}
            merged_at = pr_info.get("merged_at")
            raw_state = row.get("state", "open")
            state = "merged" if merged_at else raw_state
            pkg, ver = parse_pkg_and_version(title)
            prs.append(
                ReviewPR(
                    number=int(row.get("number", 0)),
                    title=title,
                    author=author,
                    state=state,
                    draft=bool(row.get("draft", False)),
                    head_sha="",
                    updated_at=row.get("updated_at", ""),
                    labels=[lb.get("name", "") for lb in (row.get("labels") or []) if lb.get("name")],
                    pkg_name=pkg,
                    version=ver,
                )
            )
        save_cache(prs, rem, lim)
        return FetchResult(prs=prs, rate_remaining=rem, rate_limit=lim, rate_unit="m", fetched_at=time.time())
    except Exception as e:
        cached = load_cache()
        cached.rate_unit = "m"
        msg = str(e)
        if "403" in msg or "429" in msg:
            cached.error = "Rate limit - wait 60s"
        else:
            cached.error = msg
        return cached


def fetch_pr_details(cfg: Config, pr: ReviewPR) -> Tuple[Optional[int], str]:
    """Fetch head_sha (if missing), CI check-runs, and latest comment for one PR."""
    err = ""
    rem: Optional[int] = None
    if not pr.head_sha:
        try:
            p_url = f"https://api.github.com/repos/{cfg.repo}/pulls/{pr.number}"
            _, pdata, hdrs = _http_get_json(p_url, token=cfg.github_token)
            if "x-ratelimit-remaining" in hdrs:
                rem = int(hdrs["x-ratelimit-remaining"])
            if isinstance(pdata, dict):
                pr.head_sha = (pdata.get("head") or {}).get("sha", "")
                if pdata.get("merged_at"):
                    pr.state = "merged"
        except Exception as e:
            err = str(e)
    if pr.head_sha:
        try:
            url = f"https://api.github.com/repos/{cfg.repo}/commits/{pr.head_sha}/check-runs?per_page=15"
            _, data, hdrs = _http_get_json(url, token=cfg.github_token)
            if "x-ratelimit-remaining" in hdrs:
                rem = int(hdrs["x-ratelimit-remaining"])
            runs = (data or {}).get("check_runs", []) if isinstance(data, dict) else []
            checks: List[CheckItem] = []
            any_fail = False
            any_pending = False
            for r in runs:
                st = r.get("status", "")
                con = r.get("conclusion") or ""
                checks.append(CheckItem(name=r.get("name", "check"), status=st, conclusion=con))
                if st != "completed":
                    any_pending = True
                elif con in ("failure", "timed_out", "action_required"):
                    any_fail = True
            # Sort failed checks first so issues are immediately visible on 320x170
            def _ck_rank(c: CheckItem) -> int:
                if c.status == "completed" and c.conclusion in ("failure", "timed_out", "action_required"):
                    return 0
                if c.status != "completed":
                    return 1
                if c.conclusion == "success":
                    return 2
                return 3
            checks.sort(key=_ck_rank)
            pr.checks = checks
            if not checks:
                pr.ci_state = "unknown"
            elif any_fail:
                pr.ci_state = "fail"
            elif any_pending:
                pr.ci_state = "pending"
            else:
                pr.ci_state = "pass"
        except Exception as e:
            err = str(e)

    try:
        c_url = f"https://api.github.com/repos/{cfg.repo}/issues/{pr.number}/comments?per_page=5"
        _, comments, hdrs = _http_get_json(c_url, token=cfg.github_token)
        if "x-ratelimit-remaining" in hdrs:
            rem = int(hdrs["x-ratelimit-remaining"])
        if isinstance(comments, list) and comments:
            last = comments[-1]
            pr.last_comment_author = (last.get("user") or {}).get("login", "")
            pr.last_comment_body = (last.get("body") or "").strip().replace("\r", "")
            pr.last_comment_at = last.get("updated_at", "")
    except Exception as e:
        if not err:
            err = str(e)
    return rem, err


def check_registry_sync(cfg: Config, pr: ReviewPR) -> None:
    """Check whether a package metadata file exists on Global & CN OSS registries."""
    if not pr.pkg_name:
        pr.global_synced = None
        pr.cn_synced = None
        return
    slug = pr.pkg_name.lower()
    global_meta = f"{cfg.global_registry_url.rstrip('/')}/pool/main/{slug}/meta.json"
    cn_meta = f"{cfg.cn_registry_url.rstrip('/')}/pool/main/{slug}/meta.json"
    pr.global_synced = _http_head_ok(global_meta)
    pr.cn_synced = _http_head_ok(cn_meta)


def make_demo_prs() -> List[ReviewPR]:
    """Realistic sample data for --demo screenshot generation."""
    return [
        ReviewPR(
            number=142,
            title="add zeroreview 1.0.0",
            author="hebian",
            state="open",
            draft=False,
            head_sha="a1b2c3d",
            updated_at="2026-12-30T11:24:00Z",
            labels=["new-app", "needs-review"],
            pkg_name="zeroreview",
            version="1.0.0",
            ci_state="pass",
            checks=[
                CheckItem("validate-manifest", "completed", "success"),
                CheckItem("security-scan", "completed", "success"),
                CheckItem("path-policy", "completed", "success"),
                CheckItem("index-dry-run", "completed", "success"),
            ],
            last_comment_author="cz-bot",
            last_comment_body="All automated checks passed. Waiting for maintainer review.",
            last_comment_at="2026-12-30T11:24:00Z",
            global_synced=False,
            cn_synced=False,
        ),
        ReviewPR(
            number=141,
            title="update zerocal 1.1.1",
            author="hebian",
            state="merged",
            draft=False,
            head_sha="e4f5a6b",
            updated_at="2026-12-29T14:10:00Z",
            labels=["update"],
            pkg_name="zerocal",
            version="1.1.1",
            ci_state="pass",
            checks=[
                CheckItem("validate-manifest", "completed", "success"),
                CheckItem("security-scan", "completed", "success"),
                CheckItem("publish-oss", "completed", "success"),
            ],
            last_comment_author="cardputer-mod",
            last_comment_body="LGTM! Merged and queued for mirror sync.",
            last_comment_at="2026-12-29T14:10:00Z",
            global_synced=True,
            cn_synced=True,
        ),
        ReviewPR(
            number=139,
            title="add zeromedia 1.0.0",
            author="hebian",
            state="merged",
            draft=False,
            head_sha="99aa88b",
            updated_at="2026-12-29T06:42:00Z",
            labels=["new-app"],
            pkg_name="zeromedia",
            version="1.0.0",
            ci_state="pass",
            checks=[
                CheckItem("validate-manifest", "completed", "success"),
                CheckItem("security-scan", "completed", "success"),
            ],
            global_synced=True,
            cn_synced=False,
        ),
        ReviewPR(
            number=138,
            title="add zeropad 1.1.0",
            author="hebian",
            state="open",
            draft=False,
            head_sha="7c6d5e4",
            updated_at="2026-12-28T19:05:00Z",
            labels=["needs-fix"],
            pkg_name="zeropad",
            version="1.1.0",
            ci_state="fail",
            checks=[
                CheckItem("path-policy", "completed", "failure"),
                CheckItem("validate-manifest", "completed", "success"),
            ],
            last_comment_author="cz-bot",
            last_comment_body="Rejected path: /usr/local/bin/zeropad not allowed.",
            last_comment_at="2026-12-28T19:05:00Z",
            global_synced=False,
            cn_synced=False,
        ),
        ReviewPR(
            number=135,
            title="update zerodex 1.1.0",
            author="hebian",
            state="merged",
            draft=False,
            head_sha="1f2e3d4",
            updated_at="2026-12-28T05:50:00Z",
            labels=["update"],
            pkg_name="zerodex",
            version="1.1.0",
            ci_state="pass",
            global_synced=True,
            cn_synced=True,
        ),
        ReviewPR(
            number=132,
            title="add oldtool 0.1.0",
            author="alice",
            state="closed",
            draft=False,
            head_sha="00ff11e",
            updated_at="2026-12-27T09:12:00Z",
            labels=["duplicate"],
            pkg_name="oldtool",
            version="0.1.0",
            ci_state="fail",
            global_synced=False,
            cn_synced=False,
        ),
    ]
