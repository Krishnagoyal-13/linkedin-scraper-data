"""Example script that finds potential buyers for specific goods on LinkedIn."""

from selenium import webdriver

from linkedin_scraper import PeopleSearch, actions


GOODS = [
    "FASTENER PRODUCTS",
    "HARDWARE PRODUCTS",
    "HOUSE HOLD GOODS",
    "ENGINEERING GOODS",
    "CUSTOM PRODUCTS",
]

TITLES = [
    "Procurement Manager",
    "Purchasing Manager",
    "Tactical Purchasing Manager",
    "Purchasing & Expediting Specialist",
    "Procurement Manager – Construction",
    "VP Purchasing (Hardware/Fasteners)",
    "Procurement Manager – Instrument Manufacturing",
    "Procurement Manager – Energy/Industrial",
    "Category Manager – Indirect Procurement",
    "Group Purchasing Manager",
    "SVP Merchandising & Supplier Mgmt",
    "EVP Purchasing",
    "VP Global Sourcing",
    "Corporate Purchasing Manager",
    "Purchasing Agent",
    "Director of Purchasing & Sourcing",
    "Strategic Sourcing Manager",
    "VP Supply Chain",
    "EVP Supply Chain Mgmt / VP Purchasing",
    "Supply Chain Director",
    "Director of Purchasing",
    "Senior Manager Sourcing",
    "Director of Supply Chain Management",
]


def main():
    driver = webdriver.Chrome()

    # Replace with your credentials or rely on the prompts.
    actions.login(driver)

    search = PeopleSearch(driver)
    results = search.search_potential_buyers(
        GOODS,
        TITLES,
        location="United States",
        page_limit=2,
    )

    for result in results:
        print(
            f"{result.name} | {result.headline} | "
            f"{result.location} | {result.profile_url}"
        )

    driver.quit()


if __name__ == "__main__":
    main()
