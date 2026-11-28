# CitizenShares UI refresh

## Homepage and project directory

The homepage uses the existing pine banner, sans-serif headline and rounded search bar. A compact story beside the introduction features the Green Dragon in Exelby. Its local profile links to the community pub society’s original prospectus and account of the purchase. The directory also includes a photograph from a guided walk at Cloughjordan Community Farm. [Directory photograph credits](directory-photograph.md)

Project cards draw on the material available for the listing. Practice offers show their terms and proceeds at closing. A mapped route or footprint uses the project’s recorded geometry. Proposals show their first published milestone when available. Documented projects cite the original publication and link reported investment amounts to the underlying evidence. On smaller screens, secondary filters sit behind a single control that reports how many are active.

Village totals group the listed projects by village, region and country. They show how many records have a published investment figure and retain each original currency. A total describes money invested in projects at that location. Investor residence is identified only when the source records it. Grants, donations and fundraising targets are excluded. Simulated proceeds appear separately and come from finalized practice closings.

## Plan a village proposal

The homepage links to a proposal planner at `/ideas/plan`. A neighbor describes an intended use, a location, a local need and a first step. The answers form a draft the neighbor can edit, copy for discussion or take to Village ideas for review before publishing. A fictional example is a tool library in Riverbend’s vacant shop. Neighbors who use tools occasionally could borrow them nearby, and a resident could start by asking the owner about a Saturday trial. [Local proposal planner](http://127.0.0.1:8000/ideas/plan) · [Village ideas](../../src/citizienshares/village_map/ideas.html)

The planning invitation appears above the directory search. The planner itself uses a workshop image. A useful next check is to ask a resident to draft a proposal for a familiar place, revise its first step and open it in Village ideas. Look for whether they can explain when their draft becomes public.

![The proposal planner showing project notes beside a sample repair-workshop proposal.](proposal-planner.jpg)

<details>
<summary>Workshop image and production prompt</summary>

The [workshop image](../../src/citizienshares/village_map/proposal-workshop.webp) depicts an imagined setting. It was created with the built-in image generator using the following prompt.

> Landscape editorial photograph for a village proposal planner. An open timber doorway leads into a modest shared repair workshop in a fictional European village. A used wooden workbench with a vise and hand tools, a bicycle awaiting repair, daylight across a pale plaster wall. Human-scale, quietly active, softly grained natural color, warm timber and muted green, like a photograph in a regional architecture magazine. Compose a strong horizontal frame, the bicycle and bench readable in the middle band. No people, signs, logos or text.

</details>

## Earlier directory study

The directory findings, mockups and implementation sequence below describe an earlier design exploration. All measurements refer to the study’s baseline and mockups.

## Directory findings

A local browser review covered the homepage at 390 × 844, 768 × 1024 and 1440 × 900, plus the Mill roof solar profile, its current offer and the donation page.

| Observation | Design consequence |
| --- | --- |
| At 390px wide, the first listing starts 924px from the top. Pitch and test-donation links, sorting and five secondary filters all come before it. | Give Search the strongest emphasis in the hero. Move the secondary links to How it works and group phone filters in one disclosure. |
| On desktop the first card and map start side by side at 407px. All seven categories use an icon on the same diagonal grid. | Keep that side-by-side browsing experience. Put an illustration in the existing card art area and carry the category symbol through to the pin where space permits. |
| The project profile already has a large title and map. Below them, community benefit and main risk receive the same treatment as the surrounding sections. The offer also uses a lime pill for both its status and its one-share action. | Give benefit and risk distinct headings and spacing. Set the offer status as text and reserve the filled lime shape for the action. |

## Desktop and phone studies

These two browser mockups use five fictional project concepts. The illustration is an artist’s impression from the brand collection. The proposed public release would use a new, web-sized illustration in this style.

![Desktop concept with the village illustration beside the headline, a full-width search bar and the map beside the first project.](homepage-desktop-concept.jpg)

Desktop map data © OpenStreetMap contributors. [Map attribution](https://www.openstreetmap.org/copyright)

[View the phone concept at 390 × 844](homepage-mobile-concept.jpg)

On the phone, the first card starts at 664px and its title at 717px. The study’s baseline placed the card at 924px, below the 844px viewport. On desktop, the mockup moves the first card from 407px to 494px to make room for the scene. The full first card and the map still fit side by side. These are layout measurements from the browser study.

## Proposed implementation order for the directory

1. **Homepage and phone filters.** Build the split hero, make the illustration a shallow strip on phones and retain the place, project type and budget fields. Move the pitch-deck and test-donation links into the existing How it works section. Keep the same filter controls on desktop and small screens, with an accessible Filters disclosure on phones. Show its active-filter count when collapsed and preserve the selections across List and Map. Start with the [directory template](../../src/citizienshares/village_map/index.html) and [homepage styles](../../src/citizienshares/village_map/home.css).
2. **Project cards and map feedback.** Pilot illustrations on the fictional solar, greenhouse and grocery concepts. Keep a labeled category icon as the fallback for other listings, including resident proposals. Keep the minimum subscription on offer pins and the source or practice status on cards. Use a short highlight when keyboard focus or pointer hover connects a card and its pin. Honor reduced motion and make the focused state clear in forced colors. Use the existing [card and pin rendering](../../src/citizienshares/village_map/map.js). Package appropriately sized artwork in the [public asset list](../../src/citizienshares/web-assets.txt), with dimensions reserved before load. The original panorama has an [editorial role](../../brand/README.md) and an [existing route test](../../tests/test_project_pages.py).
3. **Profiles and offers.** Carry the category accent into the profile. Show proposed milestones as a sequence with open markers. Give the issuer, price and main risk enough visual weight to read together. Check the documented-project layout with its original-source link and the practice-offer layout with its versioned terms. Keep the donation page’s test recipient, €5.00 and mode grouped above its checkout action. [Project profile](../../src/citizienshares/village_map/project.html) · [Share offer](../../src/citizienshares/village_map/offer.html) · [Test donation](../../src/citizienshares/village_map/donate.html)

## Acceptance checks for the directory proposal

- At 390 × 844, the first project name is visible on initial load with default text size. At 1440 × 900, the first full listing and the adjacent map are visible. At 320px and 200% zoom, all labels and actions remain reachable without horizontal page scrolling.
- Run the keyboard discovery journey at 320, 768 and 1280px. Search for Feldheim, select Energetic Projects and open the Mill roof solar offer. Check the announced result count, focus, active filters and reset in both views. Repeat with street tiles blocked. [Discovery acceptance scenario](../specs/01-project-discovery.md)
- With reduced motion enabled, selection and focus are immediately visible. In forced colors, the selected listing and map pin remain identifiable. With artwork blocked, the category, project name, status and terms still render.
- Open a documented reference, a concept with a practice offer and the €5 donation page. Verify the source for the reference, the issuer, risk and version for the offer, and the recipient and test mode before checkout for the donation.
