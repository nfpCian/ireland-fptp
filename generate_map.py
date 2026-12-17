#!/usr/bin/env python3
"""
Generate interactive HTML map of Ireland under FPTP with estimated 2024 GE results.

Methodology:
1. Use 2024 local election first preference data by LEA for granular vote distribution
2. Apply uniform national swing so aggregate national totals match 2024 GE first preferences
3. Each ED inherits its parent LEA's adjusted vote shares
4. Each FPTP constituency's votes = population-weighted average of its EDs' shares
5. Party with most votes wins each seat
"""

import csv
import json
from collections import defaultdict
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

PARTY_COLORS = {
    "FF": "#66BB66", "FG": "#6699FF", "SF": "#326760",
    "GP": "#99CC33", "LAB": "#CC3333", "SD": "#752F8B",
    "PBP": "#8B0000", "AONTU": "#44532A", "II": "#ADD8E6",
    "IND": "#CCCCCC", "OTH": "#999999",
}
PARTY_NAMES = {
    "FF": "Fianna Fáil", "FG": "Fine Gael", "SF": "Sinn Féin",
    "GP": "Green Party", "LAB": "Labour", "SD": "Social Democrats",
    "PBP": "PBP-Solidarity", "AONTU": "Aontú", "II": "Independent Ireland",
    "IND": "Independents", "OTH": "Others",
}
PARTIES = ["FF", "FG", "SF", "GP", "LAB", "SD", "PBP", "AONTU", "II", "IND", "OTH"]

# 2024 GE national first preference percentages (target)
GE_NATIONAL = {
    "FF": 21.86, "FG": 20.80, "SF": 19.01, "GP": 3.04, "LAB": 4.65,
    "SD": 4.81, "PBP": 2.84, "AONTU": 3.91, "II": 3.55, "IND": 13.20, "OTH": 2.33,
}


def load_local_results():
    with open('data/local_2024_results.json') as f:
        return json.load(f)


def compute_regional_swings(local_results, eds):
    """
    Compute per-Dáil-constituency swing by comparing:
    - Aggregated local election votes for LEAs within each Dáil constituency
    - Actual 2024 GE first preference results for that constituency
    Each ED (and hence LEA) gets the swing of the Dáil constituency it sits in.
    """
    with open('data/ge2024_by_constituency.json') as f:
        ge = json.load(f)['constituencies']
    with open('data/ed_to_dail.json') as f:
        ed_to_dail = json.load(f)
    with open('data/ed_boundaries.geojson') as f:
        ed_geo = json.load(f)

    # Map ED GUID -> CSO LEA name
    ed_to_lea = {}
    for feat in ed_geo['features']:
        ed_to_lea[feat['properties']['ED_GUID']] = feat['properties']['CSO_LEA']

    # Build CSO LEA name -> scraped LEA name mapping
    cso_to_scraped = {}
    scraped_names = set(local_results.keys())
    for cso in set(ed_to_lea.values()):
        if cso in scraped_names:
            cso_to_scraped[cso] = cso
            continue
        cu = cso.upper().replace('-', ' ').replace('–', ' ')
        best, best_score = None, 0
        for s in scraped_names:
            su = s.upper().replace('-', ' ').replace('–', ' ')
            overlap = len(set(cu.split()) & set(su.split()))
            if overlap > best_score:
                best_score = overlap
                best = s
        if best_score > 0:
            cso_to_scraped[cso] = best

    # For each Dáil constituency, aggregate local election votes from its EDs' LEAs
    dail_local = defaultdict(lambda: defaultdict(int))
    for guid, dail_name in ed_to_dail.items():
        cso_lea = ed_to_lea.get(guid)
        if not cso_lea:
            continue
        scraped = cso_to_scraped.get(cso_lea)
        if not scraped or scraped not in local_results:
            continue
        for party, votes in local_results[scraped]['votes'].items():
            p = party if party in PARTIES else "OTH"
            dail_local[dail_name][p] += votes

    # Compute swing per Dáil constituency
    dail_swings = {}
    print("Regional swings (top changes per Dáil constituency):")
    for dail_name in sorted(ge.keys()):
        local_votes = dail_local.get(dail_name, {})
        local_total = sum(local_votes.values())
        if local_total == 0:
            dail_swings[dail_name] = {p: 0 for p in PARTIES}
            continue

        ge_data = ge[dail_name]
        swing = {}
        notable = []
        for p in PARTIES:
            local_pct = local_votes.get(p, 0) / local_total * 100
            ge_pct = ge_data.get(p, 0)
            swing[p] = ge_pct - local_pct
            if abs(swing[p]) > 4:
                notable.append(f"{p} {swing[p]:+.1f}")

        dail_swings[dail_name] = swing
        print(f"  {dail_name:30s}: {', '.join(notable) if notable else '(small)'}")

    # Build ED-level swing lookup: each ED gets swing of its Dáil constituency
    ed_swing = {}
    for guid, dail_name in ed_to_dail.items():
        ed_swing[guid] = dail_swings.get(dail_name, {p: 0 for p in PARTIES})

    # Also build LEA-level swing: average of swings of EDs in that LEA
    lea_swing = defaultdict(lambda: defaultdict(float))
    lea_swing_count = defaultdict(int)
    for guid, swing in ed_swing.items():
        cso_lea = ed_to_lea.get(guid)
        if not cso_lea:
            continue
        scraped = cso_to_scraped.get(cso_lea)
        if not scraped:
            continue
        for p in PARTIES:
            lea_swing[scraped][p] += swing.get(p, 0)
        lea_swing_count[scraped] += 1

    # Average
    for lea_name in lea_swing:
        count = lea_swing_count[lea_name]
        if count > 0:
            for p in PARTIES:
                lea_swing[lea_name][p] /= count

    return dict(lea_swing)


def build_lea_vote_shares(local_results, lea_swings):
    """Build vote shares using:
    1. Multiplicative NATIONAL swing as baseline (prevents regional personal vote leakage)
    2. Top independent's share instead of aggregate (models FPTP vote-splitting)
    3. Personal vote bonuses for specific candidates in their home LEAs
    """
    try:
        with open('data/top_independent.json') as f:
            top_ind_data = json.load(f)
    except:
        top_ind_data = {}

    try:
        with open('data/ge_candidates.json') as f:
            ge_cands = json.load(f)
    except:
        ge_cands = []

    with open('data/ge2024_by_constituency.json') as f:
        ge_all = json.load(f)['constituencies']

    pv_data = []  # No longer used - replaced by ge_candidates

    # Build personal vote lookup: LEA name -> list of (party, excess_pp)
    # Also need to know which Dáil constituency each LEA is in
    with open('data/ed_to_dail.json') as f:
        ed_to_dail = json.load(f)
    with open('data/ed_boundaries.geojson') as f:
        ed_geo_pv = json.load(f)
    ed_to_lea_pv = {}
    for feat in ed_geo_pv['features']:
        ed_to_lea_pv[feat['properties']['ED_GUID']] = feat['properties']['CSO_LEA']

    # Map each LEA to its primary Dáil constituency
    from collections import Counter
    lea_dail_votes = defaultdict(Counter)
    for guid, dail in ed_to_dail.items():
        lea = ed_to_lea_pv.get(guid, '')
        lea_dail_votes[lea][dail] += 1
    lea_to_dail = {}
    for lea, counts in lea_dail_votes.items():
        lea_to_dail[lea] = counts.most_common(1)[0][0]

    # CSO name -> scraped name mapping
    scraped_names = set(local_results.keys())
    cso_to_scraped = {}
    for cso in set(ed_to_lea_pv.values()):
        if cso in scraped_names:
            cso_to_scraped[cso] = cso
            continue
        cu = cso.upper().replace('-', ' ')
        best, best_score = None, 0
        for s in scraped_names:
            su = s.upper().replace('-', ' ')
            overlap = len(set(cu.split()) & set(su.split()))
            if overlap > best_score:
                best_score = overlap
                best = s
        if best_score > 0:
            cso_to_scraped[cso] = best

    scraped_to_cso = {v: k for k, v in cso_to_scraped.items()}

    # (personal votes now handled via ge_candidates.json)

    # Compute local national averages
    local_totals = defaultdict(int)
    for lea_data in local_results.values():
        for party, v in lea_data['votes'].items():
            if party in PARTIES:
                local_totals[party] += v
            else:
                local_totals["OTH"] += v
    local_grand_total = sum(local_totals.values())
    local_national_pct = {p: local_totals[p] / local_grand_total * 100 for p in PARTIES}

    lea_shares = {}
    for lea_name, lea_data in local_results.items():
        votes = defaultdict(int)
        for party, v in lea_data['votes'].items():
            if party in PARTIES:
                votes[party] += v
            else:
                votes["OTH"] += v

        total = sum(votes.values())
        if total == 0:
            continue

        # For independents: use top independent's share, not aggregate
        top_ind = top_ind_data.get(lea_name, {})
        local_top_ind_pct = top_ind.get('top_ind_pct', 0)

        # Apply multiplicative NATIONAL swing (not regional)
        # For independents, use top-independent share but calibrate the swing
        # ratio to the top-IND national average, not the aggregate
        adjusted = {}

        # Compute average top-IND share nationally for calibration
        all_top_ind = [d.get('top_ind_pct', 0) for d in top_ind_data.values() if d.get('top_ind_pct', 0) > 0]
        avg_top_ind = sum(all_top_ind) / len(all_top_ind) if all_top_ind else 10.0

        for p in PARTIES:
            local_pct = votes[p] / total * 100
            if p == "IND":
                local_pct = local_top_ind_pct
                # Swing ratio calibrated to top-IND average, not aggregate
                if avg_top_ind > 0.1:
                    ratio = GE_NATIONAL['IND'] / avg_top_ind
                else:
                    ratio = 1.0
            elif local_national_pct.get(p, 0) > 0.1:
                ratio = GE_NATIONAL[p] / local_national_pct[p]
            else:
                ratio = 1.0

            adjusted[p] = max(local_pct * ratio, 0)

        # Note: we don't zero out parties that didn't run in the GE constituency
        # because under FPTP they might choose to run in different places.
        # The local election data captures their underlying support.
        cso_name = scraped_to_cso.get(lea_name, '')
        dail_const = lea_to_dail.get(cso_name, '')

        # Cap generic IND at national average. This represents unnamed local
        # independents who wouldn't win a GE seat under FPTP.
        # Named GE candidates (Lowry, Murphy etc) override this at constituency
        # level with their actual GE vote share.
        if adjusted.get('IND', 0) > GE_NATIONAL['IND']:
            adjusted['IND'] = GE_NATIONAL['IND']

        # Cap all parties at their actual GE constituency vote share
        # A party can't do better in a sub-area than it did across the whole
        # Dáil constituency, unless there's a named candidate floor pushing it up
        if dail_const and dail_const in ge_all:
            ge_const = ge_all[dail_const]
            named_parties = set(c['party'] for c in ge_cands
                               if c['home_lea'].upper().replace('-',' ') == lea_name.upper().replace('-',' '))
            for p in PARTIES:
                if p in named_parties or p == 'IND':
                    continue  # Named IND candidates handled at constituency level
                ge_cap = ge_const.get(p, 0)
                if ge_cap > 0 and adjusted.get(p, 0) > ge_cap * 1.3:
                    adjusted[p] = ge_cap * 1.3
                elif ge_cap == 0 and adjusted.get(p, 0) > 0:
                    # Party didn't run in GE - zero them out
                    adjusted[p] = 0

        # Renormalize to 100%
        adj_total = sum(adjusted.values())
        if adj_total > 0:
            for p in adjusted:
                adjusted[p] = adjusted[p] / adj_total * 100

        lea_shares[lea_name] = adjusted

    return lea_shares


def load_ed_data():
    """Load ED population and geographic data."""
    ed_pop = {}
    with open('data/saps_ed.csv', encoding='latin-1') as f:
        reader = csv.reader(f)
        headers = next(reader)
        t_idx = headers.index('T1_1AGETT')
        for row in reader:
            if row[2] == 'Ireland':
                continue
            ed_pop[row[0]] = int(row[t_idx])

    with open('data/ed_boundaries.geojson') as f:
        ed_geo = json.load(f)

    eds = {}
    for feature in ed_geo['features']:
        props = feature['properties']
        guid = props['ED_GUID']
        if guid in ed_pop:
            eds[guid] = {
                'name': props['ED_ENGLISH'],
                'county': props['COUNTY_ENGLISH'],
                'lea': props['CSO_LEA'],
                'population': ed_pop[guid],
            }
    return eds


def match_lea_names(eds, lea_shares):
    """Map CSO LEA names to scraped LEA names (fuzzy matching)."""
    cso_leas = set(ed['lea'] for ed in eds.values())
    scraped_leas = set(lea_shares.keys())

    mapping = {}
    for cso_name in cso_leas:
        # Try exact match first
        if cso_name in scraped_leas:
            mapping[cso_name] = cso_name
            continue

        # Try case-insensitive
        cso_upper = cso_name.upper().replace('-', ' ').replace('–', ' ')
        best = None
        best_score = 0
        for scraped in scraped_leas:
            scraped_upper = scraped.upper().replace('-', ' ').replace('–', ' ')
            # Simple word overlap score
            cso_words = set(cso_upper.split())
            scraped_words = set(scraped_upper.split())
            overlap = len(cso_words & scraped_words)
            if overlap > best_score:
                best_score = overlap
                best = scraped

        if best_score > 0:
            mapping[cso_name] = best

    print(f"\nLEA name matching: {len(mapping)}/{len(cso_leas)} CSO LEAs matched")
    unmatched = cso_leas - set(mapping.keys())
    if unmatched:
        print(f"  Unmatched: {sorted(unmatched)}")

    return mapping


def estimate_constituency_votes(const_data_path, eds, lea_shares, lea_mapping):
    """Estimate vote shares for each FPTP constituency."""
    with open(const_data_path) as f:
        const_data = json.load(f)

    with open('data/constituencies.geojson') as f:
        const_geo = json.load(f)

    # Build ED GUID to LEA share mapping
    ed_shares = {}
    for guid, ed in eds.items():
        cso_lea = ed['lea']
        scraped_lea = lea_mapping.get(cso_lea)
        if scraped_lea and scraped_lea in lea_shares:
            ed_shares[guid] = lea_shares[scraped_lea]

    # Load candidate data with FPTP constituency assignments
    try:
        with open('data/ge_candidates.json') as f:
            ge_cands_const = json.load(f)
    except:
        ge_cands_const = []

    # Build candidate floors by FPTP constituency UID (stable) or name (fallback)
    cand_floors = defaultdict(list)
    for c in ge_cands_const:
        fptp_uid = c.get('fptp_uid')
        fptp_name = c.get('fptp_constituency')
        if fptp_uid:
            cand_floors[fptp_uid].append((c['party'], c['fptp_floor'], c['candidate']))
        elif fptp_name:
            cand_floors[fptp_name].append((c['party'], c['fptp_floor'], c['candidate']))

    # Use ED lists from constituency_data.json to match
    const_by_id = {c['id']: c for c in const_data}
    for feature in const_geo['features']:
        props = feature['properties']
        cid = props['id']
        cd = const_by_id.get(cid)
        matched_eds = cd['eds'] if cd else []

        # Population-weighted vote shares
        total_pop = sum(eds[g]['population'] for g in matched_eds if g in eds)
        votes = {p: 0.0 for p in PARTIES}

        for guid in matched_eds:
            if guid not in ed_shares or guid not in eds:
                continue
            pop = eds[guid]['population']
            weight = pop / total_pop if total_pop > 0 else 0
            for p in PARTIES:
                votes[p] += ed_shares[guid].get(p, 0) * weight

        # Apply candidate floors for THIS specific FPTP constituency (by UID or name)
        const_uid = props.get('uid', '')
        const_name = props['name']
        floors = cand_floors.get(const_uid, []) or cand_floors.get(const_name, [])
        for party, floor, candidate in floors:
            if floor > votes.get(party, 0):
                votes[party] = floor

        # Renormalize to 100% after applying floors
        vtotal = sum(votes.values())
        if vtotal > 0 and vtotal != 100:
            for p in votes:
                votes[p] = votes[p] / vtotal * 100

        # Determine winner
        winner = max(PARTIES, key=lambda p: votes[p])
        margin = votes[winner] - sorted(votes.values(), reverse=True)[1]

        props['votes'] = {p: round(votes[p], 1) for p in PARTIES if votes[p] > 0.05}
        props['winner'] = winner
        props['winner_pct'] = round(votes[winner], 1)
        props['margin'] = round(margin, 1)

    return const_geo


def reproject_and_simplify(const_geo):
    """Reproject from ITM (EPSG:2157) to WGS84 (EPSG:4326) and simplify."""
    from pyproj import Transformer
    transformer = Transformer.from_crs('EPSG:2157', 'EPSG:4326', always_xy=True)

    def transform_coords(coords):
        """Recursively transform coordinate arrays."""
        if isinstance(coords[0], (int, float)):
            lon, lat = transformer.transform(coords[0], coords[1])
            return [round(lon, 5), round(lat, 5)]
        return [transform_coords(c) for c in coords]

    for feature in const_geo['features']:
        try:
            # Reproject
            geom = feature['geometry']
            geom['coordinates'] = transform_coords(geom['coordinates'])
            # Simplify (in degrees now - 0.001 ≈ 100m)
            s = shape(geom)
            simplified = s.simplify(0.001, preserve_topology=True)
            feature['geometry'] = mapping(simplified)
        except Exception as e:
            print(f"  Warning: {feature['properties'].get('name', '?')}: {e}")

    return const_geo


def generate_html(const_geo):
    """Generate the interactive HTML map."""
    # Count seats
    seat_counts = defaultdict(int)
    for f in const_geo['features']:
        seat_counts[f['properties'].get('winner', 'IND')] += 1

    geojson_str = json.dumps(const_geo)
    seat_counts_json = json.dumps(dict(seat_counts))

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Ireland Under FPTP - 2024 Election Simulation</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #1a1a2e; color: #eee; }}
  #map {{ position: absolute; top: 0; left: 0; right: 340px; bottom: 0; }}
  #sidebar {{ position: absolute; top: 0; right: 0; width: 340px; bottom: 0; overflow-y: auto;
              background: #16213e; padding: 16px; border-left: 2px solid #0f3460; }}
  h1 {{ font-size: 18px; margin-bottom: 4px; color: #e94560; }}
  h2 {{ font-size: 14px; margin: 14px 0 6px; color: #e94560; }}
  .subtitle {{ font-size: 12px; color: #888; margin-bottom: 12px; }}
  .seat-bar {{ display: flex; height: 30px; margin: 8px 0; border-radius: 4px; overflow: hidden; }}
  .seat-segment {{ display: flex; align-items: center; justify-content: center;
                    font-size: 11px; font-weight: bold; color: #fff; text-shadow: 0 1px 2px rgba(0,0,0,0.7);
                    min-width: 18px; }}
  .party-row {{ display: flex; align-items: center; padding: 3px 0; font-size: 13px; }}
  .party-dot {{ width: 12px; height: 12px; border-radius: 50%; margin-right: 8px; flex-shrink: 0; }}
  .party-name {{ flex: 1; }}
  .party-seats {{ font-weight: bold; width: 30px; text-align: right; }}
  .party-pct {{ width: 50px; text-align: right; color: #888; font-size: 12px; }}
  #info {{ margin-top: 14px; padding: 12px; background: #0f3460; border-radius: 6px; }}
  #info h3 {{ font-size: 15px; margin-bottom: 8px; }}
  .info-row {{ display: flex; justify-content: space-between; font-size: 12px; padding: 2px 0; }}
  .info-bar {{ height: 6px; border-radius: 3px; margin: 2px 0 4px; }}
  .note {{ font-size: 11px; color: #666; margin-top: 12px; line-height: 1.5; }}
  .comparison {{ margin-top: 10px; font-size: 12px; }}
  .comparison td {{ padding: 2px 6px; }}
  .comparison th {{ padding: 2px 6px; font-size: 11px; color: #888; text-align: right; }}
  @media (max-width: 768px) {{
    #map {{ right: 0; bottom: 45%; }}
    #sidebar {{ top: 55%; width: 100%; }}
  }}
</style>
</head>
<body>
<div id="map"></div>
<div id="sidebar">
  <h1>Ireland Under FPTP</h1>
  <p class="subtitle">2024 General Election simulated with 160 single-seat constituencies</p>

  <h2>Seat Projection</h2>
  <div id="seat-bar" class="seat-bar"></div>
  <div id="party-list"></div>

  <h2>Comparison: FPTP vs PR-STV</h2>
  <table class="comparison" id="comparison"></table>

  <div id="info">
    <h3>Hover over a constituency</h3>
    <p style="font-size: 12px; color: #888;">Click or hover to see estimated results</p>
  </div>

  <h2>Methodology</h2>
  <p class="note">
    174 constituencies built from 3,420 Electoral Divisions, targeting ~29,600 population each (Census 2022),
    respecting county boundaries.<br><br>
    Vote shares from 2024 local election first preferences by LEA (166 areas),
    with regional swing applied per Dáil constituency so local totals match 2024 GE first preferences in each area.
    Under FPTP, the party with the plurality of (adjusted) first preferences wins each seat.<br><br>
    Independent vote is discounted by 45% to model FPTP fragmentation
    (data shows the top independent typically gets ~55% of the combined independent pool).<br><br>
    <strong>Caveats:</strong> Real FPTP would involve tactical voting and different campaign dynamics.
    Some independents would consolidate more than modelled; others less.
  </p>
</div>

<script>
const GEOJSON = {geojson_str};
const SEAT_COUNTS = {seat_counts_json};
const PARTY_COLORS = {json.dumps(PARTY_COLORS)};
const PARTY_NAMES = {json.dumps(PARTY_NAMES)};
const TOTAL_SEATS = 174;
const PARTY_ORDER = ["FF", "FG", "SF", "LAB", "SD", "GP", "PBP", "AONTU", "II", "IND", "OTH"];

// Actual 2024 GE seats under PR-STV (174 TDs)
const ACTUAL_SEATS = {{"FF": 48, "FG": 38, "SF": 39, "LAB": 11, "SD": 11, "GP": 1, "PBP": 3, "AONTU": 2, "II": 4, "IND": 16, "OTH": 1}};

const map = L.map('map', {{ center: [53.5, -7.5], zoom: 7 }});
L.tileLayer('https://{{s}}.basemaps.cartocdn.com/dark_nolabels/{{z}}/{{x}}/{{y}}{{r}}.png', {{
  attribution: '&copy; OSM &copy; CARTO', maxZoom: 19
}}).addTo(map);

function getStyle(feature) {{
  return {{
    fillColor: PARTY_COLORS[feature.properties.winner] || '#999',
    weight: 1, opacity: 0.8, color: '#333', fillOpacity: 0.75
  }};
}}

function highlightFeature(e) {{
  e.target.setStyle({{ weight: 3, color: '#fff', fillOpacity: 0.9 }});
  e.target.bringToFront();
  updateInfo(e.target.feature.properties);
}}

function resetHighlight(e) {{ geojsonLayer.resetStyle(e.target); }}

function updateInfo(p) {{
  const votes = p.votes || {{}};
  const sorted = PARTY_ORDER.filter(k => votes[k] > 0.05).sort((a,b) => (votes[b]||0) - (votes[a]||0));
  let bars = sorted.map(k => `
    <div class="info-row">
      <span><span class="party-dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${{PARTY_COLORS[k]}};margin-right:6px"></span>${{PARTY_NAMES[k]||k}}</span>
      <span>${{(votes[k]||0).toFixed(1)}}%</span>
    </div>
    <div class="info-bar" style="width:${{Math.max(votes[k]*2.5,2)}}%;background:${{PARTY_COLORS[k]}}"></div>
  `).join('');

  document.getElementById('info').innerHTML = `
    <h3>${{p.name}}</h3>
    <div class="info-row"><span>County</span><span>${{p.county}}</span></div>
    <div class="info-row"><span>Population</span><span>${{(p.population||0).toLocaleString()}}</span></div>
    <div class="info-row"><span>Electoral Divisions</span><span>${{p.num_eds}}</span></div>
    <div class="info-row"><span>LEA(s)</span><span style="font-size:11px">${{(p.leas||'').split(',').slice(0,2).join(', ')}}</span></div>
    <div class="info-row" style="margin:8px 0;font-weight:bold;font-size:14px">
      <span>FPTP Winner</span>
      <span style="color:${{PARTY_COLORS[p.winner]}}">${{PARTY_NAMES[p.winner]||p.winner}} (${{p.winner_pct}}%)</span>
    </div>
    <div class="info-row" style="margin-bottom:6px"><span>Winning margin</span><span>${{p.margin}}pp</span></div>
    ${{bars}}
  `;
}}

const geojsonLayer = L.geoJSON(GEOJSON, {{
  style: getStyle,
  onEachFeature: (f, layer) => {{
    layer.on({{ mouseover: highlightFeature, mouseout: resetHighlight, click: e => updateInfo(f.properties) }});
  }}
}}).addTo(map);
map.fitBounds(geojsonLayer.getBounds());

function buildSeatDisplay() {{
  const bar = document.getElementById('seat-bar');
  const list = document.getElementById('party-list');
  const comp = document.getElementById('comparison');
  const sorted = PARTY_ORDER.filter(p => SEAT_COUNTS[p] > 0).sort((a,b) => SEAT_COUNTS[b] - SEAT_COUNTS[a]);

  bar.innerHTML = sorted.map(p => {{
    const pct = SEAT_COUNTS[p] / TOTAL_SEATS * 100;
    return `<div class="seat-segment" style="width:${{pct}}%;background:${{PARTY_COLORS[p]}}">${{SEAT_COUNTS[p]}}</div>`;
  }}).join('');

  list.innerHTML = sorted.map(p => `
    <div class="party-row">
      <div class="party-dot" style="background:${{PARTY_COLORS[p]}}"></div>
      <div class="party-name">${{PARTY_NAMES[p]||p}}</div>
      <div class="party-seats">${{SEAT_COUNTS[p]}}</div>
      <div class="party-pct">${{(SEAT_COUNTS[p]/TOTAL_SEATS*100).toFixed(1)}}%</div>
    </div>
  `).join('');

  // Comparison table
  const allParties = PARTY_ORDER.filter(p => (SEAT_COUNTS[p]||0) > 0 || (ACTUAL_SEATS[p]||0) > 0);
  comp.innerHTML = `
    <tr><th></th><th>FPTP</th><th>PR-STV*</th><th>Diff</th></tr>
    ${{allParties.sort((a,b) => (SEAT_COUNTS[b]||0)-(SEAT_COUNTS[a]||0)).map(p => {{
      const fptp = SEAT_COUNTS[p]||0;
      const prstv = ACTUAL_SEATS[p]||0;
      const diff = fptp - prstv;
      const diffStr = diff > 0 ? `<span style="color:#4f4">+${{diff}}</span>` : diff < 0 ? `<span style="color:#f44">${{diff}}</span>` : '0';
      return `<tr><td><span class="party-dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${{PARTY_COLORS[p]}};margin-right:4px"></span>${{PARTY_NAMES[p]||p}}</td><td style="text-align:right;font-weight:bold">${{fptp}}</td><td style="text-align:right">${{prstv}}</td><td style="text-align:right">${{diffStr}}</td></tr>`;
    }}).join('')}}
    <tr style="border-top:1px solid #333;font-size:11px;color:#888"><td colspan=4>*Actual 2024 GE results (174 TDs)</td></tr>
  `;
}}
buildSeatDisplay();
</script>
</body>
</html>"""
    return html


def main():
    print("Loading data...")
    local_results = load_local_results()
    eds = load_ed_data()

    print("\nApplying national swing + personal vote adjustments...")
    lea_shares = build_lea_vote_shares(local_results, None)

    print("\nMatching LEA names...")
    lea_mapping = match_lea_names(eds, lea_shares)

    print("\nEstimating constituency votes...")
    const_geo = estimate_constituency_votes('data/constituency_data.json', eds, lea_shares, lea_mapping)

    print("\nReprojecting and simplifying...")
    const_geo = reproject_and_simplify(const_geo)

    print("\nGenerating HTML...")
    html = generate_html(const_geo)
    with open('index.html', 'w') as f:
        f.write(html)

    # Summary
    seats = defaultdict(int)
    for f in const_geo['features']:
        seats[f['properties'].get('winner', 'IND')] += 1

    print("\n=== FPTP SEAT PROJECTION ===")
    for p in sorted(seats.keys(), key=lambda p: seats[p], reverse=True):
        name = PARTY_NAMES.get(p, p)
        print(f"  {name:25s}: {seats[p]:3d} seats ({seats[p]/160*100:.1f}%)")
    print(f"  {'Total':25s}: {sum(seats.values())}")
    print(f"\nOutput: index.html ({len(html)//1024}KB)")


if __name__ == '__main__':
    main()
