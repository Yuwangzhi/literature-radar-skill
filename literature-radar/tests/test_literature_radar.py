import json
import gzip
import sys
from pathlib import Path
from datetime import date

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import literature_radar  # noqa: E402

from literature_radar import (  # noqa: E402
    build_run_status,
    build_targeted_topics,
    candidate_from_openalex_work,
    collect_file_exclusions,
    discover_daily_mix,
    is_accepted_or_published_candidate,
    extract_ojs_pdf_url_from_html,
    maybe_decompress_response,
    is_arxiv_like,
    load_default_venue_rules,
    normalize_doi,
    select_candidates,
    select_candidates_with_exclusions,
    write_refs_raw,
    heuristic_summary,
    load_venue_targets,
    load_exclusion_file,
    resolve_arxiv_fallbacks,
    build_openalex_params,
    select_diverse_candidates,
    select_family_balanced_candidates,
    ensure_venue_group_coverage,
    daily_required_venue_groups,
    build_weekday_focus_topics,
    weekday_focus_venues,
    sort_candidates_for_mode,
    domain_relevance_score,
    research_priority_tier,
    research_priority_label,
    venue_rules_from_targets,
    write_email_summary,
    write_interactive_html,
    write_obsidian_copy,
    write_report,
)


def test_normalize_doi_strips_wrappers_urls_and_fullwidth_slash():
    assert normalize_doi("{https://doi.org/10.1145／3774904.3792829}.") == "10.1145/3774904.3792829"


def test_daily_defaults_request_fifteen_papers():
    assert literature_radar.DAILY_LATEST_LIMIT == 11
    assert literature_radar.DAILY_CLASSIC_LIMIT == 4


def test_sunday_weekday_focus_adds_core_conferences_and_tkde_tnnls():
    run_date = date(2026, 7, 5)  # Sunday in Asia/Shanghai automation context.

    assert weekday_focus_venues(run_date) == (
        "NeurIPS/NIPS",
        "WWW/The Web Conference",
        "ICML",
        "ICLR",
        "TKDE",
        "TNNLS",
    )
    topics = build_weekday_focus_topics(run_date)
    joined = "\n".join(topics)
    assert "NeurIPS/NIPS financial time series forecasting" in joined
    assert "WWW/The Web Conference financial time series multi-agent systems" in joined
    assert "TKDE LLM agents for financial time series" in joined
    assert "TNNLS multi-agent stock market prediction" in joined


def test_daily_required_venue_groups_always_include_nips_www_icml_iclr():
    labels = [label for label, _ in daily_required_venue_groups(date(2026, 7, 1))]

    assert labels[:4] == ["NeurIPS/NIPS", "WWW/The Web Conference", "ICML", "ICLR"]


def test_is_arxiv_like_rejects_arxiv_doi_and_host():
    assert is_arxiv_like({"doi": "10.48550/arXiv.2501.13041", "official_url": "https://arxiv.org/pdf/2501.13041"})
    assert not is_arxiv_like({"doi": "10.1145/3774904.3792829", "official_url": "https://dl.acm.org/doi/10.1145/3774904.3792829"})


def test_accepted_only_filter_rejects_review_and_arxiv_only_candidates():
    accepted = {
        "doi": "10.1145/3774904.3792829",
        "title": "Accepted financial time series forecasting paper",
        "venue": "Proceedings of the ACM Web Conference 2026",
        "venue_bucket": "ccf-a",
        "accepted_by_rule": True,
        "official_url": "https://dl.acm.org/doi/10.1145/3774904.3792829",
    }
    under_review = dict(accepted, title="Financial time series forecasting under review", status="under review")
    arxiv_only = {
        "doi": "10.48550/arXiv.2501.13041",
        "title": "Financial time series forecasting graph model",
        "venue": "arXiv",
        "accepted_by_rule": True,
        "official_url": "https://arxiv.org/abs/2501.13041",
        "arxiv_fallback": True,
    }

    assert is_accepted_or_published_candidate(accepted)
    assert not is_accepted_or_published_candidate(under_review)
    assert not is_accepted_or_published_candidate(arxiv_only)


def test_openalex_candidate_uses_official_location_and_venue_rules():
    rules = load_default_venue_rules()
    work = {
        "id": "https://openalex.org/W123",
        "doi": "https://doi.org/10.1145/3774904.3792829",
        "title": "Delay-Aware Graph Neural Stochastic Differential Equations for Financial Time Series Modeling and Forecasting",
        "publication_date": "2026-04-13",
        "publication_year": 2026,
        "primary_location": {
            "landing_page_url": "https://dl.acm.org/doi/10.1145/3774904.3792829",
            "pdf_url": None,
            "source": {"display_name": "Proceedings of the ACM Web Conference 2026"},
        },
        "authorships": [
            {"author": {"display_name": "Zhongxi Chen"}},
            {"author": {"display_name": "Dawei Cheng"}},
        ],
    }

    candidate = candidate_from_openalex_work(work, "financial time series graph", rules)

    assert candidate["doi"] == "10.1145/3774904.3792829"
    assert candidate["official_url"] == "https://dl.acm.org/doi/10.1145/3774904.3792829"
    assert candidate["venue_bucket"] == "ccf-a"
    assert candidate["source_family"] == "ccf-a-data-conf"
    assert candidate["accepted_by_rule"] is True


def test_venue_target_loader_reads_required_groups():
    targets = load_venue_targets()

    assert set(targets["groups"]) >= {"ccf-a-data-conf", "ccf-a-ai-ml-conf", "ccf-a-journals", "cas-top-q1-q2", "arxiv"}
    assert any("knowledge discovery and data mining" in p for p in targets["groups"]["ccf-a-data-conf"]["patterns"])
    assert any("aaai" in p for p in targets["groups"]["ccf-a-ai-ml-conf"]["patterns"])
    assert any("ieee transactions on neural networks and learning systems" in p for p in targets["groups"]["ccf-a-journals"]["patterns"])
    assert any("international journal of forecasting" in p for p in targets["groups"]["cas-top-q1-q2"]["patterns"])
    assert targets["groups"]["arxiv"]["fallback_only"] is True

    rules = venue_rules_from_targets(targets)
    assert "ccf-a" in rules.buckets
    assert "cas-top-q1-q2" in rules.buckets
    assert "arxiv" not in literature_radar.default_allowed_buckets_from_targets(targets)


def test_build_targeted_topics_queries_each_venue_group():
    targets = load_venue_targets()

    topics = build_targeted_topics(["financial time series forecasting"], targets, max_topics=20)

    assert any("KDD" in topic and "financial time series" in topic for topic in topics)
    assert any("International Journal of Forecasting" in topic for topic in topics)
    assert any("arXiv" in topic for topic in topics)


def test_openalex_candidate_rejects_symposium_false_positive():
    rules = load_default_venue_rules()
    work = {
        "id": "https://openalex.org/W999",
        "doi": "https://doi.org/10.1609/aaaiss.v9i1.42926",
        "title": "FinTruthQA",
        "publication_date": "2026-06-23",
        "publication_year": 2026,
        "primary_location": {
            "landing_page_url": "https://doi.org/10.1609/aaaiss.v9i1.42926",
            "source": {"display_name": "Proceedings of the AAAI Symposium Series"},
        },
        "authorships": [],
    }

    candidate = candidate_from_openalex_work(work, "financial time series", rules)

    assert candidate["accepted_by_rule"] is False
    assert candidate["venue_bucket"] == ""


def test_select_candidates_dedupes_filters_and_limits():
    rules = load_default_venue_rules()
    accepted = {
        "doi": "10.1145/3774904.3792829",
        "title": "Accepted Financial Time Series Forecasting Paper",
        "publication_date": "2026-04-13",
        "official_url": "https://dl.acm.org/doi/10.1145/3774904.3792829",
        "accepted_by_rule": True,
    }
    duplicate = dict(accepted, title="Duplicate title should be dropped")
    arxiv = {
        "doi": "10.48550/arXiv.2501.13041",
        "title": "Arxiv only",
        "publication_date": "2026-04-14",
        "official_url": "https://arxiv.org/abs/2501.13041",
        "accepted_by_rule": True,
    }

    selected = select_candidates([arxiv, accepted, duplicate], rules, limit=5)

    assert [c["title"] for c in selected] == ["Accepted Financial Time Series Forecasting Paper"]


def test_resolve_arxiv_candidate_to_published_version():
    candidate = {
        "doi": "10.48550/arXiv.2501.13041",
        "title": "TimeFilter: Patch-Specific Spatial-Temporal Graph Filtration for Time Series Forecasting",
        "publication_date": "2025-05-20",
        "official_url": "https://arxiv.org/abs/2501.13041",
        "accepted_by_rule": True,
    }

    resolved = resolve_arxiv_fallbacks(
        [candidate],
        lambda c: {
            "doi": "10.5555/published",
            "official_url": "https://proceedings.mlr.press/v267/hu25ac.html",
            "venue": "Proceedings of Machine Learning Research",
        },
    )

    assert resolved[0]["doi"] == "10.5555/published"
    assert resolved[0]["official_url"] == "https://proceedings.mlr.press/v267/hu25ac.html"
    assert resolved[0]["arxiv_replaced"] is True
    assert resolved[0]["arxiv_original_doi"] == "10.48550/arxiv.2501.13041"


def test_keep_arxiv_when_no_published_version_exists():
    candidate = {
        "doi": "10.48550/arXiv.2501.13041",
        "title": "Arxiv only financial time series forecasting graph paper",
        "publication_date": "2025-05-20",
        "official_url": "https://arxiv.org/abs/2501.13041",
        "accepted_by_rule": True,
    }

    resolved = resolve_arxiv_fallbacks([candidate], lambda c: {})

    assert resolved[0]["doi"] == "10.48550/arxiv.2501.13041"
    assert resolved[0]["arxiv_fallback"] is True
    assert select_candidates(resolved, load_default_venue_rules(), limit=1, allowed_buckets=["arxiv"]) == []


def test_write_refs_raw_creates_mode_b_project(tmp_path):
    candidates = [
        {
            "doi": "10.1145/3774904.3792829",
            "title": "Delay-Aware Graph Neural SDE",
            "authors": "Zhongxi Chen, Dawei Cheng",
            "year": 2026,
            "venue": "Proceedings of the ACM Web Conference 2026",
            "official_url": "https://dl.acm.org/doi/10.1145/3774904.3792829",
            "source_query": "financial time series graph",
        }
    ]

    raw_path = write_refs_raw(tmp_path, "daily_test", candidates)
    data = json.loads(raw_path.read_text(encoding="utf-8"))

    assert data["parent_title"] == "Custom batch - daily_test"
    assert data["references"][0]["doi"] == "10.1145/3774904.3792829"
    assert data["references"][0]["unstructured"] == "Delay-Aware Graph Neural SDE"


def test_heuristic_summary_extracts_abstract_and_conclusion_signals():
    text = """
    Abstract
    We propose a market-aware graph neural model for financial time series forecasting.
    The model combines dynamic correlations and temporal state space layers.
    Introduction
    Many stock prediction methods ignore market structure.
    Conclusion
    Experiments on CSI300 and S&P500 show improved risk-adjusted returns.
    Future work will include news and limit-order-book data.
    """

    summary = heuristic_summary(text)

    assert "market-aware graph neural model" in summary["abstract"]
    assert "improved risk-adjusted returns" in summary["findings"]


def test_build_openalex_params_latest_uses_publication_date_filter():
    params = build_openalex_params(
        topic="time series forecasting",
        from_date="2026-06-01",
        to_date="2026-06-26",
        per_topic=10,
        mode="latest",
    )

    assert "from_publication_date:2026-06-01" in params["filter"]
    assert params["sort"] == "publication_date:desc"


def test_build_openalex_params_classic_uses_citation_sort_without_recent_filter():
    params = build_openalex_params(
        topic="time series forecasting",
        from_date="2026-06-01",
        to_date="2026-06-26",
        per_topic=10,
        mode="classic",
    )

    assert "from_publication_date" not in params["filter"]
    assert params["sort"] == "cited_by_count:desc"


def test_sort_candidates_for_classic_prefers_citation_count():
    candidates = [
        {"title": "newer", "publication_date": "2026-01-01", "cited_by_count": 5},
        {"title": "classic", "publication_date": "2018-01-01", "cited_by_count": 500},
    ]

    sorted_candidates = sort_candidates_for_mode(candidates, "classic")

    assert [c["title"] for c in sorted_candidates] == ["classic", "newer"]


def test_domain_relevance_filters_generic_metric_paper():
    generic = {
        "title": "The use of the area under the ROC curve in the evaluation of machine learning algorithms",
        "venue": "Pattern Recognition",
    }
    relevant = {
        "title": "Informer: Beyond Efficient Transformer for Long Sequence Time-Series Forecasting",
        "venue": "Proceedings of the AAAI Conference on Artificial Intelligence",
    }

    assert domain_relevance_score(generic) == 0
    assert domain_relevance_score(relevant) > 0


def test_domain_relevance_recognizes_financial_multi_agent_scope():
    candidate = {
        "title": "金融时序多智能体大模型系统用于股票市场预测",
        "abstract": "We study LLM agents for financial time series and multi-agent stock market prediction.",
        "venue": "Proceedings of the AAAI Conference on Artificial Intelligence",
    }

    assert domain_relevance_score(candidate) >= 6


def test_select_candidates_skips_highly_cited_but_irrelevant_classic():
    rules = load_default_venue_rules()
    generic = {
        "doi": "10.1016/j.patcog.2005.10.010",
        "title": "The use of the area under the ROC curve in the evaluation of machine learning algorithms",
        "venue": "Pattern Recognition",
        "publication_date": "2006-06-01",
        "cited_by_count": 7233,
        "accepted_by_rule": True,
    }
    relevant = {
        "doi": "10.1609/aaai.v35i12.17325",
        "title": "Informer: Beyond Efficient Transformer for Long Sequence Time-Series Forecasting",
        "venue": "Proceedings of the AAAI Conference on Artificial Intelligence",
        "publication_date": "2021-05-18",
        "cited_by_count": 6098,
        "accepted_by_rule": True,
    }

    selected = select_candidates([generic, relevant], rules, limit=3, mode="classic")

    assert [candidate["title"] for candidate in selected] == [relevant["title"]]


def test_select_candidates_honors_allowed_bucket_priority_over_ccf_b():
    rules = load_default_venue_rules()
    candidates = [
        {
            "doi": "10.1609/aaai.v35i5.16523",
            "title": "Graph Neural Network-Based Anomaly Detection in Multivariate Time Series",
            "venue_bucket": "ccf-b",
            "accepted_by_rule": True,
            "publication_date": "2026-06-25",
        },
        {
            "doi": "10.1145/3394486.3403118",
            "title": "Connecting the Dots: Multivariate Time Series Forecasting with Graph Neural Networks",
            "venue_bucket": "ccf-a",
            "accepted_by_rule": True,
            "publication_date": "2020-08-22",
        },
        {
            "doi": "10.1016/j.ins.2025.121887",
            "title": "A top journal paper for time series forecasting with graph neural networks",
            "venue_bucket": "journal-q1-q2-allowlist",
            "accepted_by_rule": True,
            "publication_date": "2026-06-26",
        },
        {
            "doi": "10.48550/arxiv.2407.18519",
            "title": "Temporal-Correlation Graph Pre-trained Network for Stock Forecasting",
            "venue_bucket": "",
            "accepted_by_rule": False,
            "arxiv_fallback": True,
            "publication_date": "2026-06-27",
        },
    ]

    selected = select_candidates_with_exclusions(
        candidates,
        rules,
        limit=3,
        mode="latest",
        allowed_buckets=["ccf-a", "journal-q1-q2-allowlist", "arxiv"],
    )

    assert [candidate["venue_bucket"] or "arxiv" for candidate in selected] == [
        "ccf-a",
        "cas-top-q1-q2",
    ]
    assert all(candidate["venue_bucket"] != "ccf-b" for candidate in selected)
    assert all(not candidate.get("arxiv_fallback") for candidate in selected)


def test_select_diverse_candidates_limits_same_venue_when_possible():
    candidates = [
        {
            "doi": f"10.1145/kdd{i}",
            "title": f"KDD Financial Time Series Forecasting Paper {i}",
            "venue": "KDD",
            "venue_bucket": "ccf-a",
            "accepted_by_rule": True,
            "publication_date": f"2026-06-{27 - i:02d}",
            "domain_relevance_score": 10,
        }
        for i in range(4)
    ] + [
        {
            "doi": "10.1145/www1",
            "title": "WWW Financial Time Series Forecasting Paper",
            "venue": "The Web Conference",
            "venue_bucket": "ccf-a",
            "accepted_by_rule": True,
            "publication_date": "2026-06-20",
            "domain_relevance_score": 10,
        },
        {
            "doi": "10.1145/www2",
            "title": "Second WWW Financial Time Series Forecasting Paper",
            "venue": "The Web Conference",
            "venue_bucket": "ccf-a",
            "accepted_by_rule": True,
            "publication_date": "2026-06-18",
            "domain_relevance_score": 10,
        },
        {
            "doi": "10.5555/icml1",
            "title": "ICML Financial Time Series Forecasting Paper",
            "venue": "ICML",
            "venue_bucket": "ccf-a",
            "accepted_by_rule": True,
            "publication_date": "2026-06-19",
            "domain_relevance_score": 10,
        },
        {
            "doi": "10.5555/icml2",
            "title": "Second ICML Financial Time Series Forecasting Paper",
            "venue": "ICML",
            "venue_bucket": "ccf-a",
            "accepted_by_rule": True,
            "publication_date": "2026-06-17",
            "domain_relevance_score": 10,
        },
    ]

    selected = select_diverse_candidates(candidates, limit=5, max_per_venue=2, min_distinct_venues=3)

    venue_counts = {venue: [c["venue"] for c in selected].count(venue) for venue in {c["venue"] for c in selected}}
    assert len(selected) == 5
    assert max(venue_counts.values()) <= 2
    assert len(venue_counts) >= 3


def test_select_family_balanced_candidates_enforces_conference_and_journal_mix():
    candidates = []
    for index in range(1, 6):
        candidates.append(
            {
                "doi": f"10.1145/kdd{index}",
                "title": f"KDD financial time series forecasting paper {index}",
                "venue": "Proceedings of the ACM SIGKDD Conference on Knowledge Discovery and Data Mining",
                "venue_bucket": "ccf-a",
                "source_family": "ccf-a-data-conf",
            }
        )
    candidates.extend(
        [
            {
                "doi": "10.1609/aaai1",
                "title": "AAAI multivariate time series forecasting paper",
                "venue": "Proceedings of the AAAI Conference on Artificial Intelligence",
                "venue_bucket": "ccf-a",
                "source_family": "ccf-a-ai-ml-conf",
            },
            {
                "doi": "10.48550/iclr1",
                "title": "ICLR time series foundation model paper",
                "venue": "International Conference on Learning Representations",
                "venue_bucket": "ccf-a",
                "source_family": "ccf-a-ai-ml-conf",
            },
            {
                "doi": "10.1109/tkde1",
                "title": "TKDE graph time series forecasting paper",
                "venue": "IEEE Transactions on Knowledge and Data Engineering",
                "venue_bucket": "ccf-a",
                "source_family": "ccf-a-journal",
            },
            {
                "doi": "10.1016/ijf1",
                "title": "International Journal of Forecasting financial time series paper",
                "venue": "International Journal of Forecasting",
                "venue_bucket": "cas-top-q1-q2",
                "source_family": "cas-top-journal",
            },
        ]
    )

    selected = select_family_balanced_candidates(
        candidates,
        limit=5,
        quotas={"ccf-a-data-conf": 1, "ccf-a-ai-ml-conf": 2, "journal": 2},
        max_per_venue=2,
    )

    groups = [literature_radar.source_family_group(candidate) for candidate in selected]
    assert groups.count("ccf-a-data-conf") == 1
    assert groups.count("ccf-a-ai-ml-conf") == 2
    assert groups.count("journal") == 2


def test_ensure_venue_group_coverage_replaces_tail_with_required_venues():
    def candidate(doi, venue, title=None, family="ccf-a-ai-ml-conf"):
        return {
            "doi": doi,
            "title": title or f"{venue} financial time series forecasting paper",
            "venue": venue,
            "venue_bucket": "ccf-a",
            "source_family": family,
            "accepted_by_rule": True,
            "publication_date": "2026-06-20",
        }

    selected = [
        candidate("10.1000/kdd1", "KDD", family="ccf-a-data-conf"),
        candidate("10.1000/kdd2", "KDD", family="ccf-a-data-conf"),
        candidate("10.1000/aaai1", "AAAI"),
        candidate("10.1000/tkde1", "IEEE Transactions on Knowledge and Data Engineering", family="ccf-a-journal"),
    ]
    eligible = selected + [
        candidate("10.1000/neurips1", "NeurIPS"),
        candidate("10.1000/www1", "The Web Conference", family="ccf-a-data-conf"),
        candidate("10.1000/icml1", "International Conference on Machine Learning"),
        candidate("10.1000/iclr1", "International Conference on Learning Representations"),
    ]

    rebalanced = ensure_venue_group_coverage(
        selected,
        eligible,
        required_groups=daily_required_venue_groups(date(2026, 7, 5))[:4],
        limit=4,
        max_per_venue=2,
    )
    venues = "\n".join(candidate["venue"] for candidate in rebalanced)

    assert "NeurIPS" in venues
    assert "The Web Conference" in venues
    assert "International Conference on Machine Learning" in venues
    assert "International Conference on Learning Representations" in venues


def test_load_exclusion_file_reads_dois_and_titles(tmp_path):
    path = tmp_path / "exclude.json"
    path.write_text(
        json.dumps(
            {
                "dois": ["https://doi.org/10.1145/3828164"],
                "titles": ["Time Series Forecasting Methods: A Systematic Review"],
                "references": [{"doi": "10.1609/aaai.v35i12.17325", "title": "Informer"}],
            }
        ),
        encoding="utf-8",
    )

    dois, titles = load_exclusion_file(path)

    assert "10.1145/3828164" in dois
    assert "10.1609/aaai.v35i12.17325" in dois
    assert "time series forecasting methods a systematic review" in titles


def test_collect_file_exclusions_reads_prior_output_tree(tmp_path):
    output = tmp_path / "literature-radar"
    project = output / "2026-06-26"
    project.mkdir(parents=True)
    (project / "prior.md").write_text(
        "- Title: Prior Time Series Forecasting Paper\nDOI: 10.1145/3828164\n",
        encoding="utf-8",
    )

    dois, titles = collect_file_exclusions([output])

    assert "10.1145/3828164" in dois
    assert "prior time series forecasting paper" in titles


def test_select_candidates_honors_excluded_dois_and_titles():
    rules = load_default_venue_rules()
    excluded = {
        "doi": "10.1145/3828164",
        "title": "Time Series Forecasting Methods: A Systematic Review from Classical Models to Deep Learning",
        "publication_date": "2026-06-24",
        "accepted_by_rule": True,
    }
    selected_candidate = {
        "doi": "10.1016/j.engappai.2026.115471",
        "title": "Feature selection methods on deep learning algorithms for stock price forecasting",
        "publication_date": "2026-06-25",
        "accepted_by_rule": True,
    }

    selected = select_candidates(
        [excluded, selected_candidate],
        rules,
        limit=2,
        mode="latest",
    )
    selected_with_exclusion = select_candidates_with_exclusions(
        [excluded, selected_candidate],
        rules,
        limit=2,
        mode="latest",
        excluded_dois={"10.1145/3828164"},
        excluded_titles={"time series forecasting methods a systematic review from classical models to deep learning"},
    )

    assert [candidate["doi"] for candidate in selected] == ["10.1016/j.engappai.2026.115471", "10.1145/3828164"]
    assert [candidate["doi"] for candidate in selected_with_exclusion] == ["10.1016/j.engappai.2026.115471"]


def test_discover_daily_mix_selects_eleven_latest_then_four_nonduplicate_classics(monkeypatch):
    calls = []

    def make_candidate(doi, title, mode, family, venue, bucket="ccf-a"):
        return {
            "doi": doi,
            "title": title,
            "venue": venue,
            "venue_bucket": bucket,
            "source_family": family,
            "accepted_by_rule": True,
            "selection_mode": mode,
            "publication_date": "2026-06-20" if mode == "latest" else "2020-01-01",
            "cited_by_count": 100,
        }

    def fake_discover_raw_candidates(**kwargs):
        calls.append(kwargs)
        if kwargs["mode"] == "latest":
            return [
                make_candidate("10.1000/latest-data1", "Latest financial time series forecasting data conference paper", "latest", "ccf-a-data-conf", "KDD"),
                make_candidate("10.1000/latest-data2", "Latest stock prediction graph Web Conference paper", "latest", "ccf-a-data-conf", "The Web Conference"),
                make_candidate("10.1000/latest-data3", "Latest multi-agent financial forecasting ICDE paper", "latest", "ccf-a-data-conf", "ICDE"),
                make_candidate("10.1000/latest-ai1", "Latest multivariate time series forecasting AAAI paper", "latest", "ccf-a-ai-ml-conf", "AAAI"),
                make_candidate("10.1000/latest-ai2", "Latest time series foundation model ICLR paper", "latest", "ccf-a-ai-ml-conf", "ICLR"),
                make_candidate("10.1000/latest-ai3", "Latest multi-agent reinforcement learning portfolio trading NeurIPS paper", "latest", "ccf-a-ai-ml-conf", "NeurIPS"),
                make_candidate("10.1000/latest-journal1", "Latest TKDE graph time series forecasting paper", "latest", "ccf-a-journal", "IEEE Transactions on Knowledge and Data Engineering"),
                make_candidate("10.1000/latest-journal2", "Latest International Journal of Forecasting financial time series paper", "latest", "cas-top-journal", "International Journal of Forecasting", bucket="cas-top-q1-q2"),
                make_candidate("10.1000/latest-journal3", "Latest TNNLS multivariate time series forecasting paper", "latest", "ccf-a-journal", "IEEE Transactions on Neural Networks and Learning Systems"),
                make_candidate("10.1000/latest-journal4", "Latest TPAMI time series representation learning paper", "latest", "ccf-a-journal", "IEEE Transactions on Pattern Analysis and Machine Intelligence"),
                make_candidate("10.1000/latest-journal5", "Latest Information Sciences financial multi-agent time series paper", "latest", "cas-top-journal", "Information Sciences", bucket="cas-top-q1-q2"),
            ]
        return [
            make_candidate("10.2000/classic-journal", "Classic TKDE time series forecasting graph paper", "classic", "ccf-a-journal", "IEEE Transactions on Knowledge and Data Engineering"),
            make_candidate("10.2000/classic-ai", "Classic ICML time series uncertainty forecasting paper", "classic", "ccf-a-ai-ml-conf", "ICML"),
            make_candidate("10.2000/classic-data", "Classic KDD financial time series forecasting graph paper", "classic", "ccf-a-data-conf", "KDD"),
            make_candidate("10.2000/classic-extra", "Classic multi-agent portfolio trading foundation paper", "classic", "ccf-a-ai-ml-conf", "NeurIPS"),
        ]

    monkeypatch.setattr(literature_radar, "discover_raw_candidates", fake_discover_raw_candidates)

    selected = discover_daily_mix(
        topics=["time series forecasting"],
        from_date=date(2026, 6, 1),
        to_date=date(2026, 6, 27),
        per_topic=10,
        rules=load_default_venue_rules(),
        latest_limit=11,
        classic_limit=4,
    )

    assert [call["mode"] for call in calls] == ["latest", "classic"]
    assert [candidate["selection_mode"] for candidate in selected] == ["latest"] * 11 + ["classic"] * 4
    assert len({candidate["doi"] for candidate in selected}) == 15
    groups = [literature_radar.source_family_group(candidate) for candidate in selected[:11]]
    assert groups.count("ccf-a-data-conf") == 3
    assert groups.count("ccf-a-ai-ml-conf") == 3
    assert groups.count("journal") == 5


def test_write_report_is_chinese_and_includes_pdf_without_reference_manager_status(tmp_path):
    project_dir = tmp_path / "2026-06-27"
    project_dir.mkdir()
    pdf_path = project_dir / "paper.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n")
    (project_dir / "download_report.csv").write_text(
        '"title","doi","status","pdf_path","reason"\n'
        f'"Graph Neural Network-Based Anomaly Detection in Multivariate Time Series","10.1609/aaai.v35i5.16523","downloaded","{pdf_path}","official PDF URL downloaded"\n',
        encoding="utf-8",
    )
    candidates = [
        {
            "title": "Graph Neural Network-Based Anomaly Detection in Multivariate Time Series",
            "doi": "10.1609/aaai.v35i5.16523",
            "year": 2021,
            "publication_date": "2021-05-18",
            "venue": "Proceedings of the AAAI Conference on Artificial Intelligence",
            "authors": "Ailin Deng, Bryan Hooi",
            "official_url": "https://doi.org/10.1609/aaai.v35i5.16523",
            "selection_mode": "classic",
            "cited_by_count": 1140,
            "domain_relevance_score": 18,
        }
    ]

    report_path = write_report(
        project_dir,
        candidates,
        build_run_status(candidates, latest_limit=7, classic_limit=3),
    )

    text = report_path.read_text(encoding="utf-8")
    assert "# 文献雷达汇报 - " in text
    assert "配额状态" in text
    assert "PDF 链接" in text
    assert "导入" not in text
    assert "| # | 论文 | Venue | Bucket | 年份 | PDF | 为什么入选 |" in text
    assert "---\n\n## Paper 1 | **Graph Neural Network-Based Anomaly Detection in Multivariate Time Series**" in text
    assert str(pdf_path) in text
    for heading in (
        "### 中文摘要",
        "### 核心创新",
        "### 方法细节",
        "### 实验设置",
        "### 主要结论",
        "### 局限性",
        "### 对我未来工作的启发",
        "### 可延伸 Future Work",
        "### 和我课题的关系",
    ):
        assert heading in text
    assert "Graph Neural Network-Based Anomaly Detection" in text


def test_write_obsidian_copy_creates_report_and_per_paper_cards(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    pdf_dir = project_dir / "pdfs"
    pdf_dir.mkdir()
    pdf_path = pdf_dir / "paper.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n")
    for filename in ("candidates.json", "refs_raw.json", "download_report.csv"):
        (project_dir / filename).write_text("stub", encoding="utf-8")
    report_path = project_dir / "digest.md"
    report_path.write_text("# 文献雷达汇报\n", encoding="utf-8")
    candidates = [
        {
            "title": "From Tweets to Polls: Linking Text Sentiment to Public Opinion Time Series",
            "doi": "10.1609/icwsm.v4i1.14031",
            "year": 2010,
            "venue": "Proceedings of the International AAAI Conference on Web and Social Media",
            "authors": "Brendan O'Connor, Ramnath Balasubramanyan, Bryan Routledge, Noah A. Smith",
            "official_url": "https://doi.org/10.1609/icwsm.v4i1.14031",
            "selection_mode": "classic",
        }
    ]

    write_interactive_html(project_dir, candidates, build_run_status(candidates))
    (project_dir / "文献雷达阅读版.pdf").write_bytes(b"%PDF-1.4\n")
    write_email_summary(project_dir, candidates, build_run_status(candidates))
    target = write_obsidian_copy(tmp_path / "vault", report_path, project_dir, candidates, "2026-06-27")

    assert target == tmp_path / "vault" / "每日自动爬取" / "2026-06-27"
    assert (target / "文献雷达汇报.md").exists()
    assert (target / "文献雷达交互报告.html").exists()
    assert (target / "文献雷达阅读版.pdf").exists()
    assert (target / "邮件执行摘要.md").exists()
    assert (target / "文献批注.md").exists()
    assert (target / "_运行数据" / "digest.md").exists()
    assert (target / "_运行数据" / "candidates.json").exists()
    assert not (target / "digest.md").exists()
    assert not (target / "candidates.json").exists()
    assert (target / "论文卡片").is_dir()
    cards = list((target / "论文卡片").glob("*.md"))
    assert len(cards) == 1
    assert "可延伸 Future Work" in cards[0].read_text(encoding="utf-8")


def test_extract_ojs_pdf_url_from_html_resolves_relative_download_link():
    html = '<a class="obj_galley_link pdf" href="/index.php/AAAI/article/download/16523/16330">PDF</a>'

    assert extract_ojs_pdf_url_from_html(html, "https://ojs.aaai.org/index.php/AAAI/article/view/16523") == (
        "https://ojs.aaai.org/index.php/AAAI/article/download/16523/16330"
    )


def test_extract_ojs_pdf_url_from_html_reads_citation_pdf_meta():
    html = '<meta name="citation_pdf_url" content="https://ojs.aaai.org/index.php/AAAI/article/download/16523/16330"/>'

    assert extract_ojs_pdf_url_from_html(html, "https://ojs.aaai.org/index.php/AAAI/article/view/16523") == (
        "https://ojs.aaai.org/index.php/AAAI/article/download/16523/16330"
    )


def test_maybe_decompress_response_handles_gzip_ojs_html():
    html = b'<a href="/index.php/AAAI/article/download/16523/16330">PDF</a>'

    assert maybe_decompress_response(gzip.compress(html), "text/html; charset=utf-8").startswith(b"<a href")


def test_default_topics_cover_finllm_agentic_quant_research_line():
    joined = "\n".join(literature_radar.DEFAULT_TOPICS).lower()

    for keyword in (
        "financial large language models",
        "multi-agent financial trading",
        "alpha mining",
        "cross-sectional quantitative trading",
        "risk-aware portfolio management",
        "memory reflection trading agents",
        "tool-augmented multimodal financial agents",
        "regime-aware factor selection",
        "factor-to-execution closed-loop",
        "live trading evaluation",
    ):
        assert keyword in joined


def test_domain_relevance_recognizes_finllm_alpha_and_execution_scope():
    candidates = [
        {"title": "LLM-driven alpha mining and factor discovery for quantitative investment"},
        {"title": "Regime-aware factor selection with risk-constrained portfolio execution"},
        {"title": "Memory and reflection trading agents with live trading evaluation"},
    ]

    assert all(literature_radar.domain_relevance_score(item) >= 4 for item in candidates)


def test_weekday_focus_small_limit_still_covers_every_sunday_venue():
    topics = build_weekday_focus_topics(date(2026, 7, 12), max_topics=6)

    assert len(topics) == 6
    assert all(any(topic.startswith(venue) for topic in topics) for venue in weekday_focus_venues(date(2026, 7, 12)))


def test_parse_args_accepts_weekday_topic_limit():
    args = literature_radar.parse_args(["--max-weekday-topics", "6"])

    assert args.max_weekday_topics == 6


def test_email_recipients_support_repeated_and_delimited_values():
    args = literature_radar.parse_args(
        [
            "--email-to",
            "owner@example.com, second@example.com",
            "--email-to",
            "OWNER@example.com;third@example.com",
        ]
    )

    assert literature_radar.normalize_email_recipients(args.email_to) == [
        "owner@example.com",
        "second@example.com",
        "third@example.com",
    ]


def test_email_manifest_records_all_recipients(tmp_path):
    body = tmp_path / "邮件执行摘要.md"
    body.write_text("summary", encoding="utf-8")

    manifest_path = literature_radar.write_email_manifest(
        tmp_path,
        body,
        [],
        ["owner@example.com", "second@example.com"],
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["recipients"] == ["owner@example.com", "second@example.com"]


def test_expanded_summary_prefers_candidate_pdf_based_summary_fields():
    candidate = {
        "title": "Accepted FinLLM paper",
        "summary_zh": {
            "one_line": "来自 PDF 的中文摘要。",
            "innovation": "来自 PDF 的创新。",
            "method_detail": "来自 PDF 的方法。",
            "experiments": "来自 PDF 的实验。",
            "findings": "来自 PDF 的结论。",
            "limitations": "来自 PDF 的局限。",
            "inspiration": "来自 PDF 的启发。",
            "future_work": "来自 PDF 的未来工作。",
            "relation": "来自 PDF 的课题关系。",
        },
    }

    summary = literature_radar.expanded_paper_summary_zh(candidate)
    assert summary["one_line"] == "来自 PDF 的中文摘要。"
    assert summary["method_detail"] == "来自 PDF 的方法。"


def test_research_priority_puts_financial_multi_agent_before_supporting_time_series():
    financial_multi_agent = {"title": "Multi-agent financial trading with portfolio risk control"}
    finance_core = {"title": "LLM-driven alpha factor discovery for quantitative investment"}
    general_multi_agent = {"title": "Memory and communication for collaborative LLM agents"}
    financial_time_series = {"title": "Financial time series forecasting with transformers"}
    general_time_series = {"title": "A foundation model for multivariate time series forecasting"}

    assert research_priority_tier(financial_multi_agent) == 0
    assert research_priority_tier(finance_core) == 1
    assert research_priority_tier(general_multi_agent) == 2
    assert research_priority_tier(financial_time_series) == 3
    assert research_priority_tier(general_time_series) == 3
    assert research_priority_label(financial_multi_agent).startswith("P0")


def test_sort_candidates_prefers_research_priority_before_recency():
    candidates = [
        {"title": "New time series forecasting paper", "publication_date": "2026-07-01", "venue_bucket": "ccf-a"},
        {"title": "Older multi-agent financial trading paper", "publication_date": "2025-07-01", "venue_bucket": "ccf-a"},
    ]

    ordered = sort_candidates_for_mode(candidates, "latest", allowed_buckets=["ccf-a"])

    assert ordered[0]["title"].startswith("Older multi-agent financial")


def test_interactive_html_is_self_contained_and_supports_comments_and_filters(tmp_path):
    project_dir = tmp_path / "2026-07-13"
    project_dir.mkdir()
    candidates = [
        {
            "title": "Multi-Agent Financial Trading with Risk Control",
            "doi": "10.1000/example",
            "venue": "NeurIPS",
            "year": 2026,
            "selection_mode": "latest",
            "accepted_by_rule": True,
            "summary_zh": {
                "one_line": "研究金融多智能体风险控制。",
                "innovation": "把协作决策和CVaR统一起来。",
                "method_detail": "由分析师、交易员和风险经理协作。",
                "experiments": "在股票市场滚动回测。",
                "findings": "费用后风险调整收益提升。",
                "limitations": "尚未进行实盘验证。",
                "inspiration": "可作为风险Agent基线。",
                "future_work": "加入真实滑点。",
                "relation": "直接对应金融多智能体主线。",
            },
        }
    ]

    html_path = write_interactive_html(project_dir, candidates, build_run_status(candidates))
    text = html_path.read_text(encoding="utf-8")

    assert "Multi-Agent Financial Trading with Risk Control" in text
    assert "<h1>文献雷达</h1>" in text
    assert "检索日期" in text
    assert "本次检索所用关键词" in text
    assert "YWZ 文献雷达" not in text
    assert "accepted-only" not in text
    assert 'id="searchInput"' in text
    assert "localStorage" in text
    assert "exportCommentsMarkdown" in text
    assert "文献批注" in text
    assert "https://cdn" not in text


def test_email_summary_is_shorter_than_full_report_and_highlights_top_papers(tmp_path):
    project_dir = tmp_path / "2026-07-13"
    project_dir.mkdir()
    candidates = [
        {
            "title": "Multi-Agent Financial Trading with Risk Control",
            "venue": "NeurIPS",
            "year": 2026,
            "selection_mode": "latest",
            "domain_relevance_score": 20,
            "summary_zh": {"one_line": "连接多智能体交易与风险控制。", "relation": "主线论文。"},
        }
    ]
    report = write_report(project_dir, candidates, build_run_status(candidates))
    summary = write_email_summary(project_dir, candidates, build_run_status(candidates))

    summary_text = summary.read_text(encoding="utf-8")
    assert "今日最值得阅读" in summary_text
    assert "Multi-Agent Financial Trading with Risk Control" in summary_text
    assert "完整交互报告" in summary_text
    assert len(summary_text) < len(report.read_text(encoding="utf-8"))
