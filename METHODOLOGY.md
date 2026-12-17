# Ireland Under FPTP: Methodology

## Overview

This project simulates what the 2024 Irish General Election might have looked like under a First Past the Post (FPTP) electoral system, replacing the current Proportional Representation by Single Transferable Vote (PR-STV) system. It constructs 174 single-seat constituencies of roughly equal population and estimates which party or candidate would win each seat using a three-layer vote estimation model.

## 1. Building Constituencies

### Data Sources
- **Electoral Division (ED) boundaries**: 3,440 EDs from the CSO/Ordnance Survey Ireland, the smallest legally defined administrative areas in the state (Census 2022 boundaries)
- **ED population**: Census 2022 Small Area Population Statistics (SAPS) from the CSO
- **Local Electoral Area (LEA) boundaries**: 166 LEAs, each composed of whole EDs

### Process
The 3,440 EDs were grouped into 174 single-seat constituencies targeting approximately 29,600 people each (5.15 million total population / 174 seats). An algorithmic approach was used for the initial partition, grouping EDs within merged county zones (Dublin's four council areas merged, as were Cork City/County, Galway City/County, Limerick City/County, Waterford City/County, and North/South Tipperary). Seats were allocated to each zone proportionally using the largest remainder method.

The algorithm's output was then extensively reviewed and manually adjusted to ensure:
- **Contiguity**: Every constituency forms a single connected area (verified by graph connectivity of ED adjacency)
- **Population balance**: All constituencies between 20,321 and 43,905 people (ratio of 2.16:1, comparable to Westminster)
- **Urban boundaries**: Top 50 towns checked — all but a few intentional splits (Dundalk, Swords) are contained in a single constituency
- **County boundaries**: 33 constituencies cross county lines, all at natural border areas (mirroring real Dáil constituencies like Longford-Westmeath, Cavan-Monaghan)
- **Recognisable names**: Each constituency named after its main town or area

### Limitations
- EDs are the atomic unit and cannot be split. Some commuter-belt EDs have very large populations (e.g. Blanchardstown-Blakestown at 43,905), forcing their constituencies to be oversized.
- Population is based on Census 2022 total population, not the electoral register.

## 2. Estimating Vote Shares: Three-Layer Model

The model estimates vote shares for each FPTP constituency by blending three layers of information, then applying named candidate overrides.

### Data Sources
- **Census 2022 SAPS**: Demographic data for each ED (age, education, social class, housing type, nationality)
- **2024 Local Election results**: First preference votes for all candidates in all 166 LEAs, scraped from irelandelection.com
- **2024 General Election results**: First preference votes by party for all 43 Dáil constituencies, from official Oireachtas results
- **Top independent candidate data**: Per-LEA first preference vote share for the strongest individual independent candidate
- **Demographic regression coefficients**: OLS regression fitted at Dáil constituency level, stored in `candidate_personal_votes.json`

### Layer 1: Demographic Baseline

An OLS regression model predicts each party's vote share from five Census 2022 demographic features, aggregated to constituency level:

1. **Average age** (population-weighted mean from age band data)
2. **Average education level** (scored 1–6 from no formal to postgraduate)
3. **Average social class** (scored 1–6 from professional workers to unskilled)
4. **Percentage apartments** (apartments as % of total dwellings)
5. **Percentage non-Irish** (born outside Ireland as % of total born)

Features are standardised using the national mean and standard deviation. The regression was trained on 43 Dáil constituencies' 2024 GE results.

Predictive power varies dramatically by party:
- **Green Party**: R² = 0.61 (highly predictable from demographics)
- **Sinn Féin**: R² = 0.47
- **Fianna Fáil**: R² = 0.30
- **Fine Gael**: R² = 0.22
- **Independents**: R² < 0 (demographics useless — personal vote dominates)

Parties without a fitted demographic model (minor parties) default to national average vote share.

### Layer 2: Local Election Residual

The 2024 local election results capture geographic voting patterns not explained by demographics — local political culture, incumbency effects, organisational strength.

For each party in each LEA, a multiplicative national swing converts local election shares to estimated GE shares:

    adjusted_p = local_p × (GE_national_p / local_national_p)

Multiplicative swing preserves zeros: if a party had no local presence, it stays at zero. For **independents**, the top individual independent's share is used (not the aggregate), since under FPTP only one independent would typically be competitive. The swing target is calibrated to `GE_NATIONAL_IND × 0.52`, reflecting the fact that the top independent captures roughly half the total independent vote nationally.

Shares are population-weighted across EDs within each constituency.

### Blending Layers 1 and 2

The demographic and local predictions are blended using per-party weights fitted by leave-one-out cross-validation on the 43 Dáil constituencies:

    blended_p = w_demo × demographic_p + (1 - w_demo) × local_p

Per-party demographic weights (i.e. how much the demographic model contributes):
| Party | Demo Weight | Meaning |
|-------|------------|---------|
| PBP | 0.65 | Mostly demographic |
| II | 0.60 | Mostly demographic |
| GP | 0.50 | Equal blend |
| Aontú | 0.50 | Equal blend |
| FF | 0.45 | Slightly local |
| SF | 0.35 | Mostly local |
| LAB | 0.30 | Mostly local |
| FG | 0.15 | Almost all local |
| SD | 0.10 | Almost all local |
| IND | 0.00 | Pure local (demographics useless) |

The overall blend is approximately 30% demographic, 70% local.

### GE Constituency Cap

After blending, each party's share is capped at 1.3× their actual vote in the corresponding Dáil constituency in the 2024 GE. This prevents local election personal votes from creating implausible FPTP outcomes (e.g. a locally popular SD councillor's 30% local vote translating to an SD FPTP win where SD only polled 13% in the GE).

Parties that received 0% in a Dáil constituency (i.e. did not run) are zeroed out. Independent votes are exempt from this cap.

### OTH Fragmentation

The "Others" (OTH) category aggregates many separate minor parties (Right to Change, Irish Freedom Party, National Party, etc.). Under FPTP they would each run separately. Before winner determination, the OTH aggregate is halved to represent the largest single minor-party component competing rather than the full aggregate.

### Renormalisation

After caps and OTH fragmentation, shares are renormalised to 100%.

### Layer 3: Named Candidate Override

Certain candidates — particularly independents and party figures with outsized personal votes — would be near-certain to win their local seat under FPTP. After renormalisation, named candidate floors are applied.

Each named candidate has a pre-computed `fptp_vote` share derived from their actual GE first preference percentage multiplied by a uniform **1.45× concentration factor**. The rationale: a candidate who won X% across a multi-seat Dáil constituency would concentrate their vote in a smaller single-seat FPTP constituency.

If the model's blended share for a candidate's party is below their `fptp_vote`, the deficit is taken from other parties proportionally. This ensures named candidates always reach at least their concentrated FPTP share without disrupting the overall normalisation.

Each candidate is assigned to exactly one FPTP constituency by UID. Named candidates include:
- Independent TDs: Michael Healy-Rae, Michael Lowry, Brian Stanley, Carol Nolan, Verona Murphy, Mattie McGrath, Seán Canney, and others
- Independent Ireland TDs: Michael Fitzmaurice, Richard O'Donoghue, Michael Collins, Ken O'Flynn
- Small party figures: Peadar Toibín (Aontú), Alan Kelly (Labour)
- Party figures with outsized personal votes: Willie O'Dea (FF), Micheál Martin (FF), Simon Harris (FG)

### Phantom IND_2: Independent Fragmentation

Under FPTP, multiple independents would typically run in each constituency, fragmenting the independent vote. After determining the winner, a phantom "IND (others)" share is added for display purposes using the ratio of non-top to top independent vote from local election data in that area.

This phantom share is capped at **15 percentage points** to prevent implausible totals in areas with high local-election independent fragmentation.

### Winner Determination

The party with the highest blended share (after all caps, overrides, and renormalisation) wins the seat. The winner is determined from the 11 real parties only — phantom IND_2 and OTH_2 are display-only and do not compete.

## 3. Key Assumptions and Caveats

### What the model captures
- **Geographic variation in party support** at a granular (LEA/ED) level
- **Demographic predictability** of party support (strong for GP/SF, weak for IND)
- **The FPTP seat bonus** for large, broadly-supported parties
- **Strong personal votes** for well-known candidates
- **The elimination of small parties** without geographically concentrated support

### What the model does not capture
- **Tactical voting**: Under FPTP, voters would behave differently — supporters of smaller parties might consolidate behind a major party
- **Different candidate selection**: Parties would run exactly one candidate per constituency
- **Campaign effects**: FPTP campaigns are fundamentally different from PR-STV campaigns
- **Transfer patterns**: Under PR-STV, lower preferences matter enormously. Under FPTP, only first preferences count.
- **Independent consolidation**: In practice, strong independents would likely face fewer independent competitors under FPTP as weaker candidates are squeezed out

### Known limitations
- The IND_2 phantom can still produce high combined independent totals (50%+) in areas with very strong independent TDs (e.g. Portlaoise with Brian Stanley)
- Per-party blend weights were fitted on 43 Dáil constituencies — a small training set
- Population rather than electorate is used for constituency sizing

## 4. Data Sources

| Data | Source | Date |
|------|--------|------|
| ED boundaries | CSO/Ordnance Survey Ireland (data.gov.ie) | 2022 |
| ED population | Census 2022 SAPS (CSO) | 2022 |
| ED demographics | Census 2022 SAPS — age, education, social class, housing, nationality | 2022 |
| LEA boundaries | CSO/Ordnance Survey Ireland (data.gov.ie) | 2022 |
| Local election results | irelandelection.com | June 2024 |
| General election results | Houses of the Oireachtas official results | November 2024 |
| Dáil constituency boundaries | Ordnance Survey Ireland (data.gov.ie) | 2023 |
| Demographic regression model | OLS fitted to Dáil constituency GE results vs Census features | 2024 |
