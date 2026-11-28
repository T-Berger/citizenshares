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
4. Open the version link and bookmark that URL to return to the same terms. Only Mill roof solar currently has published example terms. The remaining projects have descriptions in the directory.

[Local directory](http://127.0.0.1:8000/) · [Mill roof solar](http://127.0.0.1:8000/projects/mill-roof/offer)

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
| `/projects/mill-roof/offer` | The offer page and calculator. Add `?version=1` to read a specific version. |
| `/api/v1/projects/mill-roof/offer` | The currently published record for this project |
| `/api/v1/projects/mill-roof/offer/versions/1` | The original version 1 record |
| `/healthz` | HTTP 200 with `{"status":"ok"}` when the server is responding |

Unknown projects and unpublished versions return HTTP 404 from the offer API. The JSON represents euro amounts in integer cents and quantities in whole shares. In version 1, `unit_price_minor` is 2500 and `minimum_units` is 4. Multiplying them gives 10,000 cents, or €100. `minimum_raise_minor` and `target_minor` apply to the whole project.

## How the pieces fit

- **Python** starts a loopback HTTP server, serves bundled browser assets and resolves offer requests. Both CLI names, `citizenshares serve` and `citizenshares map`, use that server. The Python package retains its original spelling, `citizienshares`. [CLI](../src/citizienshares/sandbox.py) · [HTTP server](../src/citizienshares/map_server.py)
- **Project data** lives in the package. The optional `offer_version` on a project identifies its current record. To publish a revision, add the next numbered JSON file under `offers/<project-id>/`, update that project's `offer_version` and restart the server. Keep earlier files so bookmarked versions remain available. [Project catalog](../src/citizienshares/village_map/projects.json) · [Version 1 record](../src/citizienshares/offers/mill-roof/1.json)
- **The browser** loads the map and directory from the same project catalog. Selecting a project with terms opens an HTML page that requests the current or bookmarked version from the API. Only the street tiles need an external service after installation. The directory, map shapes, offer and calculator work locally. [Map code](../src/citizienshares/village_map/map.js) · [Offer code](../src/citizienshares/village_map/offer.js)
- **Payments** have their own entry point. The offer and calculator are read-only. The optional `citizenshares preview` command prints a sample donation request offline. Only `citizenshares checkout` contacts Mollie and requires a test key. [Test checkout setup](../README.md#try-the-donation-sandbox)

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
