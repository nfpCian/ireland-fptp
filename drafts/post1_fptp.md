# What If Ireland Used First Past the Post?

*174 single-seat constituencies, modelled from the 2024 General Election*

Nearly ten years ago, two friends — Ross and Kieran — challenged me with a question over pints: what would Irish elections actually look like under first-past-the-post? I thought about it for a moment and replied, "give me six months and a team of research assistants."

It took ten years. But I finally have my team of research assistants — they just happen to be artificial.

Welcome to **The Tally**, a new home for the kind of obsessive Irish political analysis that doesn't fit in a tweet or a panel discussion. Data-heavy, assumption-transparent, and deeply nerdy. If you've ever spent an afternoon arguing about transfer patterns in Cork South-Central, this is for you.

And we're starting with the big one.

## The Question

Ireland uses PR-STV — proportional representation by single transferable vote. It's a system so elegant and so peculiar that it's essentially unique to us and Malta. Voters rank candidates in order of preference, and through a baroque but beautiful counting process, seats are allocated roughly in proportion to support.

But what if we didn't? What if Ireland used the same system as the UK, the US, Canada, and India — first past the post? One seat per constituency. Whoever gets the most votes wins. No transfers. No proportionality. Just a raw plurality.

It sounds simple. Modelling it is anything but.

## Building 174 Constituencies

Ireland currently elects 174 TDs from 43 multi-seat constituencies. Under FPTP, you need 174 *single-seat* constituencies — one TD each. Building them from scratch means solving a puzzle with several constraints pulling in different directions.

### Starting from the Ground Up: Electoral Divisions

The atomic unit is the Electoral Division — Ireland's 3,440 smallest administrative areas, each with known Census population. Every constituency must be built from whole EDs. No splitting an ED across two seats. This is non-negotiable: EDs are how we count people, and they're the smallest unit for which we have both demographic data and electoral returns.

EDs nest within Local Electoral Areas (166 LEAs across the country), which is where we have actual local election data from 2024. Keeping LEAs intact within constituencies where possible means we can more reliably estimate vote shares. Where an LEA had to be split, it was done at ED level with an eye on geographic coherence.

### Contiguity

Every constituency must be geographically contiguous — a single connected area, no detached fragments. This sounds obvious but is surprisingly hard to achieve algorithmically. The initial partition produced 68 non-contiguous constituencies. Each had to be manually inspected and repaired by moving individual EDs to adjacent seats.

### Population Balance

The target population per constituency is about 29,600 (5.15 million people divided by 174 seats). In practice, perfect equality is impossible when building from irregularly-shaped EDs, so the question is how much variation to tolerate.

Our range runs from 20,321 (Kildare) to 43,905 (Blanchardstown) — a ratio of 2.16 to 1. For context, Westminster's 2024 boundaries keep most seats within ±5% of quota, giving a ratio of about 1.1:1 — but that excludes the protected island seats. Include Na h-Eileanan an Iar (population ~21,000 versus a quota of 73,000) and Westminster's ratio blows out to 3.5:1. We're comfortably between those extremes.

### Urban Boundaries

Cities and large towns should, where possible, not be split across constituencies. Nobody wants half of Kilkenny in one seat and half in another. We checked the top 50 towns in the country and all but a handful are contained within a single constituency. The exceptions are places like Dundalk (33,000 people — too large for one seat, intentionally split into Dundalk North and South) and Swords (split between Swords and Donabate, where moving 10,000 people to unify the town would create an oversized seat).

### County Boundaries

This is where it gets contentious. Irish people identify strongly with their county — splitting a constituency across county lines feels wrong. But Ireland's 26 counties vary enormously in population. Longford has 46,751 people — not enough for two seats, too many for one. So Granard constituency spills into Westmeath, mirroring the real-life Longford-Westmeath Dáil constituency.

We ended up with 33 constituencies that cross county boundaries. Three were genuine algorithmic errors that we fixed (Offaly EDs wrongly placed in a Kildare seat, Fingal EDs in a Meath seat, Cork EDs in a Limerick seat). The remaining 30 are natural border-area crossings — Carrick-on-Shannon pulling in some Roscommon, Blessington straddling Wicklow and Kildare, Athlone bridging Westmeath and Roscommon. In each case, there's a geographic and community logic. Real Dáil constituencies cross county boundaries all the time: Longford-Westmeath, Cavan-Monaghan, Sligo-Leitrim.

### Naming

Every constituency needed a name, and this turned out to be surprisingly subjective. We went through several passes. "West Cork" became Macroom (its main town). "Tipperary South East" became Fethard. "East Clare" became Shannon. "Roscrea" had to be renamed Newport when we realised the town of Roscrea was actually in the neighbouring Thurles constituency. "Portlaw" became Kilmacthomas. Each rename involved checking which towns were actually *in* the constituency rather than just nearby.

## The Headline Finding

Under FPTP with 2024 first-preference votes:

| Party | Vote Share | FPTP Seats | PR-STV Seats | Change |
|-------|-----------|------------|--------------|--------|
| Fine Gael | 20.8% | 56 | 38 | +18 |
| Sinn Féin | 19.0% | 53 | 39 | +14 |
| Fianna Fáil | 21.9% | 51 | 48 | +3 |
| Independents | 13.2% | 8 | 16 | -8 |
| Labour | 4.7% | 1 | 11 | -10 |
| Social Democrats | 4.8% | 1 | 11 | -10 |
| Others | — | 4 | 9 | -5 |

The three big parties would hoover up almost every seat — 160 out of 174. Labour and the Social Democrats, despite nearly 10% of the vote between them, would be virtually wiped out. The Greens would win nothing.

And here's the twist: **Fianna Fáil gets the most first-preference votes but the fewest seats of the big three.** FF finishes second in 85 constituencies — nearly half the Dáil. Their vote is the most evenly spread of any party (standard deviation 7.7%, versus 8.0% for FG and 8.6% for SF). Under FPTP, you need concentrated support, not broad appeal. FF is competitive everywhere but dominant nowhere.

This also reveals something about how FF benefits from the current system. Under PR-STV, FF converts 21.9% of first preferences into 27.6% of seats — the biggest proportionality bonus of any party, worth nearly six percentage points. They are everyone's second preference. Transfers from Fine Gael, from independents, even eventually from Sinn Féin, flow disproportionately to Fianna Fáil. Under FPTP, that transfer advantage vanishes entirely.

## Explore the Map

The full interactive map is live at **[interactives.baldo.ie/ireland-fptp](https://ireland-fptp.pages.dev)**. Hover over any constituency to see the estimated vote breakdown. The sidebar shows the seat projection alongside actual 2024 results for comparison.

## What's Next

This is just the first cut. Future posts on The Tally will dig into:

- **The demographic model** — which Irish parties are most "tribal"? A regression analysis of Census data reveals that the Green Party vote is the most predictable from demographics alone. What does that tell us about their coalition?
- **The transfer tax** — quantifying exactly how much PR-STV helps Fianna Fáil and hurts smaller parties
- **The personal vote** — Brian Stanley, the Healy-Raes, Michael Lowry: which TDs survive on personal brand alone, and would they survive under FPTP?
- **The methodology** — for the true nerds, a deep dive into the three-layer estimation model (demographic baseline + local election residual + personal vote overlay)

I'd love to hear what *you* want to see. What questions about Irish elections keep you up at night? What assumptions should I challenge? Reply to this post or get in touch — this is meant to be a conversation, not a lecture.

## A Note on Tools

I want to be transparent: this project was built collaboratively with Claude, Anthropic's AI assistant. The constituency boundaries, the vote estimation model, the demographic regression, the interactive map — all of it was a conversation between a human with domain knowledge and an AI with computational stamina. I provided the political judgment (this constituency name is wrong, that boundary doesn't make sense, Fianna Fáil don't do that well in Blackrock). Claude provided the ability to manipulate 3,440 electoral divisions, run leave-one-out cross-validation on 43 Dáil constituencies, and rebuild an interactive map thirty times in an afternoon.

Ten years ago, this project would have required a team of research assistants, a GIS analyst, and several months of work. Today it required one political nerd with a subscription. That's not a threat to expertise — the model is only as good as the judgment applied to it. But it is a genuine transformation in what one person can explore. I'm excited to see where it goes.

*The Tally is a new Substack about Irish electoral analysis, data, and the occasionally reckless application of quantitative methods to a qualitative country. Subscribe at [teaili.substack.com](https://teaili.substack.com) to get future posts delivered to your inbox.*
