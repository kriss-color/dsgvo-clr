import json
import os
import sys

BROKERS = [
    # List 2 - DACH (Austria / Germany)
    ("eu-dach-01", "KSV1870", "ksv1870.datenschutzbeauftragter@ksv.at", "https://www.ksv.at", "Austria credit bureau"),
    ("eu-dach-02", "CRIF Austria", "datenschutz.at@crif.com", "https://www.crif.at", "Austria credit bureau"),
    ("eu-dach-03", "AZ Direct Austria", "datenschutz@bertelsmann.at", "https://at.az-direct.com", "Austria address publisher"),
    ("eu-dach-04", "SCHUFA", "datenschutz@schufa.de", "https://www.schufa.de", "Germany credit bureau"),
    ("eu-dach-05", "Acxiom Deutschland", "datenschutz@acxiom.com", "https://www.acxiom.com", "EU marketing data"),
    ("eu-dach-06", "AZ Direct Germany", "datenschutz@az-direct.com", "https://www.az-direct.com", "Germany address publisher"),
    ("eu-dach-07", "Capaneo (Schober)", "datenschutz@capaneo.de", "https://capaneo.de", "Germany address publisher"),
    ("eu-dach-08", "Deutsche Post Direkt", "datenschutz@postdirekt.de", "https://www.deutschepost.de", "Germany address matching"),
    ("eu-dach-09", "LiveRamp Germany", "privacy.de@liveramp.com", "https://liveramp.com", "EU identity matching"),

    # List 3 - EU cross-border
    ("eu-int-01", "LiveRamp", "privacy@liveramp.com", "https://liveramp.com", "EU identity matching"),
    ("eu-int-02", "Weborama", "privacy@weborama.com", "https://www.weborama.com", "EU ad-tech"),
    ("eu-int-03", "Numberly", "dpo@numberly.com", "https://numberly.com", "France ad-tech"),
    ("eu-int-04", "Altares (D&B France)", "dpo@altares.com", "https://www.altares.com", "France company data"),
    ("eu-int-05", "Black Tiger", "privacy@blacktiger.tech", "https://www.blacktiger.tech", "Belgium identity data"),
    ("eu-int-06", "ID5", "privacy@id5.io", "https://id5.io", "EU identity matching"),
    ("eu-int-07", "Equativ", "dpo@equativ.com", "https://equativ.com", "EU ad-tech"),
    ("eu-int-08", "Kaspr", "privacy@kaspr.io", "https://www.kaspr.io", "EU contact data"),
    ("eu-int-09", "LeadIQ", "privacy@leadiq.com", "https://www.leadiq.com", "EU contact data"),
    ("eu-int-10", "Kompass", "dpo@kompass.com", "https://www.kompass.com", "EU business data"),
    ("eu-int-11", "Dun & Bradstreet", "complianceofficer@dnb.com", "https://www.dnb.com", "Global business data"),

    # List 4 - UK
    ("eu-uk-01", "Data HQ", "info@datahq.co.uk", "https://datahq.co.uk", "UK marketing data"),
    ("eu-uk-02", "Data Bubble", "info@databubble.co.uk", "https://databubble.co.uk", "UK marketing data"),
    ("eu-uk-03", "Creditsafe UK", "help@creditsafeuk.com", "https://www.creditsafe.com", "UK credit bureau"),
]


def main():
    fdb_home = sys.argv[1]
    state_path = os.path.join(fdb_home, "state.json")
    state = json.load(open(state_path))
    brokers = state.setdefault("brokers", {})
    added = 0
    for key, name, email, site, source in BROKERS:
        if key in brokers:
            continue
        brokers[key] = {
            "name": name,
            "email": email,
            "website": site,
            "rights_url": "",
            "source": source,
        }
        added += 1
    json.dump(state, open(state_path, "w"), indent=1, ensure_ascii=False)
    print(f"{fdb_home}: added {added} brokers, total {len(brokers)}")


if __name__ == "__main__":
    main()
