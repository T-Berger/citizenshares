# Project discovery

A neighbor can browse Village Infrastructure Projects by category and see where each would operate. The discovery pilot uses fictional projects and public project locations.

**Baseline and dependencies.** Run `uv run --locked citizenshares serve` to open the Feldheim map. The map and directory share a catalog. One ordered category list supplies the card labels and category filters. The Mill roof solar card links to the versioned offer through its project ID. [Project catalog](../../src/citizienshares/village_map/projects.json) · [Category list](../../src/citizienshares/village_map/categories.json) · [Offer terms](02-offer-terms.md) · [Village business use cases](10-project-use-cases.md)

## Tasks

- [x] **MAP-01** Display the solar site as a point, the heating route as a line and the broadband area as a polygon on Leaflet. The street map visibly credits OpenStreetMap contributors.
- [x] **MAP-02** Label each keyboard-accessible project card with its category and offer filters for all seven categories. Choosing Monetized Parking shows the car park in both the list and the map. Selecting either opens the same project detail. Clearing the category filter restores the full directory.
- [x] **MAP-03** Load the directory and map from the same project catalog. Keep the original IDs, including `mill-roof`, when adding use cases. Renaming a project in the fixture updates both views and preserves selection by ID.
- [x] **MAP-04** Add village search to both views. Searching for Feldheim finds the projects without requesting a location. An unknown village produces an empty list with a way to clear the search.
- [x] **Resident proposals** Let a resident start from a blank form or one of their ideas, choose a public site and category, explain the plan and review the listing. Publishing once creates one directory entry and map pin, even if the browser retries. Anyone can open the project profile.
- [ ] **MAP-05** Filter by instrument and offer stage using the linked offer records. Combining these with the category filter yields the same IDs on the map and in the directory.
- [ ] **MAP-06** Show the issuer, target, minimum subscription and closing date alongside each offer. Opening the offer from a card shows identical figures for that project.
- [ ] **MAP-07** Verify the complete discovery flow with a keyboard and screen reader. The result count is announced, focus stays visible and the offer is reachable when map tiles fail.

**Acceptance scenario.** Search for Feldheim without sharing a location, choose Energetic Projects and open the Mill roof solar offer using the keyboard. Clear the filters and the full catalog reappears.
