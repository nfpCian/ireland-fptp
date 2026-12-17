#!/usr/bin/env python3
"""Final balance fix for Innfield."""
import json, csv
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

with open('data/constituency_data.json') as f:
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

const_by_name = {c['name']: c for c in const_data}

def move(en, src, dst):
    s = const_by_name[src]; d = const_by_name[dst]
    g = next((g for g in s['eds'] if ed_nm.get(g) == en), None)
    if not g: print(f"  WARN: {en} not in {src}"); return
    p = ed_pop.get(g, 0)
    s['eds'].remove(g); d['eds'].append(g)
    s['population'] -= p; d['population'] += p
    s['num_eds'] -= 1; d['num_eds'] += 1

# Innfield (18,361) needs ~11k. Pull from Trim (32,378) - nearby rural EDs
print("FIX: Innfield <- Trim")
for ed in ['KILLACONNIGAN', 'CASTLERICKARD', 'RATHMOLYON', 'CULMULLIN', 'GALLOW', 'BALLYCONNELL', 'KILLYON', 'CLOGHBRACK']:
    move(ed, 'TRIM', 'INNFIELD')

print(f"  INNFIELD: {const_by_name['INNFIELD']['population']:,}")
print(f"  TRIM: {const_by_name['TRIM']['population']:,}")

pops = [c['population'] for c in const_data]
print(f"\nResult: {len(const_data)} constituencies")
print(f"Range: {min(pops):,} - {max(pops):,}")
print(f"Under 20k: {sum(1 for p in pops if p < 20000)}")
print(f"Over 43k: {sum(1 for p in pops if p > 43000)}")

# Save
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
with open('data/constituencies.geojson', 'w') as f:
    json.dump({'type': 'FeatureCollection', 'features': features}, f)
with open('data/constituency_data.json', 'w') as f:
    json.dump(const_data, f, indent=2)
print(f"Saved {len(features)}")
