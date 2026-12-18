#!/usr/bin/env python3
"""Fetch recent early-career data/AI jobs from public company ATS feeds."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, urlunparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
USER_AGENT = "JobRadar/1.0 (+https://github.com/neeraj40225/JobRadar)"
MAX_PAGES = 10
PAGE_SIZE = 100
LOOKBACK_HOURS = 168

ROLE_PATTERNS = [
    ("GenAI / LLM / RAG", re.compile(r"\b(gen\s*ai|generative ai|llm|large language model|rag engineer|retrieval[- ]augmented|agentic ai|ai agent)\b", re.I)),
    ("Applied AI Engineer", re.compile(r"\b(applied ai|applied artificial intelligence)\b", re.I)),
    ("AI / ML Engineer", re.compile(r"\b(ai engineer|machine learning engineer|ml engineer|deep learning engineer|computer vision engineer|nlp engineer)\b", re.I)),
    ("Applied Scientist", re.compile(r"\b(applied scientist|research scientist|research engineer)\b", re.I)),
    ("Data Scientist", re.compile(r"\b(data scientist|decision scientist|data science|analytics scientist)\b", re.I)),
    ("Data Analyst", re.compile(r"\b(data analyst|business data analyst|business intelligence analyst|bi analyst|product analyst)\b", re.I)),
]
SENIOR_TITLE = re.compile(r"\b(senior|sr\.?|staff|principal|lead|head|director|manager|architect|distinguished|vice president|vp)\b", re.I)
EXPERIENCE_RANGE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*\+?\s*years?\b", re.I)
EXPERIENCE_MIN = re.compile(r"\b(?:minimum(?: of)?|at least|more than)\s*(\d+(?:\.\d+)?)\s*\+?\s*years?\b", re.I)
EXPERIENCE_OF = re.compile(r"\b(\d+(?:\.\d+)?)\s*\+?\s*years?\s+(?:of\s+)?(?:relevant\s+)?experience\b", re.I)
INDIA_TERMS = re.compile(r"\b(india|bengaluru|bangalore|hyderabad|gurugram|gurgaon|noida|new delhi|delhi|mumbai|pune|chennai|kolkata|ahmedabad|jaipur|kochi)\b", re.I)
REMOTE_TERMS = re.compile(r"\b(remote|distributed|work from anywhere|anywhere)\b", re.I)
INTERN_TERMS = re.compile(r"\b(intern(ship)?|summer intern|winter intern|off[- ]cycle intern|trainee)\b", re.I)
ROLE_TEXT_TERMS = re.compile(r"\b(data|analytics|machine learning|ml\b|artificial intelligence|ai\b|genai|llm|rag|deep learning|nlp|applied scientist)\b", re.I)

def http_json(url: str) -> Any:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise
        except (URLError, TimeoutError, json.JSONDecodeError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    return None

def plain_text(value: Any) -> str:
    if not value:
        return ""
    text = html.unescape(str(value))
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def parse_date(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            # Lever publishes Unix milliseconds; tolerate seconds too.
            stamp = float(value)
            if stamp > 10_000_000_000:
                stamp /= 1000
            return datetime.fromtimestamp(stamp, timezone.utc)
        value = str(value).strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None

def classify(title: str, description: str, employment: str) -> tuple[str | None, str]:
    title_text = title.strip()
    search = f"{title_text} {description[:12000]}"
    is_intern = bool(INTERN_TERMS.search(title_text)) or "intern" in (employment or "").lower()
    role_family = None
    for family, pattern in ROLE_PATTERNS:
        if pattern.search(title_text):
            role_family = family
            break
    if is_intern and not role_family:
        if re.search(r"\b(ml|machine learning|deep learning|computer vision)\b", title_text, re.I):
            role_family = "AI / ML Engineer"
        elif re.search(r"\b(genai|gen ai|llm|rag|applied ai)\b", title_text, re.I):
            role_family = "GenAI / LLM / RAG"
        elif re.search(r"\b(data|analytics|bi)\b", title_text, re.I):
            role_family = "Data Scientist"
    if not role_family:
        # Internship titles can be broad; use job text only after the title says
        # that it is a relevant data/AI internship.
        if is_intern and ROLE_TEXT_TERMS.search(search):
            for family, pattern in ROLE_PATTERNS:
                if pattern.search(search):
                    role_family = family
                    break
    if not role_family:
        return None, "Not a target data/AI role"
    if is_intern:
        return role_family, "Internship"
    if SENIOR_TITLE.search(title_text):
        return None, "Senior / lead title excluded"
    experience = experience_signal(description)
    if experience["minimum_years"] is not None and experience["minimum_years"] > 1:
        return None, "Requires more than 1 year of experience"
    return role_family, experience["label"]

def experience_signal(description: str) -> dict[str, Any]:
    sample = description[:20000]
    range_match = EXPERIENCE_RANGE.search(sample)
    if range_match:
        low, high = float(range_match.group(1)), float(range_match.group(2))
        return {"minimum_years": low, "label": "0–1 years" if high <= 1 else "Early-career / check range"}
    min_match = EXPERIENCE_MIN.search(sample)
    if min_match:
        years = float(min_match.group(1))
        return {"minimum_years": years, "label": f"{years:g}+ years required"}
    of_match = EXPERIENCE_OF.search(sample)
    if of_match:
        years = float(of_match.group(1))
        return {"minimum_years": years, "label": f"{years:g}+ years required"}
    if re.search(r"\b(fresher|fresh graduate|new graduate|entry[- ]level|0[- ]1 years?)\b", sample, re.I):
        return {"minimum_years": 0, "label": "Fresher / entry-level"}
    return {"minimum_years": None, "label": "Experience requirement not explicit"}

def normalize_location(location: str, is_remote: bool) -> tuple[bool, str, str]:
    loc = re.sub(r"\s+", " ", location or "").strip(" ,")
    india = bool(INDIA_TERMS.search(loc))
    remote = is_remote or bool(REMOTE_TERMS.search(loc))
    if india:
        return True, loc or "India", "Remote" if remote else "India"
    if remote:
        return True, loc or "Remote · Worldwide", "Worldwide remote"
    return False, loc or "Location not specified", "Outside target locations"

def canonical_url(url: str) -> str:
    try:
        parsed = urlparse(url)
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", "", ""))
    except Exception:
        return url

def normalize_job(provider: str, board: str, company: str, title: str, location: str,
                  posted: Any, url: str, apply_url: str, description: str,
                  employment: str = "", workplace: str = "", remote: bool = False) -> dict[str, Any] | None:
    description = plain_text(description)
    role_family, exp_label = classify(title, description, employment)
    if not role_family:
        return None
    is_intern = exp_label == "Internship"
    eligible, normalized_location, location_bucket = normalize_location(location, remote or workplace.lower() == "remote")
    if not eligible:
        return None
    posted_dt = parse_date(posted)
    if not posted_dt:
        return None
    now = datetime.now(timezone.utc)
    age = now - posted_dt
    lookback = timedelta(hours=LOOKBACK_HOURS)
    if age < timedelta(minutes=-5) or age > lookback:
        return None
    official = canonical_url(url or apply_url)
    if not official.startswith("https://"):
        return None
    key = f"{provider}:{board}:{urlparse(official).path}"
    return {
        "id": key,
        "title": title.strip(),
        "company": company,
        "role_family": role_family,
        "employment_type": "Internship" if is_intern else "Full-time",
        "location": normalized_location,
        "location_bucket": location_bucket,
        "workplace_type": workplace or ("Remote" if remote else "Not specified"),
        "experience_label": exp_label,
        "posted_at": posted_dt.isoformat(),
        "posted_label": posted_dt.astimezone(timezone.utc).strftime("%d %b %Y %H:%M UTC"),
        "hours_ago": round(max(0.0, age.total_seconds() / 3600), 1),
        "official_url": official,
        "apply_url": apply_url or official,
        "description": description[:5000],
        "source_provider": provider,
        "source_board": board,
        "source_checked_at": now.isoformat(),
    }

def fetch_ashby(board: str) -> tuple[list[dict[str, Any]], str]:
    data = http_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
    jobs = []
    for item in data.get("jobs", []):
        if item.get("isListed") is False:
            continue
        address = item.get("address") or {}
        address = address.get("postalAddress") or {}
        location = item.get("location") or ", ".join(filter(None, [
            address.get("addressLocality"), address.get("addressRegion"), address.get("addressCountry")
        ]))
        secondary = item.get("secondaryLocations") or []
        if secondary:
            location = str(location) + " " + " ".join(x.get("location", "") for x in secondary)
        workplace = item.get("workplaceType") or ""
        normalized = normalize_job(
            "ashby", board, board.replace("-", " ").title(), item.get("title", ""),
            location, item.get("publishedAt"), item.get("jobUrl", ""), item.get("applyUrl", ""),
            item.get("descriptionPlain") or item.get("descriptionHtml", ""),
            item.get("employmentType", ""), workplace, bool(item.get("isRemote"))
        )
        if normalized:
            jobs.append(normalized)
    return jobs, f"{len(data.get('jobs', []))} published records checked"

def fetch_lever(board: str) -> tuple[list[dict[str, Any]], str]:
    found: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        skip = page * PAGE_SIZE
        data = http_json(f"https://api.lever.co/v0/postings/{board}?mode=json&limit={PAGE_SIZE}&skip={skip}")
        if not isinstance(data, list) or not data:
            break
        for item in data:
            categories = item.get("categories") or {}
            location = categories.get("allLocations") or categories.get("location") or ""
            if isinstance(location, list):
                location = ", ".join(str(x) for x in location)
            desc = " ".join([
                item.get("descriptionPlain") or "",
                item.get("openingPlain") or "",
                item.get("additionalPlain") or "",
                " ".join(x.get("content", "") for x in item.get("lists", []) if isinstance(x, dict))
            ])
            normalized = normalize_job(
                "lever", board, board.replace("-", " ").title(), item.get("text", ""),
                str(location), item.get("createdAt") or item.get("publishedAt") or item.get("updatedAt") or item.get("created_at"), item.get("hostedUrl", ""),
                item.get("applyUrl", ""), desc, categories.get("commitment", ""),
                item.get("workplaceType") or "",
                (item.get("workplaceType") or "").lower() == "remote"
            )
            if normalized:
                found.append(normalized)
        if len(data) < PAGE_SIZE:
            break
    return found, f"{len(found)} matching recent roles"

def fetch_greenhouse(board: str) -> tuple[list[dict[str, Any]], str]:
    data = http_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true")
    jobs = []
    for item in data.get("jobs", []):
        location = (item.get("location") or {}).get("name", "")
        normalized = normalize_job(
            "greenhouse", board, board.replace("-", " ").title(), item.get("title", ""),
            location, item.get("updated_at"), item.get("absolute_url", ""),
            item.get("absolute_url", ""), item.get("content", ""),
            "", "", False
        )
        if normalized:
            jobs.append(normalized)
    return jobs, f"{len(data.get('jobs', []))} published records checked"

def load_previous(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("jobs", []) if isinstance(data, dict) else []
    except Exception:
        return []

def main() -> int:
    global LOOKBACK_HOURS
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", default=str(ROOT / "sources.json"))
    parser.add_argument("--output", default=str(ROOT / "jobs.json"))
    args = parser.parse_args()
    config = json.loads(Path(args.sources).read_text(encoding="utf-8"))
    output = Path(args.output)
    lookback = int(config.get("lookback_hours", 168))
    LOOKBACK_HOURS = lookback
    jobs: dict[str, dict[str, Any]] = {}
    source_status: list[dict[str, str]] = []
    errors = 0
    providers = config.get("providers", {})
    fetchers = {"ashby": fetch_ashby, "lever": fetch_lever, "greenhouse": fetch_greenhouse}
    for provider, boards in providers.items():
        fetcher = fetchers.get(provider)
        if not fetcher:
            continue
        for board in boards:
            try:
                board_jobs, note = fetcher(board)
                for job in board_jobs:
                    # Respect configurable lookback in addition to the per-provider default.
                    posted = parse_date(job["posted_at"])
                    if posted and datetime.now(timezone.utc) - posted <= timedelta(hours=lookback):
                        jobs[job["id"]] = job
                source_status.append({"provider": provider, "board": board, "status": "ok", "detail": note})
                print(f"[ok] {provider}/{board}: {note}")
            except Exception as exc:
                errors += 1
                source_status.append({"provider": provider, "board": board, "status": "error", "detail": str(exc)[:240]})
                print(f"[error] {provider}/{board}: {exc}", file=sys.stderr)
    ordered = sorted(jobs.values(), key=lambda item: item["posted_at"], reverse=True)
    # Avoid wiping a previously populated feed during a provider outage.
    if not ordered and errors:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback)
        previous = [j for j in load_previous(output) if (parse_date(j.get("posted_at")) or cutoff) >= cutoff]
        if previous:
            ordered = previous
            print(f"[warn] All sources failed; retaining {len(previous)} prior listings still inside the lookback window.")
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "lookback_hours": lookback,
        "total_jobs": len(ordered),
        "source_count": len(source_status),
        "successful_sources": sum(1 for s in source_status if s["status"] == "ok"),
        "failed_sources": errors,
        "source_status": source_status,
        "jobs": ordered,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Published {len(ordered)} matching jobs from {len(source_status)} ATS boards.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
