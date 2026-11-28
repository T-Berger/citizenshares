# Project discovery

A neighbor can find a local investment, see where the business would operate and open its offer. The discovery pilot uses fictional projects and public project locations.

**Baseline and dependencies.** Run `uv run --locked citizenshares map` to open the Feldheim demo. Its map and directory read ten fictional projects from a [shared catalog](../../src/citizienshares/village_map/projects.json). Future offer records will supply financial terms by project ID. [Offer terms](02-offer-terms.md) · [Village business use cases](10-project-use-cases.md)

## Tasks

- [x] **MAP-01** Display the solar site as a point, the heating route as a line and the broadband area as a polygon on Leaflet. The street map visibly credits OpenStreetMap contributors.
- [x] **MAP-02** Keep the sector filter, map and keyboard-accessible directory in sync. Choosing Heating leaves one route and one card. Selecting either opens the same project detail.
- [x] **MAP-03** Load the directory and map from the same project catalog. Keep the original IDs, including `mill-roof`, when adding use cases. Renaming a project in the fixture updates both views and preserves selection by ID.
- [ ] **MAP-04** Add village search to both views. Searching for Feldheim finds the projects without requesting a location. An unknown village produces an empty list with a way to clear the search.
- [ ] **MAP-05** Filter by instrument and offer stage using the linked offer records. Combining these with the sector filter yields the same IDs on the map and in the directory.
- [ ] **MAP-06** Show the issuer, target, minimum subscription and closing date alongside each offer. Opening the offer from a card shows identical figures for that project.
- [ ] **MAP-07** Verify the complete discovery flow with a keyboard and screen reader. The result count is announced, focus stays visible and the offer is reachable when map tiles fail.

**Acceptance scenario.** Search for Feldheim without sharing a location, filter to solar and open the Mill roof offer using the keyboard. Clear the filters and the full catalog reappears.
