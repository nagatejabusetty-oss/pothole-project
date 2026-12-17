---
paths:
  - "frontend/**"
---

# Frontend rules (React + Leaflet + Recharts)

One React app, three role views. API list: `.claude/rules/backend.md`.

## Stack
- Vite + React + React Router + **Tailwind CSS**. Function components and hooks.
- Not Next.js: the app is behind login (no SEO need), and a static build is simpler to serve
  from Caddy on every server behind the load balancer.
- Icons: `lucide-react`. Charts: Recharts. Map: react-leaflet.
- API base URL from `VITE_API_URL`: local `http://localhost:4000`, production `/api` (AWS, same
  domain, set in `frontend/Dockerfile`). Never hard-code a URL. Deploy details: `docs/DEPLOY.md`.
- One `api.js` helper adds the JWT header and sends the user to `/login` on 401.
  Store the token in `localStorage`.

## Look and feel: dark theme
- Dark only. Background `slate-950`, cards `slate-900` with `border-slate-800`, text `slate-100`,
  muted text `slate-400`, primary buttons `amber-500` with dark text (road / warning feel).
- Severity: low = `yellow-400`, medium = `orange-500`, high = `red-500`. Always add a text badge
  too (never colour only). Status badges: one colour per status, same everywhere.
- Map: dark tiles so it matches the theme: OpenStreetMap tiles + CSS invert filter (`.dark-tiles`), credit OSM. (CARTO now needs an API key: changed 17 Dec.)
- Rounded corners (`rounded-xl`), soft shadows, enough spacing. Font: system font stack.
- Text contrast at least 4.5:1. Visible focus rings for keyboard users.
- Put colours in `tailwind.config.js` theme (e.g. `severity.low`) so they are changed in one place.

## Responsive: a different layout for each user type
| user | main device | layout |
|---|---|---|
| driver | phone (360-430 px wide, small and big phones) | mobile-first, one column, bottom nav, big buttons (min 48 px tall), map fills the screen |
| inspector | phone in the field, sometimes laptop | phone: list -> detail pages; laptop (`lg:`): list + map side by side |
| admin | laptop (1280 px+) | left sidebar, cards in a grid, map + table side by side; on a phone the sidebar becomes a menu button |
- Build phone first, add `sm:` / `md:` / `lg:` / `xl:` for bigger screens.
- Test widths: 360, 390, 430 (phones), 768 (tablet), 1280 and 1536 (laptops).
- No sideways scrolling on any page. Tables become cards on phones.
- Respect phone safe areas (notch): `env(safe-area-inset-*)`.

## Pages
API calls: use ONLY routes listed in `docs/API_ROUTES.md`, with the bodies and errors shown there.
If a page needs a route that is missing, ask for it on the backend first; do not guess.

```
/login, /register            everyone (register = driver)
/drive                       driver
/inspect, /inspect/:id       inspector
/admin                       admin dashboard
/admin/potholes/:id          admin pothole detail
/admin/users, /admin/settings
```
After login, send the user to the page for their role. Hide links the role cannot use.

## Driver view (`/drive`) - phone browser
- Pick vehicle (first time: add one). Big Start trip / Stop trip button.
- While driving: read `DeviceMotionEvent` + `navigator.geolocation.watchPosition`.
  - `ax ay az` = `event.acceleration` (without gravity).
  - `grav_*` = `accelerationIncludingGravity - acceleration`.
  - `gx gy gz` = `rotationRate` converted from deg/s to rad/s (beta->x, gamma->y, alpha->z).
  - Record `t` (ms) for every sample. Do not assume 100 Hz; the server resamples.
- Every 120 s send one batch to `POST /trips/{id}/batches` with an increasing `seq`.
  If it fails, keep it in a queue and retry later with the same `seq` (safe on the server).
- Show: trip time, batches sent / waiting, last upload status, GPS ok yes/no.
- Map of confirmed potholes within 10 km of the user (refresh each minute), and a warning banner +
  short beep when one is within 300 m ahead.
- Motion sensors need HTTPS on a phone and a "Allow motion" button tap on iPhone. Show a clear
  message if sensors are missing or blocked. Keep the screen awake (Wake Lock API) during a trip.
- Tell the driver the phone must be fixed in a holder (not in a pocket).

## Inspector view (`/inspect`)
- Queue of potholes assigned to me (oldest first) + map. Detail: location, vehicles count,
  reports over time chart, severity level, "Open in Google Maps" link.
- Form: Real / Fake, observed level, notes -> `POST /potholes/{id}/inspections`.
- Button "Mark fixed" for repair_scheduled potholes.

## Admin view (`/admin`)
- Top cards (within 10 km of the admin's location, or a point clicked on the map):
  total potholes, by status, by severity, vehicles affected, pending inspections.
- Map with all potholes (detected = grey) + filter by status. Table below (sortable).
- Detail page: stats, Recharts line chart of severity over time by speed band (label simulated data
  "simulated"), reports list, inspections, status history timeline.
  Actions: assign inspector, schedule repair (date), mark fixed.
- Notifications bell with unread count (poll every 10 s).
- Users page (create inspector/admin, deactivate). Settings page (threshold etc.).

## General
- Every list/map: one short message each for loading, empty and error.
- Confirm before status changes. Show the server error text if one fails.
- No model accuracy numbers in the UI.
- Keep it demo-ready for the video: clear title, simple words, big buttons on the phone.
- Tests: Vitest + React Testing Library, see `docs/BUILD_PLAN.md` phases 5-7.
