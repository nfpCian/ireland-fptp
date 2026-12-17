#!/usr/bin/env python3
"""Fix non-contiguous constituencies by moving orphan EDs to adjacent constituencies.
Run ONCE after manual_fixes.py. Reads and writes constituency_data.json and constituencies.geojson."""

import json
import csv
from collections import defaultdict
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

# Load
with open('data/constituency_data.json') as f:
    const_data = json.load(f)
with open('data/ed_assignments.json') as f:
    ea = json.load(f)
with open('data/ed_boundaries.geojson') as f:
    ed_geo = json.load(f)

ed_pop = {}
with open('data/saps_ed.csv', encoding='latin-1') as f:
    reader = csv.reader(f)
    headers = next(reader)
    t_idx = headers.index('T1_1AGETT')
    for row in reader:
        if row[2] == 'Ireland': continue
        ed_pop[row[0]] = int(row[t_idx])

ed_geom = {}
ed_info = {}
for feat in ed_geo['features']:
    guid = feat['properties']['ED_GUID']
    s = shape(feat['geometry'])
    ed_geom[guid] = feat['geometry']
    ed_info[guid] = {'name': feat['properties']['ED_ENGLISH'], 'shape': s if s.is_valid else s.buffer(0)}

# Build ED adjacency
from shapely.strtree import STRtree
guid_list = list(ed_info.keys())
shape_list = [ed_info[g]['shape'] for g in guid_list]
tree = STRtree(shape_list)

ed_adj = defaultdict(set)
for i, guid in enumerate(guid_list):
    for j in tree.query(shape_list[i].buffer(0.001)):
        if i != j and shape_list[i].intersects(shape_list[j]):
            ed_adj[guid].add(guid_list[j])
            ed_adj[guid_list[j]].add(guid)

# Build assignment map
assigned = {}
for c in const_data:
    for g in c['eds']:
        assigned[g] = c['name']

const_by_name = {c['name']: c for c in const_data}

# Islands we accept as non-contiguous (geographically disconnected from mainland)
ISLAND_EDS = {'INISHMORE', 'GORUMNA', 'INISHBOFIN', 'CLARE ISLAND', 'SLIEVEMORE',
              'DOOEGA', 'ACHILL', 'BEAR', 'VALENCIA', 'ARAN', 'WHITECASTLE'}

# For each constituency, find orphan EDs and move them
moves = 0
for iteration in range(10):  # Multiple passes since moving orphans may create new ones
    changed = False
    for c in list(const_data):
        eds_set = set(c['eds'])
        if len(eds_set) <= 1:
            continue

        # BFS to find main component
        start = max(eds_set, key=lambda g: ed_pop.get(g, 0))  # Start from most populous ED
        visited = {start}
        queue = [start]
        while queue:
            cur = queue.pop(0)
            for n in ed_adj.get(cur, set()):
                if n in eds_set and n not in visited:
                    visited.add(n)
                    queue.append(n)

        orphans = eds_set - visited
        # Filter out islands
        orphans = {g for g in orphans if ed_info.get(g, {}).get('name', '') not in ISLAND_EDS}

        if not orphans:
            continue

        # Move each orphan to the best adjacent constituency
        for g in list(orphans):
            ed_name = ea.get(g, {}).get('ed_name', '?') if g in ea else ed_info.get(g, {}).get('name', '?')
            pop = ed_pop.get(g, 0)

            # Find adjacent constituencies (excluding current)
            candidates = {}
            for n in ed_adj.get(g, set()):
                if n in assigned and assigned[n] != c['name']:
                    cand_name = assigned[n]
                    if cand_name not in candidates:
                        candidates[cand_name] = const_by_name[cand_name]['population']

            if not candidates:
                # Try orphan's orphan neighbours
                continue

            # Pick smallest adjacent constituency
            best = min(candidates, key=candidates.get)
            dst = const_by_name[best]

            c['eds'].remove(g)
            dst['eds'].append(g)
            c['population'] -= pop
            dst['population'] += pop
            c['num_eds'] -= 1
            dst['num_eds'] += 1
            assigned[g] = best
            moves += 1
            changed = True
            print(f"  {ed_name} ({pop:,}): {c['name']} -> {best}")

    if not changed:
        break

print(f"\nTotal moves: {moves}")

# Remove any empty constituencies
for c in [c for c in const_data if not c['eds']]:
    print(f"Removed empty: {c['name']}")
    const_data.remove(c)

# Check result
remaining_bad = 0
for c in const_data:
    eds_set = set(c['eds'])
    if len(eds_set) <= 1:
        continue
    start = max(eds_set, key=lambda g: ed_pop.get(g, 0))
    visited = {start}
    queue = [start]
    while queue:
        cur = queue.pop(0)
        for n in ed_adj.get(cur, set()):
            if n in eds_set and n not in visited:
                visited.add(n)
                queue.append(n)
    orphans = eds_set - visited
    orphans = {g for g in orphans if ed_info.get(g, {}).get('name', '') not in ISLAND_EDS}
    if orphans:
        remaining_bad += 1
        print(f"  Still bad: {c['name']} ({len(orphans)} orphans)")

pops = [c['population'] for c in const_data]
print(f"\nResult: {len(const_data)} constituencies")
print(f"Range: {min(pops):,} - {max(pops):,}")
print(f"Remaining non-contiguous: {remaining_bad}")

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
        leas_set = set()
        for g in c['eds']:
            if g in ea:
                leas_set.add(ea[g].get('lea', ''))
        features.append({'type': 'Feature',
            'properties': {'id': c['id'], 'name': c['name'], 'county': c['county'],
                          'population': c['population'], 'num_eds': c['num_eds'],
                          'leas': ','.join(leas_set)},
            'geometry': mapping(merged)})

with open('data/constituencies.geojson', 'w') as f:
    json.dump({'type': 'FeatureCollection', 'features': features}, f)
with open('data/constituency_data.json', 'w') as f:
    json.dump(const_data, f, indent=2)
print(f"Saved {len(features)} constituencies")
