import json
import os
import sys

FORMS = [
    ("eu-f-01", "Apollo.io", "https://www.apollo.io/privacy-policy/remove", "Cross-border contact data"),
    ("eu-f-02", "Cognism", "https://cognism.privacy.saymine.io/cognism", "Cross-border contact data"),
    ("eu-f-03", "ContactOut", "https://contactout.com/optout", "Cross-border contact data"),
    ("eu-f-04", "Dealfront", "https://privacycockpit.leadfeeder.com/", "Cross-border contact data"),
    ("eu-f-05", "Hunter", "https://hunter.io/claim", "Cross-border contact data"),
    ("eu-f-06", "Lusha", "https://www.lusha.com/privacy-center/request-removal/", "Cross-border contact data"),
    ("eu-f-07", "Madison Logic", "https://www.madisonlogic.com/privacy/", "Cross-border contact data"),
    ("eu-f-08", "RocketReach", "https://rocketreach.co/remove-profile", "Cross-border contact data"),
    ("eu-f-09", "ZoomInfo", "https://privacyrequest.zoominfo.com/remove/verify", "Cross-border contact data"),
    ("eu-f-10", "Eyeota", "https://www.eyeota.com/data-subject-request", "EU ad-tech"),
    ("eu-f-11", "Epsilon", "https://legal.epsilon.com/dsr", "Cross-border ad-tech"),
    ("eu-f-12", "Criteo", "https://www.criteo.com/privacy/your-rights/", "EU ad-tech"),
    ("eu-f-13", "Quantcast", "https://data-access.quantserve.com/gdpr/", "EU ad-tech"),
    ("eu-f-14", "192.com", "https://www.192.com/misc/privacy-policy/", "UK directory"),
    ("eu-f-15", "Endole", "https://www.endole.co.uk/help/privacy-policy/", "UK company data"),
    ("eu-f-16", "Experian Marketing Services UK", "https://www.experian.co.uk/privacy/consumer-information-portal/opt-out-options", "UK marketing data"),
    ("eu-f-17", "TransUnion UK", "https://www.transunion.co.uk/legal/privacy-centre", "UK credit bureau"),
    ("eu-f-18", "Equifax UK", "https://www.equifax.co.uk/privacy-hub", "UK credit bureau"),
    ("eu-f-19", "Seawave Media", "https://seawavemedia.com/compliance/", "UK marketing data"),
    ("eu-f-20", "Selectabase", "https://www.selectabase.co.uk/data-protection/data-optout/", "UK marketing data"),
]


def main():
    fdb_home = sys.argv[1]
    state_path = os.path.join(fdb_home, "state.json")
    state = json.load(open(state_path))
    brokers = state.setdefault("brokers", {})
    added = 0
    for key, name, url, source in FORMS:
        if key in brokers:
            continue
        brokers[key] = {
            "name": name,
            "email": "",
            "website": url,
            "rights_url": url,
            "source": source,
        }
        added += 1
    json.dump(state, open(state_path, "w"), indent=1, ensure_ascii=False)
    print(f"{fdb_home}: added {added} form brokers, total {len(brokers)}")


if __name__ == "__main__":
    main()
