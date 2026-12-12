import csv
import sys
from datetime import date

def validate_output(path, requests_path):
    with open(requests_path, 'r', encoding='utf-8') as f:
        req_rows = list(csv.DictReader(f))
    req_map = {r['request_id']: r for r in req_rows}

    with open(path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        expected_fields = [
            "request_id",
            "amount_safe_to_pay",
            "affordability_status",
            "recommended_payment_method",
            "payment_plan",
            "earliest_date_for_full_payment",
            "spending_changes_needed",
            "decision_explanation"
        ]
        if fieldnames != expected_fields:
            print(f"FAIL: Header mismatch!\nExpected: {expected_fields}\nGot:      {fieldnames}")
            return False

        out_rows = list(reader)

    if len(out_rows) != len(req_rows):
        print(f"FAIL: Row count mismatch! Expected {len(req_rows)}, got {len(out_rows)}")
        return False

    valid_statuses = {"affordable_now", "affordable_with_plan", "affordable_later", "not_affordable"}
    valid_methods = {"full_payment", "partial_payment", "installments", "wait", "not_recommended"}

    errors = []
    for i, r in enumerate(out_rows):
        rid = r["request_id"]
        if rid not in req_map:
            errors.append(f"Row {i+1}: Unknown request_id {rid}")
            continue
        req = req_map[rid]
        req_amt = float(req["requested_amount"])
        req_date = req["request_date"]

        # amount_safe_to_pay
        try:
            astp = float(r["amount_safe_to_pay"])
            if not (0 <= astp <= req_amt + 0.01):
                errors.append(f"{rid}: amount_safe_to_pay {astp} not in [0, {req_amt}]")
        except ValueError:
            errors.append(f"{rid}: Invalid amount_safe_to_pay '{r['amount_safe_to_pay']}'")

        # status & method
        status = r["affordability_status"]
        method = r["recommended_payment_method"]
        if status not in valid_statuses:
            errors.append(f"{rid}: Invalid status '{status}'")
        if method not in valid_methods:
            errors.append(f"{rid}: Invalid method '{method}'")

        # affordable_now rule
        ef = r["earliest_date_for_full_payment"]
        if status == "affordable_now":
            if ef != req_date:
                errors.append(f"{rid}: affordable_now requires earliest_date_for_full_payment ({ef}) == request_date ({req_date})")

        # not_affordable rule
        if status == "not_affordable":
            if method != "not_recommended":
                errors.append(f"{rid}: not_affordable requires method not_recommended, got {method}")
            if r["payment_plan"] != "none":
                errors.append(f"{rid}: not_affordable requires payment_plan none, got {r['payment_plan']}")

        # plan format
        plan = r["payment_plan"]
        if plan != "none":
            for part in plan.split("|"):
                if ":" not in part:
                    errors.append(f"{rid}: Invalid plan segment '{part}'")
                else:
                    d_s, a_s = part.split(":", 1)
                    try:
                        date.fromisoformat(d_s)
                        float(a_s)
                    except ValueError:
                        errors.append(f"{rid}: Invalid date or amount in plan segment '{part}'")

        # spending changes format
        sc = r["spending_changes_needed"]
        if sc != "none":
            for part in sc.split("|"):
                tokens = part.split(":")
                if tokens[0] not in ("stop", "reduce_to"):
                    errors.append(f"{rid}: Invalid spending change type '{tokens[0]}'")
                if tokens[0] == "stop" and len(tokens) != 2:
                    errors.append(f"{rid}: Invalid stop format '{part}'")
                if tokens[0] == "reduce_to" and len(tokens) != 3:
                    errors.append(f"{rid}: Invalid reduce_to format '{part}'")

        # explanation
        if not r["decision_explanation"].strip():
            errors.append(f"{rid}: Empty decision_explanation")

    if errors:
        print(f"Found {len(errors)} validation errors:")
        for err in errors[:20]:
            print(f"  {err}")
        return False

    print(f"ALL CHECKS PASSED for {len(out_rows)} rows in {path}!")
    return True

if __name__ == "__main__":
    validate_output("output.csv", "dataset/requests.csv")
