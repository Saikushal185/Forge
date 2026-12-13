"""Extract dated claims locally, then ground them in a versioned Forge trace."""
import json
import re
from datetime import date
from email import policy
from email.parser import Parser
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC


def train():
    data = json.loads(Path(__file__).with_name("mail_roles.json").read_text())
    pairs = [(phrase, label) for label, phrases in data.items() for phrase in phrases]
    examples, labels = zip(*pairs)
    return make_pipeline(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                         LinearSVC(random_state=42, class_weight="balanced")).fit(examples, labels)


MODEL = train()
ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
PO = re.compile(r"\bPO[- ](\d+)\b", re.I)
QTY = re.compile(r"(?<![\w.,+\-])(\d+)\s+(?:units?|pieces?)\b", re.I)
RISK = re.compile(r"\b(no|not|never|cannot|unable|might|may|could|if|tentative|unconfirmed|"
                  r"partial\w*|split|remaining|cancel\w*|instead|ignore|disregard|correction|"
                  r"retract\w*|uncertain|unless|possibly|earliest|latest)\b|n['’]t\b|[?]", re.I)


def classify(sentence):
    text = ISO.sub("DATE", sentence)
    text = re.sub(r"\d+ (?:units?|pieces?) of .*?(?= to arrive| will arrive| are due)", "order",
                  text, flags=re.I)
    scores = MODEL.decision_function([text])[0]
    first, second = scores.argsort()[-2:][::-1]
    margin = float(scores[first] - scores[second])
    return dict(role=str(MODEL.classes_[first]) if margin >= 0.25 else "uncertain",
                margin=round(margin, 3), quote=sentence)


def parse(raw):
    message = Parser(policy=policy.default).parsestr(raw)
    body = message.get_payload()
    subject = str(message.get("Subject", ""))
    issues, claims = [], []
    if not isinstance(body, str) or message.get_content_type() != "text/plain":
        return dict(issues=["plain_text_required"], claims=[])
    senders = message.get_all("From", [])
    addresses = [a.addr_spec.lower() for h in senders for a in h.addresses]
    if len(senders) != 1 or len(addresses) != 1 or len(message.get_all("Subject", [])) != 1:
        issues.append("ambiguous_headers")
    refs = set(PO.findall(subject + "\n" + body))
    if len(refs) != 1:
        issues.append("single_po_required")
    if RISK.search(body + " " + subject) or re.search(r"(?m)^>|^From:", body):
        issues.append("ambiguous_or_quoted_message")
    if ISO.search(subject):
        issues.append("date_in_subject")
    for sentence in re.split(r"(?<=[.!?])\s+|[\r\n;]+", body.strip()):
        dates = ISO.findall(sentence)
        if not dates:
            continue
        if len(dates) != 1:
            issues.append("multiple_dates_in_clause")
            continue
        try:
            date.fromisoformat(dates[0])
        except ValueError:
            issues.append("invalid_date")
            continue
        claim = classify(sentence)
        claim["date"] = dates[0]
        claims.append(claim)
        if claim["role"] not in ("original", "arrival"):
            issues.append("non_delivery_or_uncertain_date")
    arrivals = [c for c in claims if c["role"] == "arrival"]
    originals = [c for c in claims if c["role"] == "original"]
    quantities = QTY.findall(body)
    if len(quantities) != 1:
        issues.append("single_quantity_required")
    if len(arrivals) != 1 or len(originals) > 1:
        issues.append("single_arrival_required")
    return dict(po="PO-" + next(iter(refs)) if len(refs) == 1 else None,
                sender=addresses[0] if len(addresses) == 1 else None, subject=subject,
                claims=claims, issues=issues, units=int(quantities[0]) if len(quantities)==1
                and len(quantities[0]) <= 9 else None)


def decide(parsed, trace):
    issues = parsed["issues"].copy()
    result = dict(outcome="review", email=parsed, reasons=issues, model="tfidf-linear-svc-v1")
    if trace is None:
        if parsed.get("po"):
            issues.append("unknown_purchase_order")
        return result
    purchase = trace["purchase"]
    component = trace["component"]
    result["erp"] = dict(purchase=purchase, supplier=trace["supplier"], component=component,
                         open_orders=trace["open_order_count"], required_units=trace["required_units"],
                         uncovered_before_receipts=trace["uncovered_before_receipts"])
    if parsed["sender"] != f"shipping@vendor{purchase['vendor']}.example":
        issues.append("sender_mismatch")
    if purchase["received"]:
        issues.append("already_received")
    if parsed["units"] != purchase["units"]:
        issues.append("quantity_mismatch")
    for claim in parsed["claims"]:
        if claim["role"] == "original" and claim["date"] != purchase["expected"]:
            issues.append("original_date_mismatch")
        if claim["role"] == "arrival":
            quote = claim["quote"]
            if not re.search(r"\b" + re.escape(component["name"]) + r"\b", quote, re.I):
                issues.append("component_unverified")
            if not QTY.search(quote) or not re.search(r"\b(arriv\w*|deliver\w*|ETA|reach)\b", quote, re.I):
                issues.append("arrival_unverified")
            if re.search(r"\b(ship|ships|shipping|dispatch\w*|original\w*|previous\w*|was)\b", quote, re.I):
                issues.append("ambiguous_arrival")
    if issues:
        return result
    revised = next(c["date"] for c in parsed["claims"] if c["role"] == "arrival")
    days = (date.fromisoformat(revised) - date.fromisoformat(purchase["expected"])).days
    result.update(revised_arrival=revised, change_days=days,
                  outcome="supplier_delay" if days > 0 else "early_delivery" if days < 0 else "on_time")
    return result
