#!/usr/bin/env python3
"""One-shot manual fixes. Run ONCE after build_constituencies.py. Never rebuild."""

import json
import csv
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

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
ed_info = {}
for feat in ed_geo['features']:
    guid = feat['properties']['ED_GUID']
    ed_geom[guid] = feat['geometry']
    ed_info[guid] = {'name': feat['properties']['ED_ENGLISH'], 'lea': feat['properties']['CSO_LEA']}

const_by_name = {c['name']: c for c in const_data}

def move_ed(ed_name, from_const, to_const):
    src = const_by_name[from_const]
    dst = const_by_name[to_const]
    guid = next(g for g in src['eds'] if g in ea and ea[g]['ed_name'] == ed_name)
    pop = ed_pop[guid]
    src['eds'].remove(guid)
    dst['eds'].append(guid)
    src['population'] -= pop
    dst['population'] += pop
    src['num_eds'] -= 1
    dst['num_eds'] += 1
    print(f"  {ed_name} ({pop:,}) : {from_const} ({src['population']:,}) -> {to_const} ({dst['population']:,})")

def remove_empty():
    for c in [c for c in const_data if not c['eds']]:
        print(f"  Removed: {c['name']}")
        const_data.remove(c)
        del const_by_name[c['name']]

# === FIX 1: Blanchardstown-Blakestown (50,801) -> standalone 43,905 ===
# Move Lucan Heights and Lucan North out, create Lucan West with Lucan-St. Helens
print("FIX 1: Split Blanchardstown + Lucan")

# First extract Lucan-St. Helens from Lucan-Esker
le = const_by_name['LUCAN-ESKER']
st_helens_guid = next(g for g in le['eds'] if ea[g]['ed_name'] == 'LUCAN-St. HELENS')
heights_guid = next(g for g in const_by_name['BLANCHARDSTOWN-BLAKESTOWN']['eds'] if ea[g]['ed_name'] == 'LUCAN HEIGHTS')
north_guid = next(g for g in const_by_name['BLANCHARDSTOWN-BLAKESTOWN']['eds'] if ea[g]['ed_name'] == 'LUCAN NORTH')

# Remove from current constituencies
for guid, src_name in [(st_helens_guid, 'LUCAN-ESKER'), (heights_guid, 'BLANCHARDSTOWN-BLAKESTOWN'), (north_guid, 'BLANCHARDSTOWN-BLAKESTOWN')]:
    src = const_by_name[src_name]
    src['eds'].remove(guid)
    src['population'] -= ed_pop[guid]
    src['num_eds'] -= 1

# Create Lucan West
new_guids = [st_helens_guid, heights_guid, north_guid]
new_pop = sum(ed_pop[g] for g in new_guids)
new_leas = list(set(ed_info[g]['lea'] for g in new_guids))
new_id = max(c['id'] for c in const_data) + 1
lucan_west = {'id': new_id, 'name': 'LUCAN WEST', 'county': 'DUBLIN', 'population': new_pop,
              'num_eds': 3, 'leas': new_leas, 'eds': new_guids}
const_data.append(lucan_west)
const_by_name['LUCAN WEST'] = lucan_west

print(f"  BLANCHARDSTOWN-BLAKESTOWN now: {const_by_name['BLANCHARDSTOWN-BLAKESTOWN']['population']:,}")
print(f"  LUCAN-ESKER now: {const_by_name['LUCAN-ESKER']['population']:,}")
print(f"  LUCAN WEST created: {new_pop:,}")

# === FIX 2: Dissolve Edenderry (26,864) among neighbours ===
print("\nFIX 2: Dissolve Edenderry")

# Tullamore LEA EDs -> Tullamore
for ed in ['CAPPANCUR', 'KILLEIGH', 'TINNYCROSS', 'SCREGGAN', 'DERRYCOOLY', 'BALLYCUMBER', 'TINAMUCK', 'BAWN', 'GORTEEN', 'CLARA']:
    move_ed(ed, 'EDENDERRY', 'TULLAMORE')

# Birr LEA EDs -> Birr
for ed in ['SRAH', 'DOON']:
    move_ed(ed, 'EDENDERRY', 'BIRR')

# Kildare LEA ED -> Morristownbiller
move_ed('LACKAGH', 'EDENDERRY', 'MORRISTOWNBILLER')

# Remaining Edenderry LEA EDs split between Birr and Portarlington South
for ed in ['HAMMERLANE', 'KILCLONFERT', 'RAHEENAKEERAN', 'BALLYSHEAR', 'MOUNTBRISCOE', 'MONASTERORIS', 'CLONMORE']:
    move_ed(ed, 'EDENDERRY', 'PORTARLINGTON SOUTH')

# Edenderry town + remainder -> Birr
for ed in ['EDENDERRY URBAN', 'GEASHILL', 'BALLYCOMMON']:
    move_ed(ed, 'EDENDERRY', 'BIRR')

remove_empty()

# === REPORT ===
pops = [c['population'] for c in const_data]
print(f"\nResult: {len(const_data)} constituencies, range {min(pops):,} - {max(pops):,}")
print(f"Within 20%: {sum(1 for p in pops if 29593*0.8 <= p <= 29593*1.2)}/{len(const_data)}")

# Rebuild GeoJSON
print("Rebuilding GeoJSON...")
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
        leas = list(set(ed_info[g]['lea'] for g in c['eds'] if g in ed_info))
        features.append({'type': 'Feature',
            'properties': {'id': c['id'], 'name': c['name'], 'county': c['county'],
                          'population': c['population'], 'num_eds': c['num_eds'],
                          'leas': ','.join(leas)},
            'geometry': mapping(merged)})

with open('data/constituencies.geojson', 'w') as f:
    json.dump({'type': 'FeatureCollection', 'features': features}, f)
with open('data/constituency_data.json', 'w') as f:
    json.dump(const_data, f, indent=2)
print(f"Saved {len(features)} constituencies")
