"""Find a business's details by name.

    python search_business.py "Taj Mahal Palace" "Mumbai"

Searches Justdial for the name in the given city, then fetches full
details (contacts, address, hours, GST, etc.) for each match found.
"""
import json
import sys

from justdial.api import companies_search, company_details
from justdial.refs import resolve_query

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print('Usage: python search_business.py "<business name>" "<city>"')
        sys.exit(1)

    name, city = sys.argv[1], sys.argv[2]
    found = companies_search(query=resolve_query(name), city=city)

    results = found.get("results", [])
    if not results:
        print("No businesses found.")
        sys.exit(0)

    for r in results:
        details = company_details(r["id"])
        print(json.dumps(details, ensure_ascii=False, indent=2))
