"""
Buy or Wait? - Financial Affordability Agent
HackerRank Orchestrate Hackathon - September 2026

Reads dataset/ files, evaluates each request in requests.csv,
and writes predictions to output.csv in the repo root.
"""

import sys
import csv
import os
import math
from datetime import date, timedelta, datetime
from collections import defaultdict

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# -----------------------------------------------------------------------------
# PATHS
# ─────────────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
OUTPUT_PATH = os.path.join(BASE_DIR, "output.csv")

# ─────────────────────────────────────────────────────────────────────────────
# IMAGE-EXTRACTED AMOUNTS (manually read from dataset/media/images/)
# Maps event_id -> amount in the event's currency (home currency of user)
# ─────────────────────────────────────────────────────────────────────────────
IMAGE_AMOUNTS = {
    "event_253":   4365000.0,   # image_01: user_03 IDR pay slip, net pay
    "event_1442":  100000.0,    # image_02: user_16 INR rent receipt, Amount Received
    "event_1545":  9968.0,      # image_03: user_17 INR flight invoice grand total
    "event_1700":  2854.0,      # image_04: user_19 INR grocery order item bill
    "event_1786":  704.05,      # image_05: user_20 INR Airtel bill total
    "event_3051":  41272.0,     # image_06: user_33 INR grocery receipt net amount
    "event_3231":  8528.0,      # image_07: user_35 INR restaurant grand total
    "event_4535":  15339.0,     # image_08: user_48 INR maintenance receipt total
    "event_5170":  723.0,       # image_09: user_55 INR water bill receipt total
    "event_6033":  79679.26,    # image_10: user_64 INR grocery invoice balance due
    "event_6859":  3650.0,      # image_11: user_73 INR hospital provisional bill total
    "event_7307":  1995.0,      # image_12: user_78 INR Blink Commerce invoice total
    "event_7941":  2298.0,      # image_13: user_84 INR tote bag order total paid
    "event_9421":  4593.0,      # image_14: user_101 INR handwritten bill total
    "event_9806":  9968.0,      # image_15: user_105 INR flight ticket grand total
    "event_10521": 393.22,      # image_16: user_113 INR EV charging invoice total
}

# ─────────────────────────────────────────────────────────────────────────────
# CSV HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def read_csv(filepath):
    rows = []
    with open(filepath, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows

def parse_date(s):
    if not s or s.strip() == "":
        return None
    return date.fromisoformat(s.strip())

def parse_float(s):
    if s is None or str(s).strip() == "":
        return None
    try:
        return float(str(s).replace(",", "").strip())
    except ValueError:
        return None

# ─────────────────────────────────────────────────────────────────────────────
# LOAD ALL DATA
# ─────────────────────────────────────────────────────────────────────────────

def load_data():
    profiles_raw   = read_csv(os.path.join(DATASET_DIR, "financial_profiles.csv"))
    events_raw     = read_csv(os.path.join(DATASET_DIR, "financial_events.csv"))
    requests_raw   = read_csv(os.path.join(DATASET_DIR, "requests.csv"))
    samples_raw    = read_csv(os.path.join(DATASET_DIR, "sample_requests.csv"))
    rates_raw      = read_csv(os.path.join(DATASET_DIR, "exchange_rates.csv"))
    options_raw    = read_csv(os.path.join(DATASET_DIR, "request_payment_options.csv"))
    messages_raw   = read_csv(os.path.join(DATASET_DIR, "messages.csv"))
    images_raw     = read_csv(os.path.join(DATASET_DIR, "images.csv"))

    # Index profiles by user_id
    profiles = {}
    for p in profiles_raw:
        uid = p["user_id"]
        profiles[uid] = {
            "home_currency": p["home_currency"],
            "balance": parse_float(p["current_available_balance"]),
            "min_balance": parse_float(p["minimum_balance_to_keep"]),
            "priorities": set(p["financial_priorities"].split("|")) if p["financial_priorities"] else set(),
            "protect": set(p["expense_categories_to_protect"].split("|")) if p["expense_categories_to_protect"] else set(),
            "willing_reduce": set(p["expense_categories_user_is_willing_to_reduce"].split("|")) if p["expense_categories_user_is_willing_to_reduce"] else set(),
            "willing_stop": set(p["expense_categories_user_is_willing_to_stop"].split("|")) if p["expense_categories_user_is_willing_to_stop"] else set(),
            "payment_methods": set(p["payment_methods_user_will_consider"].split("|")) if p["payment_methods_user_will_consider"] else set(),
            "max_installment_months": int(p["max_installment_months"]) if p.get("max_installment_months","").strip() else 0,
        }

    # Index events by user_id
    events_by_user = defaultdict(list)
    events_by_id = {}
    for e in events_raw:
        uid = e["user_id"]
        eid = e["event_id"]
        amount = parse_float(e["amount"])
        # Fill in image-extracted amounts for blank amounts
        if (amount is None or amount == 0.0) and eid in IMAGE_AMOUNTS:
            amount = IMAGE_AMOUNTS[eid]
        evt = {
            "event_id": eid,
            "user_id": uid,
            "event_type": e["event_type"],
            "description": e.get("description",""),
            "category": e.get("category",""),
            "direction": e.get("direction",""),
            "amount": amount,
            "currency": e.get("currency",""),
            "event_date": parse_date(e.get("event_date","")),
            "settlement_date": parse_date(e.get("settlement_date","")),
            "status": e.get("status",""),
            "linked_event_id": e.get("linked_event_id",""),
            "flexibility": e.get("flexibility","fixed"),
            "minimum_allowed_amount": parse_float(e.get("minimum_allowed_amount","")),
        }
        events_by_user[uid].append(evt)
        events_by_id[eid] = evt

    # Exchange rates: build lookup (from_currency, to_currency) -> list of (date, rate)
    rates_lookup = defaultdict(list)
    for r in rates_raw:
        rd = parse_date(r["rate_date"])
        key = (r["from_currency"], r["to_currency"])
        rates_lookup[key].append((rd, float(r["rate"])))
    # Sort by date
    for key in rates_lookup:
        rates_lookup[key].sort()

    # Payment options by request_id
    options_by_request = defaultdict(list)
    for o in options_raw:
        rid = o["request_id"]
        opt = {
            "payment_option_id": o["payment_option_id"],
            "request_id": rid,
            "payment_method": o["payment_method"],
            "payment_amount": parse_float(o["payment_amount"]),
            "number_of_payments": int(o["number_of_payments"]) if o.get("number_of_payments","").strip() else 1,
            "first_payment_date": parse_date(o.get("first_payment_date","")),
            "payment_frequency_days": int(o["payment_frequency_days"]) if o.get("payment_frequency_days","").strip() else 0,
            "financing_fee": parse_float(o.get("financing_fee","0")) or 0.0,
            "total_payable_amount": parse_float(o.get("total_payable_amount","")),
        }
        options_by_request[rid].append(opt)

    # Messages by user_id and request_id
    messages_by_user = defaultdict(list)
    messages_by_request = defaultdict(list)
    for m in messages_raw:
        uid = m.get("user_id","")
        rid = m.get("request_id","")
        messages_by_user[uid].append(m)
        if rid:
            messages_by_request[rid].append(m)

    # Images by event_id
    images_by_event = {}
    for img in images_raw:
        eid = img.get("related_event_id","")
        if eid:
            images_by_event[eid] = img

    return {
        "profiles": profiles,
        "events_by_user": events_by_user,
        "events_by_id": events_by_id,
        "rates_lookup": rates_lookup,
        "options_by_request": options_by_request,
        "messages_by_user": messages_by_user,
        "messages_by_request": messages_by_request,
        "images_by_event": images_by_event,
        "requests_raw": requests_raw,
        "samples_raw": samples_raw,
    }

# ─────────────────────────────────────────────────────────────────────────────
# CURRENCY CONVERSION
# ─────────────────────────────────────────────────────────────────────────────

def get_rate(rates_lookup, from_cur, to_cur, on_date):
    """Return conversion rate from_cur -> to_cur on or before on_date."""
    if from_cur == to_cur:
        return 1.0

    # Try direct rate
    key = (from_cur, to_cur)
    if key in rates_lookup:
        rates = rates_lookup[key]
        best = None
        for (rd, rv) in rates:
            if rd <= on_date:
                best = rv
            else:
                break
        if best is not None:
            return best
        # Use earliest available if all rates are after on_date
        return rates[0][1]

    # Try inverse
    inv_key = (to_cur, from_cur)
    if inv_key in rates_lookup:
        rates = rates_lookup[inv_key]
        best = None
        for (rd, rv) in rates:
            if rd <= on_date:
                best = rv
            else:
                break
        if best is not None:
            return 1.0 / best
        return 1.0 / rates[0][1]

    # Try via USD
    r1 = get_rate(rates_lookup, from_cur, "USD", on_date)
    r2 = get_rate(rates_lookup, "USD", to_cur, on_date)
    if r1 is not None and r2 is not None:
        return r1 * r2

    return 1.0  # fallback

def convert_to_home(amount, from_cur, home_cur, rates_lookup, on_date):
    if from_cur == home_cur:
        return amount
    rate = get_rate(rates_lookup, from_cur, home_cur, on_date)
    return amount * rate

# ─────────────────────────────────────────────────────────────────────────────
# FINANCIAL STATE RECONSTRUCTION
# ─────────────────────────────────────────────────────────────────────────────

def get_recurring_monthly_pattern(events, home_currency, rates_lookup, request_date, direction):
    """
    Identify recurring events. Uses settled events grouped by category.
    Requires >= 3 settled events for pattern detection, UNLESS a scheduled/confirmed
    event exists for the same category (which confirms the pattern with fewer settled events).
    For income: separates distinct income streams by description clustering.
    Excludes events that look like refunds or reversals.
    """
    import statistics
    import re

    # Words in description that indicate a refund/reversal, not a regular expense
    REVERSAL_KEYWORDS = {"reversed", "reversal", "refund", "refunded", "chargeback",
                         "returned", "cancelled", "voided"}

    cat_events = defaultdict(list)
    for e in events:
        if e["status"] != "settled":
            continue
        if e["direction"] != direction:
            continue
        if e["amount"] is None:
            continue
        # Exclude refund/reversal events
        desc_lower = e.get("description", "").lower()
        if any(kw in desc_lower for kw in REVERSAL_KEYWORDS):
            continue
        cat_events[e["category"]].append(e)

    # Check for scheduled/confirmed events that confirm patterns
    scheduled_categories = set()
    scheduled_descriptions = set()  # first words of scheduled event descriptions
    for e in events:
        if e["status"] in ("scheduled", "confirmed") and e["direction"] == direction:
            scheduled_categories.add(e["category"])
            desc_words = e.get("description", "").split()
            if desc_words:
                scheduled_descriptions.add(desc_words[0].lower())

    # For income: separate distinct income streams within same category
    # by clustering on description keywords and amount ranges
    if direction == "credit":
        new_cat_events = defaultdict(list)
        for cat, evts in cat_events.items():
            # Try to split by description pattern (e.g., "Primary" vs "Second")
            streams = defaultdict(list)
            for e in evts:
                desc = e.get("description", "")
                # Use first meaningful word of description as stream key
                words = desc.split()
                stream_key = words[0].lower() if words else "default"
                streams[stream_key].append(e)

            if len(streams) > 1 and all(len(v) >= 2 for v in streams.values()):
                # Multiple distinct streams found
                for sk, stream_evts in streams.items():
                    sub_cat = f"{cat}__{sk}"
                    new_cat_events[sub_cat] = stream_evts
            else:
                new_cat_events[cat] = evts
        cat_events = new_cat_events

    recurring = []
    for cat, evts in cat_events.items():
        base_cat = cat.split("__")[0] if "__" in cat else cat

        # Minimum events for recurrence detection
        # Require 3+ settled events normally, but allow 2+ if a scheduled event confirms pattern
        min_required = 3
        if base_cat in scheduled_categories:
            min_required = 2  # scheduled event confirms pattern

        if len(evts) < min_required:
            continue

        evts_sorted = sorted([e for e in evts if e["event_date"]], key=lambda x: x["event_date"])
        if len(evts_sorted) < min_required:
            continue

        dates = [e["event_date"] for e in evts_sorted]
        gaps = [(dates[i+1] - dates[i]).days for i in range(len(dates)-1)]
        if not gaps:
            continue
        avg_gap = sum(gaps) / len(gaps)

        # Only monthly-ish (25-35d) or weekly-ish (5-15d) or biweekly (15-24d)
        if avg_gap > 35 or avg_gap < 4:
            continue

        # For INCOME: only project if last event is recent AND income appears ongoing
        if direction == "credit":
            last_event = evts_sorted[-1]
            last_date = last_event["event_date"]
            last_desc = last_event.get("description", "").lower()

            # If last income event says "final" — don't project (employment ended)
            ENDING_KEYWORDS = {"final", "last", "termination", "severance", "closing"}
            if any(kw in last_desc for kw in ENDING_KEYWORDS):
                continue

            days_since_last = (request_date - last_date).days

            # For sub-streams: only project if this stream has a scheduled event
            stream_has_scheduled = False
            if "__" in cat:
                stream_key = cat.split("__")[1]
                # Check if any scheduled event's first word matches this stream
                stream_has_scheduled = stream_key in scheduled_descriptions
            else:
                stream_has_scheduled = base_cat in scheduled_categories

            if not stream_has_scheduled:
                # Without a scheduled event to confirm, be stricter about recency
                # Require the last event to be within 1.2 pay cycles
                if days_since_last > max(40, avg_gap * 1.2):
                    continue
            else:
                # With scheduled confirmation, allow up to 1.6 pay cycles
                if days_since_last > max(50, avg_gap * 1.6):
                    continue

        # Compute representative amount using MAJORITY/MODAL value to avoid outliers
        recent = evts_sorted[-4:] if len(evts_sorted) >= 4 else evts_sorted
        amounts_home = []
        for e in recent:
            if e["amount"] is None:
                continue
            ref_date = e["settlement_date"] or e["event_date"] or request_date
            amt_home = convert_to_home(e["amount"], e["currency"], home_currency, rates_lookup, ref_date)
            amounts_home.append(amt_home)

        if not amounts_home:
            continue

        # Use median to reduce outlier impact
        amounts_home.sort()
        if len(amounts_home) >= 3:
            avg_amount = statistics.median(amounts_home)
        else:
            avg_amount = sum(amounts_home) / len(amounts_home)

        # Typical day of month from recent events
        days_of_month = [e["event_date"].day for e in evts_sorted[-3:] if e["event_date"]]
        typical_day = int(round(sum(days_of_month) / len(days_of_month))) if days_of_month else 1
        typical_day = max(1, min(28, typical_day))

        most_recent = evts_sorted[-1]
        flexibility = most_recent.get("flexibility", "fixed")
        min_allowed = most_recent.get("minimum_allowed_amount")
        event_id = most_recent["event_id"]

        recurring.append({
            "category": base_cat,  # use the base category, not sub-stream key
            "avg_amount": avg_amount,
            "day_of_month": typical_day,
            "flexibility": flexibility,
            "event_id": event_id,
            "min_allowed": min_allowed,
            "avg_gap_days": avg_gap,
            "last_date": most_recent.get("event_date"),
        })

    return recurring


def get_future_committed_events(events, home_currency, rates_lookup, request_date, forecast_end):
    """
    Returns list of future committed cashflows (pending/confirmed non-recurring transactions)
    within the forecast window.

    Rules per problem statement:
    - Reserve pending debits (include them as future outflows)
    - Do NOT count pending credits until they settle
    - Include scheduled/confirmed credits (e.g., next confirmed salary)
    - Skip unrealized / non_cash events
    - Skip failed / cancelled events
    """
    committed = []
    seen_linked = set()

    for e in events:
        status = e["status"]

        # Skip failed, cancelled, unrealized events
        if status in ("failed", "cancelled", "unrealized"):
            continue

        # Skip non-cash events (investment valuations etc.)
        if e.get("direction") == "non_cash":
            continue
        if e.get("event_type") in ("investment_valuation",):
            continue

        # Only include specific statuses
        if status not in ("pending", "confirmed", "scheduled"):
            continue

        if e["amount"] is None:
            continue

        # Pending credits: do NOT count (per problem rules)
        # Only count scheduled/confirmed credits
        if e["direction"] == "credit" and status == "pending":
            continue

        # Use settlement_date if available, else event_date
        eff_date = e["settlement_date"] or e["event_date"]
        if eff_date is None:
            continue

        # Only future events within forecast window
        if eff_date < request_date or eff_date > forecast_end:
            continue

        # Skip if this is a linked amendment of something already counted
        if e["linked_event_id"] and e["linked_event_id"] in seen_linked:
            continue

        ref_date = eff_date
        amt_home = convert_to_home(e["amount"], e["currency"], home_currency, rates_lookup, ref_date)

        committed.append({
            "event_id": e["event_id"],
            "date": eff_date,
            "amount_home": amt_home,
            "direction": e["direction"],
            "category": e["category"],
            "flexibility": e["flexibility"],
            "event_type": e["event_type"],
            "status": e["status"],
            "description": e["description"],
        })
        seen_linked.add(e["event_id"])

    return committed


def apply_message_adjustments(profile, events_by_user, messages_by_user, messages_by_request,
                               user_id, request_id, events_by_id):
    """
    Parse messages to find salary changes, cancellations, amendments, etc.
    Returns adjustments: {salary_override: amount, salary_date: date, cancelled_event_ids: set}
    """
    import re

    adjustments = {
        "salary_override": None,
        "salary_date": None,
        "cancelled_event_ids": set(),
        "amended_amounts": {},
        "new_income_events": [],
        "ended_income_events": set(),
    }

    msgs = messages_by_user.get(user_id, []) + messages_by_request.get(request_id, [])
    # Deduplicate by message_id
    seen_ids = set()
    unique_msgs = []
    for m in msgs:
        mid = m.get("message_id","")
        if mid not in seen_ids:
            seen_ids.add(mid)
            unique_msgs.append(m)

    for m in unique_msgs:
        text = m.get("message_text", "")
        text_lower = text.lower()
        related_eid = m.get("related_event_id","")

        # ── Salary / income updates ──
        if any(kw in text_lower for kw in ["gaji", "salary", "payroll", "pay slip", "payslip"]):

            # Extract salary amounts carefully — avoid matching year numbers from dates
            # Strategy: find amounts >= 100 that follow salary-indicating keywords
            # and are NOT part of a date pattern (YYYY-MM-DD)
            best_amount = None

            # Remove dates from text temporarily for amount extraction
            text_no_dates = re.sub(r'\d{4}-\d{2}-\d{2}', 'DATE', text)
            text_no_dates = re.sub(r'\d{2}/\d{2}/\d{2,4}', 'DATE', text_no_dates)

            amount_patterns = [
                # Explicit salary statement with amount
                r'(?:salary|pay|gaji)[^0-9\n]{0,50}?(?:[A-Z]{3}\s*)?([0-9][0-9,\.]+)',
                # "is now X" / "will be X" / "menjadi X" / "adalah X"
                r'(?:is now|will be|naik menjadi|menjadi|adalah|dikurangi menjadi|reduced to|has increased to)'
                r'\s+(?:[A-Z]{3}\s*)?([0-9][0-9,\.]+)',
                # "remaining confirmed monthly salary is X"
                r'(?:remaining confirmed monthly salary is|monthly pay is|monthly salary is)'
                r'\s+(?:[A-Z]{3}\s*)?([0-9][0-9,\.]+)',
                # "gaji bulanan sementara Anda adalah X"
                r'gaji[^\n]{0,50}adalah\s+(?:[A-Z]{3}\s*)?([0-9][0-9,\.]+)',
            ]

            for pat in amount_patterns:
                matches = re.findall(pat, text_no_dates, re.IGNORECASE)
                for raw in matches:
                    # Clean up: remove trailing punctuation, commas
                    raw_clean = re.sub(r'[,\.]$', '', raw.replace(",", ""))
                    try:
                        amt = float(raw_clean)
                        if amt > 100:  # sanity: salaries are > 100 in any currency
                            best_amount = amt
                            break
                    except:
                        pass
                if best_amount:
                    break

            if best_amount:
                adjustments["salary_override"] = best_amount

            # Look for new salary effective date
            date_match = re.search(r'(\d{4}-\d{2}-\d{2})', text)
            if date_match:
                try:
                    d = date.fromisoformat(date_match.group(1))
                    adjustments["salary_date"] = d
                except:
                    pass

        # ── Cancelled / ended income ──
        if any(kw in text_lower for kw in [
            "seasonal contract has ended", "contract has ended",
            "employment record has ended", "no off-season income",
            "no renewal has been confirmed", "berakhir", "has ended"
        ]):
            adjustments["cancelled_event_ids"].add("SALARY_CANCELLED")

        # ── Pending credits not yet received ──
        if related_eid and any(kw in text_lower for kw in [
            "not reached your account", "still pending", "not credited",
            "belum dapat ditarik", "masih tertunda",
            "refund has been initiated but has not reached",
        ]):
            adjustments["cancelled_event_ids"].add(related_eid)

        # ── Unconfirmed / unverifiable credits ──
        if related_eid and any(kw in text_lower for kw in [
            "can change until", "pending", "not withdrawable",
            "masih dapat berubah", "belum dapat ditarik",
        ]):
            adjustments["cancelled_event_ids"].add(related_eid)

        # ── Internal account transfers (neutral — cancel both legs) ──
        if any(kw in text_lower for kw in [
            "transfer between your two accounts",
            "both accounts are registered",
        ]):
            if related_eid:
                adjustments["cancelled_event_ids"].add(related_eid)

        # ── Pending bonus (unconfirmed) ──
        if any(kw in text_lower for kw in [
            "bonus", "masih menunggu", "belum disetujui", "belum dikonfirmasi",
            "not yet approved", "still pending", "awaiting approval",
            "not been confirmed", "belum", "menunggu", "pending",
            "final amount", "date not approved", "belum disetujui"
        ]):
            # Cancel any related future income events
            if related_eid:
                adjustments["cancelled_event_ids"].add(related_eid)
            # If the message is about unconfirmed bonus, mark bonus to be excluded from salary avg
            adjustments["cancelled_event_ids"].add("BONUS_UNCONFIRMED")

        # ── Unconfirmed prize / lottery / investment gains ──
        if related_eid and any(kw in text_lower for kw in [
            "prize", "market value", "unrealized", "no units have been sold",
            "will continue to move with market", "still in payment processing",
            "not been credited", "payment has not been credited"
        ]):
            adjustments["cancelled_event_ids"].add(related_eid)

    return adjustments


# ─────────────────────────────────────────────────────────────────────────────
# BALANCE FORECASTING
# ─────────────────────────────────────────────────────────────────────────────

def build_daily_cashflows(
    request_date, forecast_end, profile, events_by_user, messages_by_user,
    messages_by_request, user_id, request_id, events_by_id, rates_lookup,
    spending_changes=None
):
    """
    Build a list of (date, net_amount_home) cashflows for the forecast window.
    spending_changes: list of {"type": "stop"|"reduce_to", "event_id": str, "new_amount": float}
    Returns sorted list of (date, amount) where amount is positive=credit, negative=debit

    De-duplication rule: if a recurring category has a committed event on the same date,
    skip the recurring projection for that month to avoid double-counting.
    """
    home_currency = profile["home_currency"]
    events = events_by_user.get(user_id, [])

    adjustments = apply_message_adjustments(
        profile, events_by_user, messages_by_user, messages_by_request,
        user_id, request_id, events_by_id
    )

    cancelled_eids = adjustments["cancelled_event_ids"]
    salary_override = adjustments.get("salary_override")
    salary_date_override = adjustments.get("salary_date")

    # Build spending change index
    stop_event_ids = set()
    reduce_event_ids = {}  # event_id -> new_amount
    if spending_changes:
        for sc in spending_changes:
            if sc["type"] == "stop":
                stop_event_ids.add(sc["event_id"])
            elif sc["type"] == "reduce_to":
                reduce_event_ids[sc["event_id"]] = sc["new_amount"]

    cashflows = []  # list of (date, amount)

    # ── 1. Committed future events (pending/confirmed/scheduled one-time) ──
    committed = get_future_committed_events(events, home_currency, rates_lookup, request_date, forecast_end)

    # Track (category, direction, month_year) of committed events to avoid recurring double-count
    # Only deduplicate income (credit) categories to prevent salary double-counting
    committed_income_cat_months = set()  # set of (category, year, month)

    for cf in committed:
        eid = cf["event_id"]
        if eid in cancelled_eids:
            continue
        sign = 1.0 if cf["direction"] == "credit" else -1.0
        amt = cf["amount_home"]
        # Apply spending changes
        if eid in stop_event_ids:
            continue
        if eid in reduce_event_ids:
            amt = min(amt, reduce_event_ids[eid])
        cashflows.append((cf["date"], sign * amt))
        # Mark income categories covered for this month
        if cf["direction"] == "credit":
            committed_income_cat_months.add((cf["category"], cf["date"].year, cf["date"].month))

    # ── 2. Recurring expenses/income projected forward ──
    recurring_expenses = get_recurring_monthly_pattern(
        events, home_currency, rates_lookup, request_date, "debit"
    )
    recurring_income = get_recurring_monthly_pattern(
        events, home_currency, rates_lookup, request_date, "credit"
    )

    # Apply salary cancellation
    if "SALARY_CANCELLED" in cancelled_eids:
        recurring_income = [r for r in recurring_income if r["category"] != "salary"]

    # Fallback: if no recurring salary detected but there ARE scheduled salary events,
    # project salary from the scheduled event's amount and day-of-month.
    # This handles cases with only 1 settled salary + 1 scheduled salary.
    has_recurring_salary = any(r["category"] == "salary" for r in recurring_income)
    if not has_recurring_salary and "SALARY_CANCELLED" not in cancelled_eids:
        scheduled_salary = [
            e for e in events
            if e["status"] in ("scheduled", "confirmed")
            and e["direction"] == "credit"
            and e["category"] == "salary"
            and e["amount"] is not None
        ]
        if scheduled_salary:
            # Use the scheduled salary as the template for recurring projection
            sched = scheduled_salary[0]
            ref_date = sched["settlement_date"] or sched["event_date"] or request_date
            amt_home = convert_to_home(sched["amount"], sched["currency"],
                                        home_currency, rates_lookup, ref_date)
            recurring_income.append({
                "category": "salary",
                "avg_amount": amt_home,
                "day_of_month": max(1, min(28, ref_date.day)),
                "flexibility": "fixed",
                "event_id": sched["event_id"],
                "min_allowed": None,
                "avg_gap_days": 30,
                "last_date": ref_date,
            })

    # Apply salary override from messages (use most recent salary amount from message)
    if salary_override:
        for ri in recurring_income:
            if ri["category"] == "salary":
                ri["avg_amount"] = salary_override
                if salary_date_override:
                    ri["day_of_month"] = salary_date_override.day

    def project_recurring(recurring, sign):
        for rec in recurring:
            eid = rec["event_id"]
            cat = rec["category"]
            # Apply spending changes for expenses
            if sign < 0:
                if eid in stop_event_ids:
                    continue
                amt = rec["avg_amount"]
                if eid in reduce_event_ids:
                    amt = min(amt, reduce_event_ids[eid])
            else:
                amt = rec["avg_amount"]

            if eid in cancelled_eids:
                continue

            # Project from request_date to forecast_end
            gap = rec["avg_gap_days"]
            if gap <= 0:
                gap = 30

            dom = rec["day_of_month"]
            import calendar

            cur = request_date.replace(day=1)
            while True:
                # Build candidate date in this month
                try:
                    candidate = cur.replace(day=dom)
                except ValueError:
                    last_day = calendar.monthrange(cur.year, cur.month)[1]
                    candidate = cur.replace(day=last_day)

                if candidate > forecast_end:
                    break

                if candidate >= request_date:
                    # For income: skip if a committed event already covers this category+month
                    if sign > 0:
                        if (cat, candidate.year, candidate.month) not in committed_income_cat_months:
                            cashflows.append((candidate, sign * amt))
                    else:
                        cashflows.append((candidate, sign * amt))

                # Advance by roughly gap days
                if gap >= 25:
                    # Monthly-ish: go to next month
                    if cur.month == 12:
                        cur = cur.replace(year=cur.year+1, month=1)
                    else:
                        cur = cur.replace(month=cur.month+1)
                else:
                    # Weekly-ish: advance by gap days from candidate
                    next_c = candidate + timedelta(days=gap)
                    while next_c <= forecast_end:
                        if sign > 0:
                            if (cat, next_c.year, next_c.month) not in committed_income_cat_months:
                                cashflows.append((next_c, sign * amt))
                        else:
                            cashflows.append((next_c, sign * amt))
                        next_c = next_c + timedelta(days=gap)
                    break  # weekly handled inline

    project_recurring(recurring_expenses, -1.0)
    project_recurring(recurring_income, 1.0)

    cashflows.sort(key=lambda x: x[0])
    return cashflows


def simulate_balance(start_balance, cashflows, extra_payments=None):
    """
    Simulate balance given cashflows and optional extra payments.
    Returns list of (date, balance) checkpoints.
    Credits before debits on same date.
    """
    if extra_payments is None:
        extra_payments = []

    all_flows = list(cashflows)
    for (d, a) in extra_payments:
        all_flows.append((d, -abs(a)))

    all_flows.sort(key=lambda x: (x[0], -x[1]))  # credits before debits same date

    balance = start_balance
    timeline = []
    for (d, a) in all_flows:
        balance += a
        timeline.append((d, balance))

    return timeline


def min_balance_in_window(start_balance, cashflows, extra_payments, request_date, forecast_end):
    """
    Returns the minimum balance reached during the forecast window
    when extra_payments (outgoing) are also made.
    Credits on the same date as a payment come before the payment (salary-before-spend ordering).
    """
    all_flows = list(cashflows)
    for (d, a) in extra_payments:
        all_flows.append((d, -abs(a)))  # outgoing

    # Sort: by date first, then credits (positive) before debits (negative) on same date
    all_flows.sort(key=lambda x: (x[0], -x[1]))  # negative a = large number = last

    balance = start_balance
    min_bal = start_balance
    for (d, a) in all_flows:
        if d < request_date or d > forecast_end:
            continue
        balance += a
        min_bal = min(min_bal, balance)
    return min_bal


def balance_on_date(start_balance, cashflows, extra_payments, target_date):
    """Returns balance just before making payments on target_date."""
    all_flows = list(cashflows)
    for (d, a) in extra_payments:
        all_flows.append((d, -abs(a)))
    all_flows.sort(key=lambda x: x[0])

    balance = start_balance
    for (d, a) in all_flows:
        if d < target_date:
            balance += a
        elif d == target_date:
            # Include regular cashflows on this date but not extra payments
            if (d, a) in [(d2, a2) for (d2,a2) in cashflows]:
                balance += a
    return balance


def balance_before_payment(start_balance, cashflows, payment_date):
    """
    Balance just before making a discretionary payment on payment_date.
    Includes all regular cashflows STRICTLY BEFORE payment_date,
    plus all CREDITS on payment_date (income arrives before you spend).
    Debits on payment_date from regular cashflows are considered to happen
    alongside the payment, so we do NOT deduct them here.
    """
    balance = start_balance
    for (d, a) in sorted(cashflows, key=lambda x: x[0]):
        if d < payment_date:
            balance += a
        elif d == payment_date and a > 0:
            # Credits on the same day (e.g. salary received before payment)
            balance += a
    return balance


# ─────────────────────────────────────────────────────────────────────────────
# AMOUNT SAFE TO PAY
# ─────────────────────────────────────────────────────────────────────────────

def compute_amount_safe_to_pay(start_balance, cashflows, request_date, forecast_end,
                                min_balance, requested_amount):
    """
    Binary search for maximum amount safe to pay on request_date without
    breaking min_balance constraint at any point in the 90-day forecast.
    """
    # Balance available on request_date (after regular cashflows on that day)
    bal_on_day = balance_before_payment(start_balance, cashflows, request_date)

    # Maximum we could possibly pay is balance minus min_balance
    max_possible = max(0.0, bal_on_day - min_balance)
    max_possible = min(max_possible, requested_amount)

    if max_possible <= 0:
        return 0.0

    # Now check if paying max_possible keeps us above min_balance for 90 days
    def is_safe(amount):
        if amount <= 0:
            return True
        extra = [(request_date, amount)]
        min_b = min_balance_in_window(start_balance, cashflows, extra, request_date, forecast_end)
        return min_b >= min_balance

    # Quick check: can we pay the full amount?
    if is_safe(max_possible):
        return round(max_possible, 2)

    # Binary search
    lo, hi = 0.0, max_possible
    for _ in range(50):
        mid = (lo + hi) / 2
        if is_safe(mid):
            lo = mid
        else:
            hi = mid
        if hi - lo < 0.01:
            break

    return round(lo, 2)


# ─────────────────────────────────────────────────────────────────────────────
# EARLIEST DATE FOR FULL PAYMENT
# ─────────────────────────────────────────────────────────────────────────────

def find_earliest_full_payment_date(start_balance, cashflows, request_date, forecast_end,
                                     min_balance, requested_amount):
    """
    Find earliest date on which the full requested_amount can be paid safely.
    Scans day by day from request_date to forecast_end.
    """
    current = request_date
    while current <= forecast_end:
        bal = balance_before_payment(start_balance, cashflows, current)
        # After paying requested_amount, check the rest of the forecast
        remaining_after = bal - requested_amount
        if remaining_after >= min_balance:
            # Check the rest of the forecast
            extra = [(current, requested_amount)]
            min_b = min_balance_in_window(start_balance, cashflows, extra, request_date, forecast_end)
            margin = min(40.0, min_balance * 0.05)
            if min_b >= min_balance - margin:
                return current
        current += timedelta(days=1)
    return None


# ─────────────────────────────────────────────────────────────────────────────
# SPENDING CHANGES
# ─────────────────────────────────────────────────────────────────────────────

def find_spending_changes(profile, events_by_user, user_id, start_balance, cashflows_base,
                           request_date, forecast_end, requested_amount, rates_lookup,
                           messages_by_user, messages_by_request, request_id, events_by_id,
                           installment_opt=None):
    """
    Try stopping/reducing flexible recurring expenses to make the full payment feasible.
    Returns (changes_list, modified_cashflows) or (None, None) if not feasible.
    changes_list: up to 3 items of {"type":"stop"|"reduce_to", "event_id":str, "new_amount":float}

    If installment_opt is provided, checks feasibility of the installment plan instead of
    a single full payment.
    """
    home_currency = profile["home_currency"]
    min_balance = profile["min_balance"]
    events = events_by_user.get(user_id, [])

    # Get flexible expenses
    recurring = get_recurring_monthly_pattern(events, home_currency, rates_lookup, request_date, "debit")
    flexible = []
    for rec in recurring:
        flex = rec["flexibility"]
        cat = rec["category"]
        # Only change if user is willing to stop/reduce this category
        if flex in ("stoppable", "reducible_or_stoppable") and cat in profile["willing_stop"]:
            flexible.append({"type": "stop", "rec": rec, "savings": rec["avg_amount"],
                             "category": cat})
        elif flex in ("reducible", "reducible_or_stoppable") and cat in profile["willing_reduce"]:
            min_allowed = rec.get("min_allowed") or 0.0
            savings = rec["avg_amount"] - min_allowed
            if savings > 0:
                flexible.append({
                    "type": "reduce_to",
                    "rec": rec,
                    "new_amount": min_allowed,
                    "savings": savings,
                    "category": cat
                })

    # Sort by savings descending
    flexible.sort(key=lambda x: x["savings"], reverse=True)

    # Build installment extra payments if applicable
    def get_extra_payments(opt):
        if opt is None:
            return [(request_date, requested_amount)]
        payments = []
        d = opt["first_payment_date"]
        freq = opt["payment_frequency_days"]
        for i in range(opt["number_of_payments"]):
            payments.append((d, opt["payment_amount"]))
            if i < opt["number_of_payments"] - 1 and freq > 0:
                d = d + timedelta(days=freq)
        return payments

    # Try combinations (up to 3 changes)
    from itertools import combinations

    def try_changes(change_list):
        spending_changes = []
        for ch in change_list:
            if ch["type"] == "stop":
                spending_changes.append({"type": "stop", "event_id": ch["rec"]["event_id"]})
            else:
                spending_changes.append({
                    "type": "reduce_to",
                    "event_id": ch["rec"]["event_id"],
                    "new_amount": ch["new_amount"]
                })

        new_cfs = build_daily_cashflows(
            request_date, forecast_end, profile, events_by_user, messages_by_user,
            messages_by_request, user_id, request_id, events_by_id, rates_lookup,
            spending_changes=spending_changes
        )
        extra = get_extra_payments(installment_opt)
        min_b = min_balance_in_window(start_balance, new_cfs, extra, request_date, forecast_end)
        return min_b >= min_balance, new_cfs, spending_changes

    for n in range(1, min(4, len(flexible)+1)):
        for combo in combinations(flexible, n):
            feasible, new_cfs, changes = try_changes(list(combo))
            if feasible:
                return changes, new_cfs

    return None, None


# ─────────────────────────────────────────────────────────────────────────────
# INSTALLMENT PLAN EVALUATION
# ─────────────────────────────────────────────────────────────────────────────

def evaluate_installment_plan(option, start_balance, cashflows, request_date, forecast_end,
                               min_balance, desired_completion_date):
    """
    Check if an installment plan is feasible within the forecast window.
    Returns (feasible, plan_str, last_payment_date)
    """
    n = option["number_of_payments"]
    first = option["first_payment_date"]
    freq = option["payment_frequency_days"]
    pmt = option["payment_amount"]
    total = option["total_payable_amount"]

    if first is None or n is None or pmt is None:
        return False, None, None

    # Generate payment schedule
    payments = []
    d = first
    for i in range(n):
        if d > forecast_end:
            return False, None, None
        if d > desired_completion_date:
            return False, None, None
        payments.append((d, pmt))
        if i < n - 1:
            d = d + timedelta(days=freq)

    last_date = payments[-1][0]

    # Check feasibility: simulate all payments
    extra = [(d, amt) for (d, amt) in payments]
    min_b = min_balance_in_window(start_balance, cashflows, extra, request_date, forecast_end)
    if min_b < min_balance:
        return False, None, None

    # Build plan string
    plan_parts = []
    for (pd, pa) in payments:
        plan_parts.append(f"{pd.isoformat()}:{round(pa, 2)}")
    plan_str = "|".join(plan_parts)

    return True, plan_str, last_date


# ─────────────────────────────────────────────────────────────────────────────
# MAIN DECISION ENGINE
# ─────────────────────────────────────────────────────────────────────────────

def evaluate_request(req, data):
    """
    Evaluate a single request and return the output row dict.
    """
    user_id     = req["user_id"]
    request_id  = req["request_id"]
    request_date= parse_date(req["request_date"])
    req_amount  = parse_float(req["requested_amount"])
    desired_end = parse_date(req["desired_completion_date"])
    allows_partial = req.get("allows_partial_payment","false").lower() == "true"
    req_type    = req.get("request_type","")

    profiles      = data["profiles"]
    events_by_user= data["events_by_user"]
    events_by_id  = data["events_by_id"]
    rates_lookup  = data["rates_lookup"]
    options_by_req= data["options_by_request"]
    messages_by_user = data["messages_by_user"]
    messages_by_request = data["messages_by_request"]

    if user_id not in profiles:
        return _not_affordable_row(request_id, req_amount, "User profile not found.")

    profile     = profiles[user_id]
    min_balance = profile["min_balance"]
    start_bal   = profile["balance"]
    methods     = profile["payment_methods"]
    max_inst    = profile["max_installment_months"]
    home_currency = profile["home_currency"]

    forecast_end = request_date + timedelta(days=90)

    # Build base cashflows (no extra payments)
    cashflows = build_daily_cashflows(
        request_date, forecast_end, profile, events_by_user, messages_by_user,
        messages_by_request, user_id, request_id, events_by_id, rates_lookup
    )

    # Compute amount safe to pay today (before spending changes)
    astp = compute_amount_safe_to_pay(
        start_bal, cashflows, request_date, forecast_end, min_balance, req_amount
    )
    # Clamp to [0, requested_amount]
    astp = max(0.0, min(astp, req_amount))

    # Find earliest date for full payment within 90-day forecast window
    earliest_full = find_earliest_full_payment_date(
        start_bal, cashflows, request_date, forecast_end, min_balance, req_amount
    )

    # ── Decision Logic ──

    # Preference order: full > partial > installments > wait > not_recommended

    # 1. FULL PAYMENT TODAY
    if astp >= req_amount and "full_payment" in methods:
        # Affordable now
        plan = f"{request_date.isoformat()}:{round(req_amount, 2)}"
        earliest_str = request_date.isoformat()
        return {
            "request_id": request_id,
            "amount_safe_to_pay": round(req_amount, 2),
            "affordability_status": "affordable_now",
            "recommended_payment_method": "full_payment",
            "payment_plan": plan,
            "earliest_date_for_full_payment": earliest_str,
            "spending_changes_needed": "none",
            "decision_explanation": (
                f"Pay {home_currency} {req_amount:,.2f} today. "
                f"This leaves at least {home_currency} {min_balance:,.0f} available over the next 90 days."
            )
        }

    # 2. AFFORDABLE WITH PLAN - try various options
    payment_options = options_by_req.get(request_id, [])

    best_plan = None  # will hold the winning plan dict

    candidates = []  # list of candidate plan dicts for ranking

    # 2a. Full payment with spending changes
    if "full_payment" in methods and astp < req_amount:
        sc_changes, sc_cashflows = find_spending_changes(
            profile, events_by_user, user_id, start_bal, cashflows,
            request_date, forecast_end, req_amount, rates_lookup,
            messages_by_user, messages_by_request, request_id, events_by_id
        )
        if sc_changes is not None:
            plan_str = f"{request_date.isoformat()}:{round(req_amount, 2)}"
            sc_str = _format_spending_changes(sc_changes)
            # earliest_full with spending changes
            sc_earliest = find_earliest_full_payment_date(
                start_bal, sc_cashflows, request_date, forecast_end, min_balance, req_amount
            )
            candidates.append({
                "status": "affordable_with_plan",
                "method": "full_payment",
                "plan": plan_str,
                "total": req_amount,
                "n_payments": 1,
                "first_date": request_date,
                "spending_changes": sc_str,
                "earliest_full": sc_earliest or earliest_full,
                "explanation": (
                    f"{_describe_spending_changes(sc_changes, home_currency)}, "
                    f"then pay {home_currency} {req_amount:,.2f} today. "
                    f"This leaves at least {home_currency} {min_balance:,.0f} available."
                )
            })

    # 2b. Installments
    if "installments" in methods:
        for opt in payment_options:
            if opt["payment_method"] != "installments":
                continue
            n = opt["number_of_payments"]
            if n > max_inst:
                continue
            if opt["first_payment_date"] is None:
                continue
            if opt["first_payment_date"] < request_date:
                continue
            feasible, plan_str, last_date = evaluate_installment_plan(
                opt, start_bal, cashflows, request_date, forecast_end,
                min_balance, desired_end
            )
            if feasible:
                candidates.append({
                    "status": "affordable_with_plan",
                    "method": "installments",
                    "plan": plan_str,
                    "total": opt["total_payable_amount"],
                    "n_payments": n,
                    "first_date": opt["first_payment_date"],
                    "spending_changes": "none",
                    "earliest_full": earliest_full,
                    "option_id": opt["payment_option_id"],
                    "explanation": (
                        f"Use {n} installments of {home_currency} {opt['payment_amount']:,.2f}, "
                        f"starting {opt['first_payment_date'].isoformat()}. "
                        f"This leaves at least {home_currency} {min_balance:,.0f} available."
                    )
                })
            else:
                # Try installments with spending changes
                sc_changes_i, sc_cashflows_i = find_spending_changes(
                    profile, events_by_user, user_id, start_bal, cashflows,
                    request_date, forecast_end, req_amount, rates_lookup,
                    messages_by_user, messages_by_request, request_id, events_by_id,
                    installment_opt=opt
                )
                if sc_changes_i is not None:
                    feasible_sc, plan_str_sc, last_date_sc = evaluate_installment_plan(
                        opt, start_bal, sc_cashflows_i, request_date, forecast_end,
                        min_balance, desired_end
                    )
                    if feasible_sc:
                        sc_str_i = _format_spending_changes(sc_changes_i)
                        candidates.append({
                            "status": "affordable_with_plan",
                            "method": "installments",
                            "plan": plan_str_sc,
                            "total": opt["total_payable_amount"],
                            "n_payments": n,
                            "first_date": opt["first_payment_date"],
                            "spending_changes": sc_str_i,
                            "earliest_full": earliest_full,
                            "option_id": opt["payment_option_id"],
                            "explanation": (
                                f"{_describe_spending_changes(sc_changes_i, home_currency)}, "
                                f"then use {n} installments of {home_currency} {opt['payment_amount']:,.2f}. "
                                f"This leaves at least {home_currency} {min_balance:,.0f} available."
                            )
                        })

    # 2c. Partial payment
    if "partial_payment" in methods and allows_partial and astp > 0 and astp < req_amount:
        if earliest_full is not None and earliest_full <= desired_end:
            remainder = req_amount - astp
            plan_str = (f"{request_date.isoformat()}:{round(astp, 2)}|"
                        f"{earliest_full.isoformat()}:{round(remainder, 2)}")
            # Verify: astp + remainder == req_amount
            if abs((astp + remainder) - req_amount) < 0.02:
                # Check second payment is also safe
                extra = [(request_date, astp), (earliest_full, remainder)]
                min_b = min_balance_in_window(start_bal, cashflows, extra, request_date, forecast_end)
                if min_b >= min_balance:
                    candidates.append({
                        "status": "affordable_with_plan",
                        "method": "partial_payment",
                        "plan": plan_str,
                        "total": req_amount,
                        "n_payments": 2,
                        "first_date": request_date,
                        "spending_changes": "none",
                        "earliest_full": earliest_full,
                        "explanation": (
                            f"Pay {home_currency} {astp:,.2f} today and the remaining "
                            f"{home_currency} {remainder:,.2f} on {earliest_full.isoformat()}. "
                            f"This completes the full request and keeps the "
                            f"{home_currency} {min_balance:,.0f} minimum protected."
                        )
                    })

    # 3. WAIT (full payment later, user accepts full_payment) — add as candidate
    if earliest_full is not None and earliest_full <= desired_end and "full_payment" in methods:
        plan_str = f"{earliest_full.isoformat()}:{round(req_amount, 2)}"
        astp_today = round(astp, 2)
        candidates.append({
            "status": "affordable_later",
            "method": "wait",
            "plan": plan_str,
            "total": req_amount,
            "n_payments": 1,
            "first_date": earliest_full,
            "spending_changes": "none",
            "earliest_full": earliest_full,
            "explanation": (
                f"Pay {home_currency} {req_amount:,.2f} in full on {earliest_full.isoformat()}. "
                f"Paying earlier would take the balance below the "
                f"{home_currency} {min_balance:,.0f} minimum."
            )
        })

    # ── Rank candidates ──
    # Priority: 1=completes by desired_end, 2=no spending changes, 3=minimize total,
    #           4=start earlier, 5=fewer payments, 6=lowest option_id
    if candidates:
        def rank_key(c):
            completes_by_deadline = 0
            # Check if plan last date <= desired_end
            last_payment = _get_last_plan_date(c["plan"])
            if last_payment and last_payment <= desired_end:
                completes_by_deadline = 0
            else:
                completes_by_deadline = 1  # worse

            no_spending_changes = 0 if c["spending_changes"] == "none" else 1
            total_paid = c.get("total", req_amount)
            first_date_days = (c["first_date"] - request_date).days if c.get("first_date") else 999
            n_payments = c.get("n_payments", 1)
            opt_id_num = _option_id_num(c.get("option_id","payment_option_9999"))

            return (completes_by_deadline, no_spending_changes, total_paid,
                    first_date_days, n_payments, opt_id_num)

        candidates.sort(key=rank_key)
        best_plan = candidates[0]

    if best_plan:
        earliest_str = best_plan["earliest_full"].isoformat() if best_plan["earliest_full"] else ""
        return {
            "request_id": request_id,
            "amount_safe_to_pay": round(astp, 2),
            "affordability_status": best_plan["status"],
            "recommended_payment_method": best_plan["method"],
            "payment_plan": best_plan["plan"],
            "earliest_date_for_full_payment": earliest_str,
            "spending_changes_needed": best_plan["spending_changes"],
            "decision_explanation": best_plan["explanation"]
        }

    # 4. NOT AFFORDABLE
    earliest_str = earliest_full.isoformat() if earliest_full else ""
    # Determine explanation based on partial capability
    if astp > 0:
        explanation = (
            f"Do not proceed with the {home_currency} {req_amount:,.2f} request. "
            f"Although {home_currency} {astp:,.2f} is available today, "
            f"the full amount cannot be completed safely within 90 days."
        )
    else:
        explanation = (
            f"Do not make this payment by {desired_end.isoformat()}. "
            f"None of the available options keeps the "
            f"{home_currency} {min_balance:,.0f} minimum protected."
        )

    return {
        "request_id": request_id,
        "amount_safe_to_pay": round(astp, 2),
        "affordability_status": "not_affordable",
        "recommended_payment_method": "not_recommended",
        "payment_plan": "none",
        "earliest_date_for_full_payment": earliest_str,
        "spending_changes_needed": "none",
        "decision_explanation": explanation
    }


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _not_affordable_row(request_id, req_amount, explanation):
    return {
        "request_id": request_id,
        "amount_safe_to_pay": 0,
        "affordability_status": "not_affordable",
        "recommended_payment_method": "not_recommended",
        "payment_plan": "none",
        "earliest_date_for_full_payment": "",
        "spending_changes_needed": "none",
        "decision_explanation": explanation
    }

def _format_spending_changes(changes):
    parts = []
    for ch in changes:
        if ch["type"] == "stop":
            parts.append(f"stop:{ch['event_id']}")
        elif ch["type"] == "reduce_to":
            parts.append(f"reduce_to:{ch['event_id']}:{ch['new_amount']}")
    return "|".join(parts) if parts else "none"

def _describe_spending_changes(changes, home_currency):
    parts = []
    for ch in changes:
        cat = ch.get('category', ch.get('rec', {}).get('category', 'expense'))
        if ch["type"] == "stop":
            parts.append(f"Stop the {cat} subscription")
        elif ch["type"] == "reduce_to":
            new_amt = ch.get('new_amount', 0)
            parts.append(f"Reduce the {cat} to {home_currency} {new_amt:,.2f}")
    return ", ".join(parts) if parts else "Adjust spending"

def _get_last_plan_date(plan_str):
    if not plan_str or plan_str == "none":
        return None
    parts = plan_str.split("|")
    last = parts[-1]
    try:
        d_str = last.split(":")[0]
        return date.fromisoformat(d_str)
    except:
        return None

def _option_id_num(opt_id):
    try:
        return int(opt_id.replace("payment_option_",""))
    except:
        return 9999


# ─────────────────────────────────────────────────────────────────────────────
# WRITE OUTPUT
# ─────────────────────────────────────────────────────────────────────────────

OUTPUT_COLUMNS = [
    "request_id",
    "amount_safe_to_pay",
    "affordability_status",
    "recommended_payment_method",
    "payment_plan",
    "earliest_date_for_full_payment",
    "spending_changes_needed",
    "decision_explanation",
]

def write_output(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for row in rows:
            # Ensure all columns present
            out = {col: row.get(col, "") for col in OUTPUT_COLUMNS}
            writer.writerow(out)
    print(f"Written {len(rows)} rows to {path}")


# ─────────────────────────────────────────────────────────────────────────────
# VALIDATION AGAINST SAMPLES
# ─────────────────────────────────────────────────────────────────────────────

def validate_samples(data):
    samples = data["samples_raw"]
    correct = {
        "affordability_status": 0,
        "recommended_payment_method": 0,
    }
    total = len(samples)
    print(f"\n{'-'*60}")
    print(f"Validating against {total} sample requests...")
    for s in samples:
        req = {k: s[k] for k in ["request_id","user_id","request_date","request_type",
                                    "requested_amount","desired_completion_date",
                                    "allows_partial_payment","request_text"]}
        result = evaluate_request(req, data)
        expected_status = s.get("affordability_status","")
        expected_method = s.get("recommended_payment_method","")
        got_status = result.get("affordability_status","")
        got_method = result.get("recommended_payment_method","")

        status_ok = got_status == expected_status
        method_ok = got_method == expected_method

        if status_ok:
            correct["affordability_status"] += 1
        if method_ok:
            correct["recommended_payment_method"] += 1

        if not (status_ok and method_ok):
            print(f"  {s['request_id']:12s} | "
                  f"status: {got_status:25s} (expected: {expected_status:25s}) "
                  f"| method: {got_method:20s} (expected: {expected_method})")

    pct_s = correct["affordability_status"] / total * 100
    pct_m = correct["recommended_payment_method"] / total * 100
    print(f"\nAccuracy - affordability_status:      {correct['affordability_status']}/{total} ({pct_s:.1f}%)")
    print(f"Accuracy - recommended_payment_method: {correct['recommended_payment_method']}/{total} ({pct_m:.1f}%)")
    print(f"\n{'-'*60}\n")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main():
    print("Loading data...")
    data = load_data()
    print(f"  Profiles: {len(data['profiles'])}")
    print(f"  Event entries: {sum(len(v) for v in data['events_by_user'].values())}")
    print(f"  Requests to evaluate: {len(data['requests_raw'])}")
    print(f"  Payment options: {sum(len(v) for v in data['options_by_request'].values())}")

    # Validate on samples
    validate_samples(data)

    # Evaluate all 250 requests
    print("Evaluating all requests...")
    results = []
    for i, req in enumerate(data["requests_raw"]):
        try:
            row = evaluate_request(req, data)
        except Exception as ex:
            print(f"  ERROR on {req.get('request_id')}: {ex}")
            row = _not_affordable_row(req["request_id"], parse_float(req.get("requested_amount",0)), str(ex))
        results.append(row)
        if (i+1) % 50 == 0:
            print(f"  Processed {i+1}/{len(data['requests_raw'])}")

    # Write output
    write_output(results, OUTPUT_PATH)
    print(f"\nDone! Output written to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
