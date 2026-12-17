#!/usr/bin/env python3
"""Scrape 2024 local election first preference data from electionsireland.org"""

import json
import re
import time
import urllib.request
from collections import defaultdict
from html.parser import HTMLParser

# All LEA IDs from electionsireland.org
LEAS = {
    "Carlow": {"Carlow": 728, "Muinebheag": 185, "Tullow": 221},
    "Cavan": {"Bailieborough Cootehill": 5015, "Ballyjamesduff": 290, "Cavan Belturbet": 5016},
    "Clare": {"Ennis": 347, "Ennistimon": 349, "Killaloe": 366, "Kilrush": 432, "Shannon": 408},
    "Cork City": {"Cork City North East": 453, "Cork City North West": 454, "Cork City South Central": 455, "Cork City South East": 456, "Cork City South West": 457},
    "Cork County": {"Bandon Kinsale": 5019, "Bantry West Cork": 5074, "Carrigaline": 312, "Cobh": 5021, "Fermoy": 351, "Kanturk": 362, "Macroom": 384, "Mallow": 386, "Midleton": 388, "Skibbereen West Cork": 5075},
    "Donegal": {"Buncrana": 488, "Carndonagh": 5076, "Donegal": 462, "Glenties": 357, "Letterkenny": 372, "Lifford Stranorlar": 5077, "Milford": 389},
    "Dublin City": {"Artane Whitehall": 1975, "Ballyfermot Drimnagh": 1976, "Ballymun Finglas": 1977, "Cabra Glasnevin": 29, "Clontarf": 47, "Donaghmede": 67, "Inner City North": 191, "Inner City South East": 207, "Inner City South West": 208, "Kimmage Rathmines": 5078, "Pembroke": 193},
    "Dun Laoghaire Rathdown": {"Blackrock": 26, "Dun Laoghaire": 461, "Dundrum": 115, "Glencullen Sandyford": 1974, "Killiney Shankill": 5031, "Stillorgan": 209},
    "Fingal": {"Balbriggan": 13, "Blanchardstown Mulhuddart": 5079, "Castleknock": 35, "Howth Malahide": 1979, "Ongar": 5080, "Rush Lusk": 5081, "Swords": 210},
    "Galway City": {"Galway City Central": 1981, "Galway City East": 1982, "Galway City West": 1983},
    "Galway County": {"Athenry Oranmore": 5032, "Ballinasloe": 286, "Conamara North": 5082, "Conamara South": 5083, "Gort Kinvara": 5084, "Loughrea": 380, "Tuam": 426},
    "Kerry": {"Castleisland": 5086, "Corca Dhuibhne": 5085, "Kenmare": 5087, "Killarney": 367, "Listowel": 378, "Tralee": 424},
    "Kildare": {"Athy": 12, "Celbridge": 40, "Clane": 41, "Kildare": 467, "Leixlip": 371, "Maynooth": 5036, "Naas": 188, "Newbridge": 5088},
    "Kilkenny": {"Callan Thomastown": 5089, "Castlecomer": 5037, "Kilkenny": 458, "Piltown": 402},
    "Laois": {"Borris-in-Ossory Mountmellick": 5040, "Graiguecullen Portarlington": 5041, "Portlaoise": 403},
    "Leitrim": {"Ballinamore": 285, "Carrick-on-Shannon": 311, "Manorhamilton": 387},
    "Limerick": {"Adare-Rathkeale": 5042, "Cappamore Kilmallock": 5043, "Limerick City East": 5062, "Limerick City North": 5063, "Limerick City West": 5064, "Newcastle West": 398},
    "Longford": {"Ballymahon": 291, "Granard": 358, "Longford": 463},
    "Louth": {"Ardee": 277, "Drogheda Urban": 5090, "Drogheda Rural": 5091, "Dundalk Carlingford": 342, "Dundalk South": 341},
    "Mayo": {"Ballina": 284, "Belmullet": 297, "Castlebar": 313, "Claremorris": 321, "Swinford": 417, "Westport": 430},
    "Meath": {"Ashbourne": 5059, "Kells": 134, "Laytown Bettystown": 5046, "Navan": 190, "Ratoath": 5047, "Trim": 220},
    "Monaghan": {"Ballybay Clones": 5048, "Carrickmacross Castleblayney": 5049, "Monaghan": 459},
    "Offaly": {"Birr": 299, "Edenderry": 345, "Tullamore": 427},
    "Roscommon": {"Athlone": 279, "Boyle": 303, "Roscommon": 460},
    "Sligo": {"Ballymote Tobercurry": 5050, "Sligo-Drumcliff": 411, "Sligo-Strandhill": 412},
    "South Dublin": {"Clondalkin": 46, "Firhouse Bohernabreena": 5092, "Lucan": 168, "Palmerstown Fonthill": 5093, "Rathfarnham Templeogue": 5094, "Tallaght Central": 211, "Tallaght South": 212},
    "Tipperary": {"Cahir": 5096, "Carrick-on-Suir": 5051, "Cashel Tipperary": 5052, "Clonmel": 5065, "Nenagh": 5066, "Newport": 5097, "Roscrea Templemore": 5095, "Thurles": 5098},
    "Waterford": {"Dungarvan": 440, "Lismore": 377, "Portlaw Kilmacthomas": 5099, "Tramore Waterford City West": 5056, "Waterford City East": 5060, "Waterford City South": 5061},
    "Westmeath": {"Athlone": 450, "Kinnegad": 5100, "Moate": 5101, "Mullingar": 5102},
    "Wexford": {"Enniscorthy": 348, "Gorey": 446, "Kilmuckridge": 5103, "New Ross": 447, "Rosslare": 5104, "Wexford": 465},
    "Wicklow": {"Arklow": 448, "Baltinglass": 449, "Bray East": 5105, "Bray West": 5106, "Greystones": 359, "Wicklow": 466},
}

# Party name normalization
PARTY_MAP = {
    "fianna fáil": "FF", "fianna fail": "FF", "ff": "FF",
    "fine gael": "FG", "fg": "FG",
    "sinn féin": "SF", "sinn fein": "SF", "sf": "SF",
    "green party": "GP", "green": "GP", "grn": "GP", "comhaontas glas": "GP",
    "labour": "LAB", "labour party": "LAB", "lab": "LAB",
    "social democrats": "SD", "sd": "SD", "soc dem": "SD",
    "people before profit": "PBP", "pbp": "PBP", "solidarity": "PBP",
    "pbp-solidarity": "PBP", "people before profit-solidarity": "PBP",
    "aontú": "AONTU", "aontu": "AONTU",
    "independent ireland": "II",
    "workers party": "WP", "workers' party": "WP",
    "independents 4 change": "I4C",
    "independent left": "INDL",
    "100% redress": "100R",
    "right to change": "RTC",
    "national party": "NP",
    "irish freedom party": "IFP",
    "ireland first": "IF",
    "rabharta": "RAB",
}

def normalize_party(party_text):
    pt = party_text.strip().lower()
    for key, val in PARTY_MAP.items():
        if key in pt:
            return val
    if "non-party" in pt or "non party" in pt or "independent" in pt:
        return "IND"
    return "OTH"


class ElectionPageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_table = False
        self.in_row = False
        self.in_cell = False
        self.current_row = []
        self.current_cell = ""
        self.rows = []
        self.in_link = False
        self.link_text = ""
        self.cell_count = 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.in_table = True
        elif tag == "tr" and self.in_table:
            self.in_row = True
            self.current_row = []
            self.cell_count = 0
        elif tag in ("td", "th") and self.in_row:
            self.in_cell = True
            self.current_cell = ""
            self.cell_count += 1
        elif tag == "a" and self.in_cell:
            self.in_link = True

    def handle_endtag(self, tag):
        if tag == "table":
            self.in_table = False
        elif tag == "tr" and self.in_row:
            self.in_row = False
            if self.current_row:
                self.rows.append(self.current_row)
        elif tag in ("td", "th") and self.in_cell:
            self.in_cell = False
            self.current_row.append(self.current_cell.strip())
        elif tag == "a" and self.in_link:
            self.in_link = False

    def handle_data(self, data):
        if self.in_cell:
            self.current_cell += data


def fetch_lea_results(cons_id):
    """Fetch first preference results for a single LEA."""
    url = f"https://electionsireland.org/result.cfm?election=2024L&cons={cons_id}"
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode('utf-8', errors='replace')
    except Exception as e:
        return None

    parser = ElectionPageParser()
    parser.feed(html)

    # Find the first count table - look for rows with candidate names and vote counts
    results = {}
    for row in parser.rows:
        if len(row) >= 3:
            # Try to find: Name, Party, Votes pattern
            # The electionsireland format typically has: Name | Party | First Count votes
            name = row[0]
            # Look for a number in the row (votes)
            for cell in row[1:]:
                cell_clean = cell.replace(',', '').strip()
                try:
                    votes = int(cell_clean)
                    if votes > 0:
                        # Find party in the row
                        party = "IND"
                        for c in row:
                            c_lower = c.lower().strip()
                            if c_lower in ['(ff)', '(fg)', '(sf)', '(gp)', '(grn)', '(lab)',
                                           '(sd)', '(pbp)', '(aontú)', '(ii)', '(wp)']:
                                party = normalize_party(c_lower.strip('()'))
                                break
                            for pname in PARTY_MAP:
                                if pname in c_lower:
                                    party = PARTY_MAP[pname]
                                    break
                        if party not in results:
                            results[party] = 0
                        results[party] += votes
                        break
                except ValueError:
                    continue

    return results


def scrape_all():
    """Scrape all LEAs and save results."""
    all_results = {}
    total = sum(len(leas) for leas in LEAS.values())
    done = 0

    for county, leas in LEAS.items():
        for lea_name, cons_id in leas.items():
            done += 1
            print(f"  [{done}/{total}] {county} - {lea_name}...", end="", flush=True)
            results = fetch_lea_results(cons_id)
            if results:
                all_results[lea_name] = {
                    "county": county,
                    "cons_id": cons_id,
                    "votes": results,
                }
                total_votes = sum(results.values())
                winner = max(results, key=results.get) if results else "?"
                print(f" {total_votes} votes, winner: {winner}")
            else:
                print(" FAILED")
            time.sleep(0.3)  # Be polite

    with open('data/local_2024_results.json', 'w') as f:
        json.dump(all_results, f, indent=2)

    print(f"\nScraped {len(all_results)}/{total} LEAs")
    return all_results


if __name__ == '__main__':
    print("Scraping 2024 local election results...")
    scrape_all()
