#!/usr/bin/env python3
"""
Manual fixes for THIS specific baseline. Uses GUIDs to be exact.
1. Split Blanchardstown-Blakestown and Lucan-Esker
2. Dissolve Edenderry among neighbours
3. Check contiguity and report any remaining issues WITHOUT fixing them
"""

import json, csv
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from collections import defaultdict

with open('data/constituency_data.json') as f:
    const_data = json.load(f)
with open('data/ed_assignments.json') as f:
    ea = json.load(f)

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
ed_geom = {}
ed_name = {}
for feat in ed_geo['features']:
    guid = feat['properties']['ED_GUID']
    ed_geom[guid] = feat['geometry']
    ed_name[guid] = feat['properties']['ED_ENGLISH']

const_by_name = {c['name']: c for c in const_data}

def find_guid(name, const_name):
    """Find GUID by ED name within a specific constituency."""
    c = const_by_name[const_name]
    for g in c['eds']:
        if ed_name.get(g) == name:
            return g
    raise ValueError(f"{name} not found in {const_name}")

def move(guid, src_name, dst_name):
    src = const_by_name[src_name]
    dst = const_by_name[dst_name]
    pop = ed_pop.get(guid, 0)
    src['eds'].remove(guid)
    dst['eds'].append(guid)
    src['population'] -= pop
    dst['population'] += pop
    src['num_eds'] -= 1
    dst['num_eds'] += 1

def move_by_name(name, src_name, dst_name):
    guid = find_guid(name, src_name)
    move(guid, src_name, dst_name)
    print(f"  {name} ({ed_pop.get(guid,0):,}): {src_name} -> {dst_name}")

# ========== FIX 1: Lucan/Blanchardstown ==========
print("FIX 1: Split BB + Lucan into 3")

# Create LUCAN WEST from: Lucan-St.Helens (from Lucan-Esker) + Lucan Heights + Lucan North (from BB)
guids = [
    find_guid('LUCAN-St. HELENS', 'LUCAN-ESKER'),
    find_guid('LUCAN HEIGHTS', 'BLANCHARDSTOWN-BLAKESTOWN'),
    find_guid('LUCAN NORTH', 'BLANCHARDSTOWN-BLAKESTOWN'),
]
for g in guids:
    for c in const_data:
        if g in c['eds']:
            c['eds'].remove(g)
            c['population'] -= ed_pop.get(g, 0)
            c['num_eds'] -= 1
            break

new_id = max(c['id'] for c in const_data) + 1
lw = {'id': new_id, 'name': 'LUCAN WEST', 'county': 'DUBLIN',
      'population': sum(ed_pop.get(g,0) for g in guids),
      'num_eds': len(guids), 'leas': ['LUCAN', 'CASTLEKNOCK'], 'eds': guids}
const_data.append(lw)
const_by_name['LUCAN WEST'] = lw
print(f"  BB: {const_by_name['BLANCHARDSTOWN-BLAKESTOWN']['population']:,}")
print(f"  LUCAN-ESKER: {const_by_name['LUCAN-ESKER']['population']:,}")
print(f"  LUCAN WEST: {lw['population']:,}")

# ========== FIX 2: Dissolve Edenderry ==========
print("\nFIX 2: Dissolve Edenderry")

# Tullamore LEA EDs -> Tullamore
for n in ['CAPPANCUR', 'KILLEIGH', 'TINNYCROSS']:
    move_by_name(n, 'EDENDERRY', 'TULLAMORE')

# Kildare LEA ED -> Morristownbiller
move_by_name('LACKAGH', 'EDENDERRY', 'MORRISTOWNBILLER')

# Southern EDs -> Portarlington South
for n in ['CLONBULLOGE', 'BRACKNAGH', 'BALLYCOMMON', 'MOUNTBRISCOE', 'PORTARLINGTON NORTH']:
    move_by_name(n, 'EDENDERRY', 'PORTARLINGTON SOUTH')

# Western/rural EDs -> Birr
for n in ['CROGHAN', 'ESKER/BALLAGHASSAAN', 'RATHFESTON', 'KILCLONFERT',
          'BALLYSHEAR', 'KNOCKDRIN', 'MONASTERORIS', 'CLONMORE', 'BALLYMACWILLIAM']:
    move_by_name(n, 'EDENDERRY', 'BIRR')

# Edenderry town + remaining -> Tullamore (closer than Birr)
for n in ['EDENDERRY URBAN', 'EDENDERRY RURAL', 'DAINGEAN', 'GEASHILL',
          'BALLYBURLY']:
    move_by_name(n, 'EDENDERRY', 'TULLAMORE')

# Remove Edenderry if empty
ed_const = const_by_name['EDENDERRY']
if not ed_const['eds']:
    const_data.remove(ed_const)
    del const_by_name['EDENDERRY']
    print("  Removed EDENDERRY")
else:
    print(f"  EDENDERRY still has {ed_const['population']:,} in {ed_const['num_eds']} EDs:")
    for g in ed_const['eds']:
        print(f"    {ed_name.get(g, '?')}: {ed_pop.get(g, 0):,}")

print(f"\n  TULLAMORE: {const_by_name['TULLAMORE']['population']:,}")
print(f"  BIRR: {const_by_name['BIRR']['population']:,}")
print(f"  PORTARLINGTON SOUTH: {const_by_name['PORTARLINGTON SOUTH']['population']:,}")
print(f"  MORRISTOWNBILLER: {const_by_name['MORRISTOWNBILLER']['population']:,}")

# ========== CONTIGUITY CHECK (report only, no fixes) ==========
print("\n========== CONTIGUITY CHECK ==========")

# Build ED adjacency
ed_shapes = {}
for feat in ed_geo['features']:
    guid = feat['properties']['ED_GUID']
    s = shape(feat['geometry'])
    ed_shapes[guid] = s if s.is_valid else s.buffer(0)

guid_list = list(ed_shapes.keys())
shape_list = [ed_shapes[g] for g in guid_list]
from shapely.strtree import STRtree
tree = STRtree(shape_list)

ed_adj = defaultdict(set)
for i, guid in enumerate(guid_list):
    for j in tree.query(shape_list[i].buffer(0.001)):
        if i != j and shape_list[i].intersects(shape_list[j]):
            ed_adj[guid].add(guid_list[j])

assigned = {}
for c in const_data:
    for g in c['eds']:
        assigned[g] = c['name']

ISLANDS = {'INISHMORE','GORUMNA','INISHBOFIN','CLARE ISLAND','SLIEVEMORE',
           'DOOEGA','ACHILL','BEAR','VALENCIA','ARAN','WHITECASTLE'}

bad_count = 0
for c in const_data:
    es = set(c['eds'])
    if len(es) <= 1: continue
    start = max(es, key=lambda g: ed_pop.get(g, 0))
    vis = {start}
    q = [start]
    while q:
        cur = q.pop(0)
        for n in ed_adj.get(cur, set()):
            if n in es and n not in vis:
                vis.add(n)
                q.append(n)
    orphans = {g for g in es - vis if ed_name.get(g, '') not in ISLANDS}
    if orphans:
        bad_count += 1
        orphan_pop = sum(ed_pop.get(g, 0) for g in orphans)
        print(f"  {c['name']} ({c['population']:,}): {len(orphans)} orphan EDs ({orphan_pop:,} pop)")
        for g in sorted(orphans, key=lambda g: ed_pop.get(g, 0), reverse=True)[:5]:
            # What are they adjacent to?
            adj_consts = set()
            for n in ed_adj.get(g, set()):
                if n in assigned and assigned[n] != c['name']:
                    adj_consts.add(assigned[n])
            print(f"    {ed_name.get(g, '?')} ({ed_pop.get(g,0):,}) -> could go to: {', '.join(sorted(adj_consts)[:3])}")

print(f"\nNon-contiguous: {bad_count}")

# ========== SAVE ==========
pops = [c['population'] for c in const_data]
print(f"\n{len(const_data)} constituencies, range {min(pops):,}-{max(pops):,}")

features = []
for c in const_data:
    sl = []
    for guid in c['eds']:
        if guid in ed_geom:
            try:
                s = shape(ed_geom[guid])
                sl.append(s if s.is_valid else s.buffer(0))
            except: pass
    if sl:
        merged = unary_union(sl)
        features.append({'type': 'Feature',
            'properties': {'id': c['id'], 'name': c['name'], 'county': c['county'],
                          'population': c['population'], 'num_eds': c['num_eds'],
                          'leas': ','.join(c.get('leas', []))},
            'geometry': mapping(merged)})

with open('data/constituencies_v2.geojson', 'w') as f:
    json.dump({'type': 'FeatureCollection', 'features': features}, f)
with open('data/constituency_data_v2.json', 'w') as f:
    json.dump(const_data, f, indent=2)
print(f"Saved to *_v2 files ({len(features)} features)")
