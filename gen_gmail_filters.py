#!/usr/bin/env python3
"""Turn the spam blocklist into a Gmail filter file.

Gmail → Settings → Filters and Blocked Addresses → Import filters
→ select gmail-filters.xml. Every blocked sender domain becomes a filter
that moves matching mail straight to Trash.

Input : $FDB_HOME/spam_blocklist.json   (written by spam_unsub.py)
Output: $FDB_HOME/gmail-filters.xml
"""

import json
import os
import time
from pathlib import Path

FDB_HOME = Path(os.getenv("FDB_HOME", str(Path.home() / ".dsgvo")))
BL_FILE = FDB_HOME / "spam_blocklist.json"
OUT_FILE = FDB_HOME / "gmail-filters.xml"

HEADER = """<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns='http://www.w3.org/2005/Atom' xmlns:apps='http://schemas.google.com/apps/2006'>
  <title>Mail Filters</title>
  <id>tag:mailfilters.google.com,2006:profile:{profile}</id>
  <updated>{updated}</updated>
"""

ENTRY = """  <entry>
    <category term='filter'></category>
    <title>block {domain}</title>
    <id>tag:mailfilters.google.com,2006:filter:{n}</id>
    <updated>{updated}</updated>
    <content></content>
    <apps:property name='from' value='*@{domain}'/>
    <apps:property name='shouldTrash' value='true'/>
  </entry>
"""


def main():
    domains = []
    if BL_FILE.exists():
        try:
            domains = json.loads(BL_FILE.read_text())
        except Exception:
            domains = []
    if not domains:
        print(f"blocklist empty: {BL_FILE}")
        return
    updated = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    parts = [HEADER.format(profile="dsgvo", updated=updated)]
    for i, d in enumerate(domains, 1):
        parts.append(ENTRY.format(domain=d, n=1000 + i, updated=updated))
    parts.append("</feed>\n")
    OUT_FILE.write_text("".join(parts))
    print(f"wrote {OUT_FILE} with {len(domains)} filter(s)")
    print("Gmail → Settings → Filters and Blocked Addresses → Import filters")


if __name__ == "__main__":
    main()