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
safe here receive bot abeg dem wan una dey don wetin fit oga biko
policy policies supportflow mean details help work see share
""".split())
FORMS = {
    "refunds": "refund", "requests": "request", "tickets": "ticket",
    "customers": "customer", "charges": "charge", "charged": "charge",
    "twice": "duplicate", "submitting": "submit", "submitted": "submit",
    "submission": "submit", "guaranteed": "guarantee", "initially": "initial",
    "verified": "verify", "verifies": "verify", "passwords": "password",
    "billed": "charge", "debited": "charge", "debit": "charge", "deducted": "charge",
    "transfers": "transfer", "reversals": "reversal",
    "send": "provide", "double": "duplicate",
    "agent": "human", "representative": "human", "transactions": "transaction",
}


# Everyday wording mapped to the vocabulary the policies use.
PHRASES = [(re.compile(pattern), value) for pattern, value in (
    (r"\b(?:(?:get|collect) )?(?:my |the )?money back\b", "refund"),
    (r"\b(?:two times|2 times|2x)\b", "duplicate"),
    (r"\b(?:otp|one time pin)s?\b", "one time password"),
    (r"\b(?:real person|human being)\b", "human assistance"),
    (r"\bcase (?:reference|number)\b", "ticket id"),
    (r"\bgets? stuck\b", "cannot resolved"),
    (r"\bas soon as\b", "completed"),
)]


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
    text = " ".join(re.findall(r"[a-z0-9]+", text.lower()))
    for pattern, value in PHRASES:
        text = pattern.sub(value, text)
    return [FORMS.get(t, t) for t in text.split() if t not in STOP]


def overview(passages, message):
    """Every paragraph of one policy, when the customer asks for it by name."""
    if not re.search(r"\b(?:polic(?:y|ies)|rules?)\b", message, re.I):
        return []
    wanted = set(terms(message)) - {"rule", "rules"}
    if len(wanted) != 1:
        return []
    return [key for key in passages if key.split(":")[0] == f"{next(iter(wanted))}_policy"]


OWN_DATA = {
    "account": {"subscription", "plan", "current", "currently", "account", "active", "status", "which"},
    "refund": {"refund", "request", "transaction", "charge", "duplicate", "payment"},
    "transfer": {"transfer", "failed", "fail", "reversed", "reverse", "reversal", "money", "charge",
                 "pending", "status", "account", "back", "refund", "yet", "still", "not", "enter"},
}


def own_data_question(message, kind):
    """True only when the whole message is about the customer's own records."""
    if not re.search(r"\b(?:my|i|i'm|me)\b", message, re.I) or re.search(
        r"\b(?:polic\w*|rules?|cost|price|fees?)\b"
        + ("" if kind == "transfer" else r"|\b(?:when|how)\b"), message, re.I
    ):
        return False
    text = re.sub(r"\bTXN\w+|[$₦£€]?\d[\d,.]*", " ", message, flags=re.I)
    return set(terms(text)) <= OWN_DATA[kind]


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
    keys = overview(passages, query) or build_ranker(passages)(query)[:3]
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
        re.search(r"\b(refunds?|tickets?|account|transfers?|reversals?|eligible|eligibility)\b", message, re.I)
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
        whole = overview(passages, message)
        if whole:
            pages = [{"source": key, "content": passages[key]} for key in whole]
            if any(page not in evidence for page in pages):
                return Decision("unverified_source")
            return Decision("verified", "\n\n".join(
                f'{page["content"]} [{page["source"]}]' for page in pages))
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


def catalogue(directory):
    """All current passages, labelled so the model can point at them."""
    passages, _ = corpus(directory)
    return "\n".join(f"[{key}] {text}" for key, text in passages.items())


CLOSEST = "I couldn't find that exact detail in our policies. The closest policy text says:"


def select(directory, passage_ids, answers_question=True):
    """Quote the passages the model chose. It supplies IDs only, never wording."""
    try:
        passages, _ = corpus(directory)
    except (OSError, UnicodeError):
        return Decision("lookup_error")
    if not isinstance(passage_ids, (list, tuple)):
        return Decision("invalid_selection")
    ids = list(dict.fromkeys(str(i).strip().strip("[]") for i in passage_ids))
    if not ids:
        return Decision("no_match")
    if any(i not in passages for i in ids):
        return Decision("unverified_source")
    quoted = "\n\n".join(f"{passages[i]} [{i}]" for i in ids)
    if answers_question is not True:
        # Related text is useful, but must not look like an answer.
        return Decision("related_only", f"{CLOSEST}\n\n{quoted}")
    return Decision("verified", quoted)


def verified(directory, message):
    """Whether the current policies fully answer this message."""
    try:
        evidence = lookup(directory, message)["results"]
    except (OSError, UnicodeError):
        return False
    return assess(directory, message, evidence).confidence == "high"
