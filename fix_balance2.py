#!/usr/bin/env python3
"""Second round of balance fixes."""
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
ed_geom = {}
ed_name_map = {}
for feat in ed_geo['features']:
    guid = feat['properties']['ED_GUID']
    ed_geom[guid] = feat['geometry']
    ed_name_map[guid] = feat['properties']['ED_ENGLISH']

const_by_name = {c['name']: c for c in const_data}

def move(ed_name, src_name, dst_name):
    src = const_by_name[src_name]
    dst = const_by_name[dst_name]
    guid = next((g for g in src['eds'] if ed_name_map.get(g) == ed_name), None)
    if not guid:
        print(f"  WARNING: {ed_name} not in {src_name}")
        return
    pop = ed_pop.get(guid, 0)
    src['eds'].remove(guid); dst['eds'].append(guid)
    src['population'] -= pop; dst['population'] += pop
    src['num_eds'] -= 1; dst['num_eds'] += 1

def show(name):
    print(f"  {name}: {const_by_name[name]['population']:,}")

# INNFIELD (14,577) needs ~15k more. Pull from Trim (32,378) and Clane (35,311)
print("FIX: Innfield")
move('KILDALKEY', 'DUNSHAUGHLIN', 'INNFIELD')  # was moved to Dunshaughlin by contiguity fix
# Pull more from Trim
move('ATHBOY', 'TRIM', 'INNFIELD')
move('RATHMORE', 'TRIM', 'INNFIELD')
move('BALLIVOR', 'TRIM', 'INNFIELD')
move('MOYAGHER', 'TRIM', 'INNFIELD')
# Pull from Clane
move('BALLYBOGGAN', 'CLANE', 'INNFIELD')
move('BALLYBURLY', 'CLANE', 'INNFIELD')
move('KNOCKDRIN', 'CLANE', 'INNFIELD')
move('MOUNTBRISCOE', 'KINNEGAD', 'INNFIELD')
show('INNFIELD'); show('TRIM'); show('CLANE'); show('KINNEGAD')

# BIRR (22,193) needs a bit more. Pull Birr Rural from Abbeyleix
print("\nFIX: Birr")
move('BIRR RURAL', 'ABBEYLEIX', 'BIRR')
move('RATHROBIN', 'ABBEYLEIX', 'BIRR')
move('BROUGHAL', 'ABBEYLEIX', 'BIRR')
move('ROSCOMROE', 'ABBEYLEIX', 'BIRR')
show('BIRR'); show('ABBEYLEIX')

# Report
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
print(f"Saved {len(features)} constituencies")
