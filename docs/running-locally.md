# Running CitizenShares locally

## Start the server

From the cloned repository, run the following commands. On first use uv can download the pinned Python version and the locked dependencies. The app serves its own HTML, JavaScript, Leaflet and data from one Python process.

```sh
uv sync --locked
uv run --locked citizenshares serve
```

The default address is `http://127.0.0.1:8000/`. Keep that terminal open. Use a second terminal for the requests below. Pass `--port 0` to have the operating system choose a free local port and use the printed address in place of port 8000. Stop the process with Ctrl+C.

## Run the project guide

Open `/guide` and select one of the example questions. In supported browsers, choose **Speak your question in English** and allow microphone access; after the guide answers, choose **Read answer aloud**. Voice transcription is handled by your browser’s speech service and only the transcript is sent to the guide. Typed questions and **Local catalog** answers work without an API key. The comparison links to the terms versions used in the answer.

For live AI, supply `OPENAI_API_KEY` to the local server through its process environment. Restart the server and ask a question. **OpenAI + catalog** identifies an answer produced with the OpenAI Responses API. The default model is `gpt-4.1-mini`. Use `OPENAI_MODEL` to select another model that supports function calling and structured output. The guide sends the question and the relevant public catalog results to OpenAI with response storage disabled. Use fictional project details in questions. [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling)

Hosted deployments serve local answers by default. To enable paid calls for visitors, configure `OPENAI_API_KEY` as a service secret and set `CITIZENSHARES_GUIDE_HOSTED=1`. Keep keys out of browser code and version control. Each worker allows up to 12 paid questions per minute and, in hosted mode, 120 per rolling 24 hours. Each paid question can use up to three model responses. If the service is unavailable or the question allowance runs out, the guide answers from the local catalog.

## Try the legal startup guide

Anyone can open **Legal startup guide** from the site footer or the project creation form. Choose your role and the country where the project or platform will start. Ask what to put in a project brief, who can authorize work at the site or how a funding appeal should be reviewed. France, Germany, Ireland and the United Kingdom have country-specific sources. The other-country and undecided options help identify the relevant authorities. [Open the live guide](https://citizenshares-production.up.railway.app/legal-guide) · [Open the local guide](http://127.0.0.1:8000/legal-guide)

Local mode selects topics from the built-in checklist. When OpenAI is enabled, the server sends the role, selected jurisdiction, question and public checklist material to the Responses API with response storage disabled. The model selects topics and drafts one question for your meeting. Each question uses at most one model response and shares the project guide’s usage allowance. Use fictional project details when testing. [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

### Enable OpenAI on Railway

1. Open the CitizenShares project in Railway, select the **production** environment, then the **citizenshares** web service. Open **Variables**.
2. Add or update `OPENAI_API_KEY` with a fresh OpenAI project key. Use the variable’s **⋯ → Seal** action to hide its value from the dashboard and API. If a previous key was shared, revoke it in the OpenAI dashboard. [OpenAI API keys](https://platform.openai.com/api-keys) · [Railway sealed variables](https://docs.railway.com/variables#sealed-variables)
3. Set `CITIZENSHARES_GUIDE_HOSTED` to `1`. This enables paid requests from public visitors to both the project guide and legal startup guide. Review and deploy the staged variable changes.
4. Open the live legal startup guide. Choose a role and country, then ask “Who should our fictional village shop contact about the proposed site?” An OpenAI attribution and a **Before your meeting** question confirm a successful live call. A local attribution means the built-in checklist answered. Check the deployed variables, model access, usage allowance and available API credit if you expected OpenAI. [Test the live guide](https://citizenshares-production.up.railway.app/legal-guide)

## Resident accounts

Open any project, choose **Sign in to save project**, register with a username and a password, then open **My account** to see that project. Your saved list persists after signing out and restarting the server. A password change requires the current password and signs out your other sessions. This first release uses usernames without collecting email addresses. A forgotten-password recovery flow is still planned.

The account database is created on first use. By default it lives at `~/.local/share/citizenshares/accounts.sqlite3`. Set `CITIZENSHARES_DATA_DIR` to a private writable directory to choose another location. On Railway, attaching a persistent volume automatically sets the default to `$RAILWAY_VOLUME_MOUNT_PATH/citizenshares`. Set up persistent storage before inviting hosted users. Keep the database and its backups private. [Railway volumes](https://docs.railway.com/volumes)

The browser communicates with the same-origin `/api/v1/account` API. Registration and sign-in accept a username and password. Password hashes use scrypt. Sessions expire in seven days and use an HttpOnly, SameSite cookie with Secure on hosted HTTPS. The API derives the owner of each saved list from the session. Saved projects and resident accounts have no payment or voting rights attached.

## Verify Railway persistence

Inspect the volume attached to the service and check its mount path. With a mount at `/data` and the default storage settings, the app writes `/data/citizenshares/accounts.sqlite3` and `/data/citizenshares/offers.sqlite3`. If you override either database location, verify that its resolved path is on persistent storage.

Use a fictional account and project in a test environment. Record the published project ID, confirm a practice investment and retain its receipt reference. After a Railway redeploy, use a fresh browser session to sign in. Check that **My account** lists the same project ID and receipt reference and that the public project still names the same author. The local test below also exercises backup and restore of both SQLite files into an empty mount.

```sh
uv run --locked pytest tests/test_practice_receipts.py
```

## Try the Mill roof solar contracts

Open the [Mill roof solar rehearsal](https://citizenshares-production.up.railway.app/projects/mill-roof/contracts) or visit `/projects/mill-roof/contracts` on the local server. Each tab deploys a share register and project agreement on its own Ethereum test chain. The page plays the registrar, issuer and reviewer with separate fictional accounts.

1. Choose Alder or Willow, enter ten shares and issue them as registrar. The holder balance and the issued total each increase by ten. The register has a 4,000-share cap, derived from the version 2 target of €100,000 at €25 per share.
2. As issuer, submit the sample commissioning report. As reviewer, approve the submitted evidence. The transaction history shows the block and signed transaction hash for each action.
3. Reload the same tab to revisit the result, or reset the rehearsal to deploy fresh contracts. The test shares carry no ownership rights. The demo operates independently of resident accounts and payment or subscription records.

The Python package includes the prebuilt browser runtime. To rebuild from the Solidity and JavaScript sources with Node.js 22 or later, run the following from the repository root.

```sh
npm ci --prefix contracts
npm run build --prefix contracts
npm test --prefix contracts
```

## Try resident participation

1. Open `/ideas` in a signed-out browser to read what residents have posted. Register or sign in from the board, then publish an idea. You choose when to publish it under your username. Your own entries include a removal action.
2. Open a current share offer and enter a whole number of shares. For Mill roof solar, try ten shares at €25 each. Save the practice investment and find the €250 record in **My account**. A later save for the same project replaces your earlier quantity.
3. Open a separate signed-out browser. The idea is public. Only the account holder can view or remove the practice investment. Removing it changes neither the fictional offer nor the project's capital raised.
4. For a dated receipt, enter five Mill roof solar shares, choose **Review practice investment** and confirm €125. The receipt appears under **My account → Practice receipts** with the archived terms and a four-day simulated withdrawal deadline. Open that receipt before the deadline and withdraw the practice subscription. Reload My account to see the dated withdrawal alongside the original terms and receipt reference.

The ideas and practice records live in the resident SQLite database. Existing logins and bookmarks survive the schema upgrade. The browser posts ideas to `/api/v1/account/ideas`. An authenticated PUT to `/api/v1/account/practice-investments/<project-id>` supplies the offer version and unit count. The server looks up the published price and minimum and calculates the amount in euro cents.

## Publish a resident project

1. Choose **Add a project** in the directory and sign in or create a resident account. To start with your own idea, use **Develop into a project** on the ideas board. Its title and description give you a starting point.
2. Name the project, choose one of the seven directory categories and describe what you want to do. Enter the village or town, optionally add its region and country, and select the proposed public site on the map, or type its latitude and longitude.
3. Explain how the project would work and who it would help. You can also add a risk, a way for neighbors to participate, a measure of success and up to three milestones. The browser keeps the unfinished draft for your account on this device.
4. On **Plan**, open **Plan the admin work** to turn your project description into two or three proposed tasks. Review the description before requesting help. The guide uses this text and the selected jurisdiction to suggest responsibilities, materials to prepare and costs to check. You can add individual tasks to empty milestone fields and edit them in the draft. A local checklist is available when OpenAI is unavailable.
5. Review what others will see, including the site and your username, then choose **Publish project**. Open the project from the confirmation page, find it by its country, region, town or category, or return to it from **My account**. An organizer can attach a fictional offer later through the organizer form.

Publication uses a signed-in JSON POST to `/api/v1/account/projects` with the same-origin account header and a version 4 UUID in `request_id`. Successful requests return the project ID, name and public URL. Retrying the same submission returns its original project. Changing its content with the same reference returns HTTP 409.

## Try the project-to-offer flow

1. Open the directory, choose **Energetic Projects** and select **Mill roof solar** from the list or map.
2. Follow **Read the share offer**. Find the fictional issuer, closing minimum, use of funds and downside if the roof needs repairs.
3. Choose **Buy one practice share · €25.00** to review one solar share. For a larger amount, use the calculator. Ten shares cost €250. Zero and fractional quantities are invalid.
4. Open the version link and bookmark that URL to return to the same terms. Go back to the map and choose **Retail → Village grocery**. Its link opens the same layout with the shop’s issuer, share price and risk from unsold fresh food.
5. Choose **Compare offers**. Check the minimum investment and funding target for each business, then follow either project’s link to its dated terms.

[Local directory](http://127.0.0.1:8000/) · [Village grocery](http://127.0.0.1:8000/projects/village-grocery/offer) · [Mill roof solar](http://127.0.0.1:8000/projects/mill-roof/offer) · [Compare offers](http://127.0.0.1:8000/offers/compare)

## Make a request

```sh
curl --fail http://127.0.0.1:8000/healthz
curl --fail http://127.0.0.1:8000/api/v1/projects/mill-roof/offer
curl --fail http://127.0.0.1:8000/api/v1/projects/mill-roof/offer/versions/1
```

| Route | What it does |
| --- | --- |
| `/` | The project directory and map |
| `/projects/<id>`, `/api/v1/projects/<id>` | The project page and its public profile, including geography, risks and milestones |
| `/account`, `/api/v1/account` | The resident account page and current session state |
| `/projects/new` | The guided project form |
| `/api/v1/account/practice-receipts` | GET the signed-in resident’s receipt history. POST the project ID, offer ID, archived version, units and confirmation key. A new receipt returns 201, an identical retry returns 200 and a conflicting reuse returns 409. |
| `/api/v1/account/practice-receipts/<reference>/withdraw` | POST `{}` as the receipt owner before the four-day deadline. The response includes `withdrawn_at` in UTC. Retrying returns the original withdrawal time. A first withdrawal at or after the deadline returns 409. |
| `/api/v1/account/projects` | The signed-in resident’s published projects |
| `/projects.json`, `/categories.json` | Project IDs, GeoJSON geometries, descriptions and the ordered category list |
| `/offers/compare` | Compare up to three current offers and open the version shown for each project |
| `/guide` | Ask the project guide about public records and follow its sources |
| `/legal-guide` | Prepare a startup checklist for a village project or the platform founding team |
| `/api/v1/offers` | An array of the current published offer records in directory catalog order |
| `/projects/mill-roof/offer` | The offer page and calculator. Add `?version=1` to read a specific version. |
| `/api/v1/projects/mill-roof/offer` | The currently published record for this project |
| `/api/v1/projects/mill-roof/offer/versions/1` | The original version 1 record |
| `/projects/mill-roof/offer/versions/1/specimen`, `/projects/mill-roof/offer/versions/1/risks` | Printable documents for the original version |
| `/projects/mill-roof/offer/provider?offer_id=mill-roof-ordinary&version=1` | Review those terms in the local provider simulator |
| `/healthz` | HTTP 200 with `{"status":"ok"}` when the server is responding |

Unknown projects and unpublished versions return HTTP 404 from the offer API. The JSON represents euro amounts in integer cents and quantities in whole shares. In the current solar offer, `unit_price_minor` is 2500 and `minimum_units` is 1. One share costs €25. The original version 1 offer still shows its four-share minimum. `minimum_raise_minor` and `target_minor` apply to the whole project.

## How the pieces fit

- **Python** starts a loopback HTTP server, serves bundled browser assets and resolves offer requests. Both CLI names, `citizenshares serve` and `citizenshares map`, use that server. The Python package retains its original spelling, `citizienshares`. [CLI](../src/citizienshares/sandbox.py) · [HTTP server](../src/citizienshares/map_server.py)
- **SQLite** stores resident proposals in the same catalog as packaged projects and versioned offers. By default the catalog lives in `offers.sqlite3` beside the accounts database. Set `CITIZENSHARES_DB_PATH` to choose another file. Use a persistent volume to retain both databases across deployments.
- **The browser** loads the map and directory from the same project catalog. Selecting a project with terms opens an HTML page that requests the current or bookmarked version from the API. Street tiles load online. The directory, map shapes, offers, calculator and local project guide work offline after installation. [Map code](../src/citizienshares/village_map/map.js) · [Offer code](../src/citizienshares/village_map/offer.js)
- **Payments** have their own entry point. The offer and calculator are read-only. The optional `citizenshares preview` command prints a sample donation request offline. Only `citizenshares checkout` contacts Mollie and requires a test key. [Test checkout setup](../README.md#try-the-donation-sandbox)

## Publish an offer

Start the local server in organizer mode on your trusted computer.

```sh
uv run --locked citizenshares serve --organizer
```

1. Choose **Create an offer** in the directory. Select a mapped project that has never had a published offer. Enter the issuer, share class, price in euros, minimum number of shares and funding terms.
2. For the village café and bakery rehearsal, choose **Fill café example**. The form fills empty fields with fictional terms. Review the budget, monthly sales and expenses, shareholder rights and closing policy.
3. Choose **Publish offer**. Follow **Read the published offer** to its permanent version 1 link, or **Compare offers** to compare the café with the grocery and solar companies. Publishing also adds the link to the project's map pin, directory entry and profile. The public pages remain read-only.

The local server stores publications in `~/.local/share/citizenshares/offers.sqlite3` by default. Both browsing and organizer mode use the same file. `CITIZENSHARES_DATA_DIR` sets the local data directory and `CITIZENSHARES_DB_PATH` sets the offer database path directly. Duplicate submissions leave the original terms intact. [Local organizer form](http://127.0.0.1:8000/admin/offers/new)

Hosted organizer access is opt-in. Set `CITIZENSHARES_DB_PATH` to a file on a persistent volume and set `CITIZENSHARES_ORGANIZER_PASSWORD` as a deployment secret. Over HTTPS, open `/admin/offers/new` and sign in at the browser prompt with username `organizer` and that password. If TLS terminates at a reverse proxy, configure the WSGI server to recognize HTTPS from that trusted proxy. Resident accounts continue to use their existing sign-in for private bookmarks.

## Package an example for a fresh installation

1. Add the project name, town or village, region, country, category, description and geometry to the catalog. Use the same region name as other projects in that region so they appear together in the filter. Add its profile under the same project ID. [Project catalog](../src/citizienshares/village_map/projects.json) · [Project profiles](../src/citizienshares/project_profiles.json)
2. Add `src/citizienshares/offers/<project-id>/1.json` using the grocery record as the example. Set the project ID, offer ID, version, fictional issuer and terms. Give the business a specific source of revenue, a downside and a milestone that neighbors could check. [Grocery offer record](../src/citizienshares/offers/village-grocery/1.json)
3. Set the project's `offer_version` to `1` in the catalog and restart the app. The map pin, directory link, detail page and comparison use the same published version. For a revision, add the next numbered file, advance `offer_version` and keep the earlier files intact.

## Verify your checkout

```sh
uv run --locked ruff format --check
uv run --locked ruff check
uv run --locked mypy
uv run --locked pytest
uv run --locked citizenshares preview
uv build
```

The HTTP tests start the installed command on a free local port, request the bundled pages and records, and check version lookup and missing offers. If a running map shows the directory but `/healthz` returns 404, stop the older map process in its terminal and start `citizenshares serve` from the updated checkout.
