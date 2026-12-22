"""Small-corpus BM25 ranking shared by chat and offline evaluation."""
from dataclasses import dataclass
import math
import re
from collections import Counter
from statistics import mean

STOP = set("""
a an the is am are was were be it i me my you your we can could would should
how what when why where who to of in on at for with by and or do does did
get tell about please want need know have has been that this if will may
policy policies supportflow mean details help work see share
""".split())
FORMS = {
    "refunds": "refund", "requests": "request", "tickets": "ticket",
    "customers": "customer", "charges": "charge", "charged": "charge",
    "twice": "duplicate", "submitting": "submit", "submitted": "submit",
    "submission": "submit", "guaranteed": "guarantee", "initially": "initial",
    "verified": "verify", "verifies": "verify", "passwords": "password",
    "agent": "human", "representative": "human", "transactions": "transaction",
}


def corpus(directory):
    passages, seen, duplicates = {}, {}, {}
    for path in sorted(directory.glob("*.txt")):
        text = path.read_text(encoding="utf-8").strip()
        if text in seen:
            duplicates[path.name] = seen[text]
            continue
        seen[text] = path.name
        parts = re.split(r"\n\s*\n", text)
        if len(parts) > 1 and (parts[0].istitle() or parts[0].isupper()) and not parts[0].endswith((".", "!", "?")):
            parts = parts[1:]
        for i, paragraph in enumerate(parts, 1):
            if not paragraph:
                continue
            passages[f"{path.stem}:{i}"] = paragraph
    return passages, duplicates


def terms(text):
    return [FORMS.get(t, t) for t in re.findall(r"[a-z0-9]+", text.lower())
            if t not in STOP]


def build_ranker(passages):
    docs = {key: Counter(terms(value)) for key, value in passages.items()}
    df = Counter(term for doc in docs.values() for term in doc)
    avg = (mean(sum(doc.values()) for doc in docs.values()) if docs else 0) or 1
    idf = {t: math.log(1 + (len(docs) - n + .5) / (n + .5)) for t, n in df.items()}

    def rank(query):
        wanted = set(terms(query))
        tokens = sorted(wanted & idf.keys())
        # A topic match alone cannot establish a price, deadline or other detail.
        if not tokens or len(tokens) < len(wanted) / 2:
            return []
        scores = {}
        for key, doc in docs.items():
            norm = 1.2 * (.25 + .75 * sum(doc.values()) / avg)
            score = sum(idf[t] * doc[t] * 2.2 / (doc[t] + norm) for t in tokens)
            if score and len(doc.keys() & wanted) >= min(2, len(wanted)):
                scores[key] = score
        return sorted(scores, key=lambda key: (-scores[key], key))

    return rank


REFUSAL = "I couldn't verify that from SupportFlow's policies. Please contact support for clarification."


def lookup(directory, query):
    passages, _ = corpus(directory)
    keys = build_ranker(passages)(query)[:3]
    return {"success": True, "results": [
        {"source": key, "content": passages[key]} for key in keys
    ]}


def explicit_policy(message):
    return bool(re.search(
        r"\b(polic(?:y|ies)|rules?|guarantee\w*|subscriptions?|"
        r"pricing|fees?|passwords?|human assistance|private information|"
        r"otp|money back|real person|case reference)\b",
        message, re.I
    ))


def policy_question(message):
    return explicit_policy(message) or bool(
        re.search(r"\b(refunds?|tickets?|account|eligible|eligibility)\b", message, re.I)
        and re.search(r"\b(can|should|how|why|does|when|what|will|are)\b", message, re.I))


REVIEW_COMMAND = "Request human review"
OFFER = f'Reply "{REVIEW_COMMAND}" to open a support ticket and share your last question with support.'


@dataclass(frozen=True)
class Decision:
    reason: str
    answer: str = REFUSAL

    @property
    def confidence(self):
        return "high" if self.reason == "verified" else "low"


def assess(directory, message, evidence, *, retrieval_failed=False):
    """Only render complete current paragraphs retrieved for this turn."""
    if retrieval_failed:
        return Decision("lookup_error")
    try:
        passages, _ = corpus(directory)
        if not passages:
            return Decision("empty_corpus")
        current = [{"source": key, "content": passages[key]}
                   for key in build_ranker(passages)(message)[:3]]
    except (OSError, UnicodeError):
        return Decision("lookup_error")
    if not current:
        return Decision("no_match")
    if current[0] not in evidence:
        return Decision("unverified_source")
    # Require all substantive terms across the passages being quoted.
    remaining = set(terms(message))
    if len(remaining) < 2:
        return Decision("vague_query")
    excerpts = []
    for match in current:
        if match not in evidence:
            continue
        covered = remaining.intersection(terms(match["content"]))
        if covered:
            excerpts.append(f'{match["content"]} [{match["source"]}]')
            remaining -= covered
        if not remaining:
            return Decision("verified", "\n\n".join(excerpts))
    return Decision("partial_evidence")


def verified_answer(directory, message, evidence):
    return assess(directory, message, evidence).answer
