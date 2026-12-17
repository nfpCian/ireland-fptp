#!/usr/bin/env python3
"""Scrape 2024 local election first preference data from irelandelection.com"""

import json
import re
import time
import urllib.request

# All 166 LEAs: (constitid, council, lea_name)
LEAS = [
    (109, "Carlow", "Carlow"), (494, "Carlow", "Muinebeag"), (248, "Carlow", "Tullow"),
    (495, "Cavan", "Bailieborough-Cootehill"), (112, "Cavan", "Ballyjamesduff"), (496, "Cavan", "Cavan-Belturbet"),
    (114, "Clare", "Ennis"), (256, "Clare", "Ennistymon"), (115, "Clare", "Killaloe"), (257, "Clare", "Kilrush"), (116, "Clare", "Shannon"),
    (119, "Cork City", "Cork City North East"), (120, "Cork City", "Cork City North West"), (121, "Cork City", "Cork City South Central"), (122, "Cork City", "Cork City South East"), (123, "Cork City", "Cork City South West"),
    (497, "Cork County", "Bandon-Kinsale"), (498, "Cork County", "Bantry-West Cork"), (279, "Cork County", "Carrigaline"), (127, "Cork County", "Cobh"), (129, "Cork County", "Fermoy"), (269, "Cork County", "Kanturk"), (277, "Cork County", "Macroom"), (268, "Cork County", "Mallow"), (270, "Cork County", "Midleton"), (499, "Cork County", "Skibbereen-West Cork"),
    (282, "Donegal", "Buncrana"), (500, "Donegal", "Carndonagh"), (132, "Donegal", "Donegal"), (133, "Donegal", "Glenties"), (135, "Donegal", "Letterkenny"), (501, "Donegal", "Lifford-Stranorlar"), (281, "Donegal", "Milford"),
    (329, "Dublin City", "Artane-Whitehall"), (137, "Dublin City", "Ballyfermot-Drimnagh"), (330, "Dublin City", "Ballymun-Finglas"), (326, "Dublin City", "Cabra-Glasnevin"), (141, "Dublin City", "Clontarf"), (316, "Dublin City", "Donaghmede"), (502, "Dublin City", "Kimmage-Rathmines"), (143, "Dublin City", "North Inner City"), (323, "Dublin City", "Pembroke"), (503, "Dublin City", "South East Inner City"), (504, "Dublin City", "South West Inner City"),
    (146, "DLR", "Blackrock"), (148, "DLR", "Dun Laoghaire"), (147, "DLR", "Dundrum"), (505, "DLR", "Glencullen-Sandyford"), (506, "DLR", "Killiney-Shankill"), (151, "DLR", "Stillorgan"),
    (152, "Fingal", "Balbriggan"), (507, "Fingal", "Blanchardstown-Mulhuddart"), (153, "Fingal", "Castleknock"), (508, "Fingal", "Howth-Malahide"), (509, "Fingal", "Ongar"), (510, "Fingal", "Rush-Lusk"), (156, "Fingal", "Swords"),
    (157, "Galway City", "Galway City Central"), (158, "Galway City", "Galway City East"), (159, "Galway City", "Galway City West"),
    (511, "Galway County", "Athenry-Oranmore"), (161, "Galway County", "Ballinasloe"), (512, "Galway County", "Conamara North"), (513, "Galway County", "Conamara South"), (514, "Galway County", "Gort-Kinvara"), (163, "Galway County", "Loughrea"), (164, "Galway County", "Tuam"),
    (516, "Kerry", "Castleisland"), (515, "Kerry", "Corca Dhuibhne"), (517, "Kerry", "Kenmare"), (166, "Kerry", "Killarney"), (167, "Kerry", "Listowel"), (168, "Kerry", "Tralee"),
    (169, "Kildare", "Athy"), (367, "Kildare", "Celbridge"), (364, "Kildare", "Clane"), (365, "Kildare", "Kildare"), (368, "Kildare", "Leixlip"), (172, "Kildare", "Maynooth"), (173, "Kildare", "Naas"), (366, "Kildare", "Newbridge"),
    (518, "Kilkenny", "Callan-Thomastown"), (174, "Kilkenny", "Castlecomer"), (371, "Kilkenny", "Kilkenny"), (177, "Kilkenny", "Piltown"),
    (519, "Laois", "Borris-in-Ossory-Mountmellick"), (520, "Laois", "Graiguecullen-Portarlington"), (180, "Laois", "Portlaoise"),
    (181, "Leitrim", "Ballinamore"), (521, "Leitrim", "Carrick-on-Shannon"), (183, "Leitrim", "Manorhamilton"),
    (522, "Limerick", "Adare-Rathkeale"), (523, "Limerick", "Cappamore-Kilmallock"), (186, "Limerick", "Limerick City East"), (187, "Limerick", "Limerick City North"), (188, "Limerick", "Limerick City West"), (189, "Limerick", "Newcastle West"),
    (190, "Longford", "Ballymahon"), (191, "Longford", "Granard"), (192, "Longford", "Longford"),
    (193, "Louth", "Ardee"), (405, "Louth", "Drogheda Rural"), (406, "Louth", "Drogheda Urban"), (196, "Louth", "Dundalk South"), (524, "Louth", "Dundalk-Carlingford"),
    (197, "Mayo", "Ballina"), (413, "Mayo", "Belmullet"), (198, "Mayo", "Castlebar"), (199, "Mayo", "Claremorris"), (409, "Mayo", "Swinford"), (411, "Mayo", "Westport"),
    (201, "Meath", "Ashbourne"), (202, "Meath", "Kells"), (525, "Meath", "Laytown-Bettystown"), (204, "Meath", "Navan"), (205, "Meath", "Ratoath"), (206, "Meath", "Trim"),
    (526, "Monaghan", "Ballybay-Clones"), (527, "Monaghan", "Carrickmacross-Castleblayney"), (209, "Monaghan", "Monaghan"),
    (210, "Offaly", "Birr"), (211, "Offaly", "Edenderry"), (212, "Offaly", "Tullamore"),
    (213, "Roscommon", "Athlone"), (214, "Roscommon", "Boyle"), (215, "Roscommon", "Roscommon"),
    (528, "Sligo", "Ballymote-Tubbercurry"), (529, "Sligo", "Sligo-Drumcliff"), (530, "Sligo", "Sligo-Strandhill"),
    (218, "South Dublin", "Clondalkin"), (531, "South Dublin", "Firhouse-Bohernabreena"), (219, "South Dublin", "Lucan"), (532, "South Dublin", "Palmerstown-Fonthill"), (533, "South Dublin", "Rathfarnham-Templeogue"), (221, "South Dublin", "Tallaght Central"), (222, "South Dublin", "Tallaght South"),
    (534, "Tipperary", "Cahir"), (224, "Tipperary", "Carrick-on-Suir"), (535, "Tipperary", "Cashel-Tipperary"), (226, "Tipperary", "Clonmel"), (227, "Tipperary", "Nenagh"), (536, "Tipperary", "Newport"), (537, "Tipperary", "Roscrea-Templemore"), (538, "Tipperary", "Thurles"),
    (539, "Waterford", "Dungarvan"), (540, "Waterford", "Lismore"), (541, "Waterford", "Portlaw-Kilmacthomas"), (542, "Waterford", "Tramore-Waterford City West"), (232, "Waterford", "Waterford City East"), (233, "Waterford", "Waterford City South"),
    (234, "Westmeath", "Athlone"), (543, "Westmeath", "Kinnegad"), (544, "Westmeath", "Moate"), (467, "Westmeath", "Mullingar"),
    (237, "Wexford", "Enniscorthy"), (238, "Wexford", "Gorey"), (545, "Wexford", "Kilmuckridge"), (239, "Wexford", "New Ross"), (546, "Wexford", "Rosslare"), (240, "Wexford", "Wexford"),
    (241, "Wicklow", "Arklow"), (242, "Wicklow", "Baltinglass"), (547, "Wicklow", "Bray East"), (548, "Wicklow", "Bray West"), (244, "Wicklow", "Greystones"), (245, "Wicklow", "Wicklow"),
]

PARTY_MAP = {
    "fianna fáil": "FF", "fianna fail": "FF",
    "fine gael": "FG",
    "sinn féin": "SF", "sinn fein": "SF",
    "green party": "GP", "green": "GP",
    "labour": "LAB", "labor": "LAB",
    "social democrats": "SD",
    "people before profit": "PBP", "solidarity": "PBP",
    "aontú": "AONTU", "aontu": "AONTU",
    "independent ireland": "II",
    "workers' party": "WP", "workers party": "WP",
    "independents 4 change": "I4C",
    "independent left": "INDL",
    "national party": "NP",
    "irish freedom party": "IFP",
    "the irish people": "TIP",
    "ireland first": "IF",
    "right to change": "RTC",
    "rabharta": "RAB",
    "100% redress": "100R",
}

def normalize_party(text):
    t = text.strip().lower()
    for key, val in PARTY_MAP.items():
        if key in t:
            return val
    if "non-party" in t or "independent" in t or t == "non party":
        return "IND"
    return "OTH"

def fetch_lea(constitid):
    """Fetch and parse first preference results for a LEA."""
    url = f"https://irelandelection.com/election.php?elecid=244&electype=5&constitid={constitid}"
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)',
            'Accept': 'text/html,application/xhtml+xml',
        })
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode('utf-8', errors='replace')
    except Exception as e:
        return None

    party_votes = {}

    # Parse TD data-value attributes: [sort_key, party_name, votes]
    rows = re.findall(r'<TR[^>]*>(.*?)</TR>', html, re.DOTALL | re.IGNORECASE)
    for row in rows:
        tds = re.findall(r'<TD[^>]*data-value="([^"]*)"[^>]*>', row, re.IGNORECASE)
        if len(tds) >= 3:
            party_raw = tds[1]
            try:
                votes = int(tds[2])
            except ValueError:
                continue
            party = normalize_party(party_raw)
            party_votes[party] = party_votes.get(party, 0) + votes

    # Extract electorate and valid poll
    electorate = None
    valid_poll = None
    m = re.search(r'Electorate:\s*([\d,]+)', html)
    if m:
        electorate = int(m.group(1).replace(',', ''))
    m = re.search(r'Valid:\s*([\d,]+)', html)
    if m:
        valid_poll = int(m.group(1).replace(',', ''))

    return {
        'votes': party_votes,
        'electorate': electorate,
        'valid_poll': valid_poll,
    }


def main():
    results = {}
    total = len(LEAS)

    for i, (cid, council, name) in enumerate(LEAS):
        print(f"  [{i+1}/{total}] {council} - {name}...", end="", flush=True)
        data = fetch_lea(cid)
        if data and data['votes']:
            results[name] = {
                'council': council,
                'constitid': cid,
                **data,
            }
            tv = sum(data['votes'].values())
            winner = max(data['votes'], key=data['votes'].get) if data['votes'] else '?'
            print(f" {tv} votes, winner: {winner}")
        else:
            print(f" NO DATA")
        time.sleep(0.2)

    with open('data/local_2024_results.json', 'w') as f:
        json.dump(results, f, indent=2)

    print(f"\nScraped {len(results)}/{total} LEAs")
    # Summary
    all_votes = {}
    for r in results.values():
        for p, v in r['votes'].items():
            all_votes[p] = all_votes.get(p, 0) + v
    total_v = sum(all_votes.values())
    print("\nNational local election vote shares:")
    for p in sorted(all_votes, key=all_votes.get, reverse=True):
        print(f"  {p}: {all_votes[p]:,} ({all_votes[p]/total_v*100:.1f}%)")


if __name__ == '__main__':
    print("Scraping 2024 local election results from irelandelection.com...")
    main()
