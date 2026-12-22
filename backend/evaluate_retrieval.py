"""Offline paragraph retrieval baseline. No application or provider imports."""
import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns

POLICIES = Path(__file__).parent / "data" / "knowledge"
# Passage numbers exclude the policy heading.
CASES = {
    "privacy": ("Can other customers see my private account information?", {"account_policy:3"}),
    "verification": ("What is verified before accessing account-specific details?", {"account_policy:2"}),
    "credentials": ("Should I share passwords or payment card numbers?", {"account_policy:6"}),
    "ticket": ("What is the initial status of my ticket ID?", {"account_policy:5"}),
    "escalation": ("When can I get human assistance?", {"account_policy:4"}),
    "duplicate": ("I was charged twice for a repeated payment. What information should I provide?",
                  {"refund_policy:3", "refund_policy:6"}),
    "pending": ("Why is my refund pending?", {"refund_policy:4"}),
    "approval": ("Is every refund guaranteed to be approved?", {"refund_policy:8"}),
    "submission": ("Does submitting a refund request mean it is completed?", {"refund_policy:5"}),
    "ineligible": ("Who can help if my transaction is not eligible?", {"refund_policy:7"}),
}
UNANSWERABLE = ("How much does a subscription cost?", "Where is my parcel?")


def corpus(directory):
    passages, seen, duplicates = {}, {}, {}
    for path in sorted(directory.glob("*.txt")):
        text = path.read_text(encoding="utf-8").strip()
        if text in seen:
            duplicates[path.name] = seen[text]
            continue
        seen[text] = path.name
        for i, paragraph in enumerate(re.split(r"\n\s*\n", text)[1:], 1):
            passages[f"{path.stem}:{i}"] = paragraph
    return passages, duplicates


def terms(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def build_ranker(passages):
    docs = {key: Counter(terms(value)) for key, value in passages.items()}
    df = Counter(term for doc in docs.values() for term in doc)
    avg = mean(sum(doc.values()) for doc in docs.values())
    idf = {t: math.log(1 + (len(docs) - n + .5) / (n + .5)) for t, n in df.items()}

    def rank(query):
        tokens = sorted(set(terms(query)) & idf.keys())
        scores = {}
        for key, doc in docs.items():
            norm = 1.2 * (.25 + .75 * sum(doc.values()) / avg)
            score = sum(idf[t] * doc[t] * 2.2 / (doc[t] + norm) for t in tokens)
            if score:
                scores[key] = score
        return sorted(scores, key=lambda key: (-scores[key], key))

    return rank


def metrics(ranked, relevant, k):
    top = ranked[:k]
    hits = len(set(top) & relevant)
    return {
        f"precision@{k}": hits / k,
        f"recall@{k}": hits / len(relevant),
        f"mrr@{k}": next((1 / i for i, key in enumerate(top, 1) if key in relevant), 0),
    }


def evaluate(quotes=None):
    passages, duplicates = corpus(POLICIES)
    missing = set.union(*(labels for _, labels in CASES.values())) - passages.keys()
    if missing:
        raise ValueError(f"Missing labeled passages: {missing}")
    rank = build_ranker(passages)
    rows, times = {}, []
    for key, (query, labels) in CASES.items():
        start = perf_counter_ns()
        top = rank(query)[:3]
        times.append((perf_counter_ns() - start) / 1e6)
        rows[key] = {"query": query, "expected": sorted(labels), "top": top,
                     "scores": metrics(top, labels, 1) | metrics(top, labels, 3)}
    report = {
        "baseline": "BM25 paragraphs", "duplicates": duplicates,
        "passages": len(passages), "cases": rows,
        "macro": {name: mean(row["scores"][name] for row in rows.values())
                  for name in next(iter(rows.values()))["scores"]},
        "rank_ms": {"median": median(times), "max": max(times)},
        "unanswerable_candidates": {q: rank(q)[:3] for q in UNANSWERABLE},
    }
    if quotes is not None:
        if not isinstance(quotes, dict) or not quotes or quotes.keys() - rows.keys():
            raise ValueError("Expected a nonempty mapping of known case IDs to citations")
        checks = {}
        for key, citation in quotes.items():
            source, quote = citation["source"], citation["quote"]
            checks[key] = (source in rows[key]["top"] and source in CASES[key][1]
                           and bool(quote.strip()) and quote in passages[source])
        report["exact_quote_checks"] = checks
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quotes", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(json.loads(args.quotes.read_text(encoding="utf-8"))
                              if args.quotes else None), indent=2))
