# Who Votes for Whom? A Demographic Model of Irish Voting Patterns

## Summary

Using Census 2022 demographic data and 2024 election results, we built regression models predicting party vote shares from just five demographic variables: average age, average education level, average social class, percentage of households in apartments, and percentage of non-Irish born residents.

The results reveal which parties' support is driven by demographics (the Greens, Sinn Féin) and which is driven by individual candidates (Independents, Aontú). The model also systematically identifies "personal vote" constituencies where a candidate significantly outperforms what demographics alone would predict.

## Background

This analysis emerged from a larger project simulating Irish elections under First Past the Post. We needed a way to estimate how people in new hypothetical constituencies would vote. A common approach — applying uniform swing from local elections to general elections — proved inadequate because it couldn't distinguish between genuine party support and individual candidates' personal followings. A demographic approach offered a more principled alternative.

## Data

- **Demographics**: Census 2022 Small Area Population Statistics (SAPS), aggregated to Local Electoral Area (LEA, n=166) and Dáil constituency (n=43) levels
- **Votes**: 2024 Local Election first preferences (166 LEAs) and 2024 General Election first preferences (43 constituencies)

Five demographic variables were constructed from the raw census data:

| Variable | Construction | Range |
|----------|-------------|-------|
| Average age | Population-weighted midpoint of age bands | 32–45 years |
| Average education | Weighted scale: 1 (primary) to 6 (postgraduate) | 3.1–5.2 |
| Average social class | Weighted scale: 1 (professional) to 6 (unskilled) | 2.1–3.5 |
| % apartments | Households in flats/apartments | 1–72% |
| % non-Irish born | Residents born outside Ireland | 9–47% |

Dimensionality was aggressively reduced to avoid overfitting, particularly with only 43 Dáil observations. Each composite variable captures a latent construct (affluence, urbanity, diversity) that would otherwise require multiple correlated inputs.

## Three Models

We fitted three separate OLS regressions, one for each party, on three different datasets:

1. **LEA Raw** (n=165): demographics predict unadjusted local election vote shares
2. **LEA Adjusted** (n=165): demographics predict local election shares after multiplicative national swing to approximate GE levels
3. **Dáil GE** (n=42): demographics predict actual 2024 General Election first preference vote shares

### Results: R² by Party

| Party | LEA Raw | LEA Adjusted | Dáil GE (adj.) |
|-------|---------|-------------|----------------|
| Green Party | 0.435 | 0.446 | **0.610** |
| Sinn Féin | 0.359 | 0.357 | **0.469** |
| PBP-Solidarity | 0.259 | 0.274 | **0.307** |
| Fianna Fáil | 0.193 | 0.193 | **0.218** |
| Social Democrats | 0.179 | 0.195 | 0.162 |
| Fine Gael | 0.163 | 0.186 | 0.140 |
| Labour | 0.153 | 0.139 | 0.138 |
| Ind. Ireland | 0.225 | 0.216 | 0.107 |
| Aontú | 0.065 | 0.064 | 0.055 |
| Independents | 0.037 | 0.033 | **-0.036** |

## Findings

### The demographically predictable parties

**The Green Party** is by far the most demographically predictable force in Irish politics. Over 60% of the variation in their vote share across constituencies can be explained by just five census variables. The Green voter profile is clear: higher education, urban (apartment-dwelling), and — slightly — more Irish-born. This is the party of the educated urban professional class.

**Sinn Féin** is the second most predictable, with demographics explaining almost half the variation in their GE vote. The Sinn Féin voter is younger, less educated (in formal terms), lower social class, and lives in areas with higher non-Irish populations. The non-Irish finding likely proxies for newer housing estates and urban areas with more immigration rather than non-Irish people voting SF. The education coefficient is the largest of any party-variable combination in the entire analysis: a one standard deviation decrease in average education level is associated with nearly 18 percentage points more Sinn Féin vote share at constituency level.

**PBP-Solidarity** follows a similar urban-working-class pattern to Sinn Féin but is far more concentrated in apartment-dwelling areas (urban Dublin in particular).

### The broad-church parties

**Fianna Fáil** and **Fine Gael** are both weakly predicted by demographics. This is exactly what you'd expect from two parties that have competed for the centre ground for a century — their support bases are broad and geographically diffuse rather than concentrated in particular demographic segments.

What signal does exist is interesting: FF performs better in areas with fewer apartments (rural) and lower professional classes, while FG is hard to pin down demographically at all (adj. R² of just 0.14).

### The personal vote parties

**Independents** have a negative adjusted R² at Dáil level — demographics are literally worse than just guessing the national average. This confirms what every Irish political observer knows: the independent vote is about individuals, not demographics. Michael Lowry in Thurles, the Healy-Raes in Kerry, Mattie McGrath in Tipperary — these votes follow people, not census categories.

**Aontú** (adj. R² = 0.055) is almost entirely the personal vote of party leader Peadar Toibín in Meath West. Remove that constituency and the party's vote is demographically random noise.

**Independent Ireland** (adj. R² = 0.107) is similar — it's Fitzmaurice in Roscommon, O'Donoghue in Limerick, and Collins in West Cork. Remove those three constituencies and the demographic signal vanishes.

**Labour** (adj. R² = 0.138) sits in an interesting middle ground. There is a faint demographic signal (urban, apartment areas) but the biggest driver of Labour's vote is specific candidates: Alan Kelly in Tipperary, George Lawlor in Wexford, Ged Nash in Louth. Labour retains a demographic base but its electoral performance depends heavily on candidate quality.

### Raw vs adjusted local results

A striking finding: adjusting local election results by national swing makes almost no difference to demographic predictiveness. The R² values for LEA Raw and LEA Adjusted are virtually identical for every party. This means the swing adjustment (which converts local election shares to approximate GE levels) shifts the level of support but preserves relative geographic patterns. Demographics predict the geography of voting equally well whether we're looking at local or general election data.

## The Residual Map: Identifying Personal Votes

The most practically useful output of the Dáil model is its residuals — constituencies where actual vote shares dramatically exceed demographic predictions. These are precisely the places where individual candidates matter most:

| Constituency | Party | Actual | Predicted | Residual | Likely candidate |
|-------------|-------|--------|-----------|----------|-----------------|
| Tipperary South | IND | 45.4% | 18.4% | +27.0pp | Mattie McGrath / Seamus Healy |
| Laois | IND | 33.8% | 12.4% | +21.4pp | Brian Stanley |
| Roscommon-Galway | II | 29.2% | 8.3% | +20.9pp | Michael Fitzmaurice |
| Tipperary North | IND | 36.4% | 15.9% | +20.5pp | Michael Lowry |
| Kerry | IND | 37.2% | 17.4% | +19.8pp | Healy-Raes |
| Limerick County | II | 23.1% | 5.7% | +17.5pp | Richard O'Donoghue |
| Mayo | FG | 35.1% | 18.9% | +16.1pp | Enda Kenny legacy |
| Offaly | IND | 31.5% | 16.2% | +15.3pp | Carol Nolan |
| Meath West | AONTU | 20.1% | 5.7% | +14.3pp | Peadar Toibín |
| Cork South-West | II | 23.3% | 9.8% | +13.5pp | Michael Collins |
| Cork South-Central | FF | 36.8% | 24.5% | +12.2pp | Micheál Martin |
| Tipperary North | LAB | 15.4% | 3.3% | +12.2pp | Alan Kelly |
| Wexford | LAB | 13.8% | 1.7% | +12.0pp | George Lawlor |

Every single large residual corresponds to a well-known political figure. The model doesn't know who these people are — it just sees the gap between demographic prediction and reality. That gap is the personal vote.

## Implications for FPTP Modelling

For the FPTP simulation, this analysis suggests a two-layer approach:

1. **Demographic baseline**: For the three main parties and the Greens, demographics provide a useful baseline prediction of vote shares at any geographic level. The model can predict approximately what FF, FG, SF, and GP would get in any hypothetical FPTP constituency based on its census profile.

2. **Personal vote overlay**: For independents, Independent Ireland, Labour, and Aontú, demographics tell us almost nothing. These parties' electoral performance is almost entirely a function of specific candidates in specific places. The FPTP model must identify these candidates and assign their vote to the specific constituency they would contest.

The parties that would be most disadvantaged by FPTP are exactly those with demographically diffuse support (FF, FG) — not because they'd lose votes, but because they'd win pluralities almost everywhere, converting 21% of the vote into 35% of the seats. The parties most disadvantaged in terms of seat efficiency would be those with geographically concentrated but minority support (Greens, SD) who would pile up votes in urban seats without winning pluralities.

## Methodological Notes

- All regressions are simple OLS with standardised predictors. No regularisation was applied given the small number of features.
- Adjusted R² is reported for the Dáil model (n=42) to penalise for the 5 degrees of freedom consumed. At the LEA level (n=165), overfitting is less of a concern.
- The LEA model uses swing-adjusted local election data as a proxy for GE behaviour at LEA level, since actual GE data is only available at Dáil constituency level.
- Social class categories follow the CSO classification: Professional Workers, Managerial & Technical, Non-Manual, Skilled, Semi-Skilled, Unskilled.
- Education levels are weighted on a 1–6 scale from primary/no formal education to postgraduate qualification.
