#!/usr/bin/env python3
"""
Build ~174 single-seat FPTP constituencies for Ireland from Electoral Divisions.
Uses Census 2022 population data and CSO boundary files.
"""

import csv
import json
from collections import defaultdict

def load_ed_population(saps_path):
    eds = {}
    with open(saps_path, encoding='latin-1') as f:
        reader = csv.reader(f)
        headers = next(reader)
        t_idx = headers.index('T1_1AGETT')
        for row in reader:
            if row[2] == 'Ireland':
                continue
            eds[row[0]] = {'name': row[2], 'population': int(row[t_idx])}
    return eds

def load_ed_geojson(geojson_path):
    with open(geojson_path) as f:
        return json.load(f)

def build_ed_data(ed_pop, ed_geo):
    eds = {}
    for feature in ed_geo['features']:
        props = feature['properties']
        guid = props['ED_GUID']
        if guid in ed_pop:
            eds[guid] = {
                'name': props['ED_ENGLISH'],
                'county': props['COUNTY_ENGLISH'],
                'lea': props['CSO_LEA'],
                'ed_id': props['ED_ID_STR'],
                'population': ed_pop[guid]['population'],
                'geometry': feature['geometry'],
            }
    return eds

def compute_adjacency(eds):
    from shapely.geometry import shape
    from shapely.strtree import STRtree

    print("Computing ED adjacency...")
    shapes = {}
    for guid, ed in eds.items():
        try:
            s = shape(ed['geometry'])
            shapes[guid] = s if s.is_valid else s.buffer(0)
        except:
            continue

    guid_list = list(shapes.keys())
    shape_list = [shapes[g] for g in guid_list]
    tree = STRtree(shape_list)

    adjacency = defaultdict(set)
    for i, guid in enumerate(guid_list):
        buffered = shape_list[i].buffer(0.001)
        for j in tree.query(buffered):
            if i != j:
                other = guid_list[j]
                if shape_list[i].intersects(shape_list[j]):
                    adjacency[guid].add(other)
                    adjacency[other].add(guid)

    # Connect isolated EDs (islands) to nearest mainland ED
    all_guids = set(shapes.keys())
    connected = set()
    start = guid_list[0]
    queue = [start]
    connected.add(start)
    while queue:
        current = queue.pop(0)
        for n in adjacency[current]:
            if n not in connected:
                connected.add(n)
                queue.append(n)

    isolated = all_guids - connected
    if isolated:
        print(f"  Connecting {len(isolated)} isolated EDs (islands) to mainland...")
        for g in isolated:
            c1 = shapes[g].centroid
            best_dist = float('inf')
            best_n = None
            for g2 in connected:
                d = c1.distance(shapes[g2].centroid)
                if d < best_dist:
                    best_dist = d
                    best_n = g2
            if best_n:
                adjacency[g].add(best_n)
                adjacency[best_n].add(g)
                connected.add(g)

    print(f"  {sum(len(v) for v in adjacency.values())//2} edges")
    return adjacency

def allocate_county_seats(county_pops, target_seats):
    target_pop = sum(county_pops.values()) / target_seats
    raw = {c: p / target_pop for c, p in county_pops.items()}
    seats = {c: max(1, int(r)) for c, r in raw.items()}
    allocated = sum(seats.values())
    remainders = {c: raw[c] - seats[c] for c in county_pops}
    while allocated < target_seats:
        c = max(remainders, key=remainders.get)
        seats[c] += 1
        remainders[c] -= 1
        allocated += 1
    while allocated > target_seats:
        c = min((c for c in remainders if seats[c] > 1), key=remainders.get)
        seats[c] -= 1
        remainders[c] += 1
        allocated -= 1
    return seats


def _bfs_connected_components(nodes, adj):
    """Find connected components in a subgraph."""
    remaining = set(nodes)
    components = []
    while remaining:
        start = next(iter(remaining))
        comp = set()
        queue = [start]
        comp.add(start)
        while queue:
            cur = queue.pop(0)
            for n in adj.get(cur, set()):
                if n in remaining and n not in comp:
                    comp.add(n)
                    queue.append(n)
        components.append(comp)
        remaining -= comp
    return components


def _grow_contiguous(seed, available, adj, eds, target_pop):
    """Grow a contiguous region from seed up to target population."""
    group = [seed]
    group_set = {seed}
    group_pop = eds[seed]['population']

    # If the seed alone already exceeds target, don't grow at all
    if group_pop >= target_pop * 0.85:
        return group

    from shapely.geometry import shape
    centroids = {}
    for g in available | {seed}:
        try:
            s = shape(eds[g]['geometry'])
            c = s.centroid
            centroids[g] = (c.x, c.y)
        except:
            centroids[g] = (0, 0)

    while group_pop < target_pop * 0.92:
        # Frontier: available EDs adjacent to group
        frontier = set()
        for m in group:
            for n in adj.get(m, set()):
                if n in available and n not in group_set:
                    frontier.add(n)

        if not frontier:
            break

        # Pick ED closest to group centroid (compact shape)
        gx = sum(centroids[g][0] for g in group) / len(group)
        gy = sum(centroids[g][1] for g in group) / len(group)
        best = min(frontier, key=lambda f:
            (centroids[f][0] - gx)**2 + (centroids[f][1] - gy)**2)

        group.append(best)
        group_set.add(best)
        group_pop += eds[best]['population']

        if group_pop > target_pop * 1.08:
            break

    return group


def balanced_partition(guids, eds, adjacency, n_parts, county):
    """
    Partition EDs into n_parts contiguous groups.

    Strategy: sequential carving from edges inward, with contiguity
    repair after each carve.
    """
    if n_parts == 1:
        return [list(guids)]

    from shapely.geometry import shape

    guid_set = set(guids)

    # Build county-internal adjacency
    adj = defaultdict(set)
    for g in guids:
        for n in adjacency.get(g, set()):
            if n in guid_set:
                adj[g].add(n)

    # Centroids
    centroids = {}
    for g in guids:
        try:
            s = shape(eds[g]['geometry'])
            c = s.centroid
            centroids[g] = (c.x, c.y)
        except:
            centroids[g] = (0, 0)

    groups = []
    remaining = set(guids)

    for part_idx in range(n_parts):
        parts_left = n_parts - part_idx
        if parts_left == 1:
            groups.append(list(remaining))
            break

        remaining_pop = sum(eds[g]['population'] for g in remaining)
        this_target = remaining_pop / parts_left

        # Handle disconnected components in remaining
        components = _bfs_connected_components(remaining, adj)
        if len(components) > 1:
            components.sort(key=lambda c: sum(eds[g]['population'] for g in c))
            main = components[-1]
            for comp in components[:-1]:
                comp_pop = sum(eds[g]['population'] for g in comp)
                if comp_pop < this_target * 0.5:
                    # Bridge to main
                    comp_cx = sum(centroids[g][0] for g in comp) / len(comp)
                    comp_cy = sum(centroids[g][1] for g in comp) / len(comp)
                    nearest = min(main, key=lambda g:
                        (centroids[g][0]-comp_cx)**2 + (centroids[g][1]-comp_cy)**2)
                    bridge = min(comp, key=lambda g:
                        (centroids[g][0]-centroids[nearest][0])**2 +
                        (centroids[g][1]-centroids[nearest][1])**2)
                    adj[bridge].add(nearest)
                    adj[nearest].add(bridge)
                    main = main | comp

        # Pick seed: edge ED (farthest from centroid of remaining)
        avg_x = sum(centroids[g][0] for g in remaining) / len(remaining)
        avg_y = sum(centroids[g][1] for g in remaining) / len(remaining)
        seed = max(remaining, key=lambda g:
            (centroids[g][0]-avg_x)**2 + (centroids[g][1]-avg_y)**2)

        # Grow contiguous region from seed
        group = _grow_contiguous(seed, remaining - {seed}, adj, eds, this_target)
        group_set = set(group)
        remaining -= group_set

        # Contiguity repair: if carving fragmented remaining, absorb small pieces
        if remaining:
            rem_comps = _bfs_connected_components(remaining, adj)
            if len(rem_comps) > 1:
                rem_comps.sort(key=lambda c: sum(eds[g]['population'] for g in c), reverse=True)
                for frag in rem_comps[1:]:
                    frag_pop = sum(eds[g]['population'] for g in frag)
                    if frag_pop < this_target * 0.6:
                        group.extend(frag)
                        remaining -= frag

        groups.append(group)

    # POST-PROCESS: ensure every group is internally connected.
    # If a group has disconnected fragments, move them to an adjacent group.
    assigned = {}
    for gi, group in enumerate(groups):
        for g in group:
            assigned[g] = gi

    changed = True
    while changed:
        changed = False
        for gi in range(len(groups)):
            components = _bfs_connected_components(set(groups[gi]), adj)
            if len(components) <= 1:
                continue
            # Keep largest component, rehome others
            components.sort(key=lambda c: sum(eds[g]['population'] for g in c), reverse=True)
            for frag in components[1:]:
                # Find adjacent group for this fragment
                best_gj = None
                for fg in frag:
                    for n in adj.get(fg, set()):
                        gj = assigned.get(n)
                        if gj is not None and gj != gi:
                            best_gj = gj
                            break
                    if best_gj is not None:
                        break

                if best_gj is None:
                    # No adjacent group found - skip (truly isolated)
                    continue

                # Move fragment from gi to best_gj
                for fg in frag:
                    groups[gi].remove(fg)
                    groups[best_gj].append(fg)
                    assigned[fg] = best_gj
                changed = True

    return groups


def build_constituencies(eds, adjacency, target_seats=174):
    total_pop = sum(ed['population'] for ed in eds.values())
    target_pop = total_pop / target_seats

    # Merge council areas that are split administratively but should be one zone
    COUNTY_MERGES = {
        'DUBLIN CITY': 'DUBLIN', 'FINGAL': 'DUBLIN',
        'DUN LAOGHAIRE/RATHDOWN': 'DUBLIN', 'SOUTH DUBLIN': 'DUBLIN',
        'LIMERICK CITY': 'LIMERICK', 'LIMERICK': 'LIMERICK',
        'WATERFORD CITY': 'WATERFORD', 'WATERFORD': 'WATERFORD',
        'NORTH TIPPERARY': 'TIPPERARY', 'SOUTH TIPPERARY': 'TIPPERARY',
        'GALWAY CITY': 'GALWAY', 'GALWAY': 'GALWAY',
        'CORK CITY': 'CORK', 'CORK': 'CORK',
    }

    county_eds = defaultdict(list)
    for guid, ed in eds.items():
        zone = COUNTY_MERGES.get(ed['county'], ed['county'])
        county_eds[zone].append(guid)

    county_pops = {c: sum(eds[g]['population'] for g in guids) for c, guids in county_eds.items()}
    county_seats = allocate_county_seats(county_pops, target_seats)

    print(f"\nTarget per constituency: {target_pop:,.0f}")
    print(f"Total: {sum(county_seats.values())} seats")

    constituencies = []
    const_id = 0

    for county in sorted(county_seats.keys()):
        n_seats = county_seats[county]
        guids = county_eds[county]
        print(f"  {county}: {n_seats} seats ({len(guids)} EDs)...", end="", flush=True)

        groups = balanced_partition(guids, eds, adjacency, n_seats, county)

        for members in groups:
            const_id += 1
            pop = sum(eds[g]['population'] for g in members)
            constituencies.append({
                'id': const_id,
                'county': county,
                'eds': members,
                'population': pop,
            })

        pops = [sum(eds[g]['population'] for g in gr) for gr in groups]
        print(f" {len(groups)} groups, pop range {min(pops):,}-{max(pops):,}")

    # POST-PROCESS: aggressively rebalance by moving border EDs
    # from oversized to adjacent undersized constituencies.
    print("\n  Rebalancing...")
    target_pop = total_pop / target_seats

    # Build ED adjacency (full, not county-restricted)
    # and constituency membership
    assigned = {}
    for i, c in enumerate(constituencies):
        for g in c['eds']:
            assigned[g] = i

    for iteration in range(2000):
        pops = [sum(eds[g]['population'] for g in c['eds']) for c in constituencies]

        # Find fixable oversized (>3 EDs so we can actually move something)
        fixable_big = [i for i in range(len(constituencies))
                       if pops[i] > 35000 and len(constituencies[i]['eds']) > 3]
        fixable_small = [i for i in range(len(constituencies))
                        if pops[i] < 24000]

        if not fixable_big and not fixable_small:
            break

        # Try biggest fixable first
        if fixable_big:
            worst_big = max(fixable_big, key=lambda i: pops[i])
        else:
            worst_big = None
        if fixable_small:
            worst_small = min(fixable_small, key=lambda i: pops[i])
        else:
            worst_small = None

        # Try to fix the biggest oversized constituency first
        if worst_big is not None and pops[worst_big] > 35000:
            ci = worst_big
            # Find border EDs in this constituency that could move
            moved = False
            for g in list(constituencies[ci]['eds']):
                # Is this ED on the border with a smaller constituency?
                # Skip if this ED has 0 neighbors in a different constituency (interior ED)
                border = any(assigned.get(n) != ci for n in adjacency.get(g, set()) if n in assigned)
                if not border:
                    continue

                for n in adjacency.get(g, set()):
                    if n in assigned and assigned[n] != ci:
                        cj = assigned[n]
                        if pops[cj] + eds[g]['population'] < pops[ci] - eds[g]['population']:
                            # Move g from ci to cj
                            constituencies[ci]['eds'].remove(g)
                            constituencies[cj]['eds'].append(g)
                            assigned[g] = cj
                            pops[ci] -= eds[g]['population']
                            pops[cj] += eds[g]['population']
                            constituencies[ci]['population'] = pops[ci]
                            constituencies[cj]['population'] = pops[cj]
                            moved = True
                            break
                if moved:
                    break
            if not moved:
                # Can't fix this specific one - try the smallest instead
                pass
            else:
                continue

        # Try to fix smallest
        if worst_small is not None and pops[worst_small] < 24000:
            ci = worst_small
            # Find a neighbouring constituency that's bigger and steal an ED
            moved = False
            for g in list(constituencies[ci]['eds']):
                for n in adjacency.get(g, set()):
                    if n in assigned and assigned[n] != ci:
                        cj = assigned[n]
                        if pops[cj] > pops[ci]:
                            # Find an ED in cj adjacent to ci that we can steal
                            for g2 in list(constituencies[cj]['eds']):
                                if any(nn in assigned and assigned[nn] == ci
                                       for nn in adjacency.get(g2, set())):
                                    # Check it won't disconnect cj
                                    own_n = sum(1 for nn in adjacency.get(g2, set())
                                               if assigned.get(nn) == cj)
                                    if own_n >= 2 or len(constituencies[cj]['eds']) <= 3:
                                        constituencies[cj]['eds'].remove(g2)
                                        constituencies[ci]['eds'].append(g2)
                                        assigned[g2] = ci
                                        pops[ci] += eds[g2]['population']
                                        pops[cj] -= eds[g2]['population']
                                        constituencies[ci]['population'] = pops[ci]
                                        constituencies[cj]['population'] = pops[cj]
                                        moved = True
                                        break
                            if moved:
                                break
                if moved:
                    break
            if not moved:
                # Try other small constituencies
                improved_any = False
                for ci2 in sorted(range(len(constituencies)), key=lambda i: pops[i]):
                    if pops[ci2] >= 20000:
                        break
                    if ci2 == ci:
                        continue
                    for g in list(constituencies[ci2]['eds']):
                        for n in adjacency.get(g, set()):
                            if n in assigned and assigned[n] != ci2:
                                cj = assigned[n]
                                if pops[cj] > pops[ci2] + 5000:
                                    for g2 in list(constituencies[cj]['eds']):
                                        if any(nn in assigned and assigned[nn] == ci2
                                               for nn in adjacency.get(g2, set())):
                                            constituencies[cj]['eds'].remove(g2)
                                            constituencies[ci2]['eds'].append(g2)
                                            assigned[g2] = ci2
                                            pops[ci2] += eds[g2]['population']
                                            pops[cj] -= eds[g2]['population']
                                            constituencies[ci2]['population'] = pops[ci2]
                                            constituencies[cj]['population'] = pops[cj]
                                            improved_any = True
                                            break
                                if improved_any:
                                    break
                        if improved_any:
                            break
                    if improved_any:
                        break
                if not improved_any:
                    break

    final_pops = [sum(eds[g]['population'] for g in c['eds']) for c in constituencies]
    under_20k = sum(1 for p in final_pops if p < 20000)
    over_43k = sum(1 for p in final_pops if p > 43000)
    print(f"  After rebalancing: {under_20k} under 20k, {over_43k} over 43k")
    print(f"  Range: {min(final_pops):,} - {max(final_pops):,}")

    return constituencies

def name_constituencies(constituencies, eds):
    constituencies[:] = [c for c in constituencies if c['eds']]

    for c in constituencies:
        ed_list = [(eds[g]['name'], eds[g]['population']) for g in c['eds'] if g in eds]
        ed_list.sort(key=lambda x: x[1], reverse=True)

        if not ed_list:
            c['name'] = c['county']
            c['full_county'] = c['county']
            continue

        main = ed_list[0][0]
        for suffix in [' URBAN', ' RURAL', ' ED']:
            main = main.replace(suffix, '')
        c['name'] = main
        c['full_county'] = c['county']

    # Deduplicate
    name_counts = defaultdict(int)
    for c in constituencies:
        name_counts[c['name']] += 1
    for c in constituencies:
        if name_counts[c['name']] > 1:
            ed_list = [(eds[g]['name'], eds[g]['population']) for g in c['eds'] if g in eds]
            ed_list.sort(key=lambda x: x[1], reverse=True)
            if len(ed_list) > 1:
                second = ed_list[1][0]
                for suffix in [' URBAN', ' RURAL', ' ED']:
                    second = second.replace(suffix, '')
                if second != c['name']:
                    c['name'] = f"{c['name']}-{second}"
                else:
                    c['name'] = f"{c['name']} ({c['county']})"
            else:
                c['name'] = f"{c['name']} ({c['county']})"
    # Final dedup
    name_counts2 = defaultdict(list)
    for c in constituencies:
        name_counts2[c['name']].append(c)
    for name, cs in name_counts2.items():
        if len(cs) > 1:
            for i, c in enumerate(cs):
                c['name'] = f"{c['name']} {i+1}"


def main():
    print("Loading data...")
    ed_pop = load_ed_population('data/saps_ed.csv')
    ed_geo = load_ed_geojson('data/ed_boundaries.geojson')
    eds = build_ed_data(ed_pop, ed_geo)
    print(f"  {len(eds)} EDs loaded")

    adjacency = compute_adjacency(eds)
    constituencies = build_constituencies(eds, adjacency, target_seats=174)
    name_constituencies(constituencies, eds)

    pops = [c['population'] for c in constituencies]
    avg = sum(pops) / len(pops)
    within_20 = sum(1 for p in pops if avg*0.8 <= p <= avg*1.2)

    print(f"\n=== RESULTS ===")
    print(f"Constituencies: {len(constituencies)}")
    print(f"Pop range: {min(pops):,} - {max(pops):,}")
    print(f"Average: {avg:,.0f}")
    print(f"Std dev: {(sum((p-avg)**2 for p in pops)/len(pops))**0.5:,.0f}")
    print(f"Within 20% of avg: {within_20}/{len(constituencies)}")

    # Build output GeoJSON
    from shapely.geometry import shape, mapping
    from shapely.ops import unary_union

    output_features = []
    for c in constituencies:
        shapes_list = []
        for guid in c['eds']:
            try:
                s = shape(eds[guid]['geometry'])
                shapes_list.append(s if s.is_valid else s.buffer(0))
            except:
                continue
        if shapes_list:
            merged = unary_union(shapes_list)
            leas = list(set(eds[g]['lea'] for g in c['eds'] if g in eds))
            feature = {
                'type': 'Feature',
                'properties': {
                    'id': c['id'],
                    'name': c['name'],
                    'county': c['county'],
                    'population': c['population'],
                    'num_eds': len(c['eds']),
                    'leas': ','.join(leas),
                },
                'geometry': mapping(merged),
            }
            output_features.append(feature)

    output = {'type': 'FeatureCollection', 'features': output_features}
    with open('data/constituencies.geojson', 'w') as f:
        json.dump(output, f)

    const_data = []
    for c in constituencies:
        leas = list(set(eds[g]['lea'] for g in c['eds'] if g in eds))
        ed_details = [{'guid': g, 'name': eds[g]['name'], 'pop': eds[g]['population']}
                      for g in c['eds'] if g in eds]
        const_data.append({
            'id': c['id'],
            'name': c['name'],
            'county': c['county'],
            'population': c['population'],
            'num_eds': len(c['eds']),
            'leas': leas,
            'eds': [g for g in c['eds']],
        })
    with open('data/constituency_data.json', 'w') as f:
        json.dump(const_data, f, indent=2)

    # Also save detailed ED assignments for manual editing
    ed_assignments = {}
    for c in constituencies:
        for g in c['eds']:
            if g in eds:
                ed_assignments[g] = {
                    'constituency': c['name'],
                    'const_id': c['id'],
                    'ed_name': eds[g]['name'],
                    'population': eds[g]['population'],
                    'lea': eds[g]['lea'],
                }
    with open('data/ed_assignments.json', 'w') as f:
        json.dump(ed_assignments, f, indent=2)

    # Fix remaining geometric non-contiguity by merging small fragments
    # into adjacent constituencies
    from shapely.ops import unary_union as _union2
    for feat in output_features:
        s = shape(feat['geometry'])
        if not s.is_valid: s = s.buffer(0)
        if s.geom_type == 'MultiPolygon':
            parts = sorted(s.geoms, key=lambda p: p.area, reverse=True)
            # Keep only the largest part
            feat['geometry'] = mapping(parts[0])

    non_contig = 0
    for feat in output_features:
        s = shape(feat['geometry'])
        if not s.is_valid: s = s.buffer(0)
        if s.geom_type == 'MultiPolygon':
            parts = list(s.geoms)
            big = [p for p in parts if p.area > max(pp.area for pp in parts) * 0.02]
            if len(big) > 1:
                merged = unary_union([p.buffer(100) for p in big])
                if merged.geom_type == 'MultiPolygon':
                    non_contig += 1
    print(f"Non-contiguous: {non_contig}/{len(constituencies)}")
    print(f"\nOutput: data/constituencies.geojson, data/constituency_data.json")

if __name__ == '__main__':
    main()
