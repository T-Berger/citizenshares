# Running CitizenShares locally

## Start the server

From the cloned repository, run the following commands. On first use uv can download the pinned Python version and the locked dependencies. The app serves its own HTML, JavaScript, Leaflet and data from one Python process.

```sh
uv sync --locked
uv run --locked citizenshares serve
```

The default address is `http://127.0.0.1:8000/`. Keep that terminal open. Use a second terminal for the requests below. Pass `--port 0` to have the operating system choose a free local port and use the printed address in place of port 8000. Stop the process with Ctrl+C.

## Try the project-to-offer flow

1. Open the directory, choose **Energetic Projects** and select **Mill roof solar** from the list or map.
2. Follow **Read the share offer**. Find the fictional issuer, closing minimum, use of funds and downside if the roof needs repairs.
3. Enter **10** whole shares. At €25 each the calculator shows **€250**. Enter **3** or **4.5** to see why the input is invalid. The example minimum is four whole shares. The calculation runs in the browser.
4. Open the version link and bookmark that URL to return to the same terms. Go back to the map and choose **Retail → Village grocery**. Its link opens the same layout with the shop’s issuer, share price and risk from unsold fresh food.
5. Choose **Compare offers**. Check the minimum investment and funding target for each business, then follow either project’s link to its dated terms.

[Local directory](http://127.0.0.1:8000/) · [Village grocery](http://127.0.0.1:8000/projects/village-grocery/offer) · [Mill roof solar](http://127.0.0.1:8000/projects/mill-roof/offer) · [Compare offers](http://127.0.0.1:8000/offers/compare)

## Make a request

```sh
curl --fail http://127.0.0.1:8000/healthz
curl --fail http://127.0.0.1:8000/api/v1/projects/mill-roof/offer
curl --fail http://127.0.0.1:8000/api/v1/projects/mill-roof/offer/versions/1
```

| Route | What a GET request returns |
| --- | --- |
| `/` | The project directory and map |
| `/projects.json`, `/categories.json` | Project IDs, GeoJSON geometries, descriptions and the ordered category list |
| `/offers/compare` | Compare the current published offers and open the version shown for either project |
| `/api/v1/offers` | An array of the current published offer records in directory catalog order |
| `/projects/mill-roof/offer` | The offer page and calculator. Add `?version=1` to read a specific version. |
| `/api/v1/projects/mill-roof/offer` | The currently published record for this project |
| `/api/v1/projects/mill-roof/offer/versions/1` | The original version 1 record |
| `/healthz` | HTTP 200 with `{"status":"ok"}` when the server is responding |

Unknown projects and unpublished versions return HTTP 404 from the offer API. The JSON represents euro amounts in integer cents and quantities in whole shares. In the solar example, `unit_price_minor` is 2500 and `minimum_units` is 4. Multiplying them gives 10,000 cents, or €100. `minimum_raise_minor` and `target_minor` apply to the whole project.

## How the pieces fit

- **Python** starts a loopback HTTP server, serves bundled browser assets and resolves offer requests. Both CLI names, `citizenshares serve` and `citizenshares map`, use that server. The Python package retains its original spelling, `citizienshares`. [CLI](../src/citizienshares/sandbox.py) · [HTTP server](../src/citizienshares/map_server.py)
- **SQLite** stores the catalog and versioned offers. Starting the app imports the packaged records. The map, comparison and individual offer API read from this catalog. Set `CITIZENSHARES_DB_PATH` to a writable database file to keep it across restarts. The default works with the packaged demo on a fresh install.
- **The browser** loads the map and directory from the same project catalog. Selecting a project with terms opens an HTML page that requests the current or bookmarked version from the API. Only the street tiles need an external service after installation. The directory, map shapes, offer and calculator work locally. [Map code](../src/citizienshares/village_map/map.js) · [Offer code](../src/citizienshares/village_map/offer.js)
- **Payments** have their own entry point. The offer and calculator are read-only. The optional `citizenshares preview` command prints a sample donation request offline. Only `citizenshares checkout` contacts Mollie and requires a test key. [Test checkout setup](../README.md#try-the-donation-sandbox)

## Add an offer

1. Find the project ID in the map catalog. For a new project, add its name, village, category, description and geometry there first. The village name also supplies the search suggestion. [Project catalog](../src/citizienshares/village_map/projects.json)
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
