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


## Experimental formation / joiner comparison

Upload screenshots containing all twelve paired stat rows. Optionally paste a confirmed profile in the modal. This example uses illustrative T10 tiers and skills, **not** the actual tiers/skills from the report. Replace these with known values. Arrays use infantry, cavalry, archer order. The exact supported base labels are in data/troop_simulator_reference.json. TG badges and decimal levels are not interchangeable. A single tier per class is supported; do not use this for mixed tiers. `joiner_pool` lists actual available copies of supported level-five heroes; `leader_effects` is a dictionary of manually confirmed community op codes not already included in visible stats. Empty means no modeled extra effects, not verified absence. Do not use the output as a guaranteed win.

```json
{
  "confirm_left_attacker": true,
  "attacker": {
    "counts": [
      650333,
      226226,
      524503
    ],
    "tiers": [
      "T10",
      "T10",
      "T10"
    ],
    "joiners": [
      "Chenko",
      "Amane",
      "Saul",
      "Hilde"
    ],
    "leader_effects": {},
    "joiner_pool": [
      "Chenko",
      "Amane",
      "Saul",
      "Hilde",
      "Gordon",
      "Vivian"
    ]
  },
  "defender": {
    "counts": [
      517587,
      506479,
      0
    ],
    "tiers": [
      "T10",
      "T10",
      "T10"
    ],
    "joiners": [
      "Saul",
      "Hilde",
      "Gordon",
      "Gordon"
    ],
    "leader_effects": {},
    "joiner_pool": [
      "Saul",
      "Hilde",
      "Gordon",
      "Gordon"
    ]
  }
}
```

Model sources: https://kingshotsim.com/damage-formula and https://kingshotsim.com/skillmod ; publisher rules: https://centurygames.helpshift.com/hc/en/140-kingshot/faq/9125-combat-faq-1783436100/ . The expected-value engine omits Truegold-specific procs, mixed tiers, unmodeled leader skills, and chance-specific hero effects. It compares a bounded grid of formations and a shortlist of available fixed-skill joiners, not every possible combination. No validated win probability or automatic hero-icon recognition.


## Local combat reference pack (2026-12-10)

New structured factual references: 66 T10/T11 display-stat rows at TG0–10; 18 troop-skill level records; 40 hero identities through Gen 9; 10 first Expedition skills with all five levels and source links; official combat rules and community arithmetic. The adviser loads the first-skill catalog (level five only at present). Troop display stats and Truegold skill records are deliberately separate from simulator coefficients and not yet used for damage predictions. Full leader skills, widgets, mixed-tier simulation, icon recognition and real-report calibration remain outstanding. Existing licensed KingshotPro snapshots are retained. No external site source code or hero artwork copied.


## Mixed troops and OCR layout

The adviser now accepts optional `truegold: [8,8,8]` (INF/CAV/ARC order) and `groups: [{"type":"infantry","tier":"T10","truegold":8,"count":1000}, ...]` in each confirmed profile. The sum by class must match counts. Joiner skill levels use e.g. "Chenko@3". Plain names still mean Lv.5. Expected TG skill effects use the local reference; mixed-group shares are held proportional during the fight, not an exact casualty distribution. Unsupported decimal engine tiers are rejected; don't treat a report's displayed Lv.10.8 as a known hidden tier. Formation experiments assume each class retains its confirmed mixture and require availability confirmation before use. The OCR now extracts paired Squad totals and troop cards from the comparison panel; no hero identity or badge is guessed. Sources: https://kingshotsim.com/rally-and-troops , https://kingshotsim.com/damage-formula , https://ks-toolkit.com/data/troops/infantry/ , https://ks-toolkit.com/data/troops/cavalry/ , https://ks-toolkit.com/data/troops/archer/ .


## Named leaders (partial catalog)

Eight heroes (Triton, Sophia, Yang, Charles, Ava, Lotte, Bayar, Theia) now have three Expedition skills and a role-specific Widget skill, with per-level numeric values and per-hero source URLs. Five fixed first skills also extend the joiner catalog to 15 heroes. In a confirmed profile, use `"leader_effects": {}, "leaders":[{"name":"Triton","levels":[5,5,5],"widget":5},{"name":"Ava","levels":[5,5,5],"widget":5},{"name":"Yang","levels":[5,5,5],"widget":5}]`. Widget is the Expedition widget SKILL level (0–5), not exclusive equipment grade (0–10). Named leader effects and manual effects cannot be combined. Simple periodic/chance effects use mean contributions and some complex skill effects are intentionally omitted and named in the report. This models current leaders against the supplied visible stats; it does not swap leaders automatically or adjust visible stats, which already include the current hero base/gear. More generations and calibrated effects remain needed.
