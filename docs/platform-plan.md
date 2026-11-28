# Investing in village projects

A neighbor opens the village map to see which local businesses are raising capital and who is behind them. The first pilot follows one investment from project discovery through subscription, share issuance and the first report to shareholders. The examples below are fictional.

The [use-case spec](specs/10-project-use-cases.md) gives each village business a small offer-writing task. The [delivery backlog](specs/README.md) covers the shared investment flow.

| Investment project | What the capital pays for | How the operator earns income | A question for the investor | What residents can track |
| --- | --- | --- | --- | --- |
| Rooftop solar company | Panels, inverters and installation | Electricity sales under a supply agreement | How would a delayed grid connection affect cash available for dividends? | Commissioning date and electricity generated against forecast |
| Village grocery store | Shop fittings, refrigeration and opening stock | Grocery sales | Can the shop cover wages and spoilage in a quiet week? | Opening date and weekly gross margin |
| Village café and bakery | Ovens, kitchen fittings and seating | Bread, drinks and meal sales | Can winter sales cover staffing and oven costs? | Opening date and average daily sales |
| Shared workshop | Tools, workbenches and ventilation | Hourly workbench rentals and paid classes | What happens to bookings and class income during a machine repair? | Paid bench hours and classes held |
| Local heating network | Heat plant, pipes and connections | Connection fees and heat sales | How many homes must connect to cover construction and running costs? | Connections in service and heat delivered |
| Shared bikes and cars | Vehicles and docking or charging equipment | Hourly bike and car rentals | Would bookings cover maintenance and insurance during quieter months? | Paid rental hours and days each vehicle is available |
| Community greenhouse | Greenhouse frame, irrigation and growing beds | Sales of salad greens to local kitchens | Could the greenhouse cover winter operating costs after a failed crop? | Saleable harvest and deliveries to kitchens |
| Home energy renovation company | Installation tools and crew training | Contracts to insulate and retrofit homes | What happens if contracts are delayed while crews are on payroll? | Completed installations and contract margin |
| Local farm | Growing equipment and produce-box packing facilities | Produce-box sales | How would a poor harvest affect the cost of filling promised boxes? | Boxes delivered and subscriber renewals |
| Rural broadband operator | Fibre lines, equipment and installation | Subscriber fees | What if too few households subscribe to cover the build cost? | Connected premises and paying subscribers |

## Local map demo

The [village map](../README.md#explore-the-village-map) and its filterable list place these fictional projects around Feldheim. Residents can locate a business, follow the heating route or explore a service area. Home renovations appear as a public service area so household addresses stay private. In that example residents would buy equity in the installation company, households keep ownership of their homes, and the energy savings accrue to those households. The company's income comes from its installation contracts. Rooftop solar remains the first end-to-end investment rehearsal.

## First investment pilot

Use a rooftop solar operating company and one ordinary share class as the design example. A company, country and provider still need to be selected. Each step below is proposed.

1. **Find and compare.** Open the map on investment projects. Give the keyboard-accessible list the same filters for village, sector, instrument and offer stage. Show the issuer, minimum subscription, target and closing date. Let residents search by village without sharing their location.
2. **Read the offer.** Identify the operator, verify the issuer and signatory, and publish the use of proceeds, milestones, fees and downside scenario. Explain voting, dividend and transfer rights, including how hard it may be to sell. Distinguish forecast electricity income from a dividend the issuer has actually declared. Link the provider’s approved offer documents and risk disclosures.
3. **Subscribe through the provider.** For the proposed partner model, the authorized provider hosts the regulated offer, handles investor onboarding and applicable protections, and supplies payment instructions. Show a dated commitment, its status and any withdrawal deadline. Track cancelled commitments and failed closings as well as successful ones. Follow the provider’s process for returning funds if the offer fails. [EU launch brief](eu-launch.md) · [Payment design](mollie.md)
4. **Close and issue.** Reconcile accepted subscriptions and cleared funds against the final allotment. Show capital committed, capital raised at closing and units issued as separate figures. Each investor can see their own allotment and the terms they accepted. Only the authorized registrar records issuance.
5. **Report to owners.** Publish construction milestones and operating results, such as electricity generated versus forecast. Show each investor their holding, any declared distributions and any voting rights attached to the shares. Give investors direct access to the provider’s complaints contact.

## Agreement and share smart contracts

Prototype both contracts on a local test chain with fictional accounts. Residents can read published project decisions and aggregate share figures without using a wallet.

| Contract | First demonstration | Authoritative record |
| --- | --- | --- |
| Project agreement | Record the published terms version. The issuer submits evidence that the solar array was commissioned. Only a designated independent reviewer can accept or return it. Amendments and dispute decisions preserve the earlier terms. | Signed agreements and inspection records remain available off-chain. A recorded approval identifies who checked the work. |
| Share register | Enforce the issue cap and registrar permissions for allotments, permitted transfers and corrections. Reconcile outstanding units to the issuer’s register. | The register recognized in the launch jurisdiction determines ownership. Investor identity, individual holdings and payment references belong in access-controlled records. |

Assess whether a live ledger is justified and whether its identifiers could identify investors before choosing a network. [European Data Protection Board blockchain guidance](https://www.edpb.europa.eu/documents/guideline/guidelines-022025-on-processing-of-personal-data-through-blockchain_en)

## Optional community support

A solar project could feature a separate appeal from a local association helping households with energy bills. Place **Donate to the energy assistance fund** under **Community support**, with its own recipient, purpose, goal, terms, Mollie checkout and receipt. Donations count only toward the appeal. Invite neighbors to help as community supporters by joining a village meeting, offering time or answering an advisory poll. Show the poll result and the organizer’s response separately from shareholder votes.

## What the first rehearsal should prove

- A resident can find the solar project, read the downside scenario, submit a fictional subscription and exercise an applicable withdrawal. A withdrawn subscription produces no allotment.
- A second test subscription closes. The registrar issues ten fictional shares once, and the investor sees ten in their holding. A repeated closing notification or a milestone approval cannot issue extra shares. An over-cap issue and an unauthorized transfer both fail.
- A separate €5 test gift and refund appear on the charity statement. Investment capital, share count and shareholder voting rights remain the same. The investment rehearsal also works for a project with no charity appeal.
