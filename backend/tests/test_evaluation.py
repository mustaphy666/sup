import pytest

from evaluate_retrieval import build_ranker, corpus, evaluate, metrics


def test_metrics_count_distinct_hits_and_preserve_rank():
    assert metrics(["wrong", "a", "a"], {"a", "b"}, 3) == {
        "precision@3": 1 / 3, "recall@3": .5, "mrr@3": .5,
    }
    assert metrics(["a"], {"a"}, 3)["precision@3"] == 1 / 3
    assert not any(metrics([], {"a"}, 3).values())


def test_duplicate_documents_and_ties(tmp_path):
    for name in ("b", "a"):
        (tmp_path / f"{name}.txt").write_text("Heading\n\nhello\n\nhello")
    passages, duplicates = corpus(tmp_path)
    assert duplicates == {"b.txt": "a.txt"}
    rank = build_ranker(passages)
    assert rank("HELLO") == ["a:1", "a:2"]
    assert rank("missing") == []


def test_saved_quotes_require_relevant_retrieved_evidence():
    result = evaluate({
        "ticket": {"source": "account_policy:5", "quote": "Support tickets are assigned a unique ticket ID and initially have an open status."},
        "pending": {"source": "refund_policy:4", "quote": "instantly approved"},
        "privacy": {"source": "account_policy:5", "quote": "Support tickets are assigned a unique ticket ID and initially have an open status."},
        "credentials": {"source": "account_policy:6", "quote": ""},
    })
    assert result["exact_quote_checks"] == {
        "ticket": True, "pending": False, "privacy": False, "credentials": False,
    }
    partial = evaluate({"ticket": {"source": "account_policy:5", "quote": "unique ticket ID"}})
    assert not partial["exact_quote_checks"]["ticket"]
    with pytest.raises(ValueError):
        evaluate({"unknown": {}})


def test_policy_retrieval_baseline():
    result = evaluate()
    assert result["macro"]["recall@3"] == 1
    assert result["macro"]["precision@1"] == 1
    assert result["answerable_with_evidence"] == 10
    assert result["unanswerable_refused"] == 2
    assert not any(result["unanswerable_candidates"].values())
