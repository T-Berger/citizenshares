# CitizenShares

<img src="brand/mark.svg" alt="Two village roofs sharing a doorway" width="72" height="72">

Imagine neighbors putting solar panels on the village hall. Who would own the panels, what would electricity sales pay for, and who would have a vote? CitizenShares is a proposed investment platform where people could find a community business in their own region or elsewhere, read its plans and risks, and decide whether to buy shares. After the shares are issued, shareholders could follow the accounts and see what their investment helped build.

There’s also a place for **community supporters**. A neighbor might help at a village meeting or donate to a local association that helps households with energy bills. Each charitable appeal has its own recipient and goal. Gifts and volunteer work confer no shares.

## Launch waitlist and cooperative workspaces

Neighbors can join the launch waitlist with an email address to hear when real investing opens. Keep the private removal link from the original signup to leave the list before launch. [Join the launch waitlist](https://citizenshares-production.up.railway.app/waitlist)

Cooperatives, including German Genossenschaften, can use a private project workspace today. A manager creates a project, tracks its status and next milestone, then shares a single-use invitation privately with each shareholder. Invited shareholders can read project updates and reply. The manager controls access. In the French SCIC rehearsal, the manager can record admissions, exits and voting mandates, circulate an edition of the statutes for review and open member ballots. Each eligible member has one vote. Closing produces minutes with the quorum, tally and outcome. [Open the cooperative workspace](https://citizenshares-production.up.railway.app/cooperatives)

Launch signups and cooperative records use the same persistent SQLite storage as resident accounts. To prepare a launch mailing, an operator with access to the deployment's data can export current opt-ins to a new private text file, one address per line, with `uv run python -m citizienshares.waitlist export /private/path/launch-contacts.txt`. Signing up stores consent for a launch notice. Sending the notice is a separate operator action.

## Run the app

With Git and uv installed, run these commands in a terminal. The repository pins Python 3.13 and the dependency versions. [Install uv](https://docs.astral.sh/uv/getting-started/installation/)

```sh
git clone https://github.com/T-Berger/citizenshares.git
cd citizenshares
uv sync --locked
uv run --locked citizenshares serve
```

Open the URL printed in the terminal. Search for **Village grocery** or select **Retail** to find the shop in both the results and the map. Its card opens the project profile and dated share terms. Choose **Compare offers** to see the shop and Mill roof solar side by side. Both current offers start at one share. A grocery share costs €20 and a solar share costs €25. [Local app](http://127.0.0.1:8000/) · [Compare the offers](http://127.0.0.1:8000/offers/compare) · [Local setup, API and verification](docs/running-locally.md)

To publish a fictional offer on your computer, start the app with `uv run --locked citizenshares serve --organizer` and choose **Create an offer**. On a fresh installation, **Fill café example** supplies editable terms for the village café and bakery. Review them, publish and choose **Compare offers** to choose up to three businesses side by side. [Organizer form](http://127.0.0.1:8000/admin/offers/new) · [Organizer setup and storage](docs/running-locally.md#publish-an-offer)

Anyone can open the **Legal startup guide** while creating a project. Pick the project organizer or founding team role and the country where you plan to start. Try “Our village wants to reopen a shop. What do we need for our first project brief?” The guide gives you practical steps, questions for local counsel and sources for France, Germany, Ireland or the United Kingdom. You can also start with another country or leave the jurisdiction undecided. [Open the live guide](https://citizenshares-production.up.railway.app/legal-guide) · [Start a project](https://citizenshares-production.up.railway.app/projects/new)

When drafting a project, open **Plan the admin work** on the **Plan** step. Review your description and choose **Suggest admin tasks**. Each task suggests a lead, paperwork to gather and costs to check for the selected country. The notes stay with your draft in this browser. Choose **Add to milestones** for any task you want people to see, then edit it before publishing.

## Three-minute hackathon demo

1. Choose **Bavaria** under **Region** to see the touring repair café in Bamberg. Switch to **Brandenburg** and choose **Map**. Pan or zoom and select **Search this area**, then switch to **List** to see the same projects. Choose **Clear map area** and **Up to €20** to find the village grocery’s one-share offer.
2. Open **Ask the project guide** and select **Compare Mill roof solar and Village grocery**. The current minimums are one €25 solar share and one €20 grocery share. Follow a source below the answer to read the dated terms. With OpenAI enabled, the guide can choose catalog tools to answer questions. Without a key, the same examples work from the local catalog. [Project guide](http://127.0.0.1:8000/guide)
3. On the solar offer, open **Risk disclosure** and see what roof repairs could do to income. Return to the offer and choose **Buy one practice share · €25.00**. Sign in, check the one-share total and choose **Confirm practice investment**. Open **My account → Practice receipts** to find the reference and the terms you accepted. The simulator uses fictional euros and creates no financial commitment. [Solar offer](http://127.0.0.1:8000/projects/mill-roof/offer)

## Deploy the app to Railway

1. In Railway, choose **New Project → GitHub repo** and select the CitizenShares repository or your fork. Deploy the branch containing `railpack.json` from the repository root. Railpack installs the locked Python dependencies and starts Gunicorn on the port Railway assigns. [Deploy from GitHub](https://docs.railway.com/quick-start#deploying-your-project---from-github)
2. Open the service settings, set **Healthcheck Path** to `/healthz`, and deploy the change. The app initializes its SQLite catalog with the packaged projects and offers. [Railway healthchecks](https://docs.railway.com/deployments/healthchecks)
3. Under **Networking → Public Networking**, choose **Generate Domain** and open the HTTPS address. The project directory opens at `/`, the project map at `/#map` and the fictional solar offer at `/projects/mill-roof/offer`. [Railway public domains](https://docs.railway.com/networking/domains/working-with-domains#railway-provided-domains)

To retain resident accounts and published projects across Railway deployments, attach a volume to the service. The app uses its mount path automatically. [Railway volumes](https://docs.railway.com/volumes)

## Help shape the project

We welcome neighbors, organizers, designers and developers. If you know your village shop well, tell us what you would want to learn about it before buying a share. You can also suggest a map improvement, clarify a confusing sentence or contribute code. Ideas and questions are welcome on GitHub today. Real-money subscriptions still require an authorized provider and a live launch decision. [Open an issue](https://github.com/T-Berger/citizenshares/issues/new) · [How to contribute](CONTRIBUTING.md)

## Short feature plan

**Café crowdsourcing pilot.** Would enough neighbors visit a village café on Saturdays to justify a trial opening? On a resident project, the organizer can open a demand check beneath a suggestion. Neighbors can register or withdraw interest until the deadline. Everyone can see the total and read the organizer’s decision, reason and next step when published. The organizer can also request time, equipment or materials for the trial. Neighbors pledge quantities, and the organizer records deliveries or hours completed. Each request shows how much has arrived, how much is still promised and how much needs a volunteer or supplier. After the trial, the organizer can publish expected and actual turnout, compare spending with the budget and tell neighbors what happens next. [Try the café pilot](docs/specs/07-community-support.md#try-the-saturday-opening-pilot)

**Investment roadmap.** The solar pilot follows a resident from finding an offer through receiving a shareholder report. [Specs and tasks](docs/specs/README.md)

| Stage | What neighbors can do |
| --- | --- |
| 1. Discover village infrastructure projects | Browse the map or choose a category in the project directory. For a project with an offer, compare the issuer, type of investment, capital target, minimum subscription and offer status. |
| 2. Assess an offer | Read how the project earns revenue, how capital will be used, which rights the shares carry, what could go wrong, and whether or when an investor can exit. |
| 3. Subscribe and track ownership | Enter the approved investment provider’s flow to review disclosures and subscribe. Track the commitment, cancellation window where applicable, closing, and the shares actually allotted. |
| 4. Follow the business | See the agreed milestones, reviewer decisions, operating reports and any distributions declared. Prototype one smart contract for the project agreement and another for authorized changes to the share register. |
| 5. Support a local cause | Follow meetings, volunteer or choose a separately labeled charity appeal. Its recipient, target, payment, receipt and progress are independent of the investment offer. |

**Proposed first investment pilot.** Model one rooftop solar company issuing one class of ordinary shares in one EU country. Start with a fictional offer and a provider sandbox. Choose the jurisdiction, confirm instrument eligibility and agree on the authorized provider and payment arrangements before marketing a real offer. [Use cases and delivery plan](docs/platform-plan.md) · [EU launch brief](docs/eu-launch.md) · [Payment design](docs/mollie.md)

**Available in the sandbox.** Residents can compare dated offers, confirm or withdraw a practice subscription, and see payments and holdings in My account. Organizers can reconcile fictional euros, review exceptions and close an offer. The registrar issues eligible shares on a local test chain. Public project pages show funding, reviewed milestones and operating reports. Residents can also attend meetings, volunteer, vote in advisory polls and try a separate €5 charity gift. [Payment desk](docs/practice-payments.md) · [Registrar and shareholder records](docs/practice-register.md) · [Community activities](docs/specs/07-community-support.md)

The project guide can answer by text or English voice.

To run the complete pilot with fresh fictional accounts and temporary databases, install Node.js 22 alongside Python and uv, then run:

```sh
uv run --locked citizenshares rehearse
```

The rehearsal covers a withdrawal, a failed close, ten shares issued once, an operating report and a separate gift and refund. A real-money pilot is on hold pending issuer selection, provider approval and signed launch evidence. [Rehearsal](docs/specs/09-pilot-readiness.md) · [Launch decision](docs/pilot-launch-decision.md)

## Explore the project map

[Open the live project map](https://citizenshares-production.up.railway.app/#map).

The packaged directory covers 48 communities in France, Germany, Ireland and the United Kingdom. Its 67 listings include 42 documented projects and 25 project concepts. Residents can also publish proposals. Choose a country to see its regions and fit the map to its projects. Choosing a region narrows both the map and the list. [Open the local project map](http://127.0.0.1:8000/) · [Project categories and use cases](docs/specs/10-project-use-cases.md)

On the French map, choose **Documented projects only** to explore 37 projects across all 18 French regions. Every region has documented projects in at least two different towns. Select a region to zoom to its towns, including those in Guadeloupe, Martinique, Guyane, La Réunion and Mayotte. In Sélestat, the investor brochure describes €50 shares for citizen-owned solar. In Til-Châtel, 35 contributors gave €2,300 after the growers reduced their target from €8,000 to €3,000 for cider-making equipment. Each pin shows the published funding figures and links to the source. Town-hall markers identify the commune, and the profile explains where the facility operates. [Open documented projects in France](https://citizenshares-production.up.railway.app/?country=france&source=documented#map) · [French administrative geography API](https://geo.api.gouv.fr/decoupage-administratif/communes)

The French directory also includes proposals for a crate wash in Concarneau, a travelling fruit press in Figeac and a timber exchange in Sélestat. Where projects share a marker, use **Projects at this pin** in the popup to choose one.

In Lesbury, the shop records that 140 shareholders bought 44,300 shares in its 2023 campaign. In Exelby, the pub’s 2018 prospectus sets out the price and target of its historical offer. Cloughjordan Community Farm, Dorfladen Farchant and the Barlissen heat network show three other ways to run village services. Each profile links back to the operator or municipality. [Lesbury share offer archive](https://lesburyshop.co.uk/share-offer/) · [Exelby share prospectus](https://www.exelbygreendragonpub.co.uk/wp-content/uploads/2018/06/Share-Prospectus.pdf)

For a practice investment, try the cycle lockers in Farchant at €12 per share or the cold store in Cloughjordan at €40. Both use the account receipt flow. [Cycle locker terms](src/citizienshares/offers/valley-cycle-lockers/2.json) · [Cold store terms](src/citizienshares/offers/orchard-lane-cold-store/2.json)

Use `uv run --locked citizenshares serve --port 8001` if port 8000 is busy. The existing `citizenshares map` command also starts the app. Press Ctrl+C in the terminal to stop it.

The map uses **Leaflet** and **OpenStreetMap**. The repository bundles the mapping library and project catalog. The street basemap loads online without an API key and credits OpenStreetMap contributors. [Leaflet](https://leafletjs.com/) · [OpenStreetMap data license](https://www.openstreetmap.org/copyright) · [Tile usage policy](https://operations.osmfoundation.org/policies/tiles/)

Reference pins link to a profile with the publisher, source and an approximate village location. Pins for project concepts explain possible routes for community shares and separate charitable giving. No payment is taken from the map. Submitting a country, region, town or project name opens the map and fits it to matching projects.

Search for a town, region or project in **Where**. Try **Bavaria** for projects in that region, or type **cafe** to find projects with “café” in their names. Map and List show the same matches. If there are no matches, **Clear search** removes the text and keeps your other filters.

To browse by location, choose **Map**, pan or zoom, then select **Search this area**. If you move the map again, a message reminds you to search the new area. Use **Clear map area** to return to all locations matching your other filters.

## Explore a proposal and save it

Open **View project details** from any directory entry or map pin. Each example profile describes the business, its proposed site or service area, the local benefit, its main risk, three milestones and how residents could help. For example, the greenhouse profile explains what local kitchens could buy and what the growers would need to check before planting. [Community greenhouse](http://127.0.0.1:8000/projects/community-greenhouse)

Choose **Sign in to save project** and create an account with a username and password. You return to the project with it already saved. Open **My account** to revisit or remove saved projects, change your password or sign out. Project pages can also be read without signing in. [My account](http://127.0.0.1:8000/account) · [Account storage and settings](docs/running-locally.md#resident-accounts)

## Share a village idea or try an investment

Choose **Plan a village proposal** on the homepage. Describe the intended use, its location, the need it would meet and a practical first step. An editable draft takes shape as you answer. Copy it for a conversation with neighbors or open it in Village ideas to review and publish when ready. [Open the local proposal planner](http://127.0.0.1:8000/ideas/plan)

Everyone can read **Village ideas**. Create your own resident login to post a title and description. To share your suggestion with a resident project, choose **Add to a project profile** on your post. The project's organizer can reply beneath it, and anyone can follow **View project conversation** from the board. Removing your post also removes the conversation from the project. [Create an account](http://127.0.0.1:8000/account?mode=register) · [Village ideas](http://127.0.0.1:8000/ideas)

Choose **Share idea** on a published suggestion to open its public link and social cards. Start a post on Facebook, LinkedIn or X, or send the idea to a WhatsApp group. For Instagram, download the square PNG for a feed post or the portrait PNG for a Story. The page includes a caption you can copy and a link back to the full suggestion.

Choose **Add a project** to propose something for your community, or **Develop into a project** on one of your own ideas. Pick a category, enter the town and optional region and country, place the site on the map and explain how it would work. You can return to your draft on the same browser. Review the listing and publish it under your username for neighbors to find. [Add a project](http://127.0.0.1:8000/projects/new) · [Walk through publication](docs/running-locally.md#publish-a-resident-project)

To try investing, open a share offer, choose the number of shares and select **Save estimate**. You can change the quantity or remove that estimate. To keep a dated receipt, choose **Review practice investment**, sign in and confirm the quantity. The private receipt records the exact offer version, unit price, total and withdrawal deadline. To cancel within four days of confirmation, open the receipt under **My account → Practice receipts** and withdraw the subscription. The same receipt shows when you withdrew. The receipt tracks the simulated payment. After a successful close, a registrar can issue practice shares to eligible holders. Real-money subscriptions remain planned. [Explore share offers](http://127.0.0.1:8000/offers/compare)

Open a project with an open share offer and select **Buy test shares**. Choose the quantity, sign in if needed, then continue to Mollie. CitizenShares shows the test payment status when you return. [Try Village heat loop](https://citizenshares-production.up.railway.app/projects/heat-loop)

## Try the donation sandbox

Choose **Donate** on the Mill roof solar card, map pin or project page to try a €5 gift to the fictional Feldheim energy assistance fund. Residents can turn on donations for their own projects under **My account → My published proposals → Activate donations**. In organizer mode, **Manage project donations** also lets you activate or deactivate any project concept or resident proposal. Each appeal has its own recipient, receipts and statement. [Practice donations and activation](docs/specs/08-charitable-donations.md)

Open [Try a test donation](http://127.0.0.1:8000/donate) to create a one-time hosted €5 test checkout for a fictional village hall appeal. The server requires `MOLLIE_TEST_API_KEY`; it rejects live keys. Mollie handles the test checkout, but this demo does not store donations, confirm payment status, or transfer real money.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run these commands from the repository root. The preview shows the €5 village hall example offline.

```sh
uv sync --locked
uv run citizenshares preview
```

To try hosted checkout, put your own Mollie **test** API key in a local, git-ignored `.env` file under `MOLLIE_TEST_API_KEY`. The command prints a single-use link for the test profile. You can simulate payment in Mollie’s checkout and inspect the result in its test dashboard. This standalone link is independent of the village charity statement. [Mollie test mode](https://docs.mollie.com/reference/testing) · [Payment Links API](https://docs.mollie.com/reference/create-payment-link)

```sh
uv run --env-file .env citizenshares checkout
```

## Design and development

The [identity guide](brand/README.md) includes the village mark, wordmark, colors and reusable styles. The [project instructions](AGENTS.md) give Codex and contributors the development workflow. GitHub Actions runs the formatting, lint, type, test and build checks on pushes and pull requests.
