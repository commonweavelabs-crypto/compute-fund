#!/usr/bin/env python3
"""CF-S74 harness: REWARD-ACCOUNTING-SPEC.md exists, carries the honesty labels + spine laws."""
import pathlib, sys
f = pathlib.Path(__file__).resolve().parent.parent / "docs" / "SPECS" / "REWARD-ACCOUNTING-SPEC.md"
assert f.exists(), f"missing {f}"
txt = f.read_text(encoding="utf-8")
checks = {
    "non-cash positioning stated": "NOT money" in txt or "non-convertible" in txt,
    "append-only spine named": "append-only" in txt and "receiptedWrite" in txt,
    "weight mapping honesty law": "never recomputed retroactively" in txt and "weight_version" in txt,
    "never a market promise": "never" in txt and "market promise" in txt.lower().replace("never a market promise", "market promise"),
    "forbidden copy list present": "redeemable" in txt and "market value" in txt,
    "credit row shape": "output_hash" in txt and "proof_ref" in txt,
    "correction rows append-only": "compensating row" in txt,
    "cash/compute buckets never summed": "never summed" in txt or "never blended" in txt,
    "dual entry thresholds": "compute entry" in txt or "compute:" in txt,
    "perk ladder reference": "PERKS-SPEC" in txt,
    "build order queued": "CF-S75" in txt,
}
fails = [k for k, ok in checks.items() if not ok]
print(f"CF-S74 verify: {len(checks)-len(fails)}/{len(checks)} pass")
for k in fails:
    print(f"  FAIL: {k}")
sys.exit(1 if fails else 0)
