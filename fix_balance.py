#!/usr/bin/env python3
"""Fix population imbalances created by contiguity fixes. Run ONCE after fix_contiguity.py."""

import json
import csv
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
ed_info_map = {}
for feat in ed_geo['features']:
    guid = feat['properties']['ED_GUID']
    ed_geom[guid] = feat['geometry']
    ed_info_map[guid] = feat['properties']['ED_ENGLISH']

const_by_name = {c['name']: c for c in const_data}

def move(ed_name, src_name, dst_name):
    src = const_by_name[src_name]
    dst = const_by_name[dst_name]
    guid = next((g for g in src['eds'] if ed_info_map.get(g) == ed_name), None)
    if not guid:
        print(f"  WARNING: {ed_name} not found in {src_name}")
        return
    pop = ed_pop.get(guid, 0)
    src['eds'].remove(guid)
    dst['eds'].append(guid)
    src['population'] -= pop
    dst['population'] += pop
    src['num_eds'] -= 1
    dst['num_eds'] += 1

def show(name):
    c = const_by_name[name]
    print(f"  {name}: {c['population']:,}")

# === FIX 1: BALLYTRUCKLE (46,480) -> TRAMORE (13,371) ===
# Move ~16k from Ballytruckle to Tramore to balance ~30k each
print("FIX 1: Ballytruckle -> Tramore")
for ed in ['FARRANSHONEEN', 'GRANGE SOUTH', 'GRANGE UPPER', 'RATHMOYLAN', 'GRANGE NORTH', 'NEWTOWN', 'KILLEA']:
    move(ed, 'BALLYTRUCKLE', 'TRAMORE')
show('TRAMORE')
show('BALLYTRUCKLE')

# === FIX 2: Pull EDs back to RATHMINES WEST A (6,115) ===
# From ROYAL EXCHANGE A (32,964) and RATHMINES EAST B (29,991)
print("\nFIX 2: Rebuild Rathmines West A")
# Pull from Royal Exchange A (nearest/largest)
for ed in ['KIMMAGE B', 'KIMMAGE D']:
    move(ed, 'ROYAL EXCHANGE A', 'RATHMINES WEST A')
# Pull from Crumlin A
for ed in ['CRUMLIN B']:
    move(ed, 'CRUMLIN A', 'RATHMINES WEST A')
# Pull from Saint Kevin's
for ed in ['CRUMLIN C']:
    move(ed, 'SAINT KEVIN\'S', 'RATHMINES WEST A')
# Pull from Rathfarnham
for ed in ['TERENURE B']:
    move(ed, 'RATHFARNHAM', 'RATHMINES WEST A')
# Pull from Rathmines East B
for ed in ['RATHMINES WEST E']:
    move(ed, 'RATHMINES EAST B', 'RATHMINES WEST A')
show('RATHMINES WEST A')
show('ROYAL EXCHANGE A')
show('RATHMINES EAST B')
show('RATHFARNHAM')

# === FIX 3: Rebuild INNFIELD (5,375) from neighbours ===
print("\nFIX 3: Rebuild Innfield")
# Pull from Kinnegad (35,177)
for ed in ['CASTLELOST', 'KINTURK', 'ARDNAMULLAN', 'KILLULAGH', 'GRIFFINSTOWN', 'BALLYNASKEAGH',
           'COLLINSTOWN', 'HILL of DOWN', 'GAYBROOK', 'CASTLEJORDAN', 'KILCUMNY']:
    move(ed, 'KINNEGAD', 'INNFIELD')
# Pull from Trim
for ed in ['TRIM URBAN']:
    move(ed, 'TRIM', 'INNFIELD')
show('INNFIELD')
show('KINNEGAD')
show('TRIM')

# === FIX 4: Rebuild BIRR (7,612) ===
print("\nFIX 4: Rebuild Birr")
# Birr only has Edenderry Urban. Pull Birr-area EDs back from neighbours
# From Nenagh West
for ed in ['BIRR URBAN', 'BIRR RURAL', 'BANAGHER', 'CULLENWAINE', 'DUNKERRIN',
           'KILCOLMAN', 'TEMPLEHARRY', 'LUSMAGH', 'SHANNONHARBOUR',
           'CANGORT', 'DERRYAD', 'BALLINCOR', 'BARNA', 'EGLISH',
           'MOUNTERIN', 'HUNTSTON']:
    move(ed, 'NENAGH WEST', 'BIRR')
# From Abbeyleix
for ed in ['KILCORMAC', 'KILLOUGHY', 'KINNITTY', 'DRUMCULLEN']:
    move(ed, 'ABBEYLEIX', 'BIRR')
show('BIRR')
show('NENAGH WEST')
show('ABBEYLEIX')

# === FIX 5: DROICHEAD NUA (15,465) - pull from Maynooth (which absorbed Bodenstown/Kill) ===
print("\nFIX 5: Rebuild Droichead Nua")
for ed in ['BODENSTOWN', 'KILL']:
    move(ed, 'MAYNOOTH', 'DROICHEAD NUA (NEWBRIDGE)')
show('DROICHEAD NUA (NEWBRIDGE)')
show('MAYNOOTH')

# === REPORT ===
pops = [c['population'] for c in const_data]
print(f"\nResult: {len(const_data)} constituencies")
print(f"Range: {min(pops):,} - {max(pops):,}")
print(f"Under 20k: {sum(1 for p in pops if p < 20000)}")
print(f"Over 43k: {sum(1 for p in pops if p > 43000)}")
print(f"Within 20%: {sum(1 for p in pops if 29593*0.8 <= p <= 29593*1.2)}/{len(const_data)}")

# Save
print("\nRebuilding GeoJSON...")
features = []
for c in const_data:
    shapes_list = []
    for guid in c['eds']:
        if guid in ed_geom:
            try:
                s = shape(ed_geom[guid])
                shapes_list.append(s if s.is_valid else s.buffer(0))
            except: pass
    if shapes_list:
        merged = unary_union(shapes_list)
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
