#!/usr/bin/env python3
"""
Complete fix script. Works from baseline.
Phase 1: Lucan/BB split + Edenderry dissolution
Phase 2: Move all orphan EDs to adjacent constituencies
Phase 3: Rebalance populations by moving border EDs between neighbours
Phase 4: Second orphan pass (moving EDs in phase 3 may create new orphans)
Saves to _final files. Never touches baseline.
"""

import json, csv
from collections import defaultdict
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from shapely.strtree import STRtree

# Load from baseline
with open('data/constituency_data_baseline.json') as f:
    const_data = json.load(f)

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

ed_geom = {}; ed_nm = {}
for feat in ed_geo['features']:
    guid = feat['properties']['ED_GUID']
    ed_geom[guid] = feat['geometry']
    ed_nm[guid] = feat['properties']['ED_ENGLISH']

# Build ED adjacency
ed_shapes = {}
for feat in ed_geo['features']:
    guid = feat['properties']['ED_GUID']
    s = shape(feat['geometry'])
    ed_shapes[guid] = s if s.is_valid else s.buffer(0)
guid_list = list(ed_shapes.keys())
shape_list = [ed_shapes[g] for g in guid_list]
tree = STRtree(shape_list)
ed_adj = defaultdict(set)
for i, guid in enumerate(guid_list):
    for j in tree.query(shape_list[i].buffer(0.001)):
        if i != j and shape_list[i].intersects(shape_list[j]):
            ed_adj[guid].add(guid_list[j])
            ed_adj[guid_list[j]].add(guid)

const_by_name = {c['name']: c for c in const_data}

ISLANDS = {'INISHMORE','GORUMNA','INISHBOFIN','CLARE ISLAND','SLIEVEMORE',
           'DOOEGA','ACHILL','BEAR','VALENCIA','ARAN','WHITECASTLE'}

def get_assigned():
    a = {}
    for c in const_data:
        for g in c['eds']:
            a[g] = c['name']
    return a

def find(name, const_name):
    c = const_by_name[const_name]
    for g in c['eds']:
        if ed_nm.get(g) == name: return g
    return None

def mv(guid, src_name, dst_name):
    src = const_by_name[src_name]; dst = const_by_name[dst_name]
    p = ed_pop.get(guid, 0)
    src['eds'].remove(guid); dst['eds'].append(guid)
    src['population'] -= p; dst['population'] += p

def find_orphans(c):
    """Return set of non-island orphan GUIDs in constituency c."""
    es = set(c['eds'])
    if len(es) <= 1: return set()
    start = max(es, key=lambda g: ed_pop.get(g, 0))
    vis = {start}; q = [start]
    while q:
        cur = q.pop(0)
        for n in ed_adj.get(cur, set()):
            if n in es and n not in vis: vis.add(n); q.append(n)
    return {g for g in es - vis if ed_nm.get(g, '') not in ISLANDS}

def count_bad():
    bad = 0
    for c in const_data:
        if find_orphans(c): bad += 1
    return bad

# ===== PHASE 1: Lucan/BB split + Edenderry dissolution =====
print("PHASE 1: Structural fixes")

# Lucan split
guids = []
for nm, src in [('LUCAN-St. HELENS','LUCAN-ESKER'),('LUCAN HEIGHTS','BLANCHARDSTOWN-BLAKESTOWN'),('LUCAN NORTH','BLANCHARDSTOWN-BLAKESTOWN')]:
    g = find(nm, src)
    const_by_name[src]['eds'].remove(g)
    const_by_name[src]['population'] -= ed_pop[g]
    guids.append(g)
new_id = max(c['id'] for c in const_data) + 1
lw = {'id': new_id, 'name': 'LUCAN WEST', 'county': 'DUBLIN',
      'population': sum(ed_pop[g] for g in guids), 'num_eds': 3,
      'leas': ['LUCAN','CASTLEKNOCK'], 'eds': guids}
const_data.append(lw); const_by_name['LUCAN WEST'] = lw
print(f"  Lucan split done. BB={const_by_name['BLANCHARDSTOWN-BLAKESTOWN']['population']:,}")

# Edenderry dissolution - split between adjacent constituencies
# Edenderry EDs by LEA: EDENDERRY(main), TULLAMORE(some), KILDARE(some)
ed_c = const_by_name.get('EDENDERRY')
if ed_c:
    # Send Tullamore-LEA EDs to Tullamore, Kildare-LEA to Portarlington/Morristownbiller
    # Remaining Edenderry-LEA: split between Tullamore and Kinnegad by geography
    from shapely.geometry import shape as _shape
    ed_centroids = {}
    for g in ed_c['eds']:
        if g in ed_shapes:
            ed_centroids[g] = ed_shapes[g].centroid

    # Tullamore centroid
    tull_eds = const_by_name['TULLAMORE']['eds']
    tull_cx = sum(ed_shapes[g].centroid.x for g in tull_eds if g in ed_shapes) / len(tull_eds)
    tull_cy = sum(ed_shapes[g].centroid.y for g in tull_eds if g in ed_shapes) / len(tull_eds)

    kinn_eds = const_by_name['KINNEGAD']['eds']
    kinn_cx = sum(ed_shapes[g].centroid.x for g in kinn_eds if g in ed_shapes) / len(kinn_eds)
    kinn_cy = sum(ed_shapes[g].centroid.y for g in kinn_eds if g in ed_shapes) / len(kinn_eds)

    for g in list(ed_c['eds']):
        if g in ed_centroids:
            c = ed_centroids[g]
            dt = (c.x - tull_cx)**2 + (c.y - tull_cy)**2
            dk = (c.x - kinn_cx)**2 + (c.y - kinn_cy)**2
            if dt < dk:
                mv(g, 'EDENDERRY', 'TULLAMORE')
            else:
                mv(g, 'EDENDERRY', 'KINNEGAD')
        else:
            mv(g, 'EDENDERRY', 'TULLAMORE')

    const_data.remove(ed_c); del const_by_name['EDENDERRY']
    print(f"  Edenderry dissolved: Tullamore={const_by_name['TULLAMORE']['population']:,}, Kinnegad={const_by_name['KINNEGAD']['population']:,}")

# ===== PHASE 2: Move all orphans to smallest adjacent constituency =====
print("\nPHASE 2: Fix orphans")
for iteration in range(5):
    assigned = get_assigned()
    total_moves = 0
    for c in list(const_data):
        orphans = find_orphans(c)
        for g in list(orphans):
            # Find smallest adjacent constituency
            adj_consts = {}
            for n in ed_adj.get(g, set()):
                if n in assigned and assigned[n] != c['name']:
                    cn = assigned[n]
                    adj_consts[cn] = const_by_name[cn]['population']
            if adj_consts:
                best = min(adj_consts, key=adj_consts.get)
                mv(g, c['name'], best)
                assigned[g] = best
                total_moves += 1
    bad = count_bad()
    print(f"  Iteration {iteration+1}: {total_moves} moves, {bad} still bad")
    if bad == 0 or total_moves == 0: break

# Remove empty
for c in [c for c in const_data if not c['eds']]:
    const_data.remove(c); del const_by_name[c['name']]
    print(f"  Removed empty: {c['name']}")

# ===== PHASE 3: Rebalance populations =====
print("\nPHASE 3: Rebalance")
# Move border EDs from oversized to adjacent undersized constituencies
# Only move EDs that are on the border AND won't create orphans
for iteration in range(2000):
    pops = {c['name']: c['population'] for c in const_data}

    # Find worst undersized (that has >3 EDs and isn't structural)
    undersized = [(n, p) for n, p in pops.items() if p < 22000 and const_by_name[n]['num_eds'] > 1]
    if not undersized: break
    undersized.sort(key=lambda x: x[1])

    target_name, target_pop = undersized[0]
    target_c = const_by_name[target_name]
    target_eds = set(target_c['eds'])

    # Find border EDs in adjacent oversized constituencies
    assigned = get_assigned()
    moved = False

    # Find all EDs adjacent to target constituency that are in bigger constituencies
    border_candidates = []
    for g in target_eds:
        for n in ed_adj.get(g, set()):
            if n in assigned and assigned[n] != target_name:
                src_name = assigned[n]
                src_pop = pops[src_name]
                if src_pop > target_pop + 2000:  # Only steal from bigger
                    # Check this ED won't orphan the source
                    src_c = const_by_name[src_name]
                    src_eds = set(src_c['eds'])
                    # Simple check: does n have >=2 neighbours in src?
                    src_neighbours = sum(1 for nn in ed_adj.get(n, set()) if nn in src_eds)
                    if src_neighbours >= 2:
                        border_candidates.append((n, src_name, src_pop, ed_pop.get(n, 0)))

    if not border_candidates:
        break

    # Pick the one from the biggest source
    border_candidates.sort(key=lambda x: x[2], reverse=True)
    g, src_name, _, ep = border_candidates[0]
    mv(g, src_name, target_name)
    moved = True

pops = {c['name']: c['population'] for c in const_data}
under20 = sum(1 for p in pops.values() if p < 20000)
over43 = sum(1 for p in pops.values() if p > 43000)
print(f"  After rebalancing: under 20k={under20}, over 43k={over43}")
print(f"  Range: {min(pops.values()):,} - {max(pops.values()):,}")

# ===== PHASE 4: Second orphan pass =====
print("\nPHASE 4: Final orphan cleanup")
for iteration in range(5):
    assigned = get_assigned()
    total_moves = 0
    for c in list(const_data):
        orphans = find_orphans(c)
        for g in list(orphans):
            adj_consts = {}
            for n in ed_adj.get(g, set()):
                if n in assigned and assigned[n] != c['name']:
                    cn = assigned[n]
                    adj_consts[cn] = const_by_name[cn]['population']
            if adj_consts:
                best = min(adj_consts, key=adj_consts.get)
                mv(g, c['name'], best)
                assigned[g] = best
                total_moves += 1
    bad = count_bad()
    print(f"  Iteration {iteration+1}: {total_moves} moves, {bad} still bad")
    if bad == 0 or total_moves == 0: break

# Remove empty
for c in [c for c in const_data if not c['eds']]:
    const_data.remove(c); del const_by_name[c['name']]
    print(f"  Removed empty: {c['name']}")

# ===== PHASE 5: Final rebalance =====
print("\nPHASE 5: Final rebalance")
for iteration in range(2000):
    pops = {c['name']: c['population'] for c in const_data}
    undersized = [(n, p) for n, p in pops.items() if p < 22000 and len(const_by_name[n]['eds']) > 1]
    if not undersized: break
    undersized.sort(key=lambda x: x[1])
    target_name, target_pop = undersized[0]
    target_c = const_by_name[target_name]
    target_eds = set(target_c['eds'])
    assigned = get_assigned()

    border_candidates = []
    for g in target_eds:
        for n in ed_adj.get(g, set()):
            if n in assigned and assigned[n] != target_name:
                src_name = assigned[n]
                src_pop = pops[src_name]
                if src_pop > target_pop + 2000:
                    src_c = const_by_name[src_name]
                    src_eds = set(src_c['eds'])
                    src_neighbours = sum(1 for nn in ed_adj.get(n, set()) if nn in src_eds)
                    if src_neighbours >= 2:
                        border_candidates.append((n, src_name, src_pop, ed_pop.get(n, 0)))
    if not border_candidates: break
    border_candidates.sort(key=lambda x: x[2], reverse=True)
    g, src_name, _, ep = border_candidates[0]
    mv(g, src_name, target_name)

# ===== PHASE 6: One more orphan+rebalance cycle =====
print("\nPHASE 6: Extra cycle")
for iteration in range(5):
    assigned = get_assigned()
    total_moves = 0
    for c in list(const_data):
        orphans = find_orphans(c)
        for g in list(orphans):
            adj_consts = {}
            for n in ed_adj.get(g, set()):
                if n in assigned and assigned[n] != c['name']:
                    cn = assigned[n]
                    adj_consts[cn] = const_by_name[cn]['population']
            if adj_consts:
                best = min(adj_consts, key=adj_consts.get)
                mv(g, c['name'], best)
                assigned[g] = best
                total_moves += 1
    bad = count_bad()
    print(f"  Orphans: {total_moves} moves, {bad} still bad")
    if bad == 0 or total_moves == 0: break

for iteration in range(2000):
    pops = {c['name']: c['population'] for c in const_data}
    undersized = [(n, p) for n, p in pops.items() if p < 22000 and len(const_by_name[n]['eds']) > 1]
    if not undersized: break
    undersized.sort(key=lambda x: x[1])
    target_name, target_pop = undersized[0]
    target_c = const_by_name[target_name]
    target_eds = set(target_c['eds'])
    assigned = get_assigned()
    border_candidates = []
    for g in target_eds:
        for n in ed_adj.get(g, set()):
            if n in assigned and assigned[n] != target_name:
                src_name = assigned[n]
                src_pop = pops[src_name]
                if src_pop > target_pop + 2000:
                    src_c = const_by_name[src_name]
                    src_eds = set(src_c['eds'])
                    src_neighbours = sum(1 for nn in ed_adj.get(n, set()) if nn in src_eds)
                    if src_neighbours >= 2:
                        border_candidates.append((n, src_name, src_pop, ed_pop.get(n, 0)))
    if not border_candidates: break
    border_candidates.sort(key=lambda x: x[2], reverse=True)
    g, src_name, _, ep = border_candidates[0]
    mv(g, src_name, target_name)

for c in [c for c in const_data if not c['eds']]:
    const_data.remove(c); del const_by_name[c['name']]

# ===== REPORT =====
pops = [c['population'] for c in const_data]
bad = count_bad()
print(f"\n===== FINAL RESULT =====")
print(f"Constituencies: {len(const_data)}")
print(f"Range: {min(pops):,} - {max(pops):,}")
print(f"Under 20k: {sum(1 for p in pops if p < 20000)}")
print(f"Over 43k: {sum(1 for p in pops if p > 43000)}")
print(f"Within 20%: {sum(1 for p in pops if 29593*0.8 <= p <= 29593*1.2)}/{len(const_data)}")
print(f"Non-contiguous: {bad}")

if bad > 0:
    print("\nRemaining non-contiguous:")
    for c in const_data:
        orphans = find_orphans(c)
        if orphans:
            print(f"  {c['name']} ({c['population']:,}): {len(orphans)} orphans")

# ===== SAVE =====
print("\nSaving...")
for c in const_data:
    c['num_eds'] = len(c['eds'])
    c['leas'] = list(set(ed_nm.get(g, '') for g in c['eds']))  # placeholder

features = []
for c in const_data:
    sl = []
    for guid in c['eds']:
        if guid in ed_geom:
            try: s = shape(ed_geom[guid]); sl.append(s if s.is_valid else s.buffer(0))
            except: pass
    if sl:
        merged = unary_union(sl)
        features.append({'type': 'Feature',
            'properties': {'id': c['id'], 'name': c['name'], 'county': c['county'],
                          'population': c['population'], 'num_eds': len(c['eds']),
                          'leas': ','.join(c.get('leas', []))},
            'geometry': mapping(merged)})

with open('data/constituencies_final.geojson', 'w') as f:
    json.dump({'type': 'FeatureCollection', 'features': features}, f)
with open('data/constituency_data_final.json', 'w') as f:
    json.dump(const_data, f, indent=2)
print(f"Saved {len(features)} constituencies to _final files")
