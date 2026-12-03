"""
Generates the demo JSON documents used to exercise the plugin and to demonstrate
acyclic and cyclic graphs at the defence (spec 2.2 requires both, and at least
200 nodes).

    python datasource_json/tools/generate_data.py

The data is generated rather than downloaded so that the cycles are deliberate and
the documents stay reproducible: the seed is fixed, so re-running produces byte
identical files.
"""

import json
import os
import random
from datetime import date, timedelta

SEED = 64
# Fixed, so that regenerating produces byte identical files (today() would not).
GENERATED_ON = "2026-08-23"
PEOPLE = 140         # every person also owns an address node, so this is ~280 nodes
COMPANIES = 15
CITIES = 10

FIRST_NAMES = ["Alice", "Peter", "Mika", "Lucy", "John", "Ana", "Marko", "Sara",
               "Tom", "Nina", "Luka", "Maja", "Ivan", "Elena", "Filip", "Jovana"]
LAST_NAMES = ["Doe", "Petrovic", "Smith", "Jovanovic", "Brown", "Nikolic",
              "Miller", "Kovac", "Davis", "Ilic"]
STREETS = ["Main St", "Second St", "Bulevar Oslobodjenja", "Zmaj Jovina",
           "Park Ave", "Danube Quay", "Futoska", "Cara Dusana"]
CITY_NAMES = ["Novi Sad", "Belgrade", "Nis", "Subotica", "Zrenjanin",
              "Pancevo", "Kragujevac", "Cacak"]
DEPARTMENTS = ["Engineering", "Sales", "Support", "Research", "Legal"]


def build_documents(seed=SEED):
    """
    Returns (acyclic, cyclic) documents. Both describe the same kind of data; the
    cyclic one additionally points back with `@id` references.
    """
    rnd = random.Random(seed)

    cities = [
        {"@id": f"city_{i}", "type": "City", "name": CITY_NAMES[i % len(CITY_NAMES)],
         "population": rnd.randint(35_000, 1_400_000)}
        for i in range(CITIES)
    ]

    companies = [
        {"@id": f"company_{i}", "type": "Company",
         "name": f"{rnd.choice(LAST_NAMES)} {rnd.choice(['Group', 'Systems', 'Works', 'Labs'])}",
         "founded": iso_date(rnd, 1950, 2020),
         "department": rnd.choice(DEPARTMENTS),
         "revenue": round(rnd.uniform(0.5, 480.0), 2)}
        for i in range(COMPANIES)
    ]

    people = []
    for i in range(PEOPLE):
        person_id = f"person_{i}"
        people.append({
            "@id": person_id,
            "type": "Person",
            "name": f"{rnd.choice(FIRST_NAMES)} {rnd.choice(LAST_NAMES)}",
            "age": rnd.randint(18, 79),
            "height": round(rnd.uniform(1.55, 2.01), 2),
            "born": iso_date(rnd, 1946, 2007),
            "languages": rnd.sample(["sr", "en", "de", "fr", "hu"], rnd.randint(1, 3)),
            "address": {
                "@id": f"address_{i}",
                "type": "Address",
                "street": f"{rnd.randint(1, 180)} {rnd.choice(STREETS)}",
                "postal_code": rnd.randint(11000, 24000),
            },
        })

    acyclic = {"type": "Registry", "generated": GENERATED_ON,
               "cities": cities, "companies": companies, "people": people}

    cyclic = json.loads(json.dumps(acyclic))
    add_cycles(cyclic, rnd)
    return acyclic, cyclic


def add_cycles(document, rnd):
    """
    Introduces the reference semantics that JSON lacks. Three kinds of cycle, so
    that the defence can show more than one shape:

    1. person -> address -> owner -> back to the same person (a 2-cycle),
    2. person -> employer -> employees -> back to people (a cycle through a company),
    3. person -> friend -> ... -> back into the same group (longer cycles).
    """
    people = document["people"]
    companies = document["companies"]
    cities = document["cities"]

    for company in companies:
        company["employees"] = []
        company["located_in"] = rnd.choice(cities)["@id"]

    for index, person in enumerate(people):
        # 1. The address points back at its owner: person -> address -> person.
        person["address"]["owner"] = person["@id"]
        person["address"]["city"] = rnd.choice(cities)["@id"]

        # 2. Employment, recorded from both sides.
        company = rnd.choice(companies)
        person["employer"] = company["@id"]
        company["employees"].append({"@ref": person["@id"]})

        # 3. Friendship, which is what creates the longer cycles.
        friend = people[(index + rnd.randint(1, 5)) % len(people)]
        person["friend"] = friend["@id"]

    # A deliberate self reference, the shortest cycle there is.
    people[0]["mentor"] = people[0]["@id"]


def iso_date(rnd, first_year, last_year):
    start = date(first_year, 1, 1)
    end = date(last_year, 12, 31)
    return (start + timedelta(days=rnd.randint(0, (end - start).days))).isoformat()


def main():
    data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    os.makedirs(data_dir, exist_ok=True)

    acyclic, cyclic = build_documents()
    for name, document in (("registry_acyclic.json", acyclic), ("registry_cyclic.json", cyclic)):
        path = os.path.join(data_dir, name)
        with open(path, "w", encoding="utf-8") as target:
            json.dump(document, target, ensure_ascii=False, indent=2)
        print(f"{path}")


if __name__ == "__main__":
    main()
