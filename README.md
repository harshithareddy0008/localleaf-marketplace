# LocalLeaf

**Find what you need, nearby.**

[Live app](https://localleaf-marketplace.vercel.app) · [API documentation](https://localleaf-api.onrender.com/docs) · [Source code](https://github.com/harshithareddy0008/localleaf-marketplace)

The API sleeps when idle, so the first search may take about a minute.

LocalLeaf is a live local business discovery app. Search by category, by business name or in plain language, and see real places from OpenStreetMap in a list and on a map.

![Pharmacies near Hyderabad in a list and on a map, with one business selected](docs/images/results.webp)

## Why LocalLeaf

Finding a nearby pharmacy, electrician or hardware store often means sorting through adverts and sponsored listings. LocalLeaf shows what is mapped around a location, nearest first, with a link to the source of every listing. It says so when results may be incomplete or when it cannot answer part of a search.

## Features

- Searches such as "pharmacies near me", "Italian restaurants in Banjara Hills" or a business name
- Location from the browser, or from a city, neighbourhood, address or postcode
- A choice of places when a location name is ambiguous
- Search radius from 1 to 10 km
- Linked list and map, with a List / Map switch on small screens
- Address, phone, website and opening hours where OpenStreetMap has them
- Directions and a link to the original listing

| Discovery | Mobile list and map |
|---|---|
| ![Start screen with search, categories and a world map](docs/images/discovery.webp) | ![Mobile results list beside the mobile map](docs/images/mobile.webp) |

*Screenshots show live results. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).*

## Technology

| Part | Built with |
|---|---|
| Web app | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, React Leaflet |
| API | Python 3.12, FastAPI, HTTPX, Pydantic |
| Data | Nominatim (locations), Overpass API (businesses), OpenStreetMap (map tiles) |
| Tests | Pytest, Vitest, Testing Library, Playwright, axe |

## Architecture

```mermaid
flowchart TD
    UI["React web app"] -->|"POST /api/search"| API["FastAPI backend"]
    API --> LIMIT["Visitor limit"]
    LIMIT --> PARSE["Search interpretation"]
    PARSE --> PLACE["Location resolution"]
    PLACE <-->|"cached, 1 request per second"| NOM["Nominatim"]
    PLACE --> BUILD["Provider query construction"]
    BUILD --> FETCH["Business retrieval"]
    FETCH <-->|"cached, within quota limits"| OVER["Overpass API"]
    FETCH --> NORM["Normalisation and distance filtering"]
    NORM -->|"JSON"| VIEW["Results list and interactive map"]
    TILES["OpenStreetMap tiles"] --> VIEW
```

1. The web app sends the search text, radius and any chosen coordinates to the API.
2. The API separates the category or name from the place, and notes words it cannot apply, such as "best".
3. If the search names a place, Nominatim finds it. When several places fit, the user is asked to choose.
4. The API builds an Overpass query and sends it, unless a recent answer is cached.
5. Results are checked, stripped of duplicates, limited to the radius and sorted by straight-line distance.
6. The web app shows them in the list and on the map. Moving the map never starts a search.

There is no database. Caches and limits are held in memory.

## Project structure

```text
├── backend/
│   ├── app/
│   │   ├── main.py            Application, error handling, CORS
│   │   ├── config.py          Settings
│   │   ├── schemas.py         Request and response models
│   │   ├── logging_config.py  Structured logs with credentials removed
│   │   ├── routes/            API endpoints
│   │   ├── providers/         Nominatim and Overpass clients
│   │   └── services/          Interpretation, queries, results, cache, limits
│   ├── tests/
│   ├── pyproject.toml
│   └── uv.lock
├── frontend/
│   ├── src/
│   │   ├── components/        Search, results, map and layout
│   │   ├── hooks/             Search and location state
│   │   ├── services/          API client and browser location
│   │   └── lib/  styles/  types/
│   ├── tests/                 Unit and browser tests
│   └── package.json
├── docs/images/
└── .env.example
```

## Run locally

You need [uv](https://docs.astral.sh/uv/), which installs Python 3.12 if needed, and Node.js 22.22.2 or later. The commands are for Windows PowerShell.

**1. API**, from the project folder:

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1 --no-proxy-headers
```

Interactive documentation is at http://127.0.0.1:8010/docs.

**2. Web app**, in a second terminal from the project folder:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5175. The server stops with an error if that port is in use.

Keep both API flags. A second worker would have its own counts and exceed the provider limits. Without `--no-proxy-headers`, Uvicorn may accept a visitor address that the visitor made up.

## Configuration

The app runs locally without any configuration. To change a setting, copy `.env.example` to `.env` in the same folder: the API reads the one in the project root, and the web app reads the one in `frontend`.

**API**

| Variable | Default | In production |
|---|---|---|
| `LOCALLEAF_OVERPASS_URL` | Private.coffee, no key | **Secret** if it contains a key. Set it to use Overpass.ch |
| `LOCALLEAF_CORS_ORIGINS` | Local addresses on port 5175 | **Required.** The web app's address |
| `LOCALLEAF_USER_AGENT` | LocalLeaf and the author's GitHub | Change it if you deploy your own copy |
| `LOCALLEAF_NOMINATIM_URL` | `https://nominatim.openstreetmap.org` | Optional |
| `LOCALLEAF_OVERPASS_MAX_CONCURRENCY` | `1` | Optional |
| `LOCALLEAF_OVERPASS_MAX_PER_MINUTE` | `30` | Optional |
| `LOCALLEAF_OVERPASS_DAILY_BUDGET` | `300` | Optional |
| `LOCALLEAF_VISITOR_SEARCHES_PER_MINUTE` | `10` | Optional |
| `LOCALLEAF_TRUSTED_PROXY_HOPS` | `0` | See [Trusted proxies](#trusted-proxies) |
| `LOCALLEAF_LOG_LEVEL` | `INFO` | Optional |

Timeouts, cache times and result limits can also be changed. They are listed in [config.py](backend/app/config.py). To use Overpass.ch, put the key in the address: `https://api.overpass.ch/v1/YOUR_API_KEY/interpreter`.

**Web app.** These values are public, because they are built into the files that browsers download.

| Variable | Default | In production |
|---|---|---|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8010` in development | **Required.** The API's https address |
| `VITE_TILE_URL` | OpenStreetMap tiles | Optional |

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Service status |
| `GET /api/locations?q=` | Find a location by name |
| `POST /api/search` | Search for businesses, nearest first |

Errors share one format: `{"error": {"code", "message", "retry_after", "fields"}}`.

## Test

```powershell
cd backend
uv run pytest
uvx ruff check .

cd ../frontend
npm run typecheck
npm run lint
npm test
npm run test:e2e
```

Tests simulate provider responses, so they use no quota. The browser tests need Google Chrome and use port 4175. To add Firefox and WebKit, run `npx playwright install firefox webkit` once, then `npm run test:e2e:all`.

Results for version 1.0.0, run locally on Windows on 30 December 2026:

| Suite | Passed |
|---|---|
| API | 212 |
| Web app unit tests | 67 |
| Browser tests in Chrome, Firefox and WebKit | 72 (24 in each) |
| **Total** | **351** |

The browser tests include automated accessibility checks at six screen widths. Physical devices, Safari itself and screen readers have not been tested.

## Request limits

| Limit | Default |
|---|---|
| Searches per visitor | 10 per minute |
| Overpass requests | 1 at a time, 30 per minute, 300 per UTC day |
| Nominatim requests | 1 per second across all visitors |

Every request sent to Overpass counts, including retries. Cached results do not, although they count towards the visitor limit. When a limit is reached, the API answers with status 429 and `Retry-After`, and the web app shows a countdown.

- Counts return to zero when the API restarts.
- The daily limit is a safeguard. The provider's own monthly count decides when its quota is used up.
- People who share an internet connection share a visitor limit.

### Trusted proxies

`X-Forwarded-For` is ignored by default because anyone can send it. Behind a hosting proxy, visitors may therefore share one limit. To separate them, find the right value for `LOCALLEAF_TRUSTED_PROXY_HOPS` by raising it one step at a time from 1, and after each redeployment checking that:

1. the 11th search within a minute from one network is refused;
2. a search from a different network still works at that moment;
3. the refused network stays refused when it sends an invented `X-Forwarded-For` value.

Keep a value only if all three checks pass. If check 3 fails, the value is too high and must be lowered. If no value passes, use `0`.

## Security and privacy

- The Overpass key stays on the server. It is removed from logs and never appears in responses or in the web app.
- Search text and coordinates are not logged. Visitor addresses are kept briefly in memory as keyed hashes, with a random key created at each start.
- The browser's location is requested only when the user asks for it, and is used only for searching. Coordinates are rounded to about 11 m before they are sent to Overpass.
- Searches cannot alter the structure of provider queries, listing links are checked before they are shown, and only configured origins can call the API from a browser.

## Deployment

LocalLeaf is set up for a limited, non-commercial demonstration, with the API on Render and the web app on Vercel. Neither needs a configuration file in the repository.

| Part | Address |
|---|---|
| Web app | https://localleaf-marketplace.vercel.app |
| API | https://localleaf-api.onrender.com ([status](https://localleaf-api.onrender.com/api/health)) |
| Source code | https://github.com/harshithareddy0008/localleaf-marketplace |

| Setting | Render web service | Vercel project |
|---|---|---|
| Root directory | `backend` | `frontend` |
| Runtime or preset | Python 3 | Vite |
| Install | Part of the build | `npm ci` |
| Build | `uv sync --frozen --no-dev` | `npm run build` |
| Start or output | See below | `dist` |
| Health check | `/api/health` | |
| Variables | `PYTHON_VERSION=3.12.13`, `LOCALLEAF_OVERPASS_URL`, `LOCALLEAF_CORS_ORIGINS` | `VITE_API_BASE_URL` |

Render start command:

```bash
uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-proxy-headers
```

Keep `--no-proxy-headers`. Render's Python environment otherwise tells Uvicorn to trust forwarded addresses from anyone.

Deploy the API first, then the web app with the API's address, then set `LOCALLEAF_CORS_ORIGINS` to the web app's address and redeploy the API. Browser location needs https, which both hosts provide.

## Known limitations

- **Coverage varies.** No results means that nothing matching is mapped, not that nothing exists. Details may be missing or out of date.
- **No ratings, prices or live opening status.** Words such as "best", "cheap" or "open now" are reported as not applied.
- **Some searches are ambiguous.** "Best Thai" finds every Thai place, including one with that name. "Best" beside a word LocalLeaf does not know is treated as part of a business name.
- **Distances are straight lines,** not travel distances.
- **Free services have limits.** The free Overpass.ch plan allows 10,000 requests a month for non-commercial use, without guaranteed uptime. Render's free services sleep after 15 minutes without traffic, take about a minute to wake and are not meant for production. Vercel's Hobby plan is for personal or non-commercial use.
- **One API process.** Running several would need shared storage for limits and caches.

## Data and attribution

- Business, location and map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the Open Database License.
- Locations come from [Nominatim](https://operations.osmfoundation.org/policies/nominatim/), which allows one request per second for the whole application and prohibits autocomplete.
- Map images come from the [OpenStreetMap tile service](https://operations.osmfoundation.org/policies/tiles/), which requires visible attribution and offers no guarantee of availability.
- Businesses come from an Overpass API service: [Private.coffee](https://overpass.private.coffee/) by default, or [Overpass.ch](https://overpass.ch/) with a key.

Keep the attribution visible, and read these policies before you deploy.

## Author

**Pajjuri Harshitha** · [@harshithareddy0008](https://github.com/harshithareddy0008)
