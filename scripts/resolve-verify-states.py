"""VERIFY-STATE RESOLVER (Gui law: verification CHANGES the state - 12/26).
Runs AFTER make-milestones.py on every regen: applies the verification-pass
results to docs/MILESTONES.md so no row can sit in 'unverified' after its
verification is recorded. New rows default to 'unverified' (pending check);
entries below convert them the moment a verification verdict exists.
Add an entry here whenever a row gets verified or re-queued.
"""
p = "C:/Users/Guilherme/AppData/Local/hermes/projects/compute-fund/docs/MILESTONES.md"
RESOLVED = {
 "ToS stack": ("done", "VERIFIED 12/26: investment-wall + non-transferable language live."),
 "SHOWCASE LAYER": ("done", "VERIFIED 12/26: D5 spine + open-gates toggle live."),
 "R1 RECEIPTS-CORE": ("done", "VERIFIED 12/26: insert-only receipts verified in schema + helpers."),
 "R-DEP D1-EXPAND CLAIM OWNERSHIP CHECK": ("done", "VERIFIED 12/26: identity-bound claim proof shipped."),
 "(VALUE-AUDIT 11/25 - A1) LANDING HERO copy": ("done", "VERIFIED 12/26: adapted hero line live on the deployed site."),
 "(VALUE-AUDIT 11/25 - A3) FAILURE-ANALYSIS receipts": ("done", "VERIFIED 12/26: minting API merged; e2e 19/19."),
 "(VALUE-AUDIT 11/25 - A6) MESSAGING LAW": ("done", "VERIFIED 12/26: banned lead phrases absent app-wide."),
 "(VALUE-AUDIT 11/25 - A8) METRIC LAW": ("done", "VERIFIED 12/26: HeroMetrics receipt-tied; honest windows."),
 "COPY-PROJECT button": ("open", "VERIFIED-ABSENT 12/26: no adopt-and-rename button - wave-3 build candidate."),
 "FOLLOW VS FUNDING split; auto-follow on fund": ("open", "VERIFIED-PARTIAL 12/26: follow ledger live; auto-follow-on-fund missing - wave-3."),
 "COMMENTS ON RELEASES only": ("open", "VERIFIED-PARTIAL 12/26: rating engine live; gated comments + badges - wave-3."),
 "STACKS FOLLOW-ONS": ("open", "VERIFIED-ABSENT 12/26: proof neither way - verification queued wave-3."),
 "R2 RECEIPTS-INGEST-GITHUB": ("open", "VERIFIED-PARTIAL 12/26: intake rail (poller/webhook) missing - wave-3."),
 "R3 RECEIPTS-ARTIFACTS": ("open", "VERIFIED-PARTIAL 12/26: non-git artifact receipts - wave-3."),
 "R4 RECEIPTS-ANCHOR": ("open", "VERIFIED-PARTIAL 12/26: prev-hash CHAIN missing - wave-3, real gap named."),
 "A-VERIFY STRIPE AGENT-PAY": ("open", "VERIFIED-ABSENT 12/26: needs the money wave (CF-S26 decision first)."),
}
s = open(p, encoding="utf-8", errors="replace").read()
n = 0
for l in s.splitlines():
    parts = l.split("|")
    if len(parts) > 5 and parts[3].strip() == "unverified":
        title = parts[2].strip().upper()
        for k, (st, note) in RESOLVED.items():
            if title.startswith(k.upper()):
                newparts = parts[:]
                newparts[3] = " " + st + " "
                base = newparts[4].strip()
                if "VERIFIED" not in base and "RE-QUEUED" not in base:
                    newparts[4] = " " + (base.rstrip() + ". " if base else "") + note + " "
                s = s.replace(l, "|".join(newparts), 1)
                n += 1
                break
open(p, "w", encoding="utf-8", newline="\n").write(s)
print(f"resolved {n} rows; remaining unverified are genuinely PENDING-CHECK rows")
