#!/usr/bin/env python3
"""
Daily literature discovery and orchestration for Literature Radar.

This script discovers recent published papers, builds a ref-downloader Mode B
project, optionally runs validation/download, writes a digest, copies the result
into Obsidian, and optionally emails the same digest.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import gzip
import json
import os
import re
import shutil
import smtplib
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Iterable

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11 fallback
    tomllib = None  # type: ignore[assignment]


DEFAULT_TOPICS = [
    "time series forecasting machine learning",
    "temporal data representation learning",
    "sequential anomaly detection foundation model",
]

DAILY_LATEST_LIMIT = 7
DAILY_CLASSIC_LIMIT = 3

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_VENUE_TARGETS_PATH = SKILL_DIR / "references" / "venue_targets.toml"

BUCKET_ALIASES = {
    "journal-q1-q2-allowlist": "cas-top-q1-q2",
    "cas-q1-q2-top": "cas-top-q1-q2",
    "cas-top": "cas-top-q1-q2",
    "arxiv-fallback": "arxiv",
}


DEFAULT_VENUE_RULES: dict[str, list[str]] = {
    "ccf-a": [
        "international conference on machine learning",
        "icml",
        "neural information processing systems",
        "neurips",
        "international conference on learning representations",
        "iclr",
        "acm sigkdd",
        "knowledge discovery and data mining",
        "the web conference",
        "acm web conference",
        "www",
        "sigir",
        "acl",
        "emnlp",
    ],
    "ccf-b": [
        "aaai",
        "ijcai",
        "cikm",
        "wsdm",
        "icdm",
        "ecml pkdd",
        "pakdd",
    ],
    "cas-top-q1-q2": [
        "acm computing surveys",
        "acm transactions on knowledge discovery from data",
        "engineering applications of artificial intelligence",
        "frontiers of computer science",
        "ieee transactions on knowledge and data engineering",
        "ieee transactions on neural networks and learning systems",
        "ieee transactions on artificial intelligence",
        "ieee transactions on big data",
        "information sciences",
        "expert systems with applications",
        "knowledge-based systems",
        "neural networks",
        "neurocomputing",
        "pattern recognition",
        "international journal of forecasting",
        "journal of forecasting",
        "decision support systems",
    ],
}

DEFAULT_EXCLUDED_VENUE_PATTERNS = [
    "symposium series",
    "workshop",
    "companion",
    "adjunct",
    "extended abstracts",
    "poster",
]

SOURCE_FAMILY_PATTERNS: dict[str, list[str]] = {
    "ccf-a-data-conf": [
        "kdd",
        "sigkdd",
        "knowledge discovery and data mining",
        "the web conference",
        "acm web conference",
        "world wide web",
        "www",
        "sigir",
        "sigmod",
        "vldb",
        "very large data bases",
        "international conference on data engineering",
        "icde",
    ],
    "ccf-a-ai-ml-conf": [
        "aaai",
        "ijcai",
        "international conference on machine learning",
        "icml",
        "neural information processing systems",
        "neurips",
        "nips",
        "international conference on learning representations",
        "iclr",
        "annual meeting of the association for computational linguistics",
        "acl",
        "empirical methods in natural language processing",
        "emnlp",
    ],
    "ccf-a-journal": [
        "ieee transactions on knowledge and data engineering",
        "tkde",
        "acm transactions on information systems",
        "tois",
        "acm transactions on knowledge discovery from data",
        "tkdd",
        "acm transactions on intelligent systems and technology",
        "tist",
        "journal of machine learning research",
        "jmlr",
        "ieee transactions on pattern analysis and machine intelligence",
        "tpami",
        "ieee transactions on neural networks and learning systems",
        "tnnls",
        "ieee transactions on artificial intelligence",
        "tai",
        "artificial intelligence",
        "acm computing surveys",
    ],
    "cas-top-journal": [
        "ieee transactions on big data",
        "information sciences",
        "expert systems with applications",
        "knowledge-based systems",
        "pattern recognition",
        "neural networks",
        "neurocomputing",
        "international journal of forecasting",
        "journal of forecasting",
        "decision support systems",
        "european journal of operational research",
        "omega",
        "management science",
        "operations research",
    ],
}

DOMAIN_RELEVANCE_THRESHOLD = 4

DOMAIN_RELEVANCE_PATTERNS: tuple[tuple[str, int], ...] = (
    (r"\btime\s+series\b", 4),
    (r"\bforecast(?:ing|s|ed)?\b", 2),
    (r"\btemporal\b", 2),
    (r"\bspatio\s+temporal\b", 3),
    (r"\bspatiotemporal\b", 3),
    (r"\blong\s+sequence\b", 3),
    (r"\bmultivariate\b", 2),
    (r"\bsequence\s+model(?:ing|ling)?\b", 2),
    (r"\bstate\s+space\s+model(?:s)?\b", 2),
    (r"\banomal(?:y|ies)\b", 2),
    (r"\bsequential\s+data\b", 3),
    (r"\bseries\s+prediction\b", 3),
    (r"\buncertainty\b", 2),
    (r"\brepresentation\s+learning\b", 2),
    (r"\bgraph\s+neural\s+network(?:s)?\b", 4),
    (r"\bgraph\s+neural\b", 4),
    (r"\bgraph\s+attention\b", 4),
    (r"\bgraph\s+convolution(?:al)?\b", 4),
    (r"\btemporal\s+graph\b", 4),
    (r"\bdynamic\s+graph\b", 3),
    (r"\bgraph\s+representation\b", 3),
    (r"\bgraph(?:s)?\b", 2),
    (r"\blarge\s+language\s+model(?:s)?\b", 4),
    (r"\bllm(?:s)?\b", 3),
    (r"\bfoundation\s+model(?:s)?\b", 3),
    (r"\blanguage\s+model(?:s)?\b", 2),
    (r"\btransformer(?:s)?\b", 1),
)


@dataclass(frozen=True)
class VenueRules:
    buckets: dict[str, list[str]]
    exclude: list[str]


def normalize_doi(value: str | None) -> str:
    """Return a canonical bare DOI or an empty string."""
    if not value:
        return ""
    text = str(value).strip()
    replacements = {
        "\uff0f": "/",
        "\uff1a": ":",
        "\uff0e": ".",
        "\u201c": '"',
        "\u201d": '"',
        "\u2018": "'",
        "\u2019": "'",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = text.strip().strip("<>()[]{}\"'")
    text = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", text, flags=re.I)
    text = text.rstrip(".,;)}]\"'")
    match = re.search(r"10\.\d{4,9}/[^\s,;<>{}\"']+", text, flags=re.I)
    return match.group(0).lower() if match else ""


def normalize_title(value: str | None) -> str:
    """Return a lowercase title key for duplicate checks."""
    if not value:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]+", " ", str(value).lower())).strip()


def load_exclusion_file(path: Path | None) -> tuple[set[str], set[str]]:
    """Load DOI/title exclusions from JSON, Markdown, or plain text."""
    if not path:
        return set(), set()
    text = path.read_text(encoding="utf-8", errors="ignore")
    dois = {normalize_doi(match) for match in re.findall(r"10\.\d{4,9}/[^\s,;<>{}\"']+", text, flags=re.I)}
    titles: set[str] = set()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    records: list[Any]
    if isinstance(data, dict):
        records = []
        for key in ("items", "papers", "candidates", "references"):
            value = data.get(key)
            if isinstance(value, list):
                records.extend(value)
        if isinstance(data.get("dois"), list):
            dois.update(normalize_doi(str(value)) for value in data["dois"])
        if isinstance(data.get("titles"), list):
            titles.update(normalize_title(str(value)) for value in data["titles"])
    elif isinstance(data, list):
        records = data
    else:
        records = []
    for record in records:
        if isinstance(record, dict):
            dois.add(normalize_doi(str(record.get("doi") or record.get("DOI") or "")))
            title = normalize_title(str(record.get("title") or record.get("unstructured") or ""))
            if title:
                titles.add(title)
    titles.update(normalize_title(match) for match in re.findall(r"(?m)^(?:TI  -|- Title:|##\s+\d+\.\s+)(.+)$", text))
    return {doi for doi in dois if doi}, {title for title in titles if title}


def _merge_exclusions(left: tuple[set[str], set[str]], right: tuple[set[str], set[str]]) -> tuple[set[str], set[str]]:
    return left[0] | right[0], left[1] | right[1]


def collect_file_exclusions(roots: Iterable[Path | None]) -> tuple[set[str], set[str]]:
    """Collect DOI/title exclusions from prior local outputs and Obsidian files."""
    excluded: tuple[set[str], set[str]] = (set(), set())
    allowed_suffixes = {".json", ".md", ".txt"}
    for root in roots:
        if not root or not root.exists():
            continue
        files = [root] if root.is_file() else [path for path in root.rglob("*") if path.is_file()]
        for path in files:
            if path.suffix.lower() not in allowed_suffixes:
                continue
            try:
                excluded = _merge_exclusions(excluded, load_exclusion_file(path))
            except OSError:
                continue
    return excluded


def collect_existing_exclusions(
    output_dir: Path | None = None,
    obsidian_root: Path | None = None,
) -> tuple[set[str], set[str]]:
    """Collect all known prior DOI/title keys for repeat avoidance."""
    return collect_file_exclusions([output_dir, obsidian_root])


def canonical_bucket(bucket: str) -> str:
    bucket = str(bucket or "").strip().lower()
    return BUCKET_ALIASES.get(bucket, bucket)


def _validate_string_list(value: Any, name: str) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a TOML list")
    return [str(item).strip() for item in value if str(item).strip()]


def load_venue_targets(path: Path | None = None) -> dict[str, Any]:
    """Load the canonical venue target list for daily literature discovery."""
    target_path = path or DEFAULT_VENUE_TARGETS_PATH
    if tomllib is None:
        raise RuntimeError("TOML venue targets require Python 3.11+")
    data = tomllib.loads(target_path.read_text(encoding="utf-8"))
    groups = data.get("groups")
    if not isinstance(groups, dict):
        raise ValueError("venue_targets.toml must contain [groups.<bucket>] tables")
    normalized_groups: dict[str, dict[str, Any]] = {}
    for raw_name, raw_group in groups.items():
        if not isinstance(raw_group, dict):
            raise ValueError(f"venue target group {raw_name!r} must be a TOML table")
        bucket = canonical_bucket(str(raw_group.get("bucket") or raw_name))
        patterns = _validate_string_list(raw_group.get("patterns", []), f"groups.{raw_name}.patterns")
        query_terms = _validate_string_list(raw_group.get("query_terms", []), f"groups.{raw_name}.query_terms")
        venues = _validate_string_list(raw_group.get("venues", []), f"groups.{raw_name}.venues")
        if not patterns:
            raise ValueError(f"venue target group {raw_name!r} has no patterns")
        group_name = str(raw_name)
        normalized_groups[group_name] = {
            "name": group_name,
            "label": str(raw_group.get("label") or bucket),
            "bucket": bucket,
            "source_family": str(raw_group.get("source_family") or group_name),
            "priority": int(raw_group.get("priority") or len(normalized_groups) + 1),
            "fallback_only": bool(raw_group.get("fallback_only", False)),
            "patterns": [pattern.lower() for pattern in patterns],
            "query_terms": query_terms,
            "venues": venues,
        }
    return {"metadata": data.get("metadata", {}), "groups": normalized_groups}


def venue_rules_from_targets(targets: dict[str, Any]) -> VenueRules:
    groups = targets.get("groups", {})
    if not isinstance(groups, dict):
        raise ValueError("venue targets missing groups")
    ordered = sorted(groups.items(), key=lambda item: int(item[1].get("priority") or 999))
    buckets: dict[str, list[str]] = {}
    for _, group in ordered:
        bucket = canonical_bucket(str(group.get("bucket") or ""))
        buckets.setdefault(bucket, [])
        buckets[bucket].extend(str(p).lower() for p in group.get("patterns", []))
    return VenueRules(
        buckets=buckets,
        exclude=[p.lower() for p in DEFAULT_EXCLUDED_VENUE_PATTERNS],
    )


def default_allowed_buckets_from_targets(targets: dict[str, Any]) -> list[str]:
    groups = targets.get("groups", {})
    if not isinstance(groups, dict):
        return []
    buckets: list[str] = []
    for bucket, group in sorted(groups.items(), key=lambda item: int(item[1].get("priority") or 999)):
        if bool(group.get("fallback_only", False)):
            continue
        normalized = canonical_bucket(str(group.get("bucket") or bucket))
        if normalized and normalized not in buckets:
            buckets.append(normalized)
    return buckets


def build_targeted_topics(
    base_topics: Iterable[str],
    targets: dict[str, Any],
    max_topics: int = 80,
) -> list[str]:
    """Build per-venue-group searches so one broad query cannot dominate."""
    topics: list[str] = []
    seen: set[str] = set()
    groups = targets.get("groups", {})
    if not isinstance(groups, dict):
        return [str(topic) for topic in base_topics]
    ordered_groups = sorted(groups.values(), key=lambda group: int(group.get("priority") or 999))
    grouped_terms: list[list[str]] = []
    for group in ordered_groups:
        terms = [str(term) for term in group.get("query_terms", []) if str(term).strip()]
        venues = [str(venue) for venue in group.get("venues", []) if str(venue).strip()]
        if not terms:
            terms = [f"{venue} {base}" for venue in venues[:5] for base in base_topics]
        grouped_terms.append(terms)
    for terms in grouped_terms:
        if not terms:
            continue
        key = re.sub(r"\s+", " ", terms[0]).strip().lower()
        if key and key not in seen:
            seen.add(key)
            topics.append(terms[0])
        if len(topics) >= max_topics:
            return topics
    for terms in grouped_terms:
        for term in terms[1:]:
            key = re.sub(r"\s+", " ", term).strip().lower()
            if key and key not in seen:
                seen.add(key)
                topics.append(term)
            if len(topics) >= max_topics:
                return topics
    for topic in base_topics:
        key = re.sub(r"\s+", " ", str(topic)).strip().lower()
        if key and key not in seen:
            seen.add(key)
            topics.append(str(topic))
        if len(topics) >= max_topics:
            break
    return topics


def load_default_venue_rules() -> VenueRules:
    if DEFAULT_VENUE_TARGETS_PATH.exists():
        return venue_rules_from_targets(load_venue_targets(DEFAULT_VENUE_TARGETS_PATH))
    return VenueRules(
        buckets={k: [p.lower() for p in v] for k, v in DEFAULT_VENUE_RULES.items()},
        exclude=[p.lower() for p in DEFAULT_EXCLUDED_VENUE_PATTERNS],
    )


def load_venue_rules(path: Path | None) -> VenueRules:
    if not path:
        return load_default_venue_rules()
    if tomllib is None:
        raise RuntimeError("TOML config requires Python 3.11+")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    buckets = data.get("venue_rules", {})
    if not isinstance(buckets, dict):
        raise ValueError("[venue_rules] must be a TOML table")
    merged = {canonical_bucket(k): list(v) for k, v in DEFAULT_VENUE_RULES.items()}
    exclude = list(DEFAULT_EXCLUDED_VENUE_PATTERNS)
    for bucket, patterns in buckets.items():
        if bucket == "exclude" and isinstance(patterns, list):
            exclude = [str(p) for p in patterns]
        elif isinstance(patterns, list):
            merged[canonical_bucket(str(bucket))] = [str(p) for p in patterns]
    return VenueRules(
        buckets={k: [p.lower() for p in v] for k, v in merged.items()},
        exclude=[p.lower() for p in exclude],
    )


def match_venue_bucket(venue: str, rules: VenueRules) -> str:
    text = (venue or "").lower()
    if any(pattern and pattern in text for pattern in rules.exclude):
        return ""
    for bucket, patterns in rules.buckets.items():
        if any(pattern and pattern in text for pattern in patterns):
            return bucket
    return ""


def infer_source_family(venue: str, bucket: str = "") -> str:
    text = (venue or "").lower()
    for family, patterns in SOURCE_FAMILY_PATTERNS.items():
        if any(pattern and pattern in text for pattern in patterns):
            return family
    if canonical_bucket(bucket) == "cas-top-q1-q2":
        return "cas-top-journal"
    if canonical_bucket(bucket) == "arxiv":
        return "arxiv"
    return "unknown"


def source_family_group(candidate: dict[str, Any]) -> str:
    family = str(candidate.get("source_family") or infer_source_family(str(candidate.get("venue") or ""), _bucket_key(candidate)))
    if family in {"ccf-a-journal", "cas-top-journal"}:
        return "journal"
    if family == "ccf-a-ai-ml-conf":
        return "ccf-a-ai-ml-conf"
    if family == "ccf-a-data-conf":
        return "ccf-a-data-conf"
    if family == "arxiv":
        return "arxiv"
    return family


def is_arxiv_like(candidate: dict[str, Any]) -> bool:
    doi = normalize_doi(candidate.get("doi"))
    official_url = str(candidate.get("official_url") or "").lower()
    venue = str(candidate.get("venue") or "").lower()
    return doi.startswith("10.48550/arxiv.") or "arxiv.org" in official_url or venue == "arxiv"


NEGATIVE_ACCEPTANCE_PATTERNS = (
    r"\breject(?:ed|ion)?\b",
    r"\bwithdrawn\b",
    r"\bretracted\b",
    r"\bunder\s+review\b",
    r"\bin\s+review\b",
    r"\bawaiting\s+review\b",
    r"\bsubmitted\s+(?:to|for)\b",
    r"\bmanuscript\s+under\s+review\b",
)

ACCEPTED_ACCEPTANCE_PATTERNS = (
    r"\baccepted\b",
    r"\bearly\s+accept(?:ed|ance)?\b",
    r"\bcamera[-\s]?ready\b",
    r"\bpublished\b",
    r"\bonline[-\s]?first\b",
    r"\bearly\s+access\b",
    r"\bproceedings\b",
    r"\bjournal\s+article\b",
)

OFFICIAL_PUBLISHED_HOSTS = (
    "doi.org",
    "dl.acm.org",
    "ieeexplore.ieee.org",
    "proceedings.mlr.press",
    "openreview.net/forum?id=",
    "aaai.org",
    "ijcai.org",
    "aclweb.org",
    "aclanthology.org",
    "link.springer.com",
    "sciencedirect.com",
    "wiley.com",
    "onlinelibrary.wiley.com",
    "tandfonline.com",
    "jmlr.org",
)


def acceptance_status(candidate: dict[str, Any]) -> tuple[bool, str]:
    """Return whether a candidate has accepted/published evidence."""
    text = " ".join(
        str(candidate.get(key) or "")
        for key in (
            "title",
            "venue",
            "publication_status",
            "acceptance_status",
            "status",
            "notes",
            "official_url",
            "source_api",
        )
    ).lower()
    for pattern in NEGATIVE_ACCEPTANCE_PATTERNS:
        if re.search(pattern, text):
            return False, f"negative acceptance signal: {pattern}"

    doi = normalize_doi(candidate.get("doi"))
    official_url = str(candidate.get("official_url") or "").lower()
    arxiv_like = is_arxiv_like(candidate)
    positive_status = any(re.search(pattern, text) for pattern in ACCEPTED_ACCEPTANCE_PATTERNS)
    official_host = any(host in official_url for host in OFFICIAL_PUBLISHED_HOSTS)

    if arxiv_like:
        if positive_status and official_host and "arxiv.org" not in official_url:
            return True, "arXiv record resolved to accepted official venue evidence"
        return False, "arXiv-only or unresolved fallback is not accepted-only eligible"
    if candidate.get("accepted_by_rule") and (doi or official_host or official_url):
        return True, "matched CCF-A/CAS venue with official metadata"
    if positive_status and (doi or official_host or official_url):
        return True, "explicit accepted/published/early-access signal"
    return False, "no accepted/published official evidence"


def is_accepted_or_published_candidate(candidate: dict[str, Any]) -> bool:
    return acceptance_status(candidate)[0]


def _source_from_location(location: dict[str, Any] | None) -> str:
    if not isinstance(location, dict):
        return ""
    source = location.get("source")
    if isinstance(source, dict):
        return str(source.get("display_name") or "")
    return ""


def _official_url_from_work(work: dict[str, Any]) -> str:
    location = work.get("primary_location")
    if isinstance(location, dict):
        landing = location.get("landing_page_url")
        if landing:
            return str(landing)
    doi = normalize_doi(work.get("doi"))
    return f"https://doi.org/{doi}" if doi else ""


def _authors_from_work(work: dict[str, Any], limit: int = 8) -> str:
    authorships = work.get("authorships") or []
    names: list[str] = []
    for item in authorships[:limit]:
        if isinstance(item, dict):
            author = item.get("author")
            if isinstance(author, dict) and author.get("display_name"):
                names.append(str(author["display_name"]))
    if len(authorships) > limit:
        names.append(f"+{len(authorships) - limit} more")
    return ", ".join(names)


def _display_names(items: Any, limit: int = 12) -> list[str]:
    if not isinstance(items, list):
        return []
    names: list[str] = []
    for item in items[:limit]:
        if isinstance(item, dict):
            name = item.get("display_name") or item.get("name")
            if name:
                names.append(str(name))
        elif item:
            names.append(str(item))
    return names


def candidate_from_openalex_work(work: dict[str, Any], source_query: str, rules: VenueRules) -> dict[str, Any]:
    doi = normalize_doi(work.get("doi"))
    primary = work.get("primary_location") if isinstance(work.get("primary_location"), dict) else {}
    venue = _source_from_location(primary)
    if not venue and isinstance(work.get("host_venue"), dict):
        venue = str(work["host_venue"].get("display_name") or "")
    bucket = match_venue_bucket(venue, rules)
    source_family = infer_source_family(venue, bucket)
    return {
        "title": str(work.get("title") or "").strip(),
        "doi": doi,
        "year": int(work.get("publication_year") or 0),
        "publication_date": str(work.get("publication_date") or ""),
        "venue": venue,
        "venue_bucket": bucket,
        "source_family": source_family,
        "accepted_by_rule": bool(bucket),
        "authors": _authors_from_work(work),
        "official_url": _official_url_from_work(work),
        "pdf_url": str(primary.get("pdf_url") or "") if isinstance(primary, dict) else "",
        "openalex_id": str(work.get("id") or ""),
        "concepts": _display_names(work.get("concepts")),
        "keywords": _display_names(work.get("keywords")),
        "cited_by_count": int(work.get("cited_by_count") or 0),
        "source_query": source_query,
        "source_api": "OpenAlex",
    }


def _candidate_from_crossref_item(item: dict[str, Any], original: dict[str, Any]) -> dict[str, Any]:
    doi = normalize_doi(item.get("DOI"))
    titles = item.get("title") or []
    containers = item.get("container-title") or []
    venue = containers[0] if containers else original.get("venue", "")
    rules = load_default_venue_rules()
    bucket = match_venue_bucket(str(venue), rules) or canonical_bucket(str(original.get("venue_bucket") or ""))
    source_family = infer_source_family(str(venue), bucket)
    issued = item.get("issued") or item.get("published-print") or item.get("published-online") or {}
    date_parts = issued.get("date-parts") if isinstance(issued, dict) else []
    year = int(date_parts[0][0]) if date_parts and date_parts[0] and date_parts[0][0] else int(original.get("year") or 0)
    authors = []
    for author in item.get("author") or []:
        if isinstance(author, dict):
            name = " ".join(part for part in [author.get("given", ""), author.get("family", "")] if part).strip()
            if name:
                authors.append(name)
    return {
        "title": titles[0] if titles else original.get("title", ""),
        "doi": doi,
        "year": year,
        "publication_date": str(original.get("publication_date") or ""),
        "venue": venue,
        "venue_bucket": bucket,
        "source_family": source_family,
        "accepted_by_rule": bool(bucket) or bool(original.get("accepted_by_rule", False)),
        "authors": ", ".join(authors) or original.get("authors", ""),
        "official_url": item.get("URL") or (f"https://doi.org/{doi}" if doi else ""),
        "pdf_url": "",
        "openalex_id": original.get("openalex_id", ""),
        "cited_by_count": int(original.get("cited_by_count") or 0),
        "source_query": original.get("source_query", ""),
        "source_api": "Crossref",
    }


def find_published_version(candidate: dict[str, Any]) -> dict[str, Any]:
    """Try to find a non-arXiv published version for an arXiv-like candidate."""
    title = str(candidate.get("title") or "").strip()
    if not title:
        return {}
    params = {
        "query.title": title,
        "rows": "5",
        "select": "DOI,title,container-title,issued,published-print,published-online,author,URL,type",
    }
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "literature-radar/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            items = json.loads(resp.read()).get("message", {}).get("items", [])
    except Exception:
        items = []
    for item in items:
        resolved = _candidate_from_crossref_item(item, candidate)
        doi = normalize_doi(resolved.get("doi"))
        if doi and not doi.startswith("10.48550/arxiv."):
            return resolved
    return {}


def resolve_arxiv_fallbacks(
    candidates: Iterable[dict[str, Any]],
    resolver: Any | None = None,
) -> list[dict[str, Any]]:
    """Replace arXiv candidates with published versions when possible."""
    resolved_candidates: list[dict[str, Any]] = []
    resolver = resolver or find_published_version
    for candidate in candidates:
        normalized = dict(candidate)
        normalized["doi"] = normalize_doi(normalized.get("doi"))
        if not is_arxiv_like(normalized):
            normalized["official_version_checked"] = True
            resolved_candidates.append(normalized)
            continue
        original_doi = normalized.get("doi", "")
        published = resolver(normalized) or {}
        published_doi = normalize_doi(published.get("doi"))
        if published_doi and not published_doi.startswith("10.48550/arxiv."):
            merged = dict(normalized)
            merged.update(published)
            merged["doi"] = published_doi
            merged["arxiv_replaced"] = True
            merged["arxiv_original_doi"] = original_doi
            merged["official_version_checked"] = True
            merged["arxiv_fallback"] = False
            resolved_candidates.append(merged)
        else:
            normalized["arxiv_fallback"] = True
            normalized["arxiv_original_doi"] = original_doi
            normalized["official_version_checked"] = True
            resolved_candidates.append(normalized)
    return resolved_candidates


def _bucket_key(candidate: dict[str, Any]) -> str:
    if candidate.get("arxiv_fallback") or (is_arxiv_like(candidate) and not candidate.get("venue_bucket")):
        return "arxiv"
    return canonical_bucket(str(candidate.get("venue_bucket") or ""))


def _normalize_allowed_buckets(values: Iterable[str] | None) -> list[str]:
    if not values:
        return []
    buckets: list[str] = []
    for value in values:
        for part in str(value).split(","):
            bucket = part.strip().lower()
            bucket = canonical_bucket(bucket)
            if bucket and bucket not in buckets:
                buckets.append(bucket)
    return buckets


def _bucket_rank(candidate: dict[str, Any], allowed_buckets: Iterable[str] | None = None) -> int:
    allowed = _normalize_allowed_buckets(allowed_buckets)
    if not allowed:
        return 0
    bucket = _bucket_key(candidate)
    return allowed.index(bucket) if bucket in allowed else len(allowed) + 1


def _bucket_allowed(candidate: dict[str, Any], allowed_buckets: Iterable[str] | None = None) -> bool:
    allowed = _normalize_allowed_buckets(allowed_buckets)
    if not allowed:
        return True
    return _bucket_key(candidate) in allowed


def sort_candidates_for_mode(
    candidates: Iterable[dict[str, Any]],
    mode: str,
    allowed_buckets: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    items = list(candidates)
    if mode == "classic":
        items = sorted(items, key=lambda c: str(c.get("publication_date") or ""), reverse=True)
        items = sorted(items, key=lambda c: int(c.get("cited_by_count") or 0), reverse=True)
        return sorted(items, key=lambda c: _bucket_rank(c, allowed_buckets))
    items = sorted(items, key=lambda c: str(c.get("publication_date") or ""), reverse=True)
    return sorted(items, key=lambda c: _bucket_rank(c, allowed_buckets))


def _venue_diversity_key(candidate: dict[str, Any]) -> str:
    venue = str(candidate.get("venue") or "").strip().lower()
    if venue:
        return re.sub(r"\s+", " ", venue)
    return _bucket_key(candidate) or "unknown"


def select_diverse_candidates(
    candidates: Iterable[dict[str, Any]],
    limit: int,
    max_per_venue: int = 2,
    min_distinct_venues: int = 3,
) -> list[dict[str, Any]]:
    """Apply the daily venue diversity rule without disturbing priority order."""
    items = list(candidates)
    if limit <= 0:
        return []
    if max_per_venue <= 0:
        return items[:limit]
    available_venues = {_venue_diversity_key(candidate) for candidate in items}
    if len(available_venues) < min_distinct_venues or len(items) <= limit:
        return items[:limit]
    selected: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    venue_counts: dict[str, int] = {}
    for candidate in items:
        venue_key = _venue_diversity_key(candidate)
        if venue_counts.get(venue_key, 0) >= max_per_venue:
            skipped.append(candidate)
            continue
        selected.append(candidate)
        venue_counts[venue_key] = venue_counts.get(venue_key, 0) + 1
        if len(selected) >= limit:
            return selected
    for candidate in skipped:
        selected.append(candidate)
        if len(selected) >= limit:
            break
    return selected


def _candidate_identity(candidate: dict[str, Any]) -> str:
    doi = normalize_doi(candidate.get("doi"))
    if doi:
        return f"doi:{doi}"
    return f"title:{normalize_title(candidate.get('title'))}"


def select_family_balanced_candidates(
    candidates: Iterable[dict[str, Any]],
    limit: int,
    quotas: dict[str, int],
    max_per_venue: int = 2,
) -> list[dict[str, Any]]:
    """Select by source-family quotas, then fill from remaining priority order."""
    items = list(candidates)
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    venue_counts: dict[str, int] = {}

    def can_add(candidate: dict[str, Any], enforce_venue_cap: bool = True) -> bool:
        identity = _candidate_identity(candidate)
        if not identity or identity in selected_ids:
            return False
        if enforce_venue_cap and max_per_venue > 0:
            venue_key = _venue_diversity_key(candidate)
            if venue_counts.get(venue_key, 0) >= max_per_venue:
                return False
        return True

    def add(candidate: dict[str, Any]) -> None:
        selected.append(candidate)
        selected_ids.add(_candidate_identity(candidate))
        venue_key = _venue_diversity_key(candidate)
        venue_counts[venue_key] = venue_counts.get(venue_key, 0) + 1

    for family_group, quota in quotas.items():
        if quota <= 0:
            continue
        count = 0
        for candidate in items:
            if source_family_group(candidate) != family_group:
                continue
            if not can_add(candidate):
                continue
            add(candidate)
            count += 1
            if len(selected) >= limit or count >= quota:
                break
        if len(selected) >= limit:
            return selected[:limit]

    for enforce_cap in (True, False):
        for candidate in items:
            if can_add(candidate, enforce_venue_cap=enforce_cap):
                add(candidate)
                if len(selected) >= limit:
                    return selected[:limit]
    return selected[:limit]


def _domain_text(candidate: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("title", "venue", "abstract", "concepts", "keywords"):
        value = candidate.get(key)
        if isinstance(value, list):
            parts.extend(str(item) for item in value if item)
        elif value:
            parts.append(str(value))
    text = " ".join(parts).lower()
    return re.sub(r"[-_/]+", " ", text)


def domain_relevance_score(candidate: dict[str, Any]) -> int:
    """Score relevance to the user's configured time-series/graph/LLM scope."""
    text = _domain_text(candidate)
    return sum(weight for pattern, weight in DOMAIN_RELEVANCE_PATTERNS if re.search(pattern, text))


def select_candidates(
    candidates: Iterable[dict[str, Any]],
    rules: VenueRules,
    limit: int,
    mode: str = "latest",
    allowed_buckets: Iterable[str] | None = None,
    max_per_venue: int = 2,
) -> list[dict[str, Any]]:
    return select_candidates_with_exclusions(
        candidates,
        rules,
        limit,
        mode=mode,
        allowed_buckets=allowed_buckets,
        max_per_venue=max_per_venue,
    )


def select_candidates_with_exclusions(
    candidates: Iterable[dict[str, Any]],
    rules: VenueRules,
    limit: int,
    mode: str = "latest",
    excluded_dois: set[str] | None = None,
    excluded_titles: set[str] | None = None,
    allowed_buckets: Iterable[str] | None = None,
    max_per_venue: int = 2,
) -> list[dict[str, Any]]:
    del rules  # rules are already applied at candidate construction time.
    eligible = eligible_candidates_with_exclusions(
        candidates,
        mode=mode,
        excluded_dois=excluded_dois,
        excluded_titles=excluded_titles,
        allowed_buckets=allowed_buckets,
    )
    return select_diverse_candidates(eligible, limit=limit, max_per_venue=max_per_venue, min_distinct_venues=3)


def eligible_candidates_with_exclusions(
    candidates: Iterable[dict[str, Any]],
    mode: str = "latest",
    excluded_dois: set[str] | None = None,
    excluded_titles: set[str] | None = None,
    allowed_buckets: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    eligible: list[dict[str, Any]] = []
    seen_dois: set[str] = set()
    excluded_dois = excluded_dois or set()
    excluded_titles = excluded_titles or set()
    sorted_candidates = sort_candidates_for_mode(candidates, mode, allowed_buckets=allowed_buckets)
    for candidate in sorted_candidates:
        if not _bucket_allowed(candidate, allowed_buckets):
            continue
        doi = normalize_doi(candidate.get("doi"))
        if not doi or doi in seen_dois:
            continue
        if doi in excluded_dois:
            continue
        title_key = normalize_title(candidate.get("title"))
        if title_key and title_key in excluded_titles:
            continue
        normalized_candidate = dict(candidate)
        normalized_candidate["doi"] = doi
        if normalized_candidate.get("venue_bucket"):
            normalized_candidate["venue_bucket"] = canonical_bucket(str(normalized_candidate.get("venue_bucket")))
        relevance_score = domain_relevance_score(normalized_candidate)
        if relevance_score < DOMAIN_RELEVANCE_THRESHOLD:
            continue
        normalized_candidate["domain_relevance_score"] = relevance_score
        if is_arxiv_like(normalized_candidate) and not normalized_candidate.get("arxiv_fallback"):
            continue
        if not normalized_candidate.get("accepted_by_rule") and not normalized_candidate.get("arxiv_fallback"):
            continue
        accepted, acceptance_reason = acceptance_status(normalized_candidate)
        if not accepted:
            continue
        normalized_candidate["acceptance_evidence"] = acceptance_reason
        seen_dois.add(doi)
        eligible.append(normalized_candidate)
    return eligible


def build_openalex_params(
    topic: str,
    from_date: str,
    to_date: str,
    per_topic: int,
    mode: str,
) -> dict[str, str]:
    filter_parts = ["has_doi:true"]
    if mode == "latest":
        filter_parts.extend([f"from_publication_date:{from_date}", f"to_publication_date:{to_date}"])
    elif mode == "classic":
        filter_parts.append(f"to_publication_date:{to_date}")
    else:
        raise ValueError(f"Unsupported OpenAlex mode: {mode}")
    params = {
        "search": topic,
        "filter": ",".join(filter_parts),
        "sort": "cited_by_count:desc" if mode == "classic" else "publication_date:desc",
        "per-page": str(per_topic),
    }
    return params


def search_openalex(topic: str, from_date: date, to_date: date, per_topic: int, mailto: str = "", mode: str = "latest") -> list[dict[str, Any]]:
    params = build_openalex_params(
        topic=topic,
        from_date=from_date.isoformat(),
        to_date=to_date.isoformat(),
        per_topic=per_topic,
        mode=mode,
    )
    if mailto:
        params["mailto"] = mailto
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "literature-radar/0.1"})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read()).get("results", [])
        except Exception:
            if attempt == 0:
                time.sleep(0.5)
                continue
            return []


def discover_candidates(
    topics: list[str],
    from_date: date,
    to_date: date,
    per_topic: int,
    limit: int,
    rules: VenueRules,
    mailto: str = "",
    mode: str = "latest",
    excluded_dois: set[str] | None = None,
    excluded_titles: set[str] | None = None,
    allowed_buckets: Iterable[str] | None = None,
    max_per_venue: int = 2,
) -> list[dict[str, Any]]:
    raw_candidates = discover_raw_candidates(
        topics=topics,
        from_date=from_date,
        to_date=to_date,
        per_topic=per_topic,
        rules=rules,
        mailto=mailto,
        mode=mode,
    )
    resolved_candidates = resolve_arxiv_fallbacks(raw_candidates)
    return select_candidates_with_exclusions(
        resolved_candidates,
        rules,
        limit,
        mode="classic" if mode == "classic" else "latest",
        excluded_dois=excluded_dois,
        excluded_titles=excluded_titles,
        allowed_buckets=allowed_buckets,
        max_per_venue=max_per_venue,
    )


def discover_raw_candidates(
    topics: list[str],
    from_date: date,
    to_date: date,
    per_topic: int,
    rules: VenueRules,
    mailto: str = "",
    mode: str = "latest",
) -> list[dict[str, Any]]:
    raw_candidates: list[dict[str, Any]] = []
    query_modes = ["latest", "classic"] if mode == "balanced" else [mode]
    for query_mode in query_modes:
        for topic in topics:
            works = search_openalex(topic, from_date, to_date, per_topic, mailto=mailto, mode=query_mode)
            raw_candidates.extend(
                dict(candidate_from_openalex_work(work, topic, rules), selection_mode=query_mode)
                for work in works
            )
            time.sleep(0.2)
    return raw_candidates


def _extend_exclusions_from_candidates(
    excluded_dois: set[str],
    excluded_titles: set[str],
    candidates: Iterable[dict[str, Any]],
) -> tuple[set[str], set[str]]:
    updated_dois = set(excluded_dois)
    updated_titles = set(excluded_titles)
    for candidate in candidates:
        doi = normalize_doi(candidate.get("doi"))
        title = normalize_title(candidate.get("title"))
        if doi:
            updated_dois.add(doi)
        if title:
            updated_titles.add(title)
    return updated_dois, updated_titles


def discover_daily_mix(
    topics: list[str],
    from_date: date,
    to_date: date,
    per_topic: int,
    rules: VenueRules,
    mailto: str = "",
    excluded_dois: set[str] | None = None,
    excluded_titles: set[str] | None = None,
    latest_limit: int = DAILY_LATEST_LIMIT,
    classic_limit: int = DAILY_CLASSIC_LIMIT,
    allowed_buckets: Iterable[str] | None = None,
    max_per_venue: int = 2,
) -> list[dict[str, Any]]:
    """Select a fixed daily mix: latest quota first, then non-overlapping classics."""
    base_dois = set(excluded_dois or set())
    base_titles = set(excluded_titles or set())
    latest_raw = discover_raw_candidates(
        topics=topics,
        from_date=from_date,
        to_date=to_date,
        per_topic=per_topic,
        rules=rules,
        mailto=mailto,
        mode="latest",
    )
    latest_resolved = resolve_arxiv_fallbacks(latest_raw)
    latest_eligible = eligible_candidates_with_exclusions(
        latest_resolved,
        mode="latest",
        excluded_dois=base_dois,
        excluded_titles=base_titles,
        allowed_buckets=allowed_buckets,
    )
    latest = select_family_balanced_candidates(
        latest_eligible,
        limit=latest_limit,
        quotas={"ccf-a-data-conf": 2, "ccf-a-ai-ml-conf": 2, "journal": 3},
        max_per_venue=max_per_venue,
    )
    classic_excluded_dois, classic_excluded_titles = _extend_exclusions_from_candidates(base_dois, base_titles, latest)
    classic_raw = discover_raw_candidates(
        topics=topics,
        from_date=from_date,
        to_date=to_date,
        per_topic=per_topic,
        rules=rules,
        mailto=mailto,
        mode="classic",
    )
    classic_resolved = resolve_arxiv_fallbacks(classic_raw)
    classic_eligible = eligible_candidates_with_exclusions(
        classic_resolved,
        mode="classic",
        excluded_dois=classic_excluded_dois,
        excluded_titles=classic_excluded_titles,
        allowed_buckets=allowed_buckets,
    )
    classic = select_family_balanced_candidates(
        classic_eligible,
        limit=classic_limit,
        quotas={"journal": 1, "ccf-a-ai-ml-conf": 1, "ccf-a-data-conf": 1},
        max_per_venue=max_per_venue,
    )
    return latest + classic


def write_refs_raw(output_dir: Path, project_name: str, candidates: list[dict[str, Any]]) -> Path:
    project_dir = output_dir / project_name
    project_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "parent_doi": "",
        "parent_title": f"Custom batch - {project_name}",
        "extracted_at": datetime.now().isoformat(timespec="seconds"),
        "total": len(candidates),
        "with_doi": len([c for c in candidates if c.get("doi")]),
        "without_doi": 0,
        "references": [
            {
                "id": index,
                "doi": normalize_doi(candidate.get("doi")),
                "key": "",
                "unstructured": candidate.get("title", ""),
                "author": candidate.get("authors", ""),
                "year": str(candidate.get("year") or ""),
                "journal": candidate.get("venue", ""),
                "volume": "",
                "first_page": "",
                "official_url": candidate.get("official_url", ""),
                "source_query": candidate.get("source_query", ""),
                "source_family": candidate.get("source_family", ""),
                "selection_mode": candidate.get("selection_mode", ""),
                "cited_by_count": int(candidate.get("cited_by_count") or 0),
                "domain_relevance_score": int(candidate.get("domain_relevance_score") or 0),
                "official_version_checked": bool(candidate.get("official_version_checked")),
                "arxiv_fallback": bool(candidate.get("arxiv_fallback")),
                "arxiv_replaced": bool(candidate.get("arxiv_replaced")),
                "arxiv_original_doi": candidate.get("arxiv_original_doi", ""),
            }
            for index, candidate in enumerate(candidates, start=1)
        ],
    }
    raw_path = project_dir / "refs_raw.json"
    raw_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (project_dir / "candidates.json").write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")
    return raw_path


KNOWN_SUMMARIES_ZH: dict[str, dict[str, str]] = {}

def _markdown_link(path: Path) -> str:
    resolved = path.resolve()
    return f"[本地 PDF](<{resolved.as_posix()}>)（路径：{resolved}）"


def _safe_filename(text: str, max_len: int = 96) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", text).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return (cleaned[:max_len].rstrip() or "paper")


def _paper_key(candidate: dict[str, Any]) -> tuple[str, str]:
    return normalize_doi(candidate.get("doi")), normalize_title(candidate.get("title"))


def read_download_report(project_dir: Path) -> list[dict[str, str]]:
    report_path = project_dir / "download_report.csv"
    if not report_path.exists():
        return []
    with report_path.open("r", encoding="utf-8", newline="") as f:
        return [dict(row) for row in csv.DictReader(f)]


def _download_row_for(candidate: dict[str, Any], rows: list[dict[str, str]]) -> dict[str, str]:
    doi, title = _paper_key(candidate)
    for row in rows:
        row_doi = normalize_doi(row.get("doi") or row.get("DOI"))
        row_title = normalize_title(row.get("title") or row.get("label"))
        if doi and row_doi == doi:
            return row
        if title and row_title == title:
            return row
    return {}


def _status_text(row: dict[str, str]) -> str:
    return (row.get("status") or row.get("pdf_status") or "").strip()


def _row_reason(row: dict[str, str]) -> str:
    return (row.get("reason") or row.get("pdf_history") or row.get("session_last_error") or "").strip()


def pdf_path_for_candidate(project_dir: Path, candidate: dict[str, Any], rows: list[dict[str, str]] | None = None) -> Path | None:
    rows = rows if rows is not None else read_download_report(project_dir)
    row = _download_row_for(candidate, rows)
    explicit = row.get("pdf_path") if row else ""
    if explicit:
        path = Path(explicit)
        if path.exists():
            return path
    label = row.get("label") if row else ""
    row_id = row.get("id") if row else ""
    candidates = []
    if row_id and label:
        candidates.append(project_dir / f"{int(row_id):02d}_{label}.pdf" if row_id.isdigit() else project_dir / f"{row_id}_{label}.pdf")
    if label:
        candidates.append(project_dir / f"{label}.pdf")
    for path in candidates:
        if path.exists():
            return path
    doi, title = _paper_key(candidate)
    for path in list((project_dir / "pdfs").glob("*.pdf")) if (project_dir / "pdfs").exists() else []:
        normalized_name = normalize_title(path.stem)
        if title and title[:40] in normalized_name:
            return path
        if doi and doi.split("/")[-1].replace(".", " ") in normalized_name:
            return path
    return None


def build_run_status(
    candidates: list[dict[str, Any]],
    latest_limit: int = DAILY_LATEST_LIMIT,
    classic_limit: int = DAILY_CLASSIC_LIMIT,
) -> dict[str, Any]:
    latest = [c for c in candidates if c.get("selection_mode") == "latest"]
    classic = [c for c in candidates if c.get("selection_mode") == "classic"]
    latest_shortfall = ""
    classic_shortfall = ""
    if len(latest) < latest_limit:
        latest_shortfall = "最新论文配额未满：在去重、已接收/已发表官方版本和领域相关性过滤后，没有足够新的非重复候选。"
    if len(classic) < classic_limit:
        classic_shortfall = "经典论文配额未满：去重、已接收/已发表官方版本和领域相关性过滤后候选不足。"
    return {
        "requested_latest": latest_limit,
        "requested_classic": classic_limit,
        "selected_latest": len(latest),
        "selected_classic": len(classic),
        "latest_shortfall": latest_shortfall,
        "classic_shortfall": classic_shortfall,
    }


def _selection_mode_zh(mode: str) -> str:
    return {"latest": "最新论文", "classic": "经典/高影响论文", "balanced": "混合候选"}.get(mode or "", mode or "未标注")


def paper_summary_zh(candidate: dict[str, Any]) -> dict[str, str]:
    summary_key = normalize_doi(candidate.get("doi")) or str(candidate.get("summary_key") or "")
    if summary_key in KNOWN_SUMMARIES_ZH:
        return KNOWN_SUMMARIES_ZH[summary_key]
    title = str(candidate.get("title") or "该论文")
    concepts = "、".join(str(x) for x in candidate.get("concepts", [])[:5]) if isinstance(candidate.get("concepts"), list) else ""
    keywords = concepts or str(candidate.get("source_query") or "相关主题")
    method = "图神经网络" if re.search(r"graph|gnn", title, re.I) else "深度学习/时序建模方法"
    if re.search(r"large language model|llm|language model", title, re.I):
        method = "大语言模型"
    elif re.search(r"transformer", title, re.I):
        method = "Transformer 类模型"
    elif re.search(r"forecast", title, re.I):
        method = "预测模型"
    return {
        "one_line": f"围绕“{title}”讨论 {keywords} 场景下的建模问题，适合作为本轮主题的候选文献继续精读。",
        "motivation": "论文关注用户配置的研究范围、时间序列建模、图结构学习或基础模型相关问题，切入点与当前文献雷达主题一致。",
        "method": f"从题名和元数据看，核心方法侧重 {method}，需要结合 PDF 正文进一步确认模型结构、损失函数和训练细节。",
        "experiments": "当前自动摘要基于元数据与可下载 PDF 信号；实验数据集、指标和对比方法应在人工精读时重点补全。",
        "innovation": "候选创新主要体现在把新模型结构或新信息源引入时序任务，并尝试改善预测、异常检测或表示学习效果。",
        "limitations": "自动摘要仍需人工复核正文，特别是数据设定、因果解释、稳健性和与目标应用场景的直接关联。",
    }


def expanded_paper_summary_zh(candidate: dict[str, Any]) -> dict[str, str]:
    base = dict(paper_summary_zh(candidate))
    title = str(candidate.get("title") or "该论文")
    venue = str(candidate.get("venue") or "目标 venue")
    bucket = _bucket_key(candidate)
    bucket_text = _bucket_label(bucket)
    base.setdefault("one_line", f"{title} 是一篇与当前研究主题相关的 {bucket_text} 候选文献。")
    base.setdefault("motivation", "论文问题与用户配置的研究范围、时序建模、图学习、异常检测或基础模型方向相关。")
    base.setdefault("method", "方法细节需要结合正文进一步复核；自动摘要优先根据题名、venue、元数据和已知笔记提炼。")
    base.setdefault("experiments", "实验设置需要人工精读 PDF 后补强；当前报告优先记录可确定的任务、数据和对比维度。")
    base.setdefault("innovation", "创新点主要体现在任务设定、结构归纳偏置、数据源使用或训练范式对时序任务的增强。")
    base.setdefault("limitations", "局限性需要关注数据非平稳、跨域泛化、部署约束、分布突变稳健性和解释性。")
    base.setdefault(
        "findings",
        "主要结论需要结合实验表格复核；从自动筛选角度看，论文的任务和 venue 与当前研究方向有较高重合度。",
    )
    base.setdefault(
        "inspiration",
        f"可借鉴其在 {venue} 场景下的问题定义、数据组织或评估方式，用于改进用户目标任务的预测、监控或结构建模。",
    )
    base.setdefault(
        "future_work",
        "后续可延伸到跨域迁移、事件/文本外生变量融合、长短周期统一建模、部署约束评估和不确定性校准。",
    )
    base.setdefault(
        "relation",
        "与当前课题的关系在于：它提供了可复用的建模假设、评估基线或目标场景外生信息建模思路。",
    )
    base.setdefault("method_detail", base["method"])
    return base


def _bucket_label(bucket: str) -> str:
    return {
        "ccf-a": "CCF-A",
        "cas-top-q1-q2": "CAS Top/Q1-Q2",
        "arxiv": "arXiv discovery-only",
    }.get(canonical_bucket(bucket), bucket or "未分桶")


def _candidate_tags(candidate: dict[str, Any]) -> list[str]:
    tags: list[str] = []
    bucket = _bucket_key(candidate)
    if bucket:
        tags.append(_bucket_label(bucket))
    if candidate.get("selection_mode"):
        tags.append(_selection_mode_zh(str(candidate.get("selection_mode") or "")))
    if candidate.get("arxiv_fallback"):
        tags.append("arXiv discovery-only")
    if candidate.get("arxiv_replaced"):
        tags.append("已替换为正式版本")
    return list(dict.fromkeys(tags))


def _why_selected(candidate: dict[str, Any]) -> str:
    bucket = _bucket_label(_bucket_key(candidate))
    score = candidate.get("domain_relevance_score", 0)
    mode = _selection_mode_zh(str(candidate.get("selection_mode") or ""))
    venue = candidate.get("venue") or "目标来源"
    return f"{bucket}；{mode}；来源 {venue}；领域相关性 {score}"


def _table_cell(value: Any) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ").strip()


def paper_markdown_lines(
    candidate: dict[str, Any],
    index: int,
    project_dir: Path,
    rows: list[dict[str, str]],
) -> list[str]:
    summary = expanded_paper_summary_zh(candidate)
    row = _download_row_for(candidate, rows)
    pdf_path = pdf_path_for_candidate(project_dir, candidate, rows)
    status = _status_text(row) or ("downloaded" if pdf_path else "not_downloaded")
    pdf_line = _markdown_link(pdf_path) if pdf_path else f"未下载；原因：{_row_reason(row) or '候选元数据没有 PDF URL，且发布方下载器未成功获取。'}"
    tags = "、".join(f"**{tag}**" for tag in _candidate_tags(candidate)) or "未标注"
    return [
        f"## Paper {index} | **{candidate.get('title', '')}**",
        "",
        f"**标签**：{tags}",
        "",
        "### 元数据",
        "",
        f"- 年份：{candidate.get('year') or ''}",
        f"- 作者：{candidate.get('authors') or ''}",
        f"- 发表：{candidate.get('venue') or ''}",
        f"- Venue Bucket：{_bucket_label(_bucket_key(candidate))}",
        f"- DOI：{candidate.get('doi') or ''}",
        f"- 官方链接：{candidate.get('official_url') or ''}",
        f"- PDF 链接：{pdf_line}",
        f"- 选择类型：{_selection_mode_zh(str(candidate.get('selection_mode') or ''))}",
        f"- 入选原因：{_why_selected(candidate)}",
        f"- 引用数：{candidate.get('cited_by_count', 0)}",
        f"- 领域相关性分数：{candidate.get('domain_relevance_score', 0)}",
        f"- 下载状态：{status}",
        "",
        "### 中文摘要",
        "",
        summary["one_line"],
        "",
        "### 核心创新",
        "",
        summary["innovation"],
        "",
        "### 方法细节",
        "",
        summary["method_detail"],
        "",
        "### 实验设置",
        "",
        summary["experiments"],
        "",
        "### 主要结论",
        "",
        summary["findings"],
        "",
        "### 局限性",
        "",
        summary["limitations"],
        "",
        "### 对我未来工作的启发",
        "",
        summary["inspiration"],
        "",
        "### 可延伸 Future Work",
        "",
        summary["future_work"],
        "",
        "### 和我课题的关系",
        "",
        summary["relation"],
        "",
    ]


def write_report(
    project_dir: Path,
    candidates: list[dict[str, Any]],
    run_status: dict[str, Any] | None = None,
) -> Path:
    today = date.today().isoformat()
    run_status = run_status or build_run_status(candidates)
    rows = read_download_report(project_dir)
    downloaded = []
    missing = []
    for candidate in candidates:
        row = _download_row_for(candidate, rows)
        pdf_path = pdf_path_for_candidate(project_dir, candidate, rows)
        status = _status_text(row)
        if pdf_path or "downloaded" in status or "already_exists" in status:
            downloaded.append((candidate, pdf_path))
        else:
            missing.append((candidate, _row_reason(row) or status or "未找到 PDF 下载结果"))
    lines = [
        f"# 文献雷达汇报 - {today}",
        "",
        "## 本次概览",
        "",
        f"- 入选论文：{len(candidates)} 篇",
        f"- 配额状态：请求 {run_status['requested_latest']} 篇最新论文 + {run_status['requested_classic']} 篇经典论文；实际入选 {run_status['selected_latest']} 篇最新论文 + {run_status['selected_classic']} 篇经典论文。",
    ]
    for key in ("latest_shortfall", "classic_shortfall"):
        if run_status.get(key):
            lines.append(f"- {run_status[key]}")
    lines.extend(
        [
            f"- PDF 下载：成功 {len(downloaded)} 篇，未成功 {len(missing)} 篇。",
            "",
            "## 总览表",
            "",
            "| # | 论文 | Venue | Bucket | 年份 | PDF | 为什么入选 |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for index, candidate in enumerate(candidates, start=1):
        pdf_path = pdf_path_for_candidate(project_dir, candidate, rows)
        pdf_cell = f"**{_markdown_link(pdf_path)}**" if pdf_path else "未下载"
        lines.append(
            "| "
            + " | ".join(
                [
                    str(index),
                    _table_cell(f"**{candidate.get('title') or ''}**"),
                    _table_cell(f"**{candidate.get('venue') or ''}**"),
                    _table_cell(f"**{_bucket_label(_bucket_key(candidate))}**"),
                    _table_cell(candidate.get("year")),
                    _table_cell(pdf_cell),
                    _table_cell(_why_selected(candidate)),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## PDF 链接",
            "",
        ]
    )
    for candidate, pdf_path in downloaded:
        lines.append(f"- {candidate.get('title', '')}：{_markdown_link(pdf_path) if pdf_path else '已下载，详见 download_report.csv'}")
    for candidate, reason in missing:
        lines.append(f"- {candidate.get('title', '')}：未下载；原因：{reason}")
    lines.extend(["", "## 逐篇总结", ""])
    for index, candidate in enumerate(candidates, start=1):
        lines.extend(["---", ""])
        lines.extend(paper_markdown_lines(candidate, index, project_dir, rows))
    report_path = project_dir / "digest.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def write_digest(project_dir: Path, candidates: list[dict[str, Any]]) -> Path:
    return write_report(project_dir, candidates, build_run_status(candidates))


def write_obsidian_card(
    cards_dir: Path,
    candidate: dict[str, Any],
    index: int,
    project_dir: Path,
    rows: list[dict[str, str]],
) -> Path:
    year = str(candidate.get("year") or date.today().year)
    title = _safe_filename(str(candidate.get("title") or f"paper-{index}"))
    card_path = cards_dir / f"{year} {title}.md"
    lines = [f"# {candidate.get('title', '')}", ""]
    lines.extend(paper_markdown_lines(candidate, index, project_dir, rows)[2:])
    card_path.write_text("\n".join(lines), encoding="utf-8")
    return card_path


def obsidian_daily_root(obsidian_root: Path) -> Path:
    return obsidian_root if obsidian_root.name == "每日自动爬取" else obsidian_root / "每日自动爬取"


def write_obsidian_copy(
    obsidian_root: Path,
    digest_path: Path,
    project_dir: Path,
    candidates: list[dict[str, Any]] | str | None = None,
    date_name: str | None = None,
) -> Path:
    if isinstance(candidates, str) and date_name is None:
        date_name = candidates
        candidates = None
    date_folder = date_name or date.today().isoformat()
    target_dir = obsidian_daily_root(obsidian_root) / date_folder
    target_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(digest_path, target_dir / "文献雷达汇报.md")
    report_copy = target_dir / "文献雷达汇报.md"
    report_text = report_copy.read_text(encoding="utf-8")
    report_text = report_text.replace(project_dir.as_posix(), target_dir.as_posix())
    report_text = report_text.replace(str(project_dir), str(target_dir))
    report_copy.write_text(report_text, encoding="utf-8")
    run_data_dir = target_dir / "_运行数据"
    run_data_dir.mkdir(exist_ok=True)
    shutil.copy2(report_copy, run_data_dir / "digest.md")
    for filename in ("candidates.json", "refs_raw.json", "refs_validated.json", "download_report.csv"):
        source = project_dir / filename
        if source.exists():
            shutil.copy2(source, run_data_dir / filename)
    source_pdfs = project_dir / "pdfs"
    if source_pdfs.exists():
        target_pdfs = target_dir / "pdfs"
        target_pdfs.mkdir(exist_ok=True)
        for old_pdf in target_pdfs.glob("*.pdf"):
            old_pdf.unlink()
        for pdf in source_pdfs.glob("*.pdf"):
            shutil.copy2(pdf, target_pdfs / pdf.name)
    if candidates:
        cards_dir = target_dir / "论文卡片"
        cards_dir.mkdir(exist_ok=True)
        for old_card in cards_dir.glob("*.md"):
            old_card.unlink()
        rows = read_download_report(project_dir)
        for index, candidate in enumerate(candidates, start=1):
            write_obsidian_card(cards_dir, candidate, index, project_dir, rows)
        for card in cards_dir.glob("*.md"):
            card_text = card.read_text(encoding="utf-8")
            card_text = card_text.replace(project_dir.as_posix(), target_dir.as_posix())
            card_text = card_text.replace(str(project_dir), str(target_dir))
            card.write_text(card_text, encoding="utf-8")
    return target_dir


def _section_after(text: str, heading: str, max_chars: int = 900) -> str:
    pattern = re.compile(rf"\b{re.escape(heading)}\b\s*(.*?)(?:\n\s*(?:introduction|background|method|methodology|experiments|results|discussion|conclusion|references)\b|$)", re.I | re.S)
    match = pattern.search(text)
    if not match:
        return ""
    return re.sub(r"\s+", " ", match.group(1)).strip()[:max_chars]


def _first_relevant_sentence(text: str, keywords: tuple[str, ...], max_chars: int = 500) -> str:
    normalized = re.sub(r"\s+", " ", text)
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    for sentence in sentences:
        lower = sentence.lower()
        if any(keyword in lower for keyword in keywords):
            return sentence.strip()[:max_chars]
    return (sentences[0].strip() if sentences else "")[:max_chars]


def heuristic_summary(text: str) -> dict[str, str]:
    """Summarize paper text using local section heuristics."""
    abstract = _section_after(text, "abstract")
    conclusion = _section_after(text, "conclusion")
    method = _first_relevant_sentence(
        text,
        ("propose", "model", "framework", "graph", "transformer", "large language model", "state space", "benchmark"),
    )
    findings_source = conclusion or text
    findings = _first_relevant_sentence(
        findings_source,
        ("improve", "outperform", "show", "achieve", "experiments", "results", "accuracy", "robustness"),
    )
    limitations = _first_relevant_sentence(
        conclusion or text,
        ("limitation", "future work", "future", "only", "however"),
    )
    return {
        "abstract": abstract or _first_relevant_sentence(text, ("we ", "this paper", "propose")),
        "method": method,
        "findings": findings,
        "limitations": limitations,
    }


def extract_pdf_text(pdf_path: Path, max_pages: int = 8) -> str:
    try:
        import fitz  # type: ignore[import-not-found]
    except Exception:
        return ""
    try:
        with fitz.open(str(pdf_path)) as doc:
            chunks = [doc.load_page(i).get_text("text") for i in range(min(max_pages, doc.page_count))]
        return "\n".join(chunks)
    except Exception:
        return ""


def append_pdf_summaries(project_dir: Path, digest_path: Path) -> None:
    validated_path = project_dir / "refs_validated.json"
    if not validated_path.exists():
        return
    validated = json.loads(validated_path.read_text(encoding="utf-8"))
    lines = ["", "# PDF-Based Summaries", ""]
    rows = read_download_report(project_dir)
    for ref in validated.get("references", []):
        if ref.get("status") != "verified":
            continue
        label = ref.get("label") or ""
        candidate = {"doi": ref.get("doi", ""), "title": ref.get("title", "")}
        pdf_path = pdf_path_for_candidate(project_dir, candidate, rows) or (project_dir / f"{label}.pdf")
        if not pdf_path.exists():
            continue
        summary = heuristic_summary(extract_pdf_text(pdf_path))
        lines.extend(
            [
                f"## {ref.get('title') or label}",
                "",
                f"- PDF: {pdf_path.name}",
                f"- Abstract: {summary['abstract']}",
                f"- Method: {summary['method']}",
                f"- Findings: {summary['findings']}",
                f"- Limitations/future work: {summary['limitations']}",
                "",
            ]
        )
    if len(lines) > 3:
        with digest_path.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines))


def run_command(args: list[str], cwd: Path) -> None:
    completed = subprocess.run(args, cwd=str(cwd), text=True)
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


def validate_project(skill_dir: Path, project_dir: Path) -> None:
    scripts_dir = skill_dir / "scripts"
    run_command([sys.executable, str(scripts_dir / "validate_refs.py"), str(project_dir)], cwd=project_dir.parent)


def extract_ojs_pdf_url_from_html(html_text: str, base_url: str) -> str:
    patterns = (
        r'<meta[^>]+name=["\']citation_pdf_url["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']citation_pdf_url["\']',
        r'href=["\']([^"\']*/article/download/\d+/\d+[^"\']*)["\']',
        r'href=["\']([^"\']*/article/download/\d+[^"\']*)["\']',
    )
    for pattern in patterns:
        match = re.search(pattern, html_text, flags=re.I)
        if match:
            return urllib.parse.urljoin(base_url, match.group(1).replace("&amp;", "&"))
    return ""


def maybe_decompress_response(data: bytes, content_type: str = "", content_encoding: str = "") -> bytes:
    del content_type
    if "gzip" in (content_encoding or "").lower() or data[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(data)
        except Exception:
            return data
    return data


def discover_ojs_pdf_url(candidate: dict[str, Any]) -> str:
    doi = normalize_doi(candidate.get("doi"))
    if not doi.startswith("10.1609/"):
        return ""
    article_url_value = str(candidate.get("official_url") or f"https://doi.org/{doi}")
    req = urllib.request.Request(article_url_value, headers={"User-Agent": "literature-radar/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            final_url = resp.geturl()
            content_type = resp.headers.get("Content-Type", "")
            content_encoding = resp.headers.get("Content-Encoding", "")
            data = maybe_decompress_response(resp.read(), content_type, content_encoding)
    except Exception:
        return ""
    if "application/pdf" in content_type.lower() or data[:64].lstrip().startswith(b"%PDF-"):
        return final_url
    try:
        html_text = data.decode("utf-8", errors="ignore")
    except Exception:
        return ""
    return extract_ojs_pdf_url_from_html(html_text, final_url)


def _candidate_pdf_url(candidate: dict[str, Any]) -> str:
    explicit = str(candidate.get("pdf_url") or "").strip()
    if explicit:
        return explicit
    return discover_ojs_pdf_url(candidate)


def _download_pdf_url(url: str, dest: Path) -> tuple[bool, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "literature-radar/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
            content_type = resp.headers.get("Content-Type", "")
    except Exception as exc:
        return False, str(exc)
    if not data[:1024].lstrip().startswith(b"%PDF-") and "application/pdf" not in content_type.lower():
        return False, f"URL did not return a PDF (Content-Type: {content_type or 'unknown'})"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return True, f"official PDF URL downloaded ({len(data)} bytes)"


def download_open_access_pdfs(project_dir: Path, candidates: list[dict[str, Any]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    pdf_dir = project_dir / "pdfs"
    existing_rows = read_download_report(project_dir)
    for candidate in candidates:
        existing_pdf = pdf_path_for_candidate(project_dir, candidate, existing_rows)
        if existing_pdf:
            rows.append(
                {
                    "title": str(candidate.get("title") or ""),
                    "doi": normalize_doi(candidate.get("doi")),
                    "status": "already_exists",
                    "pdf_path": str(existing_pdf),
                    "reason": "PDF already exists",
                }
            )
            continue
        pdf_url = _candidate_pdf_url(candidate)
        if not pdf_url:
            rows.append(
                {
                    "title": str(candidate.get("title") or ""),
                    "doi": normalize_doi(candidate.get("doi")),
                    "status": "not_downloaded",
                    "pdf_path": "",
                    "reason": "No open PDF URL found in candidate metadata or OJS article page.",
                }
            )
            continue
        year = str(candidate.get("year") or date.today().year)
        first_author = re.sub(r"\W+", "", str(candidate.get("authors") or "Paper").split(",")[0]) or "Paper"
        title_slug = re.sub(r"[^A-Za-z0-9]+", "_", str(candidate.get("title") or "paper")).strip("_")[:60] or "paper"
        pdf_path = pdf_dir / f"{first_author}{year}_{title_slug}.pdf"
        ok, reason = _download_pdf_url(pdf_url, pdf_path)
        rows.append(
            {
                "title": str(candidate.get("title") or ""),
                "doi": normalize_doi(candidate.get("doi")),
                "status": "downloaded" if ok else "not_downloaded",
                "pdf_path": str(pdf_path) if ok else "",
                "reason": reason,
            }
        )
    report_path = project_dir / "download_report.csv"
    with report_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["title", "doi", "status", "pdf_path", "reason"])
        writer.writeheader()
        writer.writerows(rows)
    return rows


def validate_and_download(
    skill_dir: Path,
    project_dir: Path,
    candidates: list[dict[str, Any]],
    download: bool,
    auto: bool,
) -> None:
    validate_project(skill_dir, project_dir)
    if download:
        scripts_dir = skill_dir / "scripts"
        rows = download_open_access_pdfs(project_dir, candidates)
        if rows and all(row.get("status") in {"downloaded", "already_exists"} for row in rows):
            return
        # Fall back to the headed publisher downloader only for papers that could
        # not be retrieved through official open PDF URLs.
        existing_report = project_dir / "download_report.csv"
        args = [sys.executable, str(scripts_dir / "download_refs.py"), str(project_dir)]
        if auto:
            args.append("--auto")
        run_command(args, cwd=project_dir.parent)
        if existing_report.exists():
            direct_rows = rows
            edge_rows = read_download_report(project_dir)
            merged = edge_rows + [
                row
                for row in direct_rows
                if row.get("status") in {"downloaded", "already_exists"}
                and not any(normalize_doi(edge.get("doi")) == normalize_doi(row.get("doi")) for edge in edge_rows)
            ]
            if merged:
                fieldnames: list[str] = []
                for row in merged:
                    for key in row:
                        if key not in fieldnames:
                            fieldnames.append(key)
                with existing_report.open("w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(merged)

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_email_manifest(project_dir: Path, body_path: Path, attachments: Iterable[Path]) -> Path:
    manifest = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "body_file": str(body_path.resolve()),
        "body_sha256": sha256_file(body_path),
        "body_mtime": datetime.fromtimestamp(body_path.stat().st_mtime).isoformat(timespec="seconds"),
        "attachments": [
            {
                "path": str(path.resolve()),
                "sha256": sha256_file(path),
                "mtime": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
            }
            for path in attachments
            if path.exists()
        ],
    }
    out = project_dir / "email_manifest.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def collect_email_attachments(project_dir: Path, body_path: Path) -> list[Path]:
    attachments: list[Path] = [body_path]
    for filename in ("candidates.json",):
        path = project_dir / filename
        if path.exists():
            attachments.append(path)
    pdf_dir = project_dir / "pdfs"
    if pdf_dir.exists():
        attachments.extend(sorted(pdf_dir.glob("*.pdf")))
    return attachments


def send_digest_email(digest_path: Path, to_addr: str, attachments: Iterable[Path] | None = None) -> None:
    host = os.environ.get("LITRADAR_SMTP_HOST", "")
    port = int(os.environ.get("LITRADAR_SMTP_PORT", "587"))
    username = os.environ.get("LITRADAR_SMTP_USER", "")
    password = os.environ.get("LITRADAR_SMTP_PASSWORD", "")
    from_addr = os.environ.get("LITRADAR_SMTP_FROM", username)
    if not host or not to_addr or not from_addr:
        raise RuntimeError("Email requires LITRADAR_SMTP_HOST, LITRADAR_SMTP_FROM or LITRADAR_SMTP_USER, and --email-to")

    msg = EmailMessage()
    msg["Subject"] = f"文献雷达汇报 - {date.today().isoformat()}"
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg.set_content(digest_path.read_text(encoding="utf-8"))
    for path in attachments or []:
        if not path.exists():
            continue
        msg.add_attachment(
            path.read_bytes(),
            maintype="application",
            subtype="octet-stream",
            filename=path.name,
        )

    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.starttls()
        if username:
            smtp.login(username, password)
        smtp.send_message(msg)


def load_config(path: Path | None) -> dict[str, Any]:
    if not path:
        return {}
    if tomllib is None:
        raise RuntimeError("TOML config requires Python 3.11+")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Discover recent published papers and build a ref-downloader project.")
    parser.add_argument("--topic", action="append", dest="topics", help="Search topic. Repeat for multiple topics.")
    parser.add_argument("--days", type=int, help="Lookback window in days.")
    parser.add_argument("--limit", type=int, help="Maximum selected papers for latest/classic/balanced modes.")
    parser.add_argument("--per-topic", type=int, help="OpenAlex results per topic before filtering.")
    parser.add_argument("--mode", choices=["latest", "classic", "balanced", "daily"], help="latest = recent accepted/published papers, classic = highly cited accepted/published papers, balanced = query both, daily = 7 latest + 3 classics.")
    parser.add_argument("--latest-limit", type=int, help="Daily mode latest-paper quota.")
    parser.add_argument("--classic-limit", type=int, help="Daily mode classic-paper quota.")
    parser.add_argument("--output-dir", type=Path, default=Path.cwd() / "literature-radar-output")
    parser.add_argument("--project-name", default=f"daily_{date.today().strftime('%Y%m%d')}")
    parser.add_argument("--config", type=Path, help="Optional TOML config with [search] and [venue_rules].")
    parser.add_argument("--venue-rules", type=Path, help="Optional TOML file with [venue_rules].")
    parser.add_argument("--venue-targets", type=Path, default=DEFAULT_VENUE_TARGETS_PATH, help="Canonical CCF-A/CAS/arXiv venue target TOML.")
    parser.add_argument("--no-venue-targets", action="store_true", help="Disable canonical venue targets and fall back to legacy venue rules.")
    parser.add_argument("--exclude-file", type=Path, help="JSON/Markdown/plain-text file containing DOI/title exclusions.")
    parser.add_argument("--allowed-buckets", default="", help="Comma-separated venue buckets in priority order, e.g. ccf-a,cas-top-q1-q2,arxiv.")
    parser.add_argument("--max-targeted-topics", type=int, default=80, help="Maximum per-venue target queries generated from venue_targets.toml.")
    parser.add_argument("--max-per-venue", type=int, default=2, help="Daily diversity cap for papers from the same venue when alternatives exist.")
    parser.add_argument("--auto-exclude-existing", action="store_true", help="Read output-dir and Obsidian files to avoid previously seen DOI/title records. Always enabled for daily mode.")
    parser.add_argument("--mailto", default=os.environ.get("REF_DOWNLOADER_MAILTO", ""))
    parser.add_argument("--download", action="store_true", help="Run publisher PDF download after validation.")
    parser.add_argument("--auto", action="store_true", help="Pass --auto to download_refs.py.")
    parser.add_argument("--summarize-pdfs", action="store_true", help="Append local PDF-based summaries for already-downloaded PDFs.")
    parser.add_argument("--obsidian-root", type=Path, help="Copy digest and metadata into this Obsidian root/date folder.")
    parser.add_argument("--obsidian-date", default="", help="Date folder name under --obsidian-root. Defaults to today.")
    parser.add_argument("--email-to", default="", help="Send digest to this address using LITRADAR_SMTP_* env vars.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cfg = load_config(args.config)
    search_cfg = cfg.get("search", {}) if isinstance(cfg.get("search", {}), dict) else {}
    venue_targets_cfg = cfg.get("venue_targets", {}) if isinstance(cfg.get("venue_targets", {}), dict) else {}
    topics = args.topics or search_cfg.get("topics") or DEFAULT_TOPICS
    topics = [str(topic) for topic in topics]
    mode = args.mode or search_cfg.get("mode") or "latest"
    days = args.days if args.days is not None else int(search_cfg.get("days", 14))
    limit = args.limit if args.limit is not None else int(search_cfg.get("limit", 10))
    per_topic = args.per_topic if args.per_topic is not None else int(search_cfg.get("per_topic", 25))
    latest_limit = args.latest_limit if args.latest_limit is not None else int(search_cfg.get("latest_limit", DAILY_LATEST_LIMIT))
    classic_limit = args.classic_limit if args.classic_limit is not None else int(search_cfg.get("classic_limit", DAILY_CLASSIC_LIMIT))
    max_targeted_topics = args.max_targeted_topics if args.max_targeted_topics != 80 else int(search_cfg.get("max_targeted_topics", args.max_targeted_topics))
    max_per_venue = args.max_per_venue if args.max_per_venue != 2 else int(search_cfg.get("max_per_venue", args.max_per_venue))
    venue_targets: dict[str, Any] | None = None
    if args.no_venue_targets:
        rules = load_venue_rules(args.venue_rules or args.config)
    else:
        venue_targets_path = args.venue_targets
        if args.venue_targets == DEFAULT_VENUE_TARGETS_PATH and venue_targets_cfg.get("path"):
            configured = Path(str(venue_targets_cfg["path"]))
            venue_targets_path = configured if configured.is_absolute() else SKILL_DIR / configured
        venue_targets = load_venue_targets(venue_targets_path)
        rules = venue_rules_from_targets(venue_targets)
        topics = build_targeted_topics(topics, venue_targets, max_topics=max_targeted_topics)
    configured_buckets = search_cfg.get("allowed_buckets", [])
    if args.allowed_buckets:
        bucket_values: Iterable[str] = [args.allowed_buckets]
    elif isinstance(configured_buckets, list):
        bucket_values = [str(bucket) for bucket in configured_buckets]
    else:
        bucket_values = [str(configured_buckets)]
    allowed_buckets = _normalize_allowed_buckets(bucket_values)
    if not allowed_buckets and venue_targets:
        allowed_buckets = default_allowed_buckets_from_targets(venue_targets)
    excluded_dois, excluded_titles = load_exclusion_file(args.exclude_file)
    if args.auto_exclude_existing or mode == "daily":
        auto_dois, auto_titles = collect_existing_exclusions(
            output_dir=args.output_dir,
            obsidian_root=args.obsidian_root,
        )
        excluded_dois |= auto_dois
        excluded_titles |= auto_titles
    to_day = date.today()
    from_day = to_day - timedelta(days=days)
    if mode == "daily":
        candidates = discover_daily_mix(
            topics=topics,
            from_date=from_day,
            to_date=to_day,
            per_topic=per_topic,
            rules=rules,
            mailto=args.mailto,
            excluded_dois=excluded_dois,
            excluded_titles=excluded_titles,
            latest_limit=latest_limit,
            classic_limit=classic_limit,
            allowed_buckets=allowed_buckets,
            max_per_venue=max_per_venue,
        )
    else:
        candidates = discover_candidates(
            topics=topics,
            from_date=from_day,
            to_date=to_day,
            per_topic=per_topic,
            limit=limit,
            rules=rules,
            mailto=args.mailto,
            mode=mode,
            excluded_dois=excluded_dois,
            excluded_titles=excluded_titles,
            allowed_buckets=allowed_buckets,
            max_per_venue=max_per_venue,
        )
    raw_path = write_refs_raw(args.output_dir, args.project_name, candidates)
    project_dir = raw_path.parent
    if args.download:
        validate_and_download(Path(__file__).resolve().parents[1], project_dir, candidates, download=True, auto=args.auto)

    digest_path = write_report(
        project_dir,
        candidates,
        build_run_status(candidates, latest_limit=latest_limit, classic_limit=classic_limit),
    )
    if args.summarize_pdfs and not args.download:
        append_pdf_summaries(project_dir, digest_path)

    obsidian_dir = ""
    email_body_path = digest_path
    if args.obsidian_root:
        obsidian_target = write_obsidian_copy(args.obsidian_root, digest_path, project_dir, candidates, args.obsidian_date or None)
        obsidian_dir = str(obsidian_target)
        email_body_path = obsidian_target / "文献雷达汇报.md"

    if args.email_to:
        attachments = collect_email_attachments(project_dir, email_body_path)
        write_email_manifest(project_dir, email_body_path, attachments)
        send_digest_email(email_body_path, args.email_to, attachments=attachments)

    print(json.dumps({"project_dir": str(project_dir), "refs_raw": str(raw_path), "digest": str(digest_path), "obsidian_report": str(email_body_path), "obsidian_dir": obsidian_dir, "count": len(candidates), "excluded_doi_count": len(excluded_dois), "excluded_title_count": len(excluded_titles)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())





