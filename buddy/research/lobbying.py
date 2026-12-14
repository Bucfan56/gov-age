#!/usr/bin/env python3
"""Who a candidate lobbied for, from the federal lobbying registry (lda.gov, the Senate and House filings since 1999).

    py buddy/research/lobbying.py pull     asks lda.gov for every filing that names the people below, writes ballot/inputs/<ST>/lobbying.json
    py buddy/research/lobbying.py apply    puts that on the cards already built (fl/ and states/), for when the raw build inputs aren't on this PC

Shown only: it never moves a score (the owner's call, forms note_9463 and note_9478).
A name match alone is never proof. Each registry id below was tied to the candidate by hand: the filings name the same past
government job, or the same clients follow the person from one firm to the next.
A client who appears only on "no activity" filings is left out. Money isn't shown: it's the firm's fee, not the person's.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API = "https://lda.gov/api/v1/filings/"
PEOPLE = {  # (state, person file, bundle): (name in the registry, registry ids, name on the card)
    ("FL", "james-pericola", "fl/cd-11.json"): ("JAMES PERICOLA", {8703, 40196, 49340}, "James Pericola"),
    ("NC", "michael-whatley", "states/NC/state.json"): ("MICHAEL WHATLEY", {24215, 42341, 46302, 47854}, "Michael Whatley"),
    ("NC", "david-rouzer", "states/NC/cd-7.json"): ("DAVID ROUZER", {27546, 45340}, "David Rouzer"),
    ("CA", "doris-matsui", "states/CA/cd-7.json"): ("DORIS MATSUI", {16872}, "Doris Matsui"),
}
# Names as people know them. Anything not listed is just put in title case.
NAMES = {
    "HOLCIM (US) INC.": "Holcim (US), cement", "DR. ING. H.C.F. PORSCHE AG": "Porsche", "CAPITOL COUNSEL ON BEHALF OF RITE AID CORPORATION": "Rite Aid",
    "RITE AID CORPORATION": "Rite Aid", "BLUECROSS BLUESHIELD OF TENNESSEE": "BlueCross BlueShield of Tennessee", "VOLUSIA COUNTY, FL": "Volusia County, Florida",
    "REPUBLIC PARKING SYSTEMS": "Republic Parking", "PODESTAMATTOON": "PodestaMattoon", "1HEALTH": "1Health", "CITY OF SANTA MONICA CALIFORNIA": "City of Santa Monica, California",
    "INDEPENDENT PILOTS ASSOCIATION": "Independent Pilots Association", "KENYON INTL EMERGENCY SERVICES": "Kenyon International Emergency Services",
    "PETROLEOS DE VENEZUELA SA": "Petróleos de Venezuela", "NATL ASSN OF CONVENIENCE STORES": "National Association of Convenience Stores", "ADVAMED": "AdvaMed",
    "MCI": "MCI", "PBM": "PBM", "GC SERVICES": "GC Services", "CARFAX": "Carfax", "JOHNSON & SON S C": "SC Johnson", "NATL FINANCIAL CORP": "National Financial Corp.",
    "EXXON MOBIL CORPORATION": "ExxonMobil", "GENERAL ELECTRIC COMPANY": "General Electric", "SOS GLOBAL EXPRESS": "SOS Global Express", "ENSCO INC": "ENSCO",
    'BWX TECHNOLOGIES (FORMERLY "THE BABCOCK AND WILCOX COMPANY"': "BWX Technologies (Babcock & Wilcox)", "PPL CORP": "PPL", "DTE ENERGY": "DTE Energy", "ICVN": "ICVN",
    "FREEPORT MCMORAN COOPER & GOLD": "Freeport-McMoRan", "OCONNOR & HANNAN": "O'Connor & Hannan", "JC WATTS COMPANIES (ON BEHALF OF SYNTROLEUM)": "Syntroleum (through JC Watts Companies)",
    "LOCKHEED MARTIN CORPORATION": "Lockheed Martin", "GENERAL MOTORS CORPORATION": "General Motors", "ATLANTIC RICHFIELD CO": "Atlantic Richfield (ARCO)", "SAKHR SOFTWARE USA INC": "Sakhr Software USA",
    "ALM BLUE FLAME LLC": "ALM Blue Flame", "SKYLINK SYSTEMS INC": "Skylink Systems", "INTL ORPHAN RESOURCE CENTER": "International Orphan Resource Center", "AMERICAN ELECTRIC POWER CO": "American Electric Power",
    "JAPAN TOBACCO INTERNATIONAL USA INC": "Japan Tobacco International USA", "JAPAN TOBACCO INTERNATIONAL USA, INC.": "Japan Tobacco International USA",
    "KING MAKER MARKETING INC": "King Maker Marketing", "KING MAKER MARKETING, INC.": "King Maker Marketing", "UNIVERSAL LEAF TOBACCO COMPANY INC": "Universal Leaf Tobacco",
    "SHERMAN'S 1400 BROADWAY NYC LTD": "Sherman's 1400 Broadway (Nat Sherman)", "SHERMAN'S 1400 BROADWAY NYC LTD.": "Sherman's 1400 Broadway (Nat Sherman)", "MT OLIVE PICKLE COMPANY": "Mt. Olive Pickle Company",
    "SOCIETY OF INDEPENDENT GASOLINE MARKETERS OF AMER": "Society of Independent Gasoline Marketers of America", "NATL ASSN OF INSURANCE & FINANCIAL ADVISORS": "National Association of Insurance & Financial Advisors",
    "RANCHERS CATTLEMEN ACTION LEGAL FUND UNITED STOCKGROWERS OF AMERICA": "R-CALF United Stockgrowers of America", "PLASMA PRODUCTS THERAPEUTIC ASSN": "Plasma Protein Therapeutics Association",
    "INDEPENDENT INSURANCE AGENTS OF AMERICA": "Independent Insurance Agents of America", "RES NORTH AMERICA": "RES North America", "FUR COMMISSION USA": "Fur Commission USA", "TOOLEX USA INC": "Toolex USA",
    "O'NEILL & ASSOC": "O'Neill & Associates", "EXPLORATION CO": "The Exploration Company", "BROIN COS": "Broin Companies", "PACIFICORP": "PacifiCorp", "AMERICAN IRON & STEEL INST": "American Iron & Steel Institute",
    "MCWANE CORP": "McWane", "OUTDOOR POWER EQUIPMENT INST": "Outdoor Power Equipment Institute", "AUSTRALIAN DAIRY CORP": "Australian Dairy Corporation",
    "VITOL SA": "Vitol", "NAACO INDUSTRIES": "NACCO Industries", "COMM TO PRESERVE AMERICAN COLOR TELEVISION": "Committee to Preserve American Color Television", "CCPI/ VALLEY FOODS INC": "CCPI / Valley Foods",
}
FIRMS = {"HALL & ASSOCIATES, LLC": "Hall & Associates", "SEWARD SQUARE GROUP": "Seward Square Group", "HOLCIM (US) INC.": "Holcim (US)", "HBW RESOURCES": "HBW Resources", "NOSSAMAN LLP": "Nossaman",
         "PATRIOT GROUP": "Patriot Group", "CONSUMER ENERGY ALLIANCE": "Consumer Energy Alliance", "THE ROUZER COMPANY": "The Rouzer Company", "JENKINS HILL CONSULTING, LLC": "Jenkins Hill Consulting",
         "COLLIER SHANNON SCOTT, PLLC": "Collier Shannon Scott"}
# Foreign clients and foreign-owned ones: from the filing's foreign-entity box, the client's country, or the client being a foreign state's own company.
FOREIGN = {"Holcim (US), cement": "owned by Holcim of Switzerland", "Porsche": "German carmaker", "Petróleos de Venezuela": "Venezuela's state oil company", "Pernod Ricard": "French company",
           "Japan Tobacco International USA": "owned by Japan Tobacco", "King Maker Marketing": "owned by ITC of India"}
SMALL = {"of", "and", "the", "for", "on", "in", "to"}


def title(raw):
    if raw.startswith("RANCHERS CATTLEMEN"):
        return "R-CALF United Stockgrowers of America"
    if raw in NAMES:
        return NAMES[raw]
    t = re.sub(r",? (INC|LLC|CORP|CORPORATION|CO|COMPANY|LTD)\.?$", "", raw.replace("NATL ", "NATIONAL ").replace("INTL ", "INTERNATIONAL ").replace(" ASSN", " ASSOCIATION").replace(" FED", " FEDERATION") if not raw.endswith("FEDERAL") else raw)
    words = [w if re.fullmatch(r"(US|USA|LLC|\d\w*)", w) else w.lower() if w.lower() in SMALL else "-".join(x.capitalize() for x in w.split("-")) for w in t.split()]
    return " ".join(words)[0].upper() + " ".join(words)[1:]


def get(url):
    for wait in (5, 20, 30, 40, 60, 60):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
            return json.load(urllib.request.urlopen(req, timeout=60))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503):
                raise
            time.sleep(wait)
    raise SystemExit(f"lda.gov never answered: {url}")


def pull():
    out = {}
    for (st, person, _), (name, ids, _) in PEOPLE.items():
        url, rows = API + "?" + urllib.parse.urlencode({"lobbyist_name": name, "page_size": 25}), []
        while url:
            d = get(url)
            for f in d["results"]:
                acts = [a for a in f["lobbying_activities"] if any(x["lobbyist"] and x["lobbyist"]["id"] in ids for x in a["lobbyists"])]
                if acts and "No Activity" not in f["filing_type_display"]:
                    rows.append((f, acts))
            url = d["next"]
            time.sleep(4)
        by = {}
        for f, acts in rows:
            c = by.setdefault(title(f["client"]["name"].strip()), {"years": set(), "issues": {}, "firms": set(), "filings": []})
            c["years"].add(f["filing_year"])
            c["firms"].add(FIRMS[f["registrant"]["name"]])
            c["filings"].append((f["filing_year"], f["filing_type"].startswith("R"), f["filing_document_url"]))
            for a in acts:
                k = re.sub(r"\s*\(.*\)", "", a["general_issue_code_display"])
                c["issues"][k] = c["issues"].get(k, 0) + 1
        clients = []
        for n, c in by.items():
            url = sorted(c["filings"], key=lambda x: (x[1], -x[0]))[0][2]      # the newest activity report, else the registration
            row = {"n": n, "y": [min(c["years"]), max(c["years"])], "i": [k for k, _ in sorted(c["issues"].items(), key=lambda x: -x[1])][:3], "f": len(c["filings"]), "u": url}
            if n in FOREIGN:
                row["x"] = FOREIGN[n]
            clients.append(row)
        clients.sort(key=lambda c: (-c["f"], -c["y"][1], c["n"]))
        years = [y for c in clients for y in c["y"]]
        firms = sorted({x for c in by.values() for x in c["firms"]}, key=lambda x: min(min(c["years"]) for c in by.values() if x in c["firms"]))
        out.setdefault(st, {})[person] = {"from": min(years), "to": max(years), "firms": firms, "clients": clients}
        print(st, person, f"{min(years)}-{max(years)}", len(clients), "clients,", len(rows), "filings", flush=True)
    for st, d in out.items():
        (ROOT / "ballot" / "inputs" / st / "lobbying.json").write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def apply():
    for (st, person, bundle), (_, _, card) in PEOPLE.items():
        h = json.loads((ROOT / "ballot" / "inputs" / st / "lobbying.json").read_text(encoding="utf-8"))[person]
        p = ROOT / bundle
        raw = p.read_text(encoding="utf-8")
        d = json.loads(raw)
        same = [s for s in ((",", ":"), (", ", ": ")) if json.dumps(d, ensure_ascii=False, separators=s) == raw.rstrip("\n")]
        if not same:
            raise SystemExit(f"{bundle} isn't in a shape this can rewrite without other changes; nothing was written to it")
        hit = [c for r in d["races"] for c in r.get("cands", []) if c["name"] == card]
        if len(hit) != 1:
            raise SystemExit(f"{card}: {len(hit)} cards in {bundle}")
        hit[0]["lobbying"] = h
        p.write_text(json.dumps(d, ensure_ascii=False, separators=same[0]) + raw[len(raw.rstrip("\n")):], encoding="utf-8", newline="\n")
        print(bundle, card, "ok")


if __name__ == "__main__":
    {"pull": pull, "apply": apply}[sys.argv[1]]()
