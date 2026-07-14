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
import html
import json
import mimetypes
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
    # P0: finance x multi-agent / agentic quantitative intersection.
    "financial time series multi-agent systems",
    "multi-agent financial time series forecasting",
    "LLM agents for financial time series",
    "multi-agent stock market prediction",
    "multi-agent reinforcement learning portfolio trading",
    "agent-based financial market modeling time series",
    "金融时序多智能体",
    "multi-agent financial trading",
    "tool-augmented multimodal financial agents",
    "memory reflection trading agents",
    # P1: finance / FinLLM / alpha / portfolio / risk / execution.
    "financial large language models FinLLMs",
    "LLM alpha mining factor discovery",
    "cross-sectional quantitative trading multi-agent",
    "risk-aware portfolio management CVaR LLM agents",
    "regime-aware factor selection",
    "factor-to-execution closed-loop trading",
    "live trading evaluation LLM agents",
    # P2: transferable general multi-agent methods.
    "LLM multi-agent collaboration memory reflection tool use",
    "multi-agent planning communication coordination",
    "multi-agent reinforcement learning credit assignment",
    "LLM multi-agent evaluation benchmark",
    # P3: supporting financial/general time-series work.
    "financial time series forecasting graph neural network",
    "financial time series large language model",
    "stock movement prediction graph model",
    "time series foundation model forecasting graph learning",
]

DAILY_LATEST_LIMIT = 11
DAILY_CLASSIC_LIMIT = 4

# Always try to surface the user's explicitly preferred CCF-A conference
# venues in the daily 15-paper report. NIPS is retained as an alias for
# NeurIPS so older proceedings and user prompts both match.
DAILY_CORE_VENUE_GROUPS: dict[str, tuple[str, ...]] = {
    "NeurIPS/NIPS": ("neurips", "nips", "neural information processing systems"),
    "WWW/The Web Conference": ("the web conference", "acm web conference", "world wide web", "www"),
    "ICML": ("icml", "international conference on machine learning", "proceedings of machine learning research"),
    "ICLR": ("iclr", "international conference on learning representations", "openreview"),
}

# Weekday focus is additive: it reorders/augments searches and selection, but
# never relaxes accepted-only or official-version checks. Python weekday:
# Monday=0 ... Sunday=6.
WEEKDAY_VENUE_FOCUS: dict[int, tuple[str, ...]] = {
    0: ("TKDE", "TNNLS", "ICML"),
    1: ("KDD", "WWW/The Web Conference", "SIGIR"),
    2: ("NeurIPS/NIPS", "ICLR", "AAAI"),
    3: ("TKDE", "TNNLS", "TPAMI"),
    4: ("ICML", "ICLR", "NeurIPS/NIPS"),
    5: ("WWW/The Web Conference", "KDD", "ICDE"),
    6: ("NeurIPS/NIPS", "WWW/The Web Conference", "ICML", "ICLR", "TKDE", "TNNLS"),
}

VENUE_GROUP_PATTERNS: dict[str, tuple[str, ...]] = {
    **DAILY_CORE_VENUE_GROUPS,
    "TKDE": ("tkde", "ieee transactions on knowledge and data engineering"),
    "TNNLS": ("tnnls", "ieee transactions on neural networks and learning systems"),
    "TPAMI": ("tpami", "ieee transactions on pattern analysis and machine intelligence"),
    "KDD": ("kdd", "sigkdd", "knowledge discovery and data mining"),
    "SIGIR": ("sigir", "information retrieval"),
    "AAAI": ("aaai", "association for the advancement of artificial intelligence"),
    "ICDE": ("icde", "international conference on data engineering"),
}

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
        "quantitative finance",
        "finance research letters",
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
        "quantitative finance",
        "journal of financial econometrics",
        "journal of banking & finance",
        "journal of banking and finance",
        "finance research letters",
    ],
}

DOMAIN_RELEVANCE_THRESHOLD = 4

DOMAIN_RELEVANCE_PATTERNS: tuple[tuple[str, int], ...] = (
    (r"\bfinancial\s+time\s+series\b", 5),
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
    (r"\bstock\s+(?:movement|price|market|return|prediction)\b", 4),
    (r"\bfinancial\s+(?:forecast(?:ing)?|prediction|market|risk|portfolio)\b", 3),
    (r"\b(?:multi[-\s]?agent|agent[-\s]?based)\b", 3),
    (r"\b(?:llm|large\s+language\s+model)\s+agents?\b", 3),
    (r"\bmulti[-\s]?agent\s+(?:reinforcement\s+learning|trading|portfolio|stock|market|forecast(?:ing)?)\b", 4),
    (r"金融时序多智能体", 6),
    (r"多智能体.*(?:金融|时序|股票|投资组合|交易)", 5),
    (r"\basset\s+pricing\b", 3),
    (r"\bvolatility\b", 2),
    (r"\bportfolio\b", 2),
    (r"\balpha\s+(?:mining|factor|discovery|search)\b", 4),
    (r"\bfactor\s+(?:discovery|mining|selection|ensemble|library)\b", 4),
    (r"\bcross[-\s]?sectional\s+(?:quantitative\s+)?trading\b", 4),
    (r"\brisk[-\s]?(?:aware|constrained)\s+(?:portfolio|execution|trading)\b", 4),
    (r"\b(?:memory|reflection)[-\s]+(?:based\s+)?trading\s+agents?\b", 4),
    (r"\btool[-\s]+augmented\s+(?:multimodal\s+)?(?:financial\s+)?agents?\b", 4),
    (r"\bregime[-\s]+aware\s+factor\s+selection\b", 4),
    (r"\bfactor[-\s]+to[-\s]+execution\b", 4),
    (r"\blive\s+trading\s+evaluation\b", 4),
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

# Research-line priority is intentionally independent from venue prestige.
# Venue/bucket rules decide whether a paper is admissible; this tier decides
# which admissible papers best match the user's current paper direction.
FINANCE_CONTEXT_PATTERN = re.compile(
    r"\b(?:financ(?:e|ial)|finllm|stock|equity|asset|portfolio|trading|market|investment|quantitative|alpha|factor|volatility|cvar)\b|金融|股票|量化|投资组合|交易",
    re.I,
)
MULTI_AGENT_PATTERN = re.compile(
    r"\b(?:multi[-\s]?agent|agentic|llm[-\s]+agents?|trading[-\s]+agents?|manager[-\s]+analyst|collaborative[-\s]+agents?)\b|多智能体|智能体协作",
    re.I,
)
FINANCE_CORE_PATTERN = re.compile(
    r"\b(?:finllm|financial\s+(?:large\s+language\s+model|decision|reasoning|rag)|alpha|factor|cross[-\s]?sectional|stock\s+(?:selection|trading|return)|portfolio|trading|execution|asset\s+pricing|quantitative\s+investment|cvar|drawdown|risk[-\s]?(?:aware|constrained))\b|因子|选股|组合优化|风险控制|量化交易",
    re.I,
)
TIME_SERIES_SUPPORT_PATTERN = re.compile(
    r"\b(?:financial\s+time\s+series|time\s+series|forecast(?:ing)?|temporal|spatio[-\s]?temporal|foundation\s+model|graph\s+neural|dynamic\s+graph)\b|金融时序|时间序列|时空图",
    re.I,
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
    req = urllib.request.Request(url, headers={"User-Agent": "literature-radar/0.2"})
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
        items = sorted(items, key=lambda c: _bucket_rank(c, allowed_buckets))
        return sorted(items, key=research_priority_tier)
    items = sorted(items, key=lambda c: str(c.get("publication_date") or ""), reverse=True)
    items = sorted(items, key=lambda c: _bucket_rank(c, allowed_buckets))
    return sorted(items, key=research_priority_tier)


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
    """Score relevance to the user's finance/time-series/graph/LLM scope."""
    text = _domain_text(candidate)
    return sum(weight for pattern, weight in DOMAIN_RELEVANCE_PATTERNS if re.search(pattern, text))


def research_priority_tier(candidate: dict[str, Any]) -> int:
    """Return P0..P4 tier: finance-agent intersection first, time series last."""
    text = _domain_text(candidate)
    has_finance = bool(FINANCE_CONTEXT_PATTERN.search(text))
    has_agents = bool(MULTI_AGENT_PATTERN.search(text))
    if has_finance and has_agents:
        return 0
    if FINANCE_CORE_PATTERN.search(text):
        return 1
    if has_agents:
        return 2
    if TIME_SERIES_SUPPORT_PATTERN.search(text) or has_finance:
        return 3
    return 4


def research_priority_label(candidate: dict[str, Any]) -> str:
    return {
        0: "P0 金融×多智能体",
        1: "P1 金融/FinLLM/Alpha/组合",
        2: "P2 通用多智能体",
        3: "P3 金融时序/通用时序支撑",
        4: "P4 低优先级外围",
    }[research_priority_tier(candidate)]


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
        normalized_candidate["research_priority_tier"] = research_priority_tier(normalized_candidate)
        normalized_candidate["research_priority_label"] = research_priority_label(normalized_candidate)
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
    req = urllib.request.Request(url, headers={"User-Agent": "literature-radar/0.2"})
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


def daily_latest_family_quotas(latest_limit: int) -> dict[str, int]:
    """Return venue-family quotas for the daily latest block."""
    if latest_limit >= 11:
        return {"ccf-a-data-conf": 3, "ccf-a-ai-ml-conf": 3, "journal": 5}
    if latest_limit >= 7:
        return {"ccf-a-data-conf": 2, "ccf-a-ai-ml-conf": 2, "journal": 3}
    if latest_limit >= 3:
        return {"ccf-a-data-conf": 1, "ccf-a-ai-ml-conf": 1, "journal": 1}
    return {}


def daily_classic_family_quotas(classic_limit: int) -> dict[str, int]:
    """Return venue-family quotas for the daily classic block."""
    if classic_limit >= 3:
        return {"journal": 1, "ccf-a-ai-ml-conf": 1, "ccf-a-data-conf": 1}
    if classic_limit >= 1:
        return {"journal": 1}
    return {}


def weekday_focus_venues(run_date: date | None = None) -> tuple[str, ...]:
    """Return additive target venues for the run weekday."""
    focus_date = run_date or date.today()
    return WEEKDAY_VENUE_FOCUS.get(focus_date.weekday(), ())


def daily_required_venue_groups(run_date: date | None = None) -> list[tuple[str, tuple[str, ...]]]:
    """Return venue groups that daily mode should try to cover when candidates exist."""
    groups: list[tuple[str, tuple[str, ...]]] = []
    seen: set[str] = set()
    for label in tuple(DAILY_CORE_VENUE_GROUPS) + weekday_focus_venues(run_date):
        patterns = VENUE_GROUP_PATTERNS.get(label)
        if not patterns or label in seen:
            continue
        groups.append((label, patterns))
        seen.add(label)
    return groups


def build_weekday_focus_topics(run_date: date | None = None, max_topics: int = 48) -> list[str]:
    """Generate weekday venue-specific query expansions for daily mode."""
    base_queries = (
        "financial time series forecasting",
        "financial time series multi-agent systems",
        "LLM agents for financial time series",
        "multi-agent stock market prediction",
        "LLM alpha mining factor discovery",
        "risk-aware portfolio management trading agents",
        "regime-aware factor selection",
        "factor-to-execution closed-loop trading",
    )
    topics: list[str] = []
    # Round-robin by query so a small operational cap still touches every
    # weekday-focus venue instead of spending the whole budget on venue one.
    for base in base_queries:
        for venue in weekday_focus_venues(run_date):
            topics.append(f"{venue} {base}")
            if len(topics) >= max_topics:
                return topics
    return topics


def _venue_match_text(candidate: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("venue", "title", "source_query"):
        value = candidate.get(key)
        if value:
            parts.append(str(value))
    text = " ".join(parts).lower()
    return re.sub(r"[-_/]+", " ", text)


def candidate_matches_venue_group(candidate: dict[str, Any], patterns: Iterable[str]) -> bool:
    """Check whether a candidate belongs to a required/focus venue group."""
    text = _venue_match_text(candidate)
    normalized = f" {re.sub(r'[^a-z0-9]+', ' ', text)} "
    for pattern in patterns:
        pat = pattern.lower().strip()
        if not pat:
            continue
        pat_norm = f" {re.sub(r'[^a-z0-9]+', ' ', pat).strip()} "
        if pat_norm.strip() and pat_norm in normalized:
            return True
    return False


def ensure_venue_group_coverage(
    selected: Iterable[dict[str, Any]],
    eligible: Iterable[dict[str, Any]],
    required_groups: Iterable[tuple[str, tuple[str, ...]]],
    limit: int,
    max_per_venue: int = 2,
) -> list[dict[str, Any]]:
    """Try to include one paper per required venue group when eligible candidates exist.

    The function only rebalances within the accepted/eligible pool. If a required
    venue has no accepted official candidate, it leaves the selection unchanged;
    the report must then disclose the missing venue query/shortage reason.
    """
    selected_list = list(selected)[:limit]
    eligible_list = list(eligible)
    if limit <= 0:
        return []
    selected_ids = {_candidate_identity(candidate) for candidate in selected_list}

    def has_group(patterns: tuple[str, ...]) -> bool:
        return any(candidate_matches_venue_group(candidate, patterns) for candidate in selected_list)

    def would_exceed_venue_cap(candidate: dict[str, Any], replacing_index: int | None = None) -> bool:
        if max_per_venue <= 0:
            return False
        counts: dict[str, int] = {}
        for index, existing in enumerate(selected_list):
            if replacing_index is not None and index == replacing_index:
                continue
            key = _venue_diversity_key(existing)
            counts[key] = counts.get(key, 0) + 1
        key = _venue_diversity_key(candidate)
        return counts.get(key, 0) >= max_per_venue

    def protected_indices() -> set[int]:
        protected: set[int] = set()
        for _, patterns in required_groups:
            matching = [i for i, candidate in enumerate(selected_list) if candidate_matches_venue_group(candidate, patterns)]
            if len(matching) == 1:
                protected.add(matching[0])
        return protected

    for _, patterns in required_groups:
        if has_group(patterns):
            continue
        replacement = next(
            (
                candidate
                for candidate in eligible_list
                if _candidate_identity(candidate) not in selected_ids
                and candidate_matches_venue_group(candidate, patterns)
            ),
            None,
        )
        if not replacement:
            continue
        if len(selected_list) < limit and not would_exceed_venue_cap(replacement):
            selected_list.append(replacement)
            selected_ids.add(_candidate_identity(replacement))
            continue
        protected = protected_indices()
        replace_index: int | None = None
        for index in range(len(selected_list) - 1, -1, -1):
            if index in protected:
                continue
            if would_exceed_venue_cap(replacement, replacing_index=index):
                continue
            replace_index = index
            break
        if replace_index is None:
            for index in range(len(selected_list) - 1, -1, -1):
                if index not in protected:
                    replace_index = index
                    break
        if replace_index is None:
            continue
        selected_ids.discard(_candidate_identity(selected_list[replace_index]))
        selected_list[replace_index] = replacement
        selected_ids.add(_candidate_identity(replacement))
    return selected_list[:limit]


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
    max_weekday_topics: int = 48,
) -> list[dict[str, Any]]:
    """Select a fixed daily mix: latest quota first, then non-overlapping classics."""
    base_dois = set(excluded_dois or set())
    base_titles = set(excluded_titles or set())
    daily_topics = list(dict.fromkeys(list(topics) + build_weekday_focus_topics(to_date, max_topics=max_weekday_topics)))
    required_groups = daily_required_venue_groups(to_date)
    latest_raw = discover_raw_candidates(
        topics=daily_topics,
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
        quotas=daily_latest_family_quotas(latest_limit),
        max_per_venue=max_per_venue,
    )
    latest = ensure_venue_group_coverage(
        latest,
        latest_eligible,
        required_groups=required_groups,
        limit=latest_limit,
        max_per_venue=max_per_venue,
    )
    classic_excluded_dois, classic_excluded_titles = _extend_exclusions_from_candidates(base_dois, base_titles, latest)
    classic_raw = discover_raw_candidates(
        topics=daily_topics,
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
        quotas=daily_classic_family_quotas(classic_limit),
        max_per_venue=max_per_venue,
    )
    combined = latest + classic
    return ensure_venue_group_coverage(
        combined,
        latest_eligible + classic_eligible,
        required_groups=required_groups,
        limit=latest_limit + classic_limit,
        max_per_venue=max_per_venue,
    )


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


KNOWN_SUMMARIES_ZH: dict[str, dict[str, str]] = {
    "10.1609/icwsm.v4i1.14031": {
        "one_line": "把社交媒体文本情绪聚合成可对齐的时间序列，并检验其与民调、消费者信心等公共意见指标的同步和领先关系。",
        "motivation": "传统民调频率低、成本高，难以及时反映公众态度变化；社交媒体提供了高频文本信号，但需要解决情绪抽取、时间聚合和外部指标对齐问题。",
        "method": "论文从 Twitter 文本中抽取情绪得分，按时间聚合为多类情绪序列，再与民调/市场类时间序列做相关、滞后相关和预测分析。",
        "experiments": "实验覆盖政治支持率、消费者信心等公共时间序列，重点比较不同情绪词典/主题过滤后的相关性和预测信号。",
        "innovation": "创新点在于把文本情绪当作高频外生时序变量，而不是只做静态情感分类；它展示了文本信号和宏观公众意见之间可量化、可预测的时序关系。",
        "limitations": "方法依赖词典和采样质量，较难处理讽刺、事件冲击和社交媒体人群偏差；对金融时序可作为新闻/社媒情绪外生变量的早期基础工作。",
    },
    "10.1609/aaai.v35i5.16523": {
        "one_line": "提出基于图神经网络的多变量时序异常检测方法，自动学习变量间依赖关系，并用预测误差定位异常变量与异常时刻。",
        "motivation": "多变量系统中传感器/指标之间存在复杂依赖，传统逐变量检测或固定相关图难以捕捉动态结构，异常解释也不够直接。",
        "method": "论文把每个变量视为图节点，通过嵌入学习构建变量关系图，再用图注意力/图神经网络结合时间窗口预测变量未来值，以预测偏差作为异常分数。",
        "experiments": "在多变量时序异常检测数据集上与传统统计方法、RNN/自编码器类方法比较，重点评估检测准确率以及异常变量定位能力。",
        "innovation": "核心创新是把变量依赖结构学习和时序异常检测结合起来，不需要人工指定图；模型既利用跨变量关系，也保留时间动态信息。",
        "limitations": "主要面向异常检测而非收益预测；迁移到金融时序时，需要额外处理非平稳性、市场制度变化和交易成本约束。",
    },
    "10.1145/3690624.3709328": {
        "one_line": "面向股票收益预测，学习跨市场、跨层级的“市场非理性因子”，把宏观/行业/个股层面的偏离信号统一注入收益预测模型。",
        "motivation": "股票收益不仅受个股历史价格影响，还受到市场情绪、行业联动与短期非理性交易的共同驱动；传统时序模型难以把这些多层市场因素统一建模。",
        "method": "论文构造多层市场非理性表示，从市场、行业和个股层面提取可迁移因子，并将这些因子与股票时序特征融合，用于改善未来收益预测。",
        "experiments": "在股票收益预测任务上与传统量化因子、深度时序模型和图/注意力模型比较，重点验证多层非理性因子对收益预测和排序效果的增益。",
        "innovation": "创新点在于把“市场非理性”作为可学习的多层表示，而不是只依赖价格技术指标；它更贴近金融市场中跨资产共振和情绪偏离的真实机制。",
        "limitations": "这类因子可能对市场制度、样本区间和交易成本敏感；后续需要检查跨市场迁移、极端行情稳健性以及真实组合回测表现。",
    },
    "10.1145/3711896.3737005": {
        "one_line": "提出面向股票数据定制的时间序列预训练框架，让通用时间序列模型先学习股票市场的结构和噪声特征，再迁移到下游金融预测任务。",
        "motivation": "通用时间序列预训练往往忽略股票数据的高噪声、非平稳和横截面联动特征，直接迁移到金融预测时容易出现领域错配。",
        "method": "论文围绕股票数据设计预训练任务和数据定制策略，使模型在预训练阶段吸收金融市场的时间动态、资产间关系和任务相关模式。",
        "experiments": "实验比较了从零训练、通用预训练和股票定制预训练在多个金融下游任务上的表现，重点验证领域定制对预测和泛化的提升。",
        "innovation": "核心创新是把 foundation/pre-training 思路落到股票时序领域，并强调预训练数据与任务结构的领域匹配，而不是简单扩大通用数据规模。",
        "limitations": "预训练效果依赖股票池、时间窗口和市场阶段；需要进一步评估跨市场、跨频率以及交易约束下的稳定收益。",
    },
    "10.1145/3690624.3709422": {
        "one_line": "针对金融时序的多周期预测问题，同时学习不同投资/预测周期下的目标，使模型能兼顾短期波动和中长期趋势。",
        "motivation": "金融预测中的日内、短期和中期信号往往不一致；单一预测周期训练容易让模型只适配一个持有期，难以服务多周期策略。",
        "method": "论文设计多周期学习框架，把多个预测 horizon 的监督信号联合建模，并通过共享表示与周期特定模块平衡共性和差异。",
        "experiments": "在金融时序预测任务上比较单周期模型、多任务模型和本文方法，重点考察不同预测周期上的准确率、收益相关指标和稳健性。",
        "innovation": "创新点在于把金融时序的多 horizon 决策需求显式纳入训练目标，减少模型在单一周期上过拟合的风险。",
        "limitations": "多周期目标之间可能冲突；实际落地还需结合交易成本、换手率和风险暴露评估最优周期组合。",
    },
    "10.1145/3690624.3709325": {
        "one_line": "DUET 用“双聚类”机制增强多变量时间序列预测，同时挖掘变量维度和时间/模式维度的簇结构，以提升跨变量依赖建模。",
        "motivation": "多变量时序中变量数量多、关系动态变化，固定图或单一注意力难以同时捕捉变量群组和时间模式群组。",
        "method": "论文通过 dual clustering 分别建模变量之间的相似结构和时间模式结构，再将聚类增强表示用于多变量预测。",
        "experiments": "在多个多变量时间序列预测数据集上与 Transformer、图模型和线性/MLP 类强基线比较，验证双聚类对长短期预测的贡献。",
        "innovation": "核心创新是把聚类作为结构归纳偏置嵌入预测模型，在变量和模式两个层面减少噪声并强化可共享信息。",
        "limitations": "聚类质量会受数据分布变化影响；金融场景下还需检查行业轮动、突发事件和非平稳相关性对聚类稳定性的影响。",
    },
    "10.1145/3711896.3737110": {
        "one_line": "RedLamp 通过多类别伪异常增强来训练鲁棒且可解释的时间序列异常检测器，缓解训练集异常污染和伪异常过度自信问题。",
        "motivation": "无监督时序异常检测通常假设训练数据基本正常，但真实数据常含污染；简单伪异常增强又难覆盖异常类型，并可能把正常样本误当异常。",
        "method": "论文生成多类别伪异常，并用 soft labels 学习多类别边界，使潜在空间按异常类型组织，从而兼顾检测鲁棒性和解释性。",
        "experiments": "在多组时序异常检测数据集上评估检测效果、异常污染鲁棒性和解释能力，并与重构式、预测式和增强式方法比较。",
        "innovation": "创新点在于从二分类“正常/异常”转向多类别伪异常建模，让模型学习更细粒度的异常结构并降低标签噪声影响。",
        "limitations": "方法主要服务异常检测；若用于金融风控或交易监控，需要定义与市场异常、数据异常和策略异常对应的伪异常类型。",
    },
    "10.1145/3394486.3403118": {
        "one_line": "MTGNN 为多变量时间序列自动学习变量依赖图，并结合图卷积与时间卷积进行端到端预测，是图时序预测的代表性 CCF-A 工作。",
        "motivation": "多变量时序的变量依赖通常未知且动态复杂，传统模型或需要预定义图，或只建模时间维而忽略变量间关系。",
        "method": "论文提出图学习层自动抽取有向变量关系，再用 mix-hop 图传播捕捉空间依赖，用 dilated inception 时间卷积捕捉多尺度时间模式。",
        "experiments": "在交通、能源、汇率等多变量预测数据集上与 RNN、TCN、Transformer/图模型等方法比较，展示自动图学习带来的预测提升。",
        "innovation": "核心创新是把图结构学习、图传播和时间卷积联合训练，使没有显式图结构的多变量时序也能使用 GNN。",
        "limitations": "自动学习的图不一定稳定或可解释；金融场景需要额外验证图边是否对应行业、供应链或资金流关系。",
    },
    "pmlr-v139-xu21h": {
        "one_line": "EnbPI 为动态时间序列构造分布无关的 conformal prediction interval，让任意 bootstrap ensemble 预测器都能输出顺序更新的不确定性区间。",
        "motivation": "时间序列预测不仅需要点预测，还需要可靠区间；传统 conformal 方法多假设 exchangeability，直接用于动态时序会破坏覆盖保证。",
        "method": "论文用 ensemble bootstrap 产生残差分布，并在时间推进中更新 conformal 校准集合，从而构造适应动态序列的预测区间。",
        "experiments": "在多类动态时间序列数据上与传统区间估计方法比较，评估覆盖率、区间宽度和在线更新能力。",
        "innovation": "创新点在于把 conformal prediction 扩展到动态时间序列，并提供可包裹任意基学习器的模型无关区间估计框架。",
        "limitations": "覆盖质量仍受残差非平稳性、突变和 ensemble 质量影响；金融风险预测中需要进一步检验极端行情下的尾部覆盖。",
    },
}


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
        "motivation": "论文关注金融时序、时间序列建模、图结构学习或基础模型相关问题，切入点与当前文献雷达主题一致。",
        "method": f"从题名和元数据看，核心方法侧重 {method}，需要结合 PDF 正文进一步确认模型结构、损失函数和训练细节。",
        "experiments": "当前自动摘要基于元数据与可下载 PDF 信号；实验数据集、指标和对比方法应在人工精读时重点补全。",
        "innovation": "候选创新主要体现在把新模型结构或新信息源引入时序任务，并尝试改善预测、异常检测或表示学习效果。",
        "limitations": "自动摘要仍需人工复核正文，特别是数据设定、因果解释、稳健性和与金融场景的直接关联。",
    }


def expanded_paper_summary_zh(candidate: dict[str, Any]) -> dict[str, str]:
    supplied = candidate.get("summary_zh")
    base = dict(paper_summary_zh(candidate))
    if isinstance(supplied, dict):
        base.update({str(key): str(value) for key, value in supplied.items() if value})
    title = str(candidate.get("title") or "该论文")
    venue = str(candidate.get("venue") or "目标 venue")
    bucket = _bucket_key(candidate)
    bucket_text = _bucket_label(bucket)
    base.setdefault("one_line", f"{title} 是一篇与当前研究主题相关的 {bucket_text} 候选文献。")
    base.setdefault("motivation", "论文问题与金融时序、通用时序、图学习、异常检测或基础模型方向相关。")
    base.setdefault("method", "方法细节需要结合正文进一步复核；自动摘要优先根据题名、venue、元数据和已知笔记提炼。")
    base.setdefault("experiments", "实验设置需要人工精读 PDF 后补强；当前报告优先记录可确定的任务、数据和对比维度。")
    base.setdefault("innovation", "创新点主要体现在任务设定、结构归纳偏置、数据源使用或训练范式对时序任务的增强。")
    base.setdefault("limitations", "局限性需要关注数据非平稳、跨市场泛化、交易成本、异常行情稳健性和解释性。")
    base.setdefault(
        "findings",
        "主要结论需要结合实验表格复核；从自动筛选角度看，论文的任务和 venue 与当前研究方向有较高重合度。",
    )
    base.setdefault(
        "inspiration",
        f"可借鉴其在 {venue} 场景下的问题定义、数据组织或评估方式，用于改进金融时序预测、风险监控或图结构建模。",
    )
    base.setdefault(
        "future_work",
        "后续可延伸到跨市场迁移、事件/文本外生变量融合、长短周期统一建模、风险约束回测和不确定性校准。",
    )
    base.setdefault(
        "relation",
        "与当前课题的关系在于：它提供了可复用的时序建模假设、评估基线或金融场景外生信息建模思路。",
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
    return f"{research_priority_label(candidate)}；{bucket}；{mode}；来源 {venue}；领域相关性 {score}"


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
        f"- 研究优先级：{research_priority_label(candidate)}",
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
    today = _project_report_date(project_dir)
    run_status = run_status or build_run_status(candidates)
    rows = read_download_report(project_dir)
    venue_counts: dict[str, int] = {}
    for candidate in candidates:
        venue = str(candidate.get("venue") or "未标注 venue")
        venue_counts[venue] = venue_counts.get(venue, 0) + 1
    venue_distribution = "；".join(
        f"{venue} {count} 篇"
        for venue, count in sorted(venue_counts.items(), key=lambda item: (-item[1], item[0]))
    )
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
        "- 交互版报告：[打开文献雷达交互报告](文献雷达交互报告.html)",
        "- 个人批注：[打开文献批注](文献批注.md)",
        f"- 入选论文：{len(candidates)} 篇",
        "- 正式版本口径：仅纳入已有 accepted、proceedings、early-access、online-first 或正式发表证据的论文；arXiv 仅作为同一篇正式论文的全文阅读镜像。",
        f"- Venue 分布：{venue_distribution or '本次无入选论文'}。",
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


def _paper_html_payload(
    project_dir: Path,
    candidate: dict[str, Any],
    index: int,
    rows: list[dict[str, str]],
) -> dict[str, Any]:
    summary = expanded_paper_summary_zh(candidate)
    pdf_path = pdf_path_for_candidate(project_dir, candidate, rows)
    pdf_href = ""
    if pdf_path:
        try:
            pdf_href = pdf_path.relative_to(project_dir).as_posix()
        except ValueError:
            pdf_href = pdf_path.as_uri()
    identity = normalize_doi(candidate.get("doi")) or normalize_title(candidate.get("title")) or f"paper-{index}"
    return {
        "id": identity,
        "index": index,
        "title": str(candidate.get("title") or ""),
        "authors": str(candidate.get("authors") or ""),
        "venue": str(candidate.get("venue") or ""),
        "year": candidate.get("year") or "",
        "doi": str(candidate.get("doi") or ""),
        "official_url": str(candidate.get("official_url") or ""),
        "pdf_href": pdf_href,
        "pdf_status": "全文可读" if pdf_href else "未能阅读全文",
        "selection_mode": _selection_mode_zh(str(candidate.get("selection_mode") or "")),
        "bucket": _bucket_label(_bucket_key(candidate)),
        "priority_tier": research_priority_tier(candidate),
        "priority": research_priority_label(candidate),
        "relevance": int(candidate.get("domain_relevance_score") or domain_relevance_score(candidate)),
        "why": _why_selected(candidate),
        "source_query": str(candidate.get("source_query") or ""),
        "summary": summary,
    }


def write_comment_template(project_dir: Path) -> Path:
    path = project_dir / "文献批注.md"
    if path.exists():
        return path
    path.write_text(
        "# 文献雷达批注\n\n"
        "> 本文件是 Obsidian 中的持久化批注入口。交互 HTML 中的批注默认保存在当前浏览器；"
        "使用“导出 Markdown”后，可将导出内容复制或合并到本文件。\n\n"
        "## 今日研究判断\n\n- \n\n"
        "## 逐篇批注\n\n",
        encoding="utf-8",
    )
    return path


def _project_report_date(project_dir: Path) -> str:
    match = re.match(r"(\d{4}-\d{2}-\d{2})", project_dir.name)
    return match.group(1) if match else date.today().isoformat()


def write_email_summary(
    project_dir: Path,
    candidates: list[dict[str, Any]],
    run_status: dict[str, Any] | None = None,
) -> Path:
    """Write the concise email body; the full report lives in HTML/Markdown attachments."""
    run_status = run_status or build_run_status(candidates)
    rows = read_download_report(project_dir)
    readable = sum(1 for candidate in candidates if pdf_path_for_candidate(project_dir, candidate, rows))
    tier_counts = {tier: sum(1 for candidate in candidates if research_priority_tier(candidate) == tier) for tier in range(5)}
    top = sorted(
        candidates,
        key=lambda c: (
            research_priority_tier(c),
            -int(c.get("domain_relevance_score") or domain_relevance_score(c)),
            str(c.get("publication_date") or ""),
        ),
    )[:3]
    lines = [
        f"# 文献雷达执行摘要 - {_project_report_date(project_dir)}",
        "",
        f"今日筛选 **{len(candidates)}** 篇 accepted/published official 论文；**{readable}** 篇已有可读 PDF。",
        f"配额：{run_status['selected_latest']}/{run_status['requested_latest']} 篇 latest，"
        f"{run_status['selected_classic']}/{run_status['requested_classic']} 篇 classic。",
        "",
        "## 主题分布",
        "",
        f"- **P0 金融×多智能体**：{tier_counts[0]} 篇",
        f"- **P1 金融/FinLLM/Alpha/组合**：{tier_counts[1]} 篇",
        f"- **P2 通用多智能体**：{tier_counts[2]} 篇",
        f"- **P3 金融时序/通用时序支撑**：{tier_counts[3]} 篇",
        f"- **P4 低优先级外围**：{tier_counts[4]} 篇",
        "",
        "## 今日最值得阅读",
        "",
    ]
    if not top:
        lines.append("- 今日没有通过 accepted-only、去重与相关性过滤的候选。")
    for index, candidate in enumerate(top, start=1):
        summary = expanded_paper_summary_zh(candidate)
        lines.append(f"{index}. **{candidate.get('title') or ''}**（{research_priority_label(candidate)}）")
        lines.append(f"   - {summary.get('one_line') or summary.get('relation') or _why_selected(candidate)}")
    lines.extend(
        [
            "",
            "## 需要关注",
            "",
            "- 完整交互报告、逐篇精读、检索筛选、阅读状态和个人批注入口见附件 **文献雷达交互报告.html**。",
            "- 适合连续阅读和打印的静态版本见附件 **文献雷达阅读版.pdf**。",
            "- Obsidian 中的 **文献雷达汇报.md** 是长期可检索正文，**文献批注.md** 是持久化批注入口。",
            "- HTML 批注默认保存在当前浏览器；请使用“导出 Markdown/JSON”进行备份并合并回 Obsidian。",
        ]
    )
    for key in ("latest_shortfall", "classic_shortfall"):
        if run_status.get(key):
            lines.append(f"- {run_status[key]}")
    path = project_dir / "邮件执行摘要.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_interactive_html(
    project_dir: Path,
    candidates: list[dict[str, Any]],
    run_status: dict[str, Any] | None = None,
) -> Path:
    """Render a self-contained, offline HTML research dashboard."""
    run_status = run_status or build_run_status(candidates)
    rows = read_download_report(project_dir)
    papers = [_paper_html_payload(project_dir, candidate, index, rows) for index, candidate in enumerate(candidates, 1)]
    data_json = json.dumps(papers, ensure_ascii=False).replace("</", "<\\/")
    report_date = _project_report_date(project_dir)
    search_keywords = list(
        dict.fromkeys(
            str(candidate.get("source_query") or "").strip()
            for candidate in candidates
            if str(candidate.get("source_query") or "").strip()
        )
    )
    search_keywords = list(dict.fromkeys(search_keywords + DEFAULT_TOPICS))
    keywords_html = "".join(f'<span class="query-chip">{html.escape(keyword)}</span>' for keyword in search_keywords[:12])
    template = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>文献雷达 · __REPORT_DATE__</title>
<style>
:root{--bg:#f4f6f8;--paper:#fff;--ink:#172033;--muted:#687386;--line:#dfe5ec;--accent:#155eef;--accent2:#7f56d9;--good:#067647;--warn:#b54708;--shadow:0 10px 30px rgba(23,32,51,.08)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:Inter,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.65}
button,input,select,textarea{font:inherit}.hero{background:radial-gradient(circle at 88% 15%,rgba(53,89,199,.65),transparent 30%),linear-gradient(135deg,#0d1728 0%,#18253a 56%,#20376f 100%);color:#fff;padding:38px clamp(20px,5vw,72px) 30px}
.hero-top{display:grid;grid-template-columns:minmax(280px,.8fr) minmax(420px,1.2fr);gap:40px;align-items:start}.kicker{display:block;color:#a9c2ff;font-size:12px;font-weight:800;letter-spacing:.18em;text-transform:uppercase;margin-bottom:8px}.hero h1{margin:0;font-size:clamp(44px,5vw,68px);line-height:1.06;letter-spacing:-.055em}.hero-sub{margin:13px 0 0;color:#cdd7e8;font-size:15px}.run-context{text-align:right;justify-self:end;max-width:760px}.run-label,.query-label{display:block;color:#e8eef9;font-size:clamp(30px,3.2vw,44px);font-weight:800;line-height:1.08;letter-spacing:-.035em}.run-date{display:block;margin:5px 0 24px;font-size:clamp(30px,3.2vw,44px);line-height:1.08;letter-spacing:-.035em}.query-chips{display:flex;justify-content:flex-end;flex-wrap:wrap;gap:9px;margin-top:12px}.query-chip{display:inline-flex;max-width:100%;padding:7px 12px;border:1px solid rgba(255,255,255,.2);background:rgba(255,255,255,.1);border-radius:999px;color:#f4f7fb;font-size:15px;font-weight:650;line-height:1.25;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.metrics{display:grid;grid-template-columns:repeat(4,minmax(120px,1fr));gap:12px;margin-top:28px}.metric{padding:15px 16px;border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.075);border-radius:14px;backdrop-filter:blur(8px)}.metric b{display:block;font-size:27px}.metric span{color:#d0d5dd;font-size:13px}
.layout{display:grid;grid-template-columns:280px minmax(0,1fr);gap:24px;max-width:1500px;margin:0 auto;padding:24px}.sidebar{position:sticky;top:18px;align-self:start;background:var(--paper);border:1px solid var(--line);border-radius:18px;padding:18px;box-shadow:var(--shadow)}
.sidebar h2{font-size:15px;margin:0 0 12px}.shortcut{font-size:11px;color:var(--muted);font-weight:500}.control{margin-bottom:14px}.control label{display:block;font-size:12px;color:var(--muted);margin-bottom:5px}.control input,.control select{width:100%;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:#fff;transition:border-color .15s,box-shadow .15s}.control input:focus,.control select:focus,.note-box textarea:focus{outline:0;border-color:#84adff;box-shadow:0 0 0 3px #eaf1ff}.actions{display:grid;gap:8px}.btn{border:0;border-radius:10px;padding:10px 12px;cursor:pointer;background:#eef4ff;color:#1849a9;font-weight:650;transition:transform .12s,filter .12s}.btn.primary{background:var(--accent);color:#fff}.btn:hover{filter:brightness(.97);transform:translateY(-1px)}.btn.secondary{background:#f2f4f7;color:#344054}.filter-status{margin:12px 0 0;padding-top:12px;border-top:1px solid var(--line);font-size:12px;color:var(--muted)}
.toolbar{position:sticky;top:0;z-index:5;display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;padding:10px 2px;background:rgba(244,246,248,.94);backdrop-filter:blur(10px)}.toolbar b{font-size:18px}.toolbar span{color:var(--muted);font-size:13px}.paper-card{background:var(--paper);border:1px solid var(--line);border-radius:18px;margin-bottom:16px;box-shadow:0 3px 14px rgba(23,32,51,.05);overflow:hidden;transition:border-color .18s,box-shadow .18s,transform .18s}.paper-card:hover{border-color:#c7d7fe;box-shadow:0 8px 24px rgba(23,32,51,.08)}.paper-head{padding:20px;display:grid;grid-template-columns:44px 1fr auto;gap:14px;align-items:start;cursor:pointer}.paper-head:focus-visible{outline:3px solid #84adff;outline-offset:-3px}.num{width:40px;height:40px;display:grid;place-items:center;border-radius:12px;background:#eef4ff;color:#1849a9;font-weight:800}.paper-head h2{font-size:20px;line-height:1.35;margin:0 0 8px}.meta{color:var(--muted);font-size:13px}.badges{display:flex;flex-wrap:wrap;gap:7px;margin-top:10px}.badge{padding:3px 8px;border-radius:99px;background:#f2f4f7;color:#344054;font-size:12px}.badge.p0{background:#f4ebff;color:#6941c6}.badge.p1{background:#ecfdf3;color:#067647}.badge.missing{background:#fff6ed;color:#b54708}.favorite{border:1px solid var(--line);background:#fff;border-radius:10px;width:38px;height:38px;cursor:pointer;font-size:19px;transition:all .15s}.favorite.active{color:#f79009;background:#fffaeb}.chevron{display:inline-block;margin-left:8px;color:#98a2b3;transition:transform .22s}.paper-card.open .chevron{transform:rotate(180deg)}
.paper-collapse{display:grid;grid-template-rows:0fr;transition:grid-template-rows .24s ease;border-top:1px solid transparent}.paper-body{min-height:0;overflow:hidden;padding:0 22px;opacity:0;transition:opacity .18s,padding .24s}.paper-card.open .paper-collapse{grid-template-rows:1fr;border-top-color:var(--line)}.paper-card.open .paper-body{padding:22px;opacity:1}.takeaway{border-left:4px solid var(--accent);background:#f5f8ff;padding:14px 16px;border-radius:0 12px 12px 0;margin-bottom:18px}.section-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.section{border:1px solid var(--line);border-radius:14px;padding:15px;background:#fff}.section h3{font-size:14px;margin:0 0 7px;color:#344054}.section p{margin:0;white-space:pre-wrap}.links{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}.links a{color:#1849a9;text-decoration:none;background:#eef4ff;padding:7px 10px;border-radius:9px}.note-box{margin-top:18px;padding:16px;border-radius:14px;background:#f9fafb;border:1px solid var(--line)}.note-grid{display:grid;grid-template-columns:180px 1fr;gap:12px}.note-box textarea{width:100%;min-height:110px;border:1px solid var(--line);border-radius:10px;padding:10px;resize:vertical}.note-box select{width:100%;padding:9px;border:1px solid var(--line);border-radius:10px;background:#fff}.saved{font-size:12px;color:var(--good);margin-top:6px}.empty{background:#fff;border:1px dashed var(--line);padding:40px;text-align:center;border-radius:16px;color:var(--muted)}.to-top{position:fixed;right:22px;bottom:22px;width:44px;height:44px;border:0;border-radius:50%;background:#101828;color:#fff;box-shadow:var(--shadow);cursor:pointer;opacity:0;pointer-events:none;transition:opacity .2s}.to-top.show{opacity:1;pointer-events:auto}
@media(max-width:900px){.hero-top{grid-template-columns:1fr;gap:22px}.run-context{text-align:left;justify-self:start}.query-chips{justify-content:flex-start}.metrics{grid-template-columns:repeat(2,1fr)}.layout{grid-template-columns:1fr}.sidebar{position:static}.section-grid{grid-template-columns:1fr}.paper-head{grid-template-columns:40px 1fr}.favorite{grid-column:2;justify-self:end}.note-grid{grid-template-columns:1fr}}
@media print{@page{size:A4;margin:15mm 14mm 16mm}html,body{background:#fff!important}.sidebar,.favorite,.note-box,.to-top,.toolbar,.links{display:none!important}.layout{display:block;max-width:none;padding:0}.hero{background:#fff!important;color:#101828;padding:0;min-height:250mm;display:flex;flex-direction:column;justify-content:center}.hero-top{grid-template-columns:1fr 1fr}.hero h1{font-size:34pt}.run-label,.run-date,.query-label{font-size:24pt}.query-chip{color:#344054;border-color:#d0d5dd;background:#f8fafc}.metric{border-color:#d0d5dd;background:#fff}.metric span{color:#667085}.paper-card{box-shadow:none;border-color:#d0d5dd;break-before:page}.paper-collapse{display:block!important}.paper-body{overflow:visible;opacity:1!important;padding:18px!important}.section{break-inside:avoid}.paper-head{cursor:default}.chevron{display:none}}
</style>
</head>
<body>
<header class="hero"><div class="hero-top"><div><span class="kicker">Literature Radar</span><h1>文献雷达</h1><p class="hero-sub">金融与多智能体优先的每日学术情报</p></div><div class="run-context"><span class="run-label">检索日期</span><strong class="run-date">__REPORT_DATE__</strong><span class="query-label">本次检索所用关键词</span><div class="query-chips">__KEYWORDS_HTML__</div></div></div><div class="metrics"><div class="metric"><b id="mTotal">0</b><span>入选论文</span></div><div class="metric"><b id="mP0">0</b><span>金融×多智能体</span></div><div class="metric"><b id="mReadable">0</b><span>全文可读</span></div><div class="metric"><b id="mNotes">0</b><span>已添加批注</span></div></div></header>
<main class="layout"><aside class="sidebar"><h2>筛选与研究管理 <span class="shortcut">按 / 搜索</span></h2><div class="control"><label for="searchInput">全文搜索</label><input id="searchInput" placeholder="标题、方法、实验、Venue…" autocomplete="off"></div><div class="control"><label for="tierFilter">研究优先级</label><select id="tierFilter"><option value="all">全部</option><option value="0">P0 金融×多智能体</option><option value="1">P1 金融主线</option><option value="2">P2 通用多智能体</option><option value="3">P3 时序支撑</option></select></div><div class="control"><label for="stateFilter">阅读状态</label><select id="stateFilter"><option value="all">全部</option><option value="unread">未读</option><option value="reading">精读中</option><option value="read">已读</option><option value="reproduce">待复现</option><option value="cite">准备引用</option><option value="favorite">仅收藏</option></select></div><div class="control"><label for="sortSelect">排序</label><select id="sortSelect"><option value="priority">研究优先级</option><option value="relevance">相关性分数</option><option value="year">年份</option></select></div><div class="actions"><button class="btn primary" onclick="expandAll(true)">展开全部</button><button class="btn" onclick="expandAll(false)">折叠全部</button><button class="btn secondary" onclick="resetFilters()">清除筛选</button><button class="btn" onclick="exportCommentsMarkdown()">导出批注 Markdown</button><button class="btn" onclick="exportCommentsJson()">导出批注 JSON</button><button class="btn secondary" onclick="document.getElementById('importNotes').click()">导入批注 JSON</button><input id="importNotes" type="file" accept="application/json,.json" hidden></div><div class="filter-status" id="filterStatus">未启用筛选</div></aside><section><div class="toolbar"><b id="resultCount">0 篇论文</b><span>评论自动保存在浏览器，可导出到 Obsidian</span></div><div id="paperList"></div></section></main><button id="toTop" class="to-top" title="返回顶部" onclick="window.scrollTo({top:0,behavior:'smooth'})">↑</button>
<script id="paperData" type="application/json">__DATA_JSON__</script>
<script>
const papers=JSON.parse(document.getElementById('paperData').textContent);const storageKey='literature-radar:__REPORT_DATE__';let notes=JSON.parse(localStorage.getItem(storageKey)||'{}');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const states={unread:'未读',reading:'精读中',read:'已读',reproduce:'待复现',cite:'准备引用'};
function noteFor(id){return notes[id]||{state:'unread',comment:'',favorite:false}}
function save(id,patch){notes[id]={...noteFor(id),...patch};localStorage.setItem(storageKey,JSON.stringify(notes));updateMetrics();}
function section(title,text){return `<div class="section"><h3>${title}</h3><p>${esc(text||'未提供')}</p></div>`}
function card(p){const n=noteFor(p.id);const s=p.summary||{};return `<article class="paper-card" data-id="${esc(p.id)}"><div class="paper-head" role="button" tabindex="0" aria-expanded="false" onclick="toggleCard(event,this)" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();toggleCard(event,this)}"><div class="num">${p.index}</div><div><h2>${esc(p.title)}<span class="chevron">⌄</span></h2><div class="meta">${esc(p.venue)} · ${esc(p.year)} · ${esc(p.authors)}</div><div class="badges"><span class="badge p${p.priority_tier}">${esc(p.priority)}</span><span class="badge">${esc(p.bucket)}</span><span class="badge">${esc(p.selection_mode)}</span><span class="badge ${p.pdf_href?'':'missing'}">${esc(p.pdf_status)}</span></div></div><button class="favorite ${n.favorite?'active':''}" title="收藏" aria-label="收藏论文" onclick="toggleFavorite(event,'${esc(p.id)}')">★</button></div><div class="paper-collapse"><div class="paper-body"><div class="takeaway"><b>一句话结论</b><br>${esc(s.one_line)}</div><div class="section-grid">${section('核心创新',s.innovation)}${section('方法细节',s.method_detail)}${section('实验设置',s.experiments)}${section('主要结论',s.findings)}${section('局限性',s.limitations)}${section('对我未来工作的启发',s.inspiration)}${section('可延伸 Future Work',s.future_work)}${section('和我课题的关系',s.relation)}</div><div class="links">${p.official_url?`<a href="${esc(p.official_url)}" target="_blank">官方页面</a>`:''}${p.pdf_href?`<a href="${esc(p.pdf_href)}" target="_blank">打开 PDF</a>`:''}${p.doi?`<a href="https://doi.org/${esc(p.doi)}" target="_blank">DOI</a>`:''}</div><div class="note-box"><b>我的文献批注</b><div class="note-grid"><div><label>阅读状态</label><select onchange="save('${esc(p.id)}',{state:this.value});render()">${Object.entries(states).map(([k,v])=>`<option value="${k}" ${n.state===k?'selected':''}>${v}</option>`).join('')}</select><div class="saved">自动保存到浏览器</div></div><textarea placeholder="记录判断、复现计划、可引用观点……" oninput="save('${esc(p.id)}',{comment:this.value})">${esc(n.comment)}</textarea></div></div></div></div></article>`}
function toggleCard(e,head){if(e.target.closest('.favorite'))return;const card=head.parentElement,open=!card.classList.contains('open');card.classList.toggle('open',open);head.setAttribute('aria-expanded',String(open))}
function toggleFavorite(e,id){e.stopPropagation();save(id,{favorite:!noteFor(id).favorite});render()}
function filtered(){const q=document.getElementById('searchInput').value.trim().toLowerCase(),tier=document.getElementById('tierFilter').value,state=document.getElementById('stateFilter').value,sort=document.getElementById('sortSelect').value;let out=papers.filter(p=>{const n=noteFor(p.id),hay=JSON.stringify(p).toLowerCase();return(!q||hay.includes(q))&&(tier==='all'||String(p.priority_tier)===tier)&&(state==='all'||(state==='favorite'?n.favorite:n.state===state))});out.sort((a,b)=>sort==='year'?String(b.year).localeCompare(String(a.year)):sort==='relevance'?b.relevance-a.relevance:a.priority_tier-b.priority_tier||b.relevance-a.relevance);return out}
function render(){const out=filtered();document.getElementById('paperList').innerHTML=out.length?out.map(card).join(''):'<div class="empty">没有符合当前条件的论文。按 Esc 可清除筛选。</div>';document.getElementById('resultCount').textContent=`${out.length} / ${papers.length} 篇论文`;const active=[];if(document.getElementById('searchInput').value)active.push('搜索');if(document.getElementById('tierFilter').value!=='all')active.push('优先级');if(document.getElementById('stateFilter').value!=='all')active.push('阅读状态');document.getElementById('filterStatus').textContent=active.length?`已启用：${active.join('、')}`:'未启用筛选';updateMetrics()}
function updateMetrics(){document.getElementById('mTotal').textContent=papers.length;document.getElementById('mP0').textContent=papers.filter(p=>p.priority_tier===0).length;document.getElementById('mReadable').textContent=papers.filter(p=>p.pdf_href).length;document.getElementById('mNotes').textContent=Object.values(notes).filter(n=>n.comment||n.state!=='unread'||n.favorite).length}
function expandAll(open){document.querySelectorAll('.paper-card').forEach(x=>{x.classList.toggle('open',open);x.querySelector('.paper-head')?.setAttribute('aria-expanded',String(open))})}
function resetFilters(){document.getElementById('searchInput').value='';document.getElementById('tierFilter').value='all';document.getElementById('stateFilter').value='all';document.getElementById('sortSelect').value='priority';render()}
function download(name,text,type='text/plain'){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;a.click();URL.revokeObjectURL(a.href)}
function exportCommentsJson(){download('文献批注-__REPORT_DATE__.json',JSON.stringify({date:'__REPORT_DATE__',notes},null,2),'application/json')}
function exportCommentsMarkdown(){let md='# 文献雷达批注 - __REPORT_DATE__\n\n';papers.forEach(p=>{const n=noteFor(p.id);if(n.comment||n.state!=='unread'||n.favorite)md+=`## ${p.title}\n\n- DOI：${p.doi||''}\n- 状态：${states[n.state]}\n- 收藏：${n.favorite?'是':'否'}\n\n${n.comment||''}\n\n---\n\n`});download('文献批注-__REPORT_DATE__.md',md)}
document.getElementById('importNotes').addEventListener('change',async e=>{const file=e.target.files[0];if(!file)return;try{const parsed=JSON.parse(await file.text());notes={...notes,...(parsed.notes||parsed)};localStorage.setItem(storageKey,JSON.stringify(notes));render()}catch{alert('批注文件无法解析，请选择由本报告导出的 JSON。')}e.target.value=''});
let searchTimer;document.getElementById('searchInput').addEventListener('input',()=>{clearTimeout(searchTimer);searchTimer=setTimeout(render,100)});['tierFilter','stateFilter','sortSelect'].forEach(id=>document.getElementById(id).addEventListener('change',render));document.addEventListener('keydown',e=>{if(e.key==='/'&&!/input|textarea|select/i.test(document.activeElement.tagName)){e.preventDefault();document.getElementById('searchInput').focus()}if(e.key==='Escape'){resetFilters();document.getElementById('searchInput').blur()}});window.addEventListener('scroll',()=>document.getElementById('toTop').classList.toggle('show',scrollY>700),{passive:true});render();
</script></body></html>'''
    rendered = (
        template.replace("__REPORT_DATE__", html.escape(report_date))
        .replace("__KEYWORDS_HTML__", keywords_html)
        .replace("__DATA_JSON__", data_json)
    )
    path = project_dir / "文献雷达交互报告.html"
    path.write_text(rendered, encoding="utf-8")
    write_comment_template(project_dir)
    return path


def write_reading_pdf(project_dir: Path, html_path: Path | None = None) -> Path:
    """Print the interactive report into a summary-first, non-interactive PDF."""
    html_path = html_path or (project_dir / "文献雷达交互报告.html")
    if not html_path.exists():
        raise FileNotFoundError(f"Interactive HTML not found: {html_path}")
    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
    except Exception as exc:  # pragma: no cover - environment dependency
        raise RuntimeError("Generating 文献雷达阅读版.pdf requires the Playwright Python package") from exc

    output = project_dir / "文献雷达阅读版.pdf"
    edge_paths = (
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    )
    executable = next((path for path in edge_paths if path.exists()), None)
    with sync_playwright() as playwright:
        launch_args: dict[str, Any] = {"headless": True}
        if executable:
            launch_args["executable_path"] = str(executable)
        browser = playwright.chromium.launch(**launch_args)
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.goto(html_path.resolve().as_uri(), wait_until="load")
            page.wait_for_function("document.querySelectorAll('.paper-card').length >= 0")
            page.emulate_media(media="print")
            page.pdf(
                path=str(output),
                format="A4",
                print_background=True,
                prefer_css_page_size=True,
                display_header_footer=True,
                header_template="<span></span>",
                footer_template=(
                    '<div style="width:100%;font-size:8px;color:#667085;padding:0 14mm;text-align:right">'
                    '<span class="pageNumber"></span> / <span class="totalPages"></span></div>'
                ),
            )
        finally:
            browser.close()
    if not output.exists() or output.stat().st_size < 1024:
        raise RuntimeError("Reading PDF generation produced an empty file")
    return output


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
    for filename in ("文献雷达交互报告.html", "文献雷达阅读版.pdf", "邮件执行摘要.md", "文献批注.md"):
        source = project_dir / filename
        if source.exists():
            target = target_dir / filename
            if filename == "文献批注.md" and target.exists():
                continue
            shutil.copy2(source, target)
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
        ("improve", "outperform", "show", "achieve", "experiments", "results", "risk-adjusted", "return"),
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
    req = urllib.request.Request(article_url_value, headers={"User-Agent": "literature-radar/0.2"})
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
    req = urllib.request.Request(url, headers={"User-Agent": "literature-radar/0.2"})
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


def normalize_email_recipients(values: str | Iterable[str] | None) -> list[str]:
    """Split, trim, and case-insensitively deduplicate email recipients."""
    if values is None:
        return []
    raw_values = [values] if isinstance(values, str) else list(values)
    recipients: list[str] = []
    seen: set[str] = set()
    for raw in raw_values:
        for item in re.split(r"[;,]", str(raw)):
            address = item.strip()
            key = address.casefold()
            if address and key not in seen:
                seen.add(key)
                recipients.append(address)
    return recipients


def write_email_manifest(
    project_dir: Path,
    body_path: Path,
    attachments: Iterable[Path],
    recipients: str | Iterable[str] | None = None,
) -> Path:
    manifest = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "recipients": normalize_email_recipients(recipients),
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
    attachments: list[Path] = []
    for path in (
        body_path,
        body_path.parent / "文献雷达交互报告.html",
        body_path.parent / "文献雷达阅读版.pdf",
        body_path.parent / "文献雷达汇报.md",
        project_dir / "文献雷达交互报告.html",
        project_dir / "文献雷达阅读版.pdf",
        project_dir / "digest.md",
    ):
        if path.exists() and path.resolve() not in {item.resolve() for item in attachments}:
            attachments.append(path)
    for filename in ("candidates.json",):
        path = project_dir / filename
        if path.exists():
            attachments.append(path)
    pdf_dir = project_dir / "pdfs"
    if pdf_dir.exists():
        attachments.extend(sorted(pdf_dir.glob("*.pdf")))
    return attachments


def send_digest_email(
    digest_path: Path,
    to_addrs: str | Iterable[str],
    attachments: Iterable[Path] | None = None,
) -> None:
    host = os.environ.get("LITRADAR_SMTP_HOST", "")
    port = int(os.environ.get("LITRADAR_SMTP_PORT", "587"))
    username = os.environ.get("LITRADAR_SMTP_USER", "")
    password = os.environ.get("LITRADAR_SMTP_PASSWORD", "")
    from_addr = os.environ.get("LITRADAR_SMTP_FROM", username)
    recipients = normalize_email_recipients(to_addrs)
    if not host or not recipients or not from_addr:
        raise RuntimeError("Email requires LITRADAR_SMTP_HOST, LITRADAR_SMTP_FROM or LITRADAR_SMTP_USER, and --email-to")

    msg = EmailMessage()
    msg["Subject"] = f"文献雷达汇报 - {date.today().isoformat()}"
    msg["From"] = from_addr
    msg["To"] = ", ".join(recipients)
    msg.set_content(digest_path.read_text(encoding="utf-8"))
    for path in attachments or []:
        if not path.exists():
            continue
        mime, _ = mimetypes.guess_type(path.name)
        maintype, subtype = (mime.split("/", 1) if mime and "/" in mime else ("application", "octet-stream"))
        msg.add_attachment(
            path.read_bytes(),
            maintype=maintype,
            subtype=subtype,
            filename=path.name,
        )

    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.starttls()
        if username:
            smtp.login(username, password)
        smtp.send_message(msg, to_addrs=recipients)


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
    parser.add_argument("--mode", choices=["latest", "classic", "balanced", "daily"], help="latest = recent accepted/published papers, classic = highly cited accepted/published papers, balanced = query both, daily = 11 latest + 4 classics.")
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
    parser.add_argument("--max-weekday-topics", type=int, default=48, help="Maximum additive weekday-focus queries in daily mode; small values are round-robin across focus venues.")
    parser.add_argument("--max-per-venue", type=int, default=2, help="Daily diversity cap for papers from the same venue when alternatives exist.")
    parser.add_argument("--auto-exclude-existing", action="store_true", help="Read output-dir and Obsidian files to avoid previously seen DOI/title records. Always enabled for daily mode.")
    parser.add_argument("--mailto", default=os.environ.get("REF_DOWNLOADER_MAILTO", ""))
    parser.add_argument("--download", action="store_true", help="Run publisher PDF download after validation.")
    parser.add_argument("--auto", action="store_true", help="Pass --auto to download_refs.py.")
    parser.add_argument("--summarize-pdfs", action="store_true", help="Append local PDF-based summaries for already-downloaded PDFs.")
    parser.add_argument("--obsidian-root", type=Path, help="Copy digest and metadata into this Obsidian root/date folder.")
    parser.add_argument("--obsidian-date", default="", help="Date folder name under --obsidian-root. Defaults to today.")
    parser.add_argument(
        "--email-to",
        action="append",
        default=[],
        help="Email recipient. Repeat the flag or use comma/semicolon-separated addresses for multiple recipients.",
    )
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
    max_weekday_topics = args.max_weekday_topics if args.max_weekday_topics != 48 else int(search_cfg.get("max_weekday_topics", args.max_weekday_topics))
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
            max_weekday_topics=max_weekday_topics,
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

    run_status = build_run_status(candidates, latest_limit=latest_limit, classic_limit=classic_limit)
    html_path = write_interactive_html(project_dir, candidates, run_status)
    reading_pdf_path = write_reading_pdf(project_dir, html_path)
    email_summary_path = write_email_summary(project_dir, candidates, run_status)

    obsidian_dir = ""
    email_body_path = email_summary_path
    if args.obsidian_root:
        obsidian_target = write_obsidian_copy(args.obsidian_root, digest_path, project_dir, candidates, args.obsidian_date or None)
        obsidian_dir = str(obsidian_target)
        email_body_path = obsidian_target / "邮件执行摘要.md"

    email_recipients = normalize_email_recipients(args.email_to)
    if email_recipients:
        attachments = collect_email_attachments(project_dir, email_body_path)
        write_email_manifest(project_dir, email_body_path, attachments, email_recipients)
        send_digest_email(email_body_path, email_recipients, attachments=attachments)

    print(json.dumps({"project_dir": str(project_dir), "refs_raw": str(raw_path), "digest": str(digest_path), "interactive_html": str(html_path), "reading_pdf": str(reading_pdf_path), "email_summary": str(email_body_path), "obsidian_report": str((Path(obsidian_dir) / "文献雷达汇报.md") if obsidian_dir else digest_path), "obsidian_dir": obsidian_dir, "count": len(candidates), "excluded_doi_count": len(excluded_dois), "excluded_title_count": len(excluded_titles)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
