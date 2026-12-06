# KSintel Battle Lab (independent development branch)

Python 3.11+. This is a research and OCR intake foundation, not a validated PvP simulator. Production main.py and database are untouched.

## Report intake
Two document types: battle (explain result using observed evidence); scout (compare a known defender with an actual attacker profile).
A scout alone cannot establish the attacker's available heroes, stats, capacity or buffs. No guaranteed win claim. Unrecognized icons and missing fields stay unknown.

Use the existing authorized external OCR service; do not copy a baked-in credential. Set BATTLE_OCR_URL and BATTLE_OCR_TOKEN as host secrets. Run:
    python -m pip install -r battle_lab/requirements.txt
    python -m battle_lab.ocr report.png --output report.ocr.json
No image upload to an external service without the operator authorizing the service and the report. Use test images locally. OCR output is not a verified parsed battle report.

## Reference data
    python -m battle_lab.catalog
Fetches published CC BY 4.0 JSON files, checks metadata, stores provenance and SHA-256. The CI workflow runs the import and uploads a downloadable catalog artifact when available. Sources may be unavailable or change. Companion-derived factual partial model records are checked in; not full hero skills or validated PvP stats. No unlicensed game images redistributed.

## Next validation
Collect representative battle and scout screenshots; label pages, sides, icons, troop tiers, stats, hero skills, and report results. Build parsers against the labeled samples; keep reported totals separate from derived gear bonuses. Calibrate a PvP simulation against held-out reports before recommending formations, hero combinations or required buffs. No automatic gameplay actions.
