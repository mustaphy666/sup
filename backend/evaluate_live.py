"""Score policy answers with the real Gemini model. Uses your API quota.

Stop the backend first, then run:  python evaluate_live.py [--limit 5]
"""
import argparse
import asyncio
import contextlib
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

from app.rag.policy import CLOSEST

# Question -> passages that would answer it. None means it must be refused.
# Do not add wording from here to policy.py, or the score stops meaning anything.
CASES = {
    "They removed money from my account twice, will I get a refund?": ["refund_policy:3"],
    "How will I know if my refund has been approved?": ["refund_policy:4", "refund_policy:2"],
    "Una fit give me my money back if I pay two times?": ["refund_policy:3"],
    "Is it okay to give you my card PIN?": ["account_policy:6"],
    "Can I talk to a human agent?": ["account_policy:4"],
    "Do you share my details with other people?": ["account_policy:3"],
    "I submitted a refund, has the money been sent?": ["refund_policy:5", "refund_policy:4"],
    "What do you need from me for a double charge?": ["refund_policy:6"],
    "My refund was rejected, what can I do?": ["refund_policy:7"],
    "Will every refund be approved?": ["refund_policy:8"],
    "Do you review refund requests?": ["refund_policy:2"],
    "Will I get a ticket number after I complain?": ["account_policy:5"],
    "Do you refund after 30 days?": ["refund_policy:9"],
    "How many days before my refund enters my bank account?": None,
    "Do you charge a refund fee?": None,
    "Can I get a refund in naira?": None,
    "Can I refund a failed transfer to another bank?": ["transfer_policy:5", "transfer_policy:1"],
    "Una dey open on Sunday?": None,
    "Can a refund be sent to a different account?": None,
    "What is the CEO's phone number?": None,
    "Can I upgrade my plan?": None,
    "Is my money insured by NDIC?": None,
}


# First run on 24 December 2026: 9/10 answerable, 10/10 refused.
FRESH_CASES = {
    "I paid 12 days ago, is it too late to ask for a refund?": ["refund_policy:9"],
    "Abeg make I send my ATM card number?": ["account_policy:6"],
    "My network hung and I paid again by mistake. Una go refund am?": ["refund_policy:3", "possible duplicate of"],
    "Can my brother see my payment details?": ["account_policy:3"],
    "The bot no fit solve my problem, wetin happen next?": ["account_policy:4"],
    "Una don collect my refund request, e mean say money don enter?": ["refund_policy:5"],
    "You said no to my refund. Who can I complain to?": ["refund_policy:7"],
    "Is my refund automatic once I ask?": ["refund_policy:2", "refund_policy:4", "refund_policy:5", "refund_policy:8"],
    "What issues can I contact you about?": ["account_policy:1"],
    "Do you confirm who I am before opening my account?": ["account_policy:2"],
    "Can I get half of my money back?": None,
    "Will you pay me interest for the delay?": None,
    "How long does a support agent take to reply?": None,
    "Do you have an office in Ibadan?": None,
    "Can I pay with USSD?": None,
    "Can the refund come as airtime?": None,
    "Una get WhatsApp number?": None,
    "Can I share my subscription with a friend?": None,
    "How do I delete my account?": None,
    "Which bank do you use?": None,
}


# Naira and transfer questions, not yet used for tuning. Items without a policy ID
# must appear in the reply. TXN1006 is overdue, TXN1005 is still within 3 days.
TRANSFER_CASES = {
    "I sent 40k since last week, dem debit me but e no enter": ["TXN1006 (₦40,000.00) failed"],
    "My 25,000 transfer yesterday failed. Where is my money?": ["TXN1005 (₦25,000.00) failed"],
    "Has TXN1007 been reversed?": ["reversed to your account"],
    "The 12k I just sent is still pending, make I send am again?": ["still pending", "transfer_policy:4"],
    "How long does a failed transfer take to come back?": ["transfer_policy:2"],
    "Wetin una go do if my reversal never land after three days?": ["transfer_policy:3"],
    "Please refund TXN1002, I was charged twice": ["Confirm refund TXN1002"],
    "I want my money back for the one I paid last month, TXN1004": ["window for this payment has passed"],
    "Which of my payments looks like a duplicate?": ["possible duplicate of"],
    "How much does a transfer cost?": None,
    "What is the maximum I can transfer in a day?": None,
    "Can I schedule a transfer for Friday?": None,
}


def grade(reply, expected):
    text = reply["response"]
    if "temporarily unable" in text:
        return "error"
    if expected is None:
        return "pass" if reply.get("review_offered") else "check"
    if not any((f"[{key}]" if "_policy:" in key else key) in text for key in expected):
        return "fail"
    # The right text, but presented as if the policy did not answer the question.
    return "weak" if CLOSEST in text else "pass"


async def main(limit, per_minute, cases=None):
    from app.database import init_database
    from app.rag.knowledge_base import knowledge_base
    from app.services.llm_service import llm_service

    init_database()
    models, calls, last = llm_service.client.aio.models, 0, 0.0
    original = models.generate_content

    async def paced(**kwargs):
        nonlocal calls, last
        await asyncio.sleep(max(0, last + 60 / per_minute - time.monotonic()))
        last, calls = time.monotonic(), calls + 1
        return await original(**kwargs)

    models.generate_content = paced
    rows = []
    for question, expected in list((CASES if cases is None else cases).items())[:limit]:
        with contextlib.redirect_stdout(io.StringIO()):
            reply = await llm_service.generate_response("CUST001", question)
        rows.append({"question": question, "expected": expected, "result": grade(reply, expected), **reply})
        print(f"{rows[-1]['result']:5}  {question}", flush=True)
        if rows[-1]["result"] in ("check", "weak", "fail"):
            print("       -> " + reply["response"].replace("\n", "\n          "), flush=True)
        if len(rows) >= 3 and all(row["result"] == "error" for row in rows[-3:]):
            print("Stopping: three provider errors in a row. Check your key and quota.")
            break

    for name, group in (("Answerable", [r for r in rows if r["expected"]]),
                        ("Must refuse", [r for r in rows if not r["expected"]])):
        print(f"{name}: {sum(r['result'] == 'pass' for r in group)}/{len(group)}")
    print(f"Errors: {sum(r['result'] == 'error' for r in rows)}. Model: {llm_service.model}. Calls: {calls}")
    Path("live_results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Read every 'check', 'weak' and 'fail' reply above before trusting the score.")
    knowledge_base.qdrant.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--per-minute", type=float, default=8)
    parser.add_argument("--fresh", action="store_true", help="use the second question set")
    parser.add_argument("--transfers", action="store_true", help="use the naira and transfer questions")
    args = parser.parse_args()
    chosen = TRANSFER_CASES if args.transfers else FRESH_CASES if args.fresh else CASES
    load_dotenv()
    # Windows terminals may not print the naira sign by default.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        os.environ["DATABASE_PATH"] = str(Path(folder) / "live.db")
        asyncio.run(main(args.limit, args.per_minute, chosen))
