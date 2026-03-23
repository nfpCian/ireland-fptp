# Ireland Under FPTP: Methodology

## Overview

This project simulates what the 2024 Irish General Election might have looked like under a First Past the Post (FPTP) electoral system, replacing the current Proportional Representation by Single Transferable Vote (PR-STV) system. It constructs 174 single-seat constituencies of roughly equal population and estimates which party or candidate would win each seat based on first preference vote data.

## 1. Building Constituencies

### Data Sources
- **Electoral Division (ED) boundaries**: 3,420 EDs from the CSO/Ordnance Survey Ireland, the smallest legally defined administrative areas in the state (Census 2022 boundaries)
- **ED population**: Census 2022 Small Area Population Statistics (SAPS) from the CSO
- **Local Electoral Area (LEA) boundaries**: 166 LEAs, each composed of whole EDs

### Process
The 3,420 EDs were grouped into 174 single-seat constituencies targeting approximately 29,600 people each (5,149,139 total population ÷ 174 seats), consistent with the constitutional requirement of one TD per 20,000–30,000 people.

An algorithmic approach was used for the initial partition, grouping EDs within merged county zones (Dublin's four council areas merged, as were Cork City/County, Galway City/County, Limerick City/County, Waterford City/County, and North/South Tipperary). Seats were allocated to each zone proportionally using the largest remainder method.

The algorithm's output was then extensively reviewed and manually adjusted to ensure:
- **Contiguity**: Every constituency forms a single connected area (verified by graph connectivity of ED adjacency)
- **Population balance**: All constituencies between 20,529 and 43,905 people (the sole outlier being Blanchardstown, an indivisible 43,905-person ED)
- **Sensible geography**: City constituencies respect urban boundaries; rural constituencies follow recognisable local boundaries
- **Recognisable names**: Each constituency is named after the main town or area it contains

A new constituency ("North Cork") was created by taking EDs from four adjacent constituencies to reach exactly 174 seats. One constituency (Edenderry) was dissolved and its EDs distributed among neighbours.

### Limitations
- EDs are the atomic unit and cannot be split. Some EDs in commuter-belt areas have very large populations (e.g. Blanchardstown-Blakestown at 43,905, Lucan-Esker at 33,849), forcing their constituencies to be oversized.
- The population is based on Census 2022 total population, not the electoral register. Constituency populations should ideally be based on eligible voters.

## 2. Estimating Vote Shares

### Data Sources
- **2024 Local Election results**: First preference votes for all candidates in all 166 LEAs, scraped from irelandelection.com. Votes are aggregated by party for each LEA.
- **2024 General Election results**: First preference votes by party for all 43 Dáil constituencies, from the official Oireachtas results book. Individual candidate results for key independent and personal-vote candidates extracted from the same source.
- **Top independent candidate data**: For each LEA, the first preference vote of the strongest individual independent candidate (as distinct from the aggregate independent vote across all independent candidates).

### Step 1: Multiplicative National Swing

The 2024 local elections (June) and general election (November) had different vote shares nationally. A multiplicative swing is applied to convert local election vote shares to estimated general election shares:

For each party p in each LEA:

    adjusted_p = local_p × (GE_national_p / local_national_p)

This preserves local variation while ensuring national totals approximate the actual GE result. Multiplicative swing (rather than additive) was chosen because it preserves zeros: if a party had no local presence, it remains at zero even if the party gained nationally. This prevents personal votes (e.g. a Labour leader's vote in one constituency) from bleeding into areas where Labour had no candidate.

For **independents**, the top individual independent's vote share is used rather than the aggregate of all independent candidates, since under FPTP multiple independents would split the vote. The swing ratio is calibrated to the average top-independent share nationally rather than the aggregate.

### Step 2: Party Caps

To prevent local election personal votes from creating implausible FPTP outcomes, each party's vote in a given LEA is capped at 1.3× their actual vote in the corresponding Dáil constituency in the 2024 GE. This prevents, for example, a locally popular SD councillor's 30% local vote from translating into an SD FPTP win in an area where SD only polled 13% in the actual general election.

Independent (IND) votes are exempt from this cap as they are handled separately through the named candidate system.

Parties that received exactly 0% in a Dáil constituency (i.e. did not run a candidate) are zeroed out in all LEAs within that constituency.

### Step 3: Named Candidate Floors

Certain candidates — particularly independents with strong personal votes — would be near-certain to win under FPTP. The model identifies these candidates from the actual GE results and assigns each to a specific FPTP constituency.

For each named candidate, a **floor** is set equal to 2× their GE constituency-wide first preference percentage (capped at 50%). The rationale: a candidate who won X% across a multi-seat constituency would concentrate their vote in a single FPTP seat and likely perform significantly better there. The 2× multiplier is a rough estimate of this concentration effect.

The floor is applied at the **FPTP constituency level** (not the LEA level) to prevent vote leakage into adjacent constituencies. Each candidate is assigned to exactly one FPTP constituency based on their known home area or base.

Named candidates include:
- **Independent TDs**: Michael Healy-Rae (Killarney), Michael Lowry (Thurles), Brian Stanley (Portlaoise), Carol Nolan (Tullamore), Verona Murphy (New Ross), Mattie McGrath (Cashel), Seán Canney (Ballinasloe), and others
- **Independent Ireland TDs**: Michael Fitzmaurice (Roscommon), Richard O'Donoghue (Kilmallock), Michael Collins (Bantry), Ken O'Flynn (Mayfield)
- **Small party leaders**: Peadar Toibín/Aontú (Navan), Alan Kelly/Labour (Nenagh)
- **Party figures with outsized personal votes**: Willie O'Dea/FF (Limerick East), Micheál Martin/FF (Cork South Central), Simon Harris/FG (Greystones)

### Step 4: Constituency Aggregation

Each FPTP constituency's vote shares are computed as the population-weighted average of its constituent EDs' adjusted LEA-level shares. Named candidate floors are then applied. The result is renormalised to 100%, and the party with the highest share wins the seat.

## 3. Key Assumptions and Caveats

### What the model captures
- **Geographic variation in party support** at a granular (LEA) level
- **The FPTP seat bonus** for large, broadly-supported parties
- **Strong personal votes** for well-known independent and small-party candidates
- **The elimination of small parties** without geographically concentrated support

### What the model does not capture
- **Tactical voting**: Under FPTP, voters would behave differently — supporters of smaller parties might vote for a major party to prevent their least-preferred candidate winning, or e.g. PBP, Labour, SD and Green votes might converge on a plausible candidate. 
- **Different candidate selection**: Parties would run exactly one candidate per constituency under FPTP, changing internal party dynamics significantly.
- **Campaign effects**: FPTP campaigns are fundamentally different from PR-STV campaigns.
- **Independent fragmentation**: The model uses the top independent's local share as a proxy, but in practice the independent landscape would be very different under FPTP. Some strong independents would consolidate support; others would be squeezed by tactical voting.
- **Transfer patterns**: Under PR-STV, lower preferences matter enormously. Under FPTP, only first preferences count. The model uses first preferences throughout, which is appropriate, but the absence of transfers means the "insurance" effect of PR-STV (where smaller parties can be elected on transfers) disappears entirely.

### Known limitations
- The model over-estimates independent wins in areas with strong local election independent showings but no obvious GE-level independent candidate.
- The multiplicative swing can produce implausible results where local and general election patterns diverge sharply (e.g. areas where a party ran locally but not in the GE, or vice versa).
- Population rather than electorate is used for constituency sizing, which may under-represent areas with younger demographics.

## 4. Data Sources

| Data | Source | Date |
|------|--------|------|
| ED boundaries | CSO/Ordnance Survey Ireland (data.gov.ie) | 2022 |
| ED population | Census 2022 SAPS (CSO) | 2022 |
| LEA boundaries | CSO/Ordnance Survey Ireland (data.gov.ie) | 2022 |
| Local election results | irelandelection.com | June 2024 |
| General election results | Houses of the Oireachtas official results | November 2024 |
| Dáil constituency boundaries | Ordnance Survey Ireland (data.gov.ie) | 2023 |
