# Project discovery

A neighbor can browse Village Infrastructure Projects by category and see where each would operate. The discovery pilot uses fictional projects and public project locations.

**Baseline and dependencies.** Run `uv run --locked citizenshares serve` to open the regional project map. The map and directory share a catalog. One ordered category list supplies the card labels and category filters. The Mill roof solar card links to the versioned offer through its project ID. [Project catalog](../../src/citizienshares/village_map/projects.json) · [Category list](../../src/citizienshares/village_map/categories.json) · [Offer terms](02-offer-terms.md) · [Village business use cases](10-project-use-cases.md)

## Tasks

- [x] **MAP-01** Display the solar site as a point, the heating route as a line and the broadband area as a polygon on Leaflet. The street map visibly credits OpenStreetMap contributors.
- [x] **MAP-02** Label each keyboard-accessible project card with its category and offer filters for all eight categories. Choosing Monetized Parking shows the car park in both the list and the map. Selecting either opens the same project detail. Clearing the category filter restores the full directory.
- [x] **MAP-03** Load the directory and map from the same project catalog. The default **Documented first** order starts with projects that link to an openly licensed record, then shows other documented projects before concepts and resident proposals. The opening cards link to the publisher and reuse terms for each open-data figure. Keep the original IDs, including `mill-roof`, when adding use cases. Renaming a project in the fixture updates both views and preserves selection by ID.
- [x] **MAP-04** Support country, region and town searches in both views. Choosing France fits its project markers in the map and limits the region menu to regions with listings. Selecting **Documented projects only** shows the original sources for real projects. Choosing Bavaria finds the Bamberg repair café, and searching for Feldheim finds its projects without requesting a location. An unknown village produces an empty list with a way to clear the search.
- [x] **Resident proposals** Let a resident start from a blank form or one of their ideas, choose a public site and category, explain the plan and review the listing. Publishing once creates one directory entry and map pin, even if the browser retries. Anyone can open the project profile.
- [x] **MAP-05** Filter by the instrument named in the published share class and by the example offer period. The publication and closing dates are inclusive. Choose **No published offer** to find proposals. Village, category, instrument and stage apply to the same projects in the directory and on the map.
- [x] **MAP-06** Show the issuer, capital target, minimum subscription and closing date from the version linked by the project card and map popup. The links reopen those terms after a revision.
- [x] **MAP-07** Verify the discovery flow with a keyboard and screen reader. In Chromium 156 with Orca 48.1, searching for Feldheim, choosing Energetic Projects and filtering for ordinary voting shares reduced the announced count from 16 projects to 4 and then 1. With street tiles unavailable, focus remained visible and Enter opened version 1 from the announced Mill roof solar offer link. Keyboard-only checks also passed at 320, 768 and 1280 pixels.

**Acceptance scenario.** Search for Feldheim without sharing a location, choose Energetic Projects and open the Mill roof solar offer using the keyboard. Clear the filters and the full catalog reappears.

**Map exploration.** Open the map, zoom in on a project and choose **Search this area**. Switch to the list to see projects in that area. A resident can clear the geographic filter, set a €20 budget and open the grocery’s dated one-share offer.
