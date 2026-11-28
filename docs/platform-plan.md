# Village Infrastructure Projects

The directory groups village infrastructure projects into eight categories. The café pilot starts with a question residents can help answer before a cooperative spends money. The solar investment rehearsal follows a subscription through share issuance and the first report to shareholders. Both examples are fictional.

## Village crowdsourcing pilot

**Available in the app.** A resident suggests opening the village café on Saturdays and attaches the idea to the café’s project profile. The organizer asks “Would you visit on a Saturday morning?” and explains that interest from 12 neighbors by Friday would justify considering a trial. Residents can respond or withdraw, see the count, and return to the same conversation for the decision. If only eight people respond, the organizer can explain the shortfall and propose a market-day opening instead. Either outcome gives contributors an answer. [First-release tasks and acceptance scenario](specs/07-community-support.md#try-the-saturday-opening-pilot)

**Organize the trial.** The organizer can post requests for setup hours, borrowed equipment and supplies on the project. Neighbors can revise their pledges, and the organizer records what each neighbor has provided. If 12 chairs are pledged and five have arrived for a 20-chair trial, seven are on the way and eight still need a supplier. [Try pledges and deliveries](specs/07-community-support.md#coordinate-trial-contributions)

**Report the result.** On the public project page, the organizer can publish the number of visitors expected and counted, the budget and actual spending in euros, and a next step. For example, 31 visitors against an estimate of 24 gives the café team a reason to schedule another opening. [Publish a trial report](specs/07-community-support.md#publish-a-trial-report)

| After the trial | Proposed next step | What the community learns |
| --- | --- | --- |
| Share a workspace update | Let the organizer choose a summary from the private cooperative workspace to include in a public report. | Neighbors can read the selected update from the public project conversation. |
| Make a cooperative decision | If the trial leads to a proposal to buy an oven, bring it to a general assembly. First support cooperative-wide membership applications, board admission and dated exits. Use the membership record on the meeting’s eligibility date to run the ballot and record the result in the minutes. | Any resident can suggest the purchase. Under the café’s terms, two admitted members holding one and ten shares respectively each get one vote. |

Participation is open to neighbors regardless of investment or membership. Keep demand responses, volunteer places and in-kind quantities in their own units. Donations, capital subscriptions and formal votes each use their own records. [Community participation](specs/07-community-support.md) · [Café voting terms](../src/citizienshares/village_map/admin/cafe-example.js)

## Village project examples

The [use-case spec](specs/10-project-use-cases.md) gives each village business a small offer-writing task. The [delivery backlog](specs/README.md) covers the shared investment flow.

| Directory category | Project and use of capital | Operating income | Downside to test | What residents can track |
| --- | --- | --- | --- | --- |
| Energetic Projects | Rooftop solar company installs panels and inverters | Electricity sales under a supply agreement | What if the grid connection is delayed? | Commissioning date and electricity generated against forecast |
| Energetic Projects | Solar farm builds a ground-mounted array | Electricity sales | How would lower generation affect receipts? | Grid connection and metered output |
| Energetic Projects | Heating network installs heat plant and pipes | Connection fees and heat sales | How many homes must connect to cover costs? | Connections in service and heat delivered |
| Energetic Projects | Home renovation company buys tools and trains installers | Home energy retrofit contracts | What if crews are paid while jobs are delayed? | Completed installations and contract margin |
| Retail | Village grocery fits out a shop and buys opening stock | Grocery sales | Can the shop cover wages and spoilage in a quiet week? | Weekly gross margin |
| Retail | Village café and bakery buys ovens and fits out its seating area | Bread, drinks and meals | Can winter sales cover staffing and energy? | Average daily sales |
| Retail | Village property company renovates an empty shop for a local merchant | Shop rent | How long could the company cover upkeep between tenants? | Leased months and rent collected |
| Farm/Agricultural | Community greenhouse installs covered beds and irrigation | Salad greens sold to local kitchens | Could the operator cover winter costs after a failed crop? | Saleable harvest and deliveries |
| Farm/Agricultural | Local farm buys equipment for packing produce boxes | Produce-box sales | How would a poor harvest affect promised deliveries? | Boxes delivered and subscriber renewals |
| Marine/Maritime | Boat workshop equips an inland shed for repairs and winter storage | Repair fees and storage rentals | What if winter storage bookings fall short? | Billed repair hours and occupied storage bays |
| Logistics | Shared bike and car operator buys vehicles and charging equipment | Hourly rentals | Would bookings cover insurance and repairs in a quiet month? | Paid rental hours and vehicle availability |
| Logistics | Warehouse operator fits out storage space | Storage fees | Would occupied space cover operating costs? | Occupied storage space and fees collected |
| Monetized Parking | Paid parking operator resurfaces bays and installs payment equipment | Parking fees | Would paid occupancy cover maintenance? | Paid bay-hours and fee income |
| Social/Events | Shared workshop equips workbenches and buys tools | Bench rentals and classes | What happens to bookings during a machine repair? | Paid bench hours and classes held |
| Social/Events | Community broadband operator lays fibre to homes and local venues | Monthly subscriptions that support household and event connectivity | What if too few premises sign up? | Connected homes and venues, and paying subscribers |
| Social/Events | Events hall operator refits the hall for local gatherings | Venue hire | Would quieter months cover the hall's running costs? | Booked event days and hire income |

## Regional project directory

The project directory includes fictional examples in France and Germany. A resident can follow the three proposed French services from Concarneau, Figeac and Sélestat using the map and the same filtered list. Residents can locate a business, follow the heating route or explore a service area. Home renovations appear as a public service area so household addresses stay private. In that example residents would buy equity in the installation company, households keep ownership of their homes, and the energy savings accrue to those households. The company's income comes from its installation contracts. Rooftop solar remains the first end-to-end investment rehearsal. [Explore the map](../README.md#explore-the-project-map)

## First investment pilot

Use a rooftop solar operating company and one ordinary share class as the design example. A company, country and provider still need to be selected. The sandbox rehearses these steps with fictional accounts and a simulated provider. A live pilot requires the separately recorded launch decision.

1. **Find and compare.** Start in the community project directory. Add village, instrument and offer-stage filters alongside the category filter on the map and in the keyboard-accessible list. Show the issuer, minimum subscription, target and closing date. Let residents search by village without sharing their location.
2. **Read the offer.** Identify the operator, verify the issuer and signatory, and publish the use of proceeds, milestones, fees and downside scenario. Explain voting, dividend and transfer rights, including how hard it may be to sell. Distinguish forecast electricity income from a dividend the issuer has actually declared. Link the provider’s approved offer documents and risk disclosures.
3. **Subscribe through the provider.** For the proposed partner model, the authorized provider hosts the regulated offer, handles investor onboarding and applicable protections, and supplies payment instructions. Show a dated commitment, its status and any withdrawal deadline. Track cancelled commitments and failed closings as well as successful ones. Follow the provider’s process for returning funds if the offer fails. [EU launch brief](eu-launch.md) · [Payment design](mollie.md)
4. **Close and issue.** Reconcile accepted subscriptions and cleared funds against the final allotment. Show capital committed, capital raised at closing and units issued as separate figures. Each investor can see their own allotment and the terms they accepted. Only the authorized registrar records issuance.
5. **Report to owners.** Publish construction milestones and operating results, such as electricity generated versus forecast. Show each investor their holding, any declared distributions and any voting rights attached to the shares. Give investors direct access to the provider’s complaints contact.

## Agreement and share smart contracts

The Mill roof solar browser rehearsal lets a resident explore the two contracts in a local tab. The persistent practice register checks issuance, transfers and corrections against the share contract. The persistent project agreement records dated evidence, independent reviews, amendments and dispute decisions for public inspection. [Registrar workflow](practice-register.md) · [Agreement workflow](practice-agreements.md)

| Contract | First demonstration | Authoritative record |
| --- | --- | --- |
| Project agreement | Record the published terms version. The issuer submits evidence that the solar array was commissioned. Only a designated independent reviewer can accept or return it. Amendments and dispute decisions preserve the earlier terms. | Signed agreements and inspection records remain available off-chain. A recorded approval identifies who checked the work. |
| Share register | Enforce the issue cap and registrar permissions for allotments, permitted transfers and corrections. Reconcile outstanding units to the issuer’s register. | The register recognized in the launch jurisdiction determines ownership. Investor identity, individual holdings and payment references belong in access-controlled records. |

Assess whether a live ledger is justified and whether its identifiers could identify investors before choosing a network. [European Data Protection Board blockchain guidance](https://www.edpb.europa.eu/documents/guideline/guidelines-022025-on-processing-of-personal-data-through-blockchain_en)

## Optional community support

A solar project could feature a separate appeal from a local association helping households with energy bills. Place **Donate to the energy assistance fund** under **Community support**, with its own recipient, purpose, goal, terms, Mollie checkout and receipt. Donations count only toward the appeal. Invite neighbors to help as community supporters by joining a village meeting, offering time or answering an advisory poll. Show the poll result and the organizer’s response separately from shareholder votes.

## What the first rehearsal verifies

- A resident can find the solar project, read the downside scenario, submit a fictional subscription and exercise an applicable withdrawal. A withdrawn subscription produces no allotment.
- A second test subscription closes. The registrar issues ten fictional shares once, and the investor sees ten in their holding. A repeated closing notification or a milestone approval cannot issue extra shares. An over-cap issue and an unauthorized transfer both fail.
- A separate €5 test gift and refund appear on the charity statement. Investment capital, share count and shareholder voting rights remain the same. The investment rehearsal also works for a project with no charity appeal.
