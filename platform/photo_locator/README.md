# GCU camera starting point

The target button in the From field opens the rear-camera capture picker on supported phones (a file picker on desktop). A compressed photo is matched on the local service against GCU's panorama cube faces. The viewer uses the matched scan as a named route origin and preserves the destination and route accessibility setting.

This estimates a nearby **scan position**, not an exact physical device pose. It is not GPS, continuous tracking, or calibrated 6DoF VPS. On-site phone photos under different lighting still need field validation. Low-detail, geometrically inconsistent, and competing distant/floor matches are rejected.

## Local setup

Requires Python with OpenCV, NumPy and Pillow. The development environment used OpenCV 5.0.0, NumPy 2.5.3 and Pillow 12.3.0.

From the repository root, build the index once (repeat when GCU panoramas change):

```sh
python3 platform/photo_locator/server.py --build \
  --assets ../navme-maps/admin/buildings/gcu-omr/assets \
  --index platform/var/data/gcu-photo-index.npz
```

Start the matching service, then run the dashboard as usual:

```sh
npm run dev:photo-locator --prefix dashboard
npm run dev --prefix dashboard
```

The first command stays running. Use separate terminals. The dashboard proxies `/api/gcu-localize` to `127.0.0.1:8792/localize`. `http://127.0.0.1:8792/health` reports readiness. The existing read-only application API, Supabase databases, and storage configuration are unchanged.

The generated index is ignored by Git. Photos are processed in memory and are not saved. Requests are size-limited and processed one at a time. Busy requests return 429 rather than accumulating.

## Hosted site

The Render static site cannot run this Python process. Hosting needs a separate matching service with the index, HTTPS, appropriate origin/request controls, and a same-origin `/api/gcu-localize` proxy, or `WF_CONFIG.photoLocateUrl` pointing to the service with CORS configured. The included HTTP server binds to loopback for local development only; it is not a public production deployment.

Do not point a hosted browser at localhost. Until that service is deployed, hosted camera location remains unavailable and manual starting-point selection still works.

## Checks

Three cropped, brightness-adjusted, recompressed reference images (scans 0, 400 and 760) matched their correct scan IDs through the local dashboard proxy. A blank image was rejected. These synthetic checks do not establish accuracy for real phone photographs.
