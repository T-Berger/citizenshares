# Reviewing a practice project agreement

The issuer submits the commissioning evidence. An independent reviewer can accept it or return it with a reason. Neighbors can read the dates, public reasons and transaction fingerprints from **Read the agreement decisions** on the project page. Keep private evidence in your own restricted storage. The timeline publishes only its SHA-256 fingerprint and the explanation you supply.

Run the commands on the same trusted computer or volume as the app, with Node.js 22 available. Set separate secret values of at least 16 characters in `PRACTICE_ISSUER_KEY` and `PRACTICE_REVIEWER_KEY` when first appointing the roles. For subsequent actions, the issuer or reviewer supplies their own key. The account database stores salted hashes for verification.

```sh
uv run citizenshares agreement appoint mill-roof 2
uv run citizenshares agreement submit mill-roof 2 inspection-01 "Commissioning inspection submitted." --evidence "$INSPECTION_SHA256"
uv run citizenshares agreement return mill-roof 2 review-01 "Supply the missing meter reading."
uv run citizenshares agreement submit mill-roof 2 inspection-02 "Meter reading included." --evidence "$REVISED_SHA256"
uv run citizenshares agreement accept mill-roof 2 review-02 "Meter and inverter checks passed."
```

Use the digest of each fictional inspection file, for example from `shasum -a 256`. The reviewer’s acceptance reference can support a dated operating report. A dispute points back to the original decision. The reviewer records a dated resolution, and the earlier submissions stay in the timeline.

```sh
uv run citizenshares agreement dispute mill-roof 2 question-01 "Check the meter calibration date." --decision review-02
uv run citizenshares agreement resolve mill-roof 2 answer-01 "Calibration certificate verified." --decision review-02
```

Use `agreement amend` with a newer published offer version and its public reason to record a successor. Existing decisions keep their original offer version. To verify the terms fingerprint on the persistent timeline, serialize the archived JSON record with Python’s `json.dumps(record, ensure_ascii=False, sort_keys=True)` and SHA-256 hash its UTF-8 bytes. The separate browser demonstration fingerprints the packaged version 2 file bytes. [Project agreement](specs/05-project-agreements.md) · [Shareholder records](practice-register.md)
