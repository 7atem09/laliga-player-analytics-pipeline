# La Liga Player Analytics & Automated Linux Data Pipeline

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-Data%20Cleaning-150458?logo=pandas&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-systemd%20%7C%20Bash%20%7C%203770-FCC624?logo=linux&logoColor=black)
![Status](https://img.shields.io/badge/Pipeline-Automated-2ea44f)

An end-to-end **Data Analysis, Statistical Testing, and Linux DevOps Automation** project evaluating **Vinícius Júnior's** multi-season performance at Real Madrid (2025–26 full season vs. 2026–27 tactical shift).

Beyond exploratory analysis in Jupyter/Colab, the analytical workflow is refactored into a **headless Python CLI pipeline** automated on Linux using **least-privilege shared permissions (`3770` SGID + Sticky Bit)**, **Bash logging/symlink wrappers**, and **`systemd` timers**.

---

## Executive Verdict: Is Vinícius Júnior the Problem?

1. **2025–26 (Full Season) — Elite Dual Threat:** Across 602 La Liga players, Vinícius Júnior ranked **#4 in total G+A (21)**, **#5 in chances created (70)**, **#6 among attackers in successful dribbles/90 (2.80)**, and **tied #1 in penalties won (4)**. He was one of only **4 players in La Liga** (alongside Kylian Mbappé, Lamine Yamal, and Marcus Rashford) to hit `8+` non-penalty goals, `40+` chances created, and `1.5+` dribbles/90.
2. **Honest Context on Criticisms & Confounders:**
   * **Deep Defending vs. High Pressing:** His overall defensive volume is low (**3.3rd percentile**, `1.00` defensive actions/90), but his **Final 3rd Possession Wins (`0.70/90`)** sit in the **66.7th percentile**—above both the attacker mean (`0.61`) and median (`0.60`).
   * **With vs. Without Real Madrid PPG:** Real Madrid averaged `2.16 PPG` with Vini (`n = 45`) vs. `2.29 PPG` without him (`n = 7`). A **Confounder Audit** revealed **0.0%** of those 7 absent/cameo games were Big Matches (vs. **42.2%** when he played), and a **Mann-Whitney U test** confirmed the gap is random small-sample noise (`p = 0.8299`).
   * **Form Volatility:** Match-by-match rolling form exposes a genuine mid-season dry spell (Matches #10–22) followed by a strong rebound (8 multi-G+A matches, steady **3.00 median shots/match**).
3. **2026–27 — Tactical Evolution, Not Decline:** Comparing within-season attacker percentiles shows a sharp role shift under José Mourinho rather than regression: **Chance Quality (`xA / Chance`) jumped +70.5 percentiles (28.6th → 99.1st)**, **xA/90 rose to the 96.3rd percentile**, and **Final 3rd Wins jumped to the 94.3rd percentile**. His core threat engine stayed flat (`95th` pct dribbles, `88th` pct shots); the dip in headline goals reflects short-term finishing variance (`npG - xG / 90`: `-0.05 → -0.11`).

---

## Visual Highlights

### 1. Scoring Threat vs. Creativity Quadrant (2025–26)
Vinícius Júnior sits firmly inside the top-right **Complete Threats** quadrant (`0.43 xG/90`, `0.18 xA/90`), joining Kylian Mbappé as the only two Real Madrid attackers above the league median on both axes.

![Scoring Threat vs Creativity Quadrant](assets/xg_vs_xa_quadrant.png)

### 2. Defensive Volume vs. High Pressing Nuance (2025–26)
Low deep-defending actions (`1.00/90`) paired with above-average final-third ball recoveries (`0.70/90`, right panel) reflects tactical positioning rather than total off-ball inactivity.

![Defensive Actions vs Possession Won in Final 3rd](assets/defensive_vs_pressing.png)

### 3. Open-Play All-Round Attacking Club (3-Circle Venn Diagnostic)
Stripping out penalties and testing three independent attacking pillars (`8+ npG`, `40+ Chances Created`, `1.5+ Dribbles/90`) narrows the entire league down to just 4 players.

![Open-Play Scorer Creator Dribbler Venn](assets/open_play_venn.png)

### 4. Multi-Season Tactical Style Shift (2025–26 vs. 2026–27)
An overlaid `mplsoccer` scouting wheel highlights the expansion in high pressing and chance quality (`2026–27` in gold vs. `2025–26` in slate gray), with finishing conversion (`Non-Penalty Goals/90`) as the sole inward dip.

![Tactical Style Shift Pizza Chart](assets/tactical_style_shift_pizza.png)

---

## Data Engineering & Statistical Rigor

| Technique | Implementation in This Project |
| :--- | :--- |
| **Progressive Filtering** | Moves transparently across 5 stages: Raw Totals (602) → Per-90 → Min-Minutes (`900+`, 346) → Non-Penalty Open Play → Behavioral Attackers (`shots/90 ≥ 1.5` or `xG/90 ≥ 0.20`, 105 players). |
| **Multi-Source `LEFT JOIN`** | Joins Real Madrid's all-competitions fixture table (`n = 52`) with Vini's match logs on parsed calendar dates (`pd.to_datetime`), preserving absent/injury matches instead of dropping them. |
| **Hypothesis Testing** | Uses a two-sided **Mann-Whitney U test** (`scipy.stats`) on non-normal match points (`0, 1, 3`) to separate signal from small-sample selection bias (`p = 0.8299`). |
| **Schema / Metric Drift Detection** | Within-season percentile ranking automatically caught a 7× raw jump in `Line-Breaking Passes/90` (`0.40 → 2.90`) whose percentile actually fell (`46.4 → 36.1`), flagging a provider definition change. |

---

## Linux DevOps Architecture

To bridge exploratory analysis and production operations, the Python pipeline runs automatically as a scheduled, least-privilege Linux service:

~~~text
systemd timer (daily, Persistent=true)
   └── triggers stats-pipeline.service (Type=oneshot, User=m1kux, Group=analytics_team)
          └── /usr/local/bin/run-stats-pipeline.sh  (SELinux-compliant Bash wrapper)
                 ├── executes .venv/bin/python src/run_pipeline.py (Agg headless backend)
                 ├── redirects stdout + stderr (2>&1) -> /srv/stats_pipeline/logs/pipeline_<TS>.log
                 ├── writes timestamped CSVs & PNGs   -> /srv/stats_pipeline/clean/
                 └── updates atomic soft links (ln -sfn) -> latest_output.csv & latest_chart.png
~~~

### Security & Systems Highlights (`ops/`)
* **Locked Shared Workspace (`3770`):** `ops/setup_workspace.sh` creates the `analytics_team` group and applies `chmod 3770` (`drwxrws--T`) to `/srv/stats_pipeline/{raw,clean,logs}`—enforcing **SGID group inheritance**, **Sticky Bit deletion protection**, and `Permission denied` for unauthorized users (`sudo -u nobody ls /srv/stats_pipeline`).
* **SELinux-Aware Deployment:** The Bash wrapper is installed to `/usr/local/bin/run-stats-pipeline.sh` (`bin_t` context) rather than executing directly out of `/home/`.
* **Self-Documenting Logs & Atomic Rollback Links:** Piping (`ls -t | head -n 1`) and `ln -sfn` guarantee downstream consumers can always read `latest_output.csv` and `latest_chart.png` without hardcoding timestamps.

---

## Repository Structure

~~~text
laliga-player-analytics-pipeline/
├── README.md                    # Project overview, findings, charts & architecture
├── requirements.txt             # Reproducible Python dependencies
├── .gitignore                   # Excludes .venv/, raw data dumps, logs & VIM swap files
├── assets/                      # High-resolution analytical visuals embedded in README
├── notebooks/
│   └── vini_jr_analysis.ipynb   # Full exploratory notebook (Sections 0–11)
├── src/
│   └── run_pipeline.py          # Headless CLI pipeline (fetch, clean, test, chart)
└── ops/
    ├── setup_workspace.sh       # Provisions group & /srv/stats_pipeline (3770 perms)
    ├── run_pipeline.sh          # Bash wrapper (redirection, piping, atomic symlinks)
    ├── stats-pipeline.service   # systemd oneshot service unit
    └── stats-pipeline.timer     # systemd persistent daily timer unit
~~~

---

## Quickstart

### 1. Local Pipeline Execution
~~~bash
git clone git@github.com:7atem09/laliga-player-analytics-pipeline.git
cd laliga-player-analytics-pipeline

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Place fotmob_laliga_seasons.json, rm_fixtures_25_26.csv, and vini_matchlogs_25_26.csv in data/raw/
python src/run_pipeline.py --raw-dir data/raw --out-dir output
~~~

### 2. Deploy Automated Linux Service (`systemd`)
~~~bash
sudo ./ops/setup_workspace.sh
sudo install -m 755 ops/run_pipeline.sh /usr/local/bin/run-stats-pipeline.sh
sudo cp ops/stats-pipeline.service ops/stats-pipeline.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now stats-pipeline.timer

# Trigger an immediate test run and inspect logs
sudo systemctl start stats-pipeline.service
systemctl status stats-pipeline.service --no-pager
~~~
