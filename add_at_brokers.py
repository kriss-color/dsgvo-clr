import json
import os
import sys

AT = [
    ("at-01", "Herold", "datenschutz@herold.at", "https://www.herold.at", "Austria phone/address directory"),
    ("at-02", "Coface Austria", "dataprotection-austria@coface.com", "https://www.coface.at", "Austria credit insurance data"),
    ("at-03", "Creditreform Austria", "datenschutz@creditreform.at", "https://www.creditreform.at", "Austria credit bureau"),
]


def main():
    fdb_home = sys.argv[1]
    state_path = os.path.join(fdb_home, "state.json")
    state = json.load(open(state_path))
    brokers = state.setdefault("brokers", {})
    added = 0
    for key, name, email, site, source in AT:
        if key in brokers:
            continue
        brokers[key] = {"name": name, "email": email, "website": site, "rights_url": "", "source": source}
        added += 1
    json.dump(state, open(state_path, "w"), indent=1, ensure_ascii=False)
    print(f"{fdb_home}: added {added}, total {len(brokers)}")


if __name__ == "__main__":
    main()