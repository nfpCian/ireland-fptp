#!/usr/bin/env python3
"""
Generate FPTP map using three-layer model:
  Layer 1: Demographic prediction (Dáil model coefficients applied to FPTP constituency demographics)
  Layer 2: Local election residual (local pattern not captured by demographics, scaled by swing)
  Layer 3: Named candidate personal vote overlay

Blending weight fitted by LOO cross-validation: 30% demographic, 70% local
Per-party weights used where available.
"""

import csv
import json
import numpy as np
from collections import defaultdict
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

PARTIES = ['FF', 'FG', 'SF', 'GP', 'LAB', 'SD', 'PBP', 'AONTU', 'II', 'IND', 'OTH']
GE_NATIONAL = {"FF": 21.86, "FG": 20.80, "SF": 19.01, "GP": 3.04, "LAB": 4.65,
    "SD": 4.81, "PBP": 2.84, "AONTU": 3.91, "II": 3.55, "IND": 13.20, "OTH": 2.33}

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

# Per-party optimal blending weights from LOO CV
# Minor parties use 0.30 (default) since we don't have enough data to fit per-party
BLEND_WEIGHTS = {
    'FF': 0.45, 'FG': 0.15, 'SF': 0.35, 'GP': 0.50, 'LAB': 0.30,
    'SD': 0.10, 'PBP': 0.65, 'AONTU': 0.50, 'II': 0.60, 'IND': 0.00,
}
# Default for any party not listed
DEFAULT_BLEND = 0.30


def build_ed_demographics():
    """Build compact demographic features for each ED."""
    result = {}
    with open('data/saps_ed.csv', encoding='latin-1') as f:
        reader = csv.reader(f)
        headers = next(reader)
        ci = {h: i for i, h in enumerate(headers)}
        for row in reader:
            guid = row[0]; name = row[2]
            if name == 'Ireland': continue
            tp = int(row[ci['T1_1AGETT']])
            if tp == 0: continue
            try:
                age_sum = sum(int(row[ci[f'T1_1AGE{i}T']])*(i+0.5) for i in range(20))
                for band,mid in [('20_24',22),('25_29',27),('30_34',32),('35_39',37),
                                 ('40_44',42),('45_49',47),('50_54',52),('55_59',57),
                                 ('60_64',62),('65_69',67),('70_74',72),('75_79',77),('80_84',82)]:
                    age_sum += int(row[ci[f'T1_1AGE{band}T']])*mid
                age_sum += int(row[ci['T1_1AGEGE_85T']])*88
                nf=int(row[ci['T10_4_NFT']])+int(row[ci['T10_4_PT']])
                ls=int(row[ci['T10_4_LST']]); us=int(row[ci['T10_4_UST']])
                tv=int(row[ci['T10_4_TVT']])+int(row[ci['T10_4_ACCAT']])+int(row[ci['T10_4_HCT']])
                deg=int(row[ci['T10_4_ODNDT']])
                pg=int(row[ci['T10_4_HDPQT']])+int(row[ci['T10_4_PDT']])+int(row[ci['T10_4_DT']])
                etot=nf+ls+us+tv+deg+pg
                pw=int(row[ci['T9_1_PWT']]); mt=int(row[ci['T9_1_MTT']])
                nm=int(row[ci['T9_1_NMT']]); sk=int(row[ci['T9_1_ST']])
                ss=int(row[ci['T9_1_SST']]); usc=int(row[ci['T9_1_UST']])
                stot=pw+mt+nm+sk+ss+usc
                apts=int(row[ci['T6_1_FA_H']]); dw=int(row[ci['T6_1_TH']])
                irish=int(row[ci['T2_1IEBP']]); bp=int(row[ci['T2_1TBP']])
                result[guid] = {
                    'pop': tp,
                    '_age_sum': age_sum,
                    '_ed_sum': nf*1+ls*2+us*3+tv*4+deg*5+pg*6, '_etot': etot,
                    '_sc_sum': pw*1+mt*2+nm*3+sk*4+ss*5+usc*6, '_stot': stot,
                    '_apts': apts, '_dw': dw, '_irish': irish, '_bp': bp,
                }
            except: continue
    return result


def aggregate_demographics(ed_guids, ed_demos):
    """Aggregate ED demographics to constituency level."""
    t = defaultdict(float)
    t_pop = 0
    for guid in ed_guids:
        if guid not in ed_demos: continue
        ef = ed_demos[guid]
        t_pop += ef['pop']
        for k in ['_age_sum','_ed_sum','_etot','_sc_sum','_stot','_apts','_dw','_irish','_bp']:
            t[k] += ef[k]
    if t_pop == 0:
        return None
    return [
        t['_age_sum']/t_pop,  # avg_age
        t['_ed_sum']/t['_etot'] if t['_etot'] > 0 else 3,  # avg_education
        t['_sc_sum']/t['_stot'] if t['_stot'] > 0 else 3.5,  # avg_social_class
        t['_apts']/t['_dw']*100 if t['_dw'] > 0 else 0,  # pct_apartments
        (t['_bp']-t['_irish'])/t['_bp']*100 if t['_bp'] > 0 else 0,  # pct_non_irish
    ]


def compute_local_shares(ed_guids, eds_info, local_results, local_nat, top_ind_data,
                         ge_top_ind=8.6, avg_top_ind_national=12.8):
    """Compute swing-adjusted local election shares for a set of EDs."""
    votes = defaultdict(float)
    total_pop = 0
    avg_top_ind = avg_top_ind_national

    for guid in ed_guids:
        if guid not in eds_info: continue
        ed = eds_info[guid]
        pop = ed['population']
        lea = ed['lea']

        # Match LEA to local results
        matched = None
        for s in local_results:
            if s.upper().replace('-',' ') == lea.upper().replace('-',' '):
                matched = s; break
            if set(s.upper().split()) & set(lea.upper().split()):
                matched = s
        if not matched or matched not in local_results:
            continue

        lea_votes = defaultdict(int)
        for p, v in local_results[matched]['votes'].items():
            if p in PARTIES: lea_votes[p] += v
            else: lea_votes['OTH'] += v
        lea_total = sum(lea_votes.values())
        if lea_total == 0: continue

        # Use top independent share
        ti = top_ind_data.get(matched, {})
        top_ind_pct = ti.get('top_ind_pct', 0)

        # Swing-adjusted shares
        for p in PARTIES:
            local_pct = lea_votes[p] / lea_total * 100
            if p == 'IND':
                local_pct = top_ind_pct
                # Use top-IND GE target (8.6%) not total IND (13.2%)
                if avg_top_ind > 0.1:
                    ratio = ge_top_ind / avg_top_ind
                else:
                    ratio = 1.0
            elif local_nat.get(p, 0) > 0.1:
                ratio = GE_NATIONAL[p] / local_nat[p]
            else:
                ratio = 1.0
            adjusted = local_pct * ratio
            votes[p] += max(adjusted, 0) * pop

        total_pop += pop

    if total_pop == 0:
        return {p: GE_NATIONAL.get(p, 0) for p in PARTIES}

    result = {p: votes[p] / total_pop for p in PARTIES}
    # Renormalize
    rt = sum(result.values())
    if rt > 0:
        result = {p: result[p]/rt*100 for p in PARTIES}
    return result


def main():
    print("Loading data...")

    # Load model parameters
    with open('data/candidate_personal_votes.json') as f:
        model = json.load(f)
    demo_betas = {p: np.array(model['demo_betas'][p]) for p in PARTIES if p in model['demo_betas']}
    X_mean = np.array(model['X_mean'])
    X_std = np.array(model['X_std'])
    candidates = model['candidates']

    # Load constituency data
    with open('data/constituency_data.json') as f:
        const_data = json.load(f)
    with open('data/constituencies.geojson') as f:
        const_geo = json.load(f)

    # Load local election data
    with open('data/local_2024_results.json') as f:
        local_results = json.load(f)
    with open('data/top_independent.json') as f:
        top_ind_data = json.load(f)
    with open('data/ge2024_by_constituency.json') as f:
        ge_all = json.load(f)['constituencies']

    # ED info
    ed_pop = {}
    with open('data/saps_ed.csv', encoding='latin-1') as f:
        reader = csv.reader(f)
        headers = next(reader)
        t_idx = headers.index('T1_1AGETT')
        for row in reader:
            if row[2] == 'Ireland': continue
            ed_pop[row[0]] = int(row[t_idx])

    with open('data/ed_boundaries.geojson') as f:
        ed_geo = json.load(f)
    eds_info = {}
    for feat in ed_geo['features']:
        guid = feat['properties']['ED_GUID']
        if guid in ed_pop:
            eds_info[guid] = {
                'population': ed_pop[guid],
                'lea': feat['properties']['CSO_LEA'],
            }

    # Local national averages (for swing calibration)
    local_tot = defaultdict(int)
    for d in local_results.values():
        for p, v in d['votes'].items():
            if p in PARTIES: local_tot[p] += v
    lt = sum(local_tot.values())
    local_nat = {p: local_tot[p]/lt*100 for p in PARTIES}
    # For IND swing: calibrate to top-IND GE share (8.6%), not total IND (13.2%)
    # Top independent nationally gets ~65% of the IND pool in the GE
    GE_TOP_IND = GE_NATIONAL['IND'] * 0.52  # Calibrated so total IND ≈ 13.2% after IND_2 + named candidates
    all_top = [d['top_ind_pct'] for d in top_ind_data.values() if d.get('top_ind_pct', 0) > 0]
    avg_top_ind = sum(all_top)/len(all_top) if all_top else 13.0
    local_nat_for_ind = dict(local_nat)
    local_nat_for_ind['IND'] = avg_top_ind

    # ED demographics
    print("Building ED demographics...")
    ed_demos = build_ed_demographics()

    # Candidate personal votes - use concentration-based FPTP estimates
    candidates_v2 = model.get('candidates_v2', [])
    cand_by_uid = defaultdict(list)
    for c in candidates_v2:
        uid = c.get('fptp_uid')
        if uid:
            cand_by_uid[uid].append({
                'candidate': c['candidate'],
                'party': c['party'],
                'fptp_vote': c['fptp_vote'],
            })

    # ED to Dáil constituency mapping (for GE constituency caps)
    with open('data/ed_to_dail.json') as f:
        ed_to_dail = json.load(f)
    ed_to_lea_map = {}
    for feat in ed_geo['features']:
        ed_to_lea_map[feat['properties']['ED_GUID']] = feat['properties']['CSO_LEA']

    # Map each constituency to its primary Dáil constituency
    lea_dail_votes = defaultdict(lambda: defaultdict(int))
    for guid, dail in ed_to_dail.items():
        lea = ed_to_lea_map.get(guid, '')
        lea_dail_votes[lea][dail] += 1
    lea_to_dail = {lea: max(counts, key=counts.get) for lea, counts in lea_dail_votes.items()}

    # ================================================================
    # COMPUTE VOTE SHARES FOR EACH FPTP CONSTITUENCY
    # ================================================================
    print("Computing three-layer vote estimates...")

    const_by_id = {c['id']: c for c in const_data}

    for feature in const_geo['features']:
        props = feature['properties']
        cid = props['id']
        cd = const_by_id.get(cid)
        if not cd: continue
        ed_guids = cd['eds']
        uid = cd.get('uid', '')

        # LAYER 1: Demographic prediction
        demo_feats = aggregate_demographics(ed_guids, ed_demos)
        if demo_feats:
            x = np.array(demo_feats)
            x_norm = (x - X_mean) / X_std
            x_aug = np.concatenate([[1], x_norm])
            demo_pred = {}
            for p in PARTIES:
                if p in demo_betas:
                    demo_pred[p] = max(float(x_aug @ demo_betas[p]), 0)
                else:
                    # Minor parties with no demographic model: use national average
                    demo_pred[p] = GE_NATIONAL.get(p, 0)
        else:
            demo_pred = {p: GE_NATIONAL.get(p, 0) for p in PARTIES}

        # LAYER 2: Local election shares (swing-adjusted)
        local_pred = compute_local_shares(ed_guids, eds_info, local_results,
                                          local_nat_for_ind, top_ind_data,
                                          ge_top_ind=GE_TOP_IND, avg_top_ind_national=avg_top_ind)

        # BLEND: per-party weights
        blended = {}
        for p in PARTIES:
            w_demo = BLEND_WEIGHTS.get(p, DEFAULT_BLEND)
            w_local = 1 - w_demo
            blended[p] = max(w_demo * demo_pred.get(p, 0) + w_local * local_pred.get(p, 0), 0)

        # GE constituency cap for parties (except IND)
        # Find primary Dáil constituency for this FPTP constituency
        dail_consts = defaultdict(int)
        for guid in ed_guids:
            if guid in ed_to_dail:
                dail_consts[ed_to_dail[guid]] += 1
        primary_dail = max(dail_consts, key=dail_consts.get) if dail_consts else None

        if primary_dail and primary_dail in ge_all:
            ge_const = ge_all[primary_dail]
            for p in PARTIES:
                if p == 'IND': continue
                ge_cap = ge_const.get(p, 0)
                if ge_cap == 0:
                    blended[p] = 0  # Party didn't run
                elif blended[p] > ge_cap * 1.3:
                    blended[p] = ge_cap * 1.3  # Cap at 1.3x constituency average

        # Cap generic IND at national average
        # (unnamed independents wouldn't consolidate under FPTP)
        # IND vote splitting: the blended IND share represents the top independent.
        # Under FPTP, other independents would also run and take votes.
        # Add them as separate non-winning candidates (IND_2, IND_3) using
        # the ratio of 2nd/3rd independent to total from local election data.
        # This absorbs vote share realistically without changing the winner.
        ind_total_local = 0
        ind_top_local = 0
        for guid in ed_guids:
            if guid not in eds_info: continue
            lea = eds_info[guid]['lea']
            matched = None
            for s in local_results:
                if s.upper().replace('-',' ') == lea.upper().replace('-',' '):
                    matched = s; break
                if set(s.upper().split()) & set(lea.upper().split()):
                    matched = s
            if matched and matched in top_ind_data:
                ti = top_ind_data[matched]
                ind_total_local = max(ind_total_local, ti.get('total_ind_pct', 0))
                ind_top_local = max(ind_top_local, ti.get('top_ind_pct', 0))

        # OTH fragmentation: OTH is an aggregate of separate minor parties.
        # Under FPTP they'd each run separately. Split before winner determination
        # so the largest single component competes, not the aggregate.
        oth_share = blended.get('OTH', 0)
        if oth_share > 1.5:
            blended['OTH'] = oth_share * 0.5

        # Renormalize real parties only (before Layer 3 and phantoms)
        bt = sum(blended.get(p, 0) for p in PARTIES)
        if bt > 0:
            for p in PARTIES:
                blended[p] = blended.get(p, 0) / bt * 100

        # LAYER 3: Named candidate override - AFTER renormalization
        # Ensure the candidate gets at least their concentrated FPTP vote share
        # Take the difference from other parties proportionally
        for cv in cand_by_uid.get(uid, []):
            party = cv['party']
            fptp_vote = cv['fptp_vote']
            current = blended.get(party, 0)
            if fptp_vote > current:
                deficit = fptp_vote - current
                # Take from other parties proportionally
                others_total = sum(v for p, v in blended.items() if p != party)
                if others_total > 0:
                    for p in blended:
                        if p != party:
                            blended[p] -= deficit * (blended[p] / others_total)
                            blended[p] = max(blended[p], 0)
                blended[party] = fptp_vote

        # Determine winner from real parties only
        winner = max(PARTIES, key=lambda p: blended.get(p, 0))
        real_vals = sorted([blended.get(p, 0) for p in PARTIES], reverse=True)
        margin = real_vals[0] - real_vals[1] if len(real_vals) > 1 else 0

        # Add phantom IND_2 representing other independents who also run.
        # Use per-constituency fragmentation from local election data.
        ind_share = blended.get('IND', 0)
        if ind_share > 0 and ind_top_local > 0 and ind_total_local > ind_top_local:
            # Ratio of other independents to top independent in this area
            others_ratio = (ind_total_local - ind_top_local) / ind_top_local
            blended['IND_2'] = ind_share * others_ratio
        elif ind_share > 0:
            # No fragmentation data - use national average (35% of pool is non-top)
            blended['IND_2'] = ind_share * 0.54

        # OTH_2 for display (rest of minor parties beyond the largest)
        if blended.get('OTH', 0) > 0.5:
            blended['OTH_2'] = blended['OTH']  # Same as OTH since we already halved it

        # Renormalize for display including phantom candidates
        display_keys = [p for p in list(blended.keys()) if blended.get(p, 0) > 0]
        dt = sum(blended[k] for k in display_keys)
        if dt > 0 and dt != 100:
            for k in display_keys:
                blended[k] = blended[k] / dt * 100

        votes_display = {}
        for p in PARTIES:
            if p == 'IND' and blended.get('IND', 0) > 0.05:
                votes_display['IND (top)'] = round(blended['IND'], 1)
            elif p == 'OTH' and blended.get('OTH', 0) > 0.05:
                votes_display['OTH (top)'] = round(blended['OTH'], 1)
            elif blended.get(p, 0) > 0.05:
                votes_display[p] = round(blended[p], 1)
        if blended.get('IND_2', 0) > 0.3:
            votes_display['IND (others)'] = round(blended['IND_2'], 1)
        if blended.get('OTH_2', 0) > 0.3:
            votes_display['OTH (others)'] = round(blended['OTH_2'], 1)
        props['votes'] = votes_display
        props['winner'] = winner
        props['winner_pct'] = round(blended[winner], 1)
        props['margin'] = round(margin, 1)

    # Reproject
    print("Reprojecting...")
    from pyproj import Transformer
    transformer = Transformer.from_crs('EPSG:2157', 'EPSG:4326', always_xy=True)
    def transform_coords(coords):
        if isinstance(coords[0], (int, float)):
            lon, lat = transformer.transform(coords[0], coords[1])
            return [round(lon, 5), round(lat, 5)]
        return [transform_coords(c) for c in coords]
    for feature in const_geo['features']:
        try:
            geom = feature['geometry']
            geom['coordinates'] = transform_coords(geom['coordinates'])
            s = shape(geom)
            simplified = s.simplify(0.001, preserve_topology=True)
            feature['geometry'] = mapping(simplified)
        except Exception as e:
            pass

    # Generate HTML (reuse template from generate_map.py)
    print("Generating HTML...")
    seat_counts = defaultdict(int)
    for f in const_geo['features']:
        seat_counts[f['properties'].get('winner', 'IND')] += 1

    geojson_str = json.dumps(const_geo)
    seat_counts_json = json.dumps(dict(seat_counts))

    # Read template from existing generate_map.py's HTML
    # (simplified - just embed the key parts)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Ireland Under FPTP - Three-Layer Model</title>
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
  <p class="subtitle">2024 GE simulated with 174 single-seat constituencies<br>Three-layer demographic + local + personal vote model</p>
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
    Three-layer model: (1) demographic baseline from Census 2022 regression on 2024 GE results,
    (2) local election residual preserving geographic patterns not captured by demographics,
    (3) named candidate personal vote overlay from GE first preference disaggregation.
    Blending weight fitted by leave-one-out cross-validation (30% demographic, 70% local overall;
    per-party weights vary from 0% to 65% demographic).
    <a href="METHODOLOGY.md" style="color:#e94560">Full methodology</a> |
    <a href="DEMOGRAPHICS_ANALYSIS.md" style="color:#e94560">Demographics analysis</a>
  </p>
</div>
<script>
const GEOJSON = {geojson_str};
const SEAT_COUNTS = {seat_counts_json};
const PARTY_COLORS = {{...{json.dumps(PARTY_COLORS)}, "IND (top)": "#CCCCCC", "IND (others)": "#AAAAAA", "OTH (top)": "#999999", "OTH (others)": "#777777"}};
const PARTY_NAMES = {{...{json.dumps(PARTY_NAMES)}, "IND (top)": "Independent (top)", "IND (others)": "Independent (others)", "OTH (top)": "Other (top)", "OTH (others)": "Other (others)"}};
const TOTAL_SEATS = 174;
const PARTY_ORDER = ["FF","FG","SF","LAB","SD","GP","PBP","AONTU","II","IND","OTH"];
const ACTUAL_SEATS = {{"FF":48,"FG":38,"SF":39,"LAB":11,"SD":11,"GP":1,"PBP":3,"AONTU":2,"II":4,"IND":16,"OTH":1}};

const map = L.map('map', {{ center: [53.5, -7.5], zoom: 7 }});
L.tileLayer('https://{{s}}.basemaps.cartocdn.com/dark_nolabels/{{z}}/{{x}}/{{y}}{{r}}.png', {{
  attribution: '&copy; OSM &copy; CARTO', maxZoom: 19
}}).addTo(map);

function getStyle(f) {{
  return {{ fillColor: PARTY_COLORS[f.properties.winner]||'#999',
    weight: 1, opacity: 0.8, color: '#333', fillOpacity: 0.75 }};
}}
function highlightFeature(e) {{
  e.target.setStyle({{ weight: 3, color: '#fff', fillOpacity: 0.9 }});
  e.target.bringToFront(); updateInfo(e.target.feature.properties);
}}
function resetHighlight(e) {{ geojsonLayer.resetStyle(e.target); }}
function updateInfo(p) {{
  const votes = p.votes||{{}};
  const sorted = PARTY_ORDER.filter(k=>votes[k]>0.05).sort((a,b)=>(votes[b]||0)-(votes[a]||0));
  let bars = sorted.map(k=>`
    <div class="info-row"><span><span class="party-dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${{PARTY_COLORS[k]}};margin-right:6px"></span>${{PARTY_NAMES[k]||k}}</span><span>${{(votes[k]||0).toFixed(1)}}%</span></div>
    <div class="info-bar" style="width:${{Math.max(votes[k]*2.5,2)}}%;background:${{PARTY_COLORS[k]}}"></div>
  `).join('');
  document.getElementById('info').innerHTML = `
    <h3>${{p.name}}</h3>
    <div class="info-row"><span>County</span><span>${{p.county}}</span></div>
    <div class="info-row"><span>Population</span><span>${{(p.population||0).toLocaleString()}}</span></div>
    <div class="info-row" style="margin:8px 0;font-weight:bold;font-size:14px">
      <span>FPTP Winner</span>
      <span style="color:${{PARTY_COLORS[p.winner]}}">${{PARTY_NAMES[p.winner]||p.winner}} (${{p.winner_pct}}%)</span>
    </div>
    <div class="info-row" style="margin-bottom:6px"><span>Winning margin</span><span>${{p.margin}}pp</span></div>
    ${{bars}}`;
}}
const geojsonLayer = L.geoJSON(GEOJSON, {{
  style: getStyle,
  onEachFeature: (f,layer) => {{
    layer.on({{ mouseover: highlightFeature, mouseout: resetHighlight, click: e=>updateInfo(f.properties) }});
  }}
}}).addTo(map);
map.fitBounds(geojsonLayer.getBounds());
function buildSeatDisplay() {{
  const bar = document.getElementById('seat-bar');
  const list = document.getElementById('party-list');
  const comp = document.getElementById('comparison');
  const sorted = PARTY_ORDER.filter(p=>SEAT_COUNTS[p]>0).sort((a,b)=>SEAT_COUNTS[b]-SEAT_COUNTS[a]);
  bar.innerHTML = sorted.map(p=>{{
    const pct = SEAT_COUNTS[p]/TOTAL_SEATS*100;
    return `<div class="seat-segment" style="width:${{pct}}%;background:${{PARTY_COLORS[p]}}">${{SEAT_COUNTS[p]}}</div>`;
  }}).join('');
  list.innerHTML = sorted.map(p=>`
    <div class="party-row"><div class="party-dot" style="background:${{PARTY_COLORS[p]}}"></div>
    <div class="party-name">${{PARTY_NAMES[p]||p}}</div>
    <div class="party-seats">${{SEAT_COUNTS[p]}}</div>
    <div class="party-pct">${{(SEAT_COUNTS[p]/TOTAL_SEATS*100).toFixed(1)}}%</div></div>
  `).join('');
  const allP = PARTY_ORDER.filter(p=>(SEAT_COUNTS[p]||0)>0||(ACTUAL_SEATS[p]||0)>0);
  comp.innerHTML = `<tr><th></th><th>FPTP</th><th>PR-STV</th><th>Diff</th></tr>
    ${{allP.sort((a,b)=>(SEAT_COUNTS[b]||0)-(SEAT_COUNTS[a]||0)).map(p=>{{
      const f=SEAT_COUNTS[p]||0, a=ACTUAL_SEATS[p]||0, d=f-a;
      const ds=d>0?`<span style="color:#4f4">+${{d}}</span>`:d<0?`<span style="color:#f44">${{d}}</span>`:'0';
      return `<tr><td><span class="party-dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${{PARTY_COLORS[p]}};margin-right:4px"></span>${{PARTY_NAMES[p]||p}}</td><td style="text-align:right;font-weight:bold">${{f}}</td><td style="text-align:right">${{a}}</td><td style="text-align:right">${{ds}}</td></tr>`;
    }}).join('')}}
    <tr style="border-top:1px solid #333;font-size:11px;color:#888"><td colspan=4>*Actual 2024 GE results (174 TDs)</td></tr>`;
}}
buildSeatDisplay();
</script>
</body>
</html>"""

    with open('index.html', 'w') as f:
        f.write(html)

    # Summary
    print(f"\n=== FPTP SEAT PROJECTION (Three-Layer Model) ===")
    for p in sorted(seat_counts.keys(), key=lambda p: seat_counts[p], reverse=True):
        name = PARTY_NAMES.get(p, p)
        print(f"  {name:25s}: {seat_counts[p]:3d} seats ({seat_counts[p]/174*100:.1f}%)")
    print(f"  {'Total':25s}: {sum(seat_counts.values())}")

    # National vote calibration check
    totals = defaultdict(float); total_pop = 0
    for f in const_geo['features']:
        pop = f['properties']['population']
        votes = f['properties'].get('votes', {})
        total_pop += pop
        for p, v in votes.items(): totals[p] += v * pop
    print(f"\nNational calibration:")
    actual = {"FF": 21.86, "FG": 20.80, "SF": 19.01, "IND": 13.20, "LAB": 4.65, "SD": 4.81}
    for p in ['FF', 'FG', 'SF', 'IND', 'LAB', 'SD', 'II', 'GP']:
        model_pct = totals[p]/total_pop if total_pop > 0 else 0
        print(f"  {p}: model={model_pct:.1f}% actual={actual.get(p, GE_NATIONAL.get(p,0)):.1f}%")

    print(f"\nOutput: index.html ({len(html)//1024}KB)")


if __name__ == '__main__':
    main()
