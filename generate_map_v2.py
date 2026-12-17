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
        # Add phantom IND_2 from local fragmentation data, capped at 15pp.
        # In practice, fragmented independents rarely exceed 15% collectively.
        ind_share = blended.get('IND', 0)
        if ind_share > 0 and ind_top_local > 0 and ind_total_local > ind_top_local:
            others_ratio = (ind_total_local - ind_top_local) / ind_top_local
            blended['IND_2'] = min(ind_share * others_ratio, 15.0)
        elif ind_share > 0:
            blended['IND_2'] = min(ind_share * 0.54, 15.0)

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
        props['towns'] = cd.get('towns', '')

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


    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Ireland Under FPTP</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=DM+Sans:wght@400;500;700&display=swap" rel="stylesheet">
<style>
  :root {{
    --bg: #0c0e14; --surface: #14161f; --surface-hover: #1c1e2a;
    --border: rgba(255,255,255,0.05); --border-strong: rgba(255,255,255,0.1);
    --text: #c8c8d0; --text-dim: #6a6a78; --text-bright: #f0f0f2;
    --accent: #d4a24e; --accent-dim: #8a6a30;
    --serif: 'DM Serif Display', Georgia, serif;
    --sans: 'DM Sans', -apple-system, sans-serif;
  }}
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ font-family: var(--sans); background: var(--bg); color: var(--text); font-size: 13px; }}

  /* === LEFT SIDEBAR (desktop) — overlay, map unaffected === */
  #sidebar {{ position: fixed; top: 0; left: 0; bottom: 0; width: 340px; z-index: 1000;
    background: var(--surface); border-right: 1px solid var(--border-strong);
    display: flex; flex-direction: column; overflow: hidden;
    transition: transform 0.35s cubic-bezier(0.4, 0, 0.2, 1); }}
  #sidebar.collapsed {{ transform: translateX(-284px); }}

  #sidebar-header {{ padding: 20px 24px 16px; flex-shrink: 0; white-space: nowrap; overflow: hidden; }}
  #sidebar-header h1 {{ font-family: var(--serif); font-size: 26px; font-weight: 400;
    color: var(--text-bright); letter-spacing: -0.01em; }}
  #sidebar-header .subtitle {{ font-size: 11px; color: var(--text); margin-top: 4px;
    line-height: 1.4; letter-spacing: 0.02em; text-transform: uppercase; }}

  #sidebar-toggle {{ background: none; border: none; border-top: 1px solid var(--border);
    color: var(--text); padding: 10px 24px; cursor: pointer; flex-shrink: 0;
    display: flex; align-items: center; gap: 8px; width: 100%;
    font-family: var(--sans); font-size: 11px; letter-spacing: 0.04em; text-transform: uppercase;
    transition: color 0.2s, background 0.2s; }}
  #sidebar-toggle:hover {{ color: var(--accent); background: rgba(212,162,78,0.06); }}
  #sidebar-toggle svg {{ transition: transform 0.3s cubic-bezier(0.4, 0, 0.2, 1); flex-shrink: 0; }}
  #sidebar.collapsed #sidebar-toggle svg {{ transform: rotate(180deg); }}
  #sidebar-toggle .toggle-text {{ overflow: hidden; white-space: nowrap; }}

  #sidebar-detail {{ flex: 1; overflow-y: auto; overflow-x: hidden; padding: 0 24px 20px; }}
  #sidebar.collapsed #sidebar-header,
  #sidebar.collapsed #sidebar-detail {{ opacity: 0; pointer-events: none;
    transition: opacity 0.15s ease; }}
  #sidebar-header, #sidebar-detail {{ transition: opacity 0.2s 0.1s ease; }}

  .bar-label {{ font-size: 9px; text-transform: uppercase; letter-spacing: 0.1em;
    color: var(--text); margin-bottom: 4px; margin-top: 16px; }}
  .bar-label:first-child {{ margin-top: 0; }}
  .seat-bar {{ display: flex; height: 28px; overflow: hidden; gap: 2px; }}
  .seat-segment {{ display: flex; align-items: center; justify-content: center;
    font-family: var(--sans); font-size: 12px; font-weight: 700; color: #fff;
    text-shadow: 0 1px 4px rgba(0,0,0,0.6);
    min-width: 20px; cursor: default; transition: filter 0.12s; }}
  .seat-segment:hover {{ filter: brightness(1.15); }}
  #party-chips {{ display: flex; flex-wrap: wrap; gap: 3px 14px; margin-top: 10px; }}
  .party-chip {{ display: flex; align-items: center; font-size: 12px; white-space: nowrap; }}
  .party-chip .dot {{ width: 10px; height: 10px; border-radius: 2px; margin-right: 6px; flex-shrink: 0; }}
  .party-chip .count {{ font-weight: 700; margin-right: 4px; color: var(--text-bright); }}
  .party-chip .label {{ color: var(--text); font-weight: 400; }}

  .cmp-section {{ margin-top: 20px; }}
  .cmp-table {{ font-size: 12px; border-collapse: collapse; width: 100%; }}
  .cmp-table td, .cmp-table th {{ padding: 3px 8px; }}
  .cmp-table th {{ color: var(--text); font-size: 10px; text-align: right; font-weight: 500;
    text-transform: uppercase; letter-spacing: 0.06em; border-bottom: 1px solid var(--border); padding-bottom: 5px; }}
  .cmp-table td:first-child {{ text-align: left; color: var(--text); }}
  .cmp-table td {{ text-align: right; color: var(--text-dim); font-variant-numeric: tabular-nums; }}
  .cmp-table td:nth-child(2) {{ color: var(--text-bright); font-weight: 700; }}
  .cmp-table tr:hover td {{ color: var(--text-bright); }}
  .cmp-dot {{ display: inline-block; width: 6px; height: 6px; border-radius: 1px; margin-right: 5px; }}

  /* === MAP — always fullscreen === */
  #map {{ position: fixed; top: 0; left: 0; right: 0; bottom: 0; }}

  /* === INFO PANEL === */
  #info-panel {{ position: fixed; top: 16px; right: 16px; width: 330px; z-index: 900;
    border-radius: 4px; padding: 0; pointer-events: none;
    opacity: 0; overflow: hidden; display: none; }}
  #info-panel.visible {{ display: block; opacity: 1; pointer-events: auto;
    background: var(--surface); border: 1px solid var(--border-strong);
    box-shadow: 0 12px 48px rgba(0,0,0,0.6);
    animation: panelIn 0.15s ease-out; }}
  @keyframes panelIn {{ from {{ opacity: 0; transform: translateX(8px); }} to {{ opacity: 1; transform: translateX(0); }} }}

  .panel-header {{ padding: 16px 20px 12px; border-bottom: 1px solid var(--border); }}
  .panel-header {{ position: relative; }}
  .panel-header h3 {{ font-family: var(--serif); font-size: 20px; font-weight: 400;
    color: var(--text-bright); letter-spacing: -0.01em; margin-bottom: 6px; padding-right: 28px; }}
  .panel-close {{ position: absolute; top: 14px; right: 16px; background: none; border: none;
    color: var(--text-dim); font-size: 18px; cursor: pointer; padding: 0; line-height: 1; }}
  .panel-close:hover {{ color: var(--text-bright); }}
  .info-meta {{ font-size: 11px; color: var(--text-dim); padding: 1px 0;
    display: flex; justify-content: space-between; }}
  .info-meta span:last-child {{ color: var(--text); }}

  .panel-winner {{ padding: 14px 20px; background: var(--surface-hover);
    border-bottom: 1px solid var(--border); }}
  .winner-label {{ font-size: 9px; text-transform: uppercase; letter-spacing: 0.1em;
    color: var(--text-dim); margin-bottom: 4px; }}
  .winner-name {{ font-family: var(--serif); font-size: 18px; }}
  .winner-margin {{ font-size: 11px; color: var(--text-dim); margin-top: 3px; }}

  .panel-votes {{ padding: 12px 20px 16px; }}
  .vote-row {{ display: flex; align-items: center; font-size: 13px; padding: 4px 0; gap: 8px; }}
  .vote-row .v-dot {{ width: 10px; height: 10px; border-radius: 2px; flex-shrink: 0; }}
  .vote-row .v-name {{ flex: 1; color: var(--text); white-space: nowrap;
    overflow: hidden; text-overflow: ellipsis; min-width: 0; }}
  .vote-row .v-pct {{ font-weight: 700; color: var(--text-bright); flex-shrink: 0;
    font-variant-numeric: tabular-nums; min-width: 42px; text-align: right; }}
  .vote-bar {{ height: 3px; border-radius: 1px; margin: 0 0 2px 18px; opacity: 0.7; }}



  /* === RESPONSIVE === */
  @media (max-width: 900px) {{
    #sidebar {{ position: fixed; top: 0; left: 0; right: 0; bottom: auto; width: 100% !important;
      border-right: none; border-bottom: 1px solid var(--border-strong);
      flex-direction: column; z-index: 1001;
      transform: none !important; transition: none; }}
    #sidebar.collapsed {{ transform: none !important; }}
    #sidebar-header {{ padding: 10px 16px 8px; opacity: 1 !important; pointer-events: auto !important; }}
    #sidebar-header h1 {{ font-size: 20px; }}
    #sidebar-detail {{ padding: 0; overflow: hidden;
      max-height: 500px; opacity: 1 !important; pointer-events: auto !important;
      transition: max-height 0.3s cubic-bezier(0.4, 0, 0.2, 1), opacity 0.2s ease; }}
    #sidebar.collapsed #sidebar-detail {{ max-height: 0; opacity: 0 !important;
      transition: max-height 0.25s cubic-bezier(0.4, 0, 0.2, 1), opacity 0.15s ease; }}
    #sidebar-detail-inner {{ overflow: hidden; padding: 0 16px 12px; }}
    #sidebar-toggle {{ padding: 8px 16px; }}
    #sidebar-toggle svg {{ transform: rotate(-90deg) !important;
      transition: transform 0.3s cubic-bezier(0.4, 0, 0.2, 1); }}
    #sidebar.collapsed #sidebar-toggle svg {{ transform: rotate(90deg) !important; }}
    .cmp-section {{ display: none; }}
    #info-panel {{ position: fixed !important; top: auto !important; bottom: 12px;
      left: 12px; right: 12px; width: auto !important;
      max-height: 38vh; overflow-y: auto; }}
    .panel-header h3 {{ font-size: 16px; }}
    .winner-name {{ font-size: 15px; }}
    .vote-row {{ font-size: 12px; padding: 2px 0; }}
    .vote-bar {{ height: 2px; }}
    .seat-bar {{ height: 22px; }}
    .bar-label {{ font-size: 8px; }}
    #party-chips {{ gap: 1px 10px; margin-top: 4px; }}
    .party-chip {{ font-size: 11px; }}
  }}
</style>
</head>
<body>
<div id="sidebar">
  <div id="sidebar-header">
    <h1>Ireland Under FPTP</h1>
    <div class="subtitle">174 constituencies &middot; 2024 GE</div>
  </div>
  <div id="sidebar-detail">
    <div id="sidebar-detail-inner">
      <div class="bar-label">VOTE SHARE</div>
      <div id="vote-bar" class="seat-bar" style="height:18px;opacity:0.7"></div>
      <div class="bar-label">SEATS</div>
      <div id="seat-bar" class="seat-bar"></div>
      <div id="party-chips"></div>
      <div class="cmp-section">
        <table class="cmp-table" id="comparison"></table>
      </div>
    </div>
  </div>
  <button id="sidebar-toggle">
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none"><path d="M10 4l-4 4 4 4" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
    <span class="toggle-text">Hide panel</span>
  </button>
</div>
<div id="map"></div>
<div id="info-panel"></div>
<script>
const GEOJSON = {geojson_str};
const SEAT_COUNTS = {seat_counts_json};
const PARTY_COLORS = {{...{json.dumps(PARTY_COLORS)}, "IND (top)": "#CCCCCC", "IND (others)": "#AAAAAA", "OTH (top)": "#999999", "OTH (others)": "#777777"}};
const PARTY_NAMES = {{...{json.dumps(PARTY_NAMES)}, "IND (top)": "Independent (top)", "IND (others)": "Independent (others)", "OTH (top)": "Other (top)", "OTH (others)": "Other (others)"}};
const TOTAL_SEATS = 174;
const PARTY_ORDER = ["FF","FG","SF","LAB","SD","GP","PBP","AONTU","II","IND","OTH"];
const ACTUAL_SEATS = {{"FF":48,"FG":38,"SF":39,"LAB":11,"SD":11,"GP":1,"PBP":3,"AONTU":2,"II":4,"IND":16,"OTH":1}};
const VOTE_SHARES = {{"FF":21.9,"FG":20.8,"SF":19.0,"LAB":4.7,"SD":4.8,"GP":3.0,"PBP":2.8,"AONTU":1.7,"II":3.5,"IND":13.2,"OTH":4.6}};

const sidebar = document.getElementById('sidebar');
const isMobileLayout = window.innerWidth <= 900;
const map = L.map('map', {{ center: [53.0, -7.8], zoom: isMobileLayout ? 6 : 7, zoomControl: false }});
L.control.zoom({{ position: 'bottomright' }}).addTo(map);

// Base tiles with labels for town names
L.tileLayer('https://{{s}}.basemaps.cartocdn.com/dark_all/{{z}}/{{x}}/{{y}}{{r}}.png', {{
  attribution: '&copy; OSM &copy; CARTO', maxZoom: 19
}}).addTo(map);

function getStyle(f) {{
  return {{ fillColor: PARTY_COLORS[f.properties.winner]||'#999',
    weight: 0.6, opacity: 0.5, color: '#0c0e14', fillOpacity: 0.6 }};
}}

const panel = document.getElementById('info-panel');
let pinned = null;
const isMobile = 'ontouchstart' in window || navigator.maxTouchPoints > 0;

// Sidebar toggle
const toggleBtn = document.getElementById('sidebar-toggle');
const toggleText = toggleBtn.querySelector('.toggle-text');
toggleBtn.addEventListener('click', () => {{
  sidebar.classList.toggle('collapsed');
  toggleText.textContent = sidebar.classList.contains('collapsed') ? 'Show results' : 'Hide';
}});
if (isMobile) {{
  sidebar.classList.add('collapsed');
  toggleText.textContent = 'Show results';
}}

// Panel close
function closePanel() {{
  panel.classList.remove('visible');
  if (pinned) {{ geojsonLayer.resetStyle(pinned); pinned = null; }}
}}

function highlightFeature(e) {{
  e.target.setStyle({{ weight: 1.5, color: 'rgba(212,162,78,0.6)', fillOpacity: 0.85 }});
  e.target.bringToFront();
  if (!isMobile && !pinned) updateInfo(e.target.feature.properties);
}}
function resetHighlight(e) {{
  geojsonLayer.resetStyle(e.target);
  if (!isMobile && !pinned) {{ panel.classList.remove('visible'); }}
}}
function clickFeature(e) {{
  if (pinned === e.target) {{
    pinned = null;
    panel.classList.remove('visible');
    geojsonLayer.resetStyle(e.target);
  }} else {{
    if (pinned) geojsonLayer.resetStyle(pinned);
    pinned = e.target;
    e.target.setStyle({{ weight: 1.5, color: 'rgba(212,162,78,0.6)', fillOpacity: 0.85 }});
    e.target.bringToFront();
    updateInfo(e.target.feature.properties);
  }}
}}

function updateInfo(p) {{
  panel.classList.add('visible');
  const votes = p.votes||{{}};
  const sorted = PARTY_ORDER.filter(k=>votes[k]>0.05).sort((a,b)=>(votes[b]||0)-(votes[a]||0));
  // Include IND/OTH split rows
  const extraKeys = ["IND (top)","IND (others)","OTH (top)","OTH (others)"];
  const allKeys = [...sorted];
  extraKeys.forEach(k => {{ if (votes[k] > 0.05 && !allKeys.includes(k)) allKeys.push(k); }});
  const finalSorted = allKeys.sort((a,b)=>(votes[b]||0)-(votes[a]||0));

  let bars = finalSorted.map(k=>{{
    const pct = (votes[k]||0).toFixed(1);
    const w = Math.max(votes[k]*2.5, 1.5);
    const col = PARTY_COLORS[k]||'#999';
    return `<div class="vote-row"><span class="v-dot" style="background:${{col}}"></span><span class="v-name">${{PARTY_NAMES[k]||k}}</span><span class="v-pct">${{pct}}%</span></div>
    <div class="vote-bar" style="width:${{w}}%;background:${{col}}"></div>`;
  }}).join('');

  panel.innerHTML = `
    <div class="panel-header">
      <button class="panel-close" onclick="closePanel()">&times;</button>
      <h3>${{p.name}}</h3>
      <div class="info-meta"><span>${{p.county}}</span><span>${{(p.population||0).toLocaleString()}} pop</span></div>
      ${{p.towns ? `<div class="info-meta"><span style="opacity:0.6">${{p.towns}}</span></div>` : ''}}
    </div>
    <div class="panel-winner">
      <div class="winner-label">Projected winner</div>
      <div class="winner-name" style="color:${{PARTY_COLORS[p.winner]}}">${{PARTY_NAMES[p.winner]||p.winner}} &mdash; ${{p.winner_pct}}%</div>
      <div class="winner-margin">Margin: ${{p.margin}}pp</div>
    </div>
    <div class="panel-votes">${{bars}}</div>`;
}}

const geojsonLayer = L.geoJSON(GEOJSON, {{
  style: getStyle,
  onEachFeature: (f, layer) => {{
    layer.on({{ mouseover: highlightFeature, mouseout: resetHighlight, click: clickFeature }});
  }}
}}).addTo(map);

setTimeout(() => {{
  map.invalidateSize();
  const params = new URLSearchParams(window.location.search);
  const z = parseFloat(params.get('z')) || (isMobileLayout ? 6.5 : 7.4);
  const lat = parseFloat(params.get('lat')) || 53.5;
  const lng = parseFloat(params.get('lng')) || -7.8;
  map.setView([lat, lng], z);
}}, 50);

// Build seat bar and comparison
(function() {{
  const bar = document.getElementById('seat-bar');
  const chips = document.getElementById('party-chips');
  const comp = document.getElementById('comparison');
  const sorted = PARTY_ORDER.filter(p=>SEAT_COUNTS[p]>0).sort((a,b)=>SEAT_COUNTS[b]-SEAT_COUNTS[a]);

  bar.innerHTML = sorted.map(p=>{{
    const pct = SEAT_COUNTS[p]/TOTAL_SEATS*100;
    return `<div class="seat-segment" style="width:${{pct}}%;background:${{PARTY_COLORS[p]}}" title="${{PARTY_NAMES[p]||p}}: ${{SEAT_COUNTS[p]}} seats">${{SEAT_COUNTS[p]}}</div>`;
  }}).join('');

  // Vote share bar
  const vbar = document.getElementById('vote-bar');
  const vsorted = PARTY_ORDER.filter(p=>VOTE_SHARES[p]>0).sort((a,b)=>VOTE_SHARES[b]-VOTE_SHARES[a]);
  vbar.innerHTML = vsorted.map(p=>{{
    const pct = VOTE_SHARES[p];
    return `<div class="seat-segment" style="width:${{pct}}%;background:${{PARTY_COLORS[p]}};font-size:10px" title="${{PARTY_NAMES[p]||p}}: ${{pct}}%">${{pct>3?pct.toFixed(0)+'%':''}}</div>`;
  }}).join('');

  chips.innerHTML = sorted.map(p=>`
    <div class="party-chip">
      <span class="dot" style="background:${{PARTY_COLORS[p]}}"></span>
      <span class="count">${{SEAT_COUNTS[p]}}</span>
      <span class="label">${{PARTY_NAMES[p]||p}}</span>
    </div>
  `).join('');

  const allP = PARTY_ORDER.filter(p=>(SEAT_COUNTS[p]||0)>0||(ACTUAL_SEATS[p]||0)>0)
    .sort((a,b)=>(SEAT_COUNTS[b]||0)-(SEAT_COUNTS[a]||0));
  comp.innerHTML = `<tr><th></th><th style="text-align:right">FPTP</th><th style="text-align:right">PR-STV</th><th style="text-align:right">+/-</th></tr>
    ${{allP.map(p=>{{
      const f=SEAT_COUNTS[p]||0, a=ACTUAL_SEATS[p]||0, d=f-a;
      const ds=d>0?`<span style="color:#5b5">+${{d}}</span>`:d<0?`<span style="color:#e55">${{d}}</span>`:'<span style="color:#666">0</span>';
      return `<tr><td><span class="cmp-dot" style="background:${{PARTY_COLORS[p]}}"></span>${{PARTY_NAMES[p]||p}}</td><td style="font-weight:bold">${{f}}</td><td style="color:#888">${{a}}</td><td>${{ds}}</td></tr>`;
    }}).join('')}}`;
}})();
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
