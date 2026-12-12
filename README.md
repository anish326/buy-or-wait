# Buy or Wait?

A deterministic Python agent for the September 2026 HackerRank Orchestrate challenge. It forecasts cash flow for 90 days and compares full payment, partial payment, installments and waiting.

## Run the demo

Use Python 3 from the repository root. The agent uses the standard library.

```sh
python code/main.py
python code/validate_output.py
```

The included synthetic profile starts with INR 30,000, has INR 10,000 in scheduled rent and keeps INR 5,000 in reserve. The requests are evaluated independently.

| Purchase | Safe to pay today | Recommendation |
| --- | ---: | --- |
| INR 8,000 | INR 8,000 | Pay in full |
| INR 22,000 | INR 15,000 | Do not proceed |

See `output.csv` for payment dates, reasons and proposed spending changes.

## How the decision works

The agent reconstructs cash flows from the CSV files under `dataset/`. It checks whether a payment would leave the projected balance above the required reserve. When the full amount fails that check, binary search estimates how much can be paid now. The agent evaluates payment schedules against the deadline and user preferences.

The original challenge used manually transcribed image amounts keyed by event ID in `IMAGE_AMOUNTS`. The demo uses separate IDs. Review that mapping before substituting another dataset. Include at least one labeled sample in `sample_requests.csv` for the built-in comparison.

The output validator passed on 250 original challenge requests and on the two demo requests. It checks output structure and consistency. It does not measure prediction accuracy. Only synthetic examples are included here.
