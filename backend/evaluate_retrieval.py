"""Offline paragraph retrieval baseline. No provider imports."""
import argparse
import json
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns

from app.rag.policy import REFUSAL, build_ranker, corpus, lookup, verified_answer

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


# Keep the initial development set stable for before/after comparisons.
EXTRA_CASES = {
    "double_debit": ("I was billed twice. Can I get my money back?", {"refund_policy:3"}),
    "pin": ("Is it safe to send my OTP here?", {"account_policy:6"}),
    "handoff": ("Can a real person help when the bot gets stuck?", {"account_policy:4"}),
    "case_number": ("Will I receive a case reference?", {"account_policy:5"}),
    "payment_wait": ("Is my money back as soon as I submit the request?", {"refund_policy:5"}),
    "topics": ("Can I contact SupportFlow regarding subscription issues?", {"account_policy:1"}),
    "identity": ("Who verifies customer information before accessing my account?", {"account_policy:2"}),
    "disclosure": ("Does SupportFlow disclose private information to other customers?", {"account_policy:3"}),
    "unresolved": ("Can support create a ticket if an issue cannot be resolved?", {"account_policy:4"}),
    "open": ("Are tickets initially open?", {"account_policy:5"}),
    "cards": ("Should I provide full payment card numbers?", {"account_policy:6"}),
    "otp": ("Should I provide one-time passwords?", {"account_policy:6"}),
    "completed": ("Can I request a refund for eligible completed transactions?", {"refund_policy:1"}),
    "review": ("Are refund requests reviewed after submission?", {"refund_policy:2"}),
    "accident": ("Are accidental duplicate charges eligible for a refund?", {"refund_policy:3"}),
    "processing": ("Do refunds remain pending until processed?", {"refund_policy:4"}),
    "assumption": ("Should I assume a submitted refund has been completed?", {"refund_policy:5"}),
    "proof": ("What transaction information should I provide for a duplicate charge?", {"refund_policy:6"}),
    "denied": ("Can I contact support if a transaction is not eligible?", {"refund_policy:7"}),
    "promise": ("Does SupportFlow guarantee every refund request will be approved?", {"refund_policy:8"}),
}
EXTRA_UNKNOWN = (
    "Are refunds guaranteed within 24 hours?", "What is the maximum refund amount?",
    "Can I pay my subscription in euros?", "What is the ticket response deadline?",
    "Can I cancel my subscription?", "Does a refund include shipping fees?",
    "Where is the nearest office?", "What is my account password reset link?",
    "Shipping policy?", "How much does human assistance cost?",
)


def challenge_report(passages, rank):
    cases = {}
    for key, (query, labels) in EXTRA_CASES.items():
        if not labels <= passages.keys():
            raise ValueError(f"Missing passage for {key}")
        top = rank(query)[:3]
        reply = verified_answer(POLICIES, query, lookup(POLICIES, query)["results"])
        cases[key] = {
            "query": query, "expected": sorted(labels), "top": top,
            "cited_expected": all(f"[{label}]" in reply for label in labels),
            "scores": metrics(top, labels, 1) | metrics(top, labels, 3),
        }
    refused = [query for query in EXTRA_UNKNOWN
               if verified_answer(POLICIES, query, lookup(POLICIES, query)["results"]) == REFUSAL]
    return {
        "cases": cases,
        "macro": {name: mean(row["scores"][name] for row in cases.values())
                  for name in next(iter(cases.values()))["scores"]},
        "expected_citations": sum(row["cited_expected"] for row in cases.values()),
        "missed_citations": [key for key, row in cases.items() if not row["cited_expected"]],
        "answerable_count": len(cases),
        "unsupported_count": len(EXTRA_UNKNOWN),
        "unsupported_refused": len(refused),
        "unsupported_accepted": [q for q in EXTRA_UNKNOWN if q not in refused],
    }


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
    def answered(query):
        evidence = lookup(POLICIES, query)["results"]
        return verified_answer(POLICIES, query, evidence) != REFUSAL

    report["answerable_with_evidence"] = sum(answered(q) for q, _ in CASES.values())
    report["unanswerable_refused"] = sum(not answered(q) for q in UNANSWERABLE)
    report["challenge"] = challenge_report(passages, rank)
    if quotes is not None:
        all_rows = rows | report["challenge"]["cases"]
        if not isinstance(quotes, dict) or not quotes or quotes.keys() - all_rows.keys():
            raise ValueError("Expected a nonempty mapping of known case IDs to citations")
        checks = {}
        for key, citation in quotes.items():
            if not isinstance(citation, dict):
                raise ValueError("Each citation needs a source and quote")
            source, quote = citation.get("source"), citation.get("quote")
            checks[key] = (source in all_rows[key]["top"] and source in all_rows[key]["expected"]
                           and quote == passages[source])
        report["exact_quote_checks"] = checks
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quotes", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(json.loads(args.quotes.read_text(encoding="utf-8"))
                              if args.quotes else None), indent=2))
