# Camera-based route starting point

The target inside the From field opens the rear-camera capture picker on supported phones (an image picker on desktop). A compressed photo is matched against this campus's panorama faces. A successful match becomes `Your location · Scan N`; the viewer moves there and uses that scan as the route origin, preserving the destination and accessibility choice.

This estimates a nearby **scan position**, not a precise physical device pose. It is not continuous tracking or calibrated 6DoF VPS. Real on-site photos under changing lighting need field validation. Low-detail, geometrically inconsistent, and competing distant/floor matches are rejected. Photos remain in memory and are not stored.

## Local setup

Python needs OpenCV, NumPy and Pillow. The hosted requirements additionally include Flask and Gunicorn. The prepared development index is under `platform/var/data/` and is intentionally ignored by Git.

Run these in separate terminals:

```sh
npm run dev:photo-locator --prefix dashboard
npm run dev --prefix dashboard
```

GCU uses locator port 8792 and dashboard 3002. UNCC uses locator port 8793 and dashboard 3001. Each dashboard proxies `/api/photo-localize` to its own service. The existing read-only application API is unchanged.

To rebuild an index from local source assets:

```sh
python3 platform/photo_locator/server.py --build \
  --building CAMPUS --assets /path/to/assets --index /path/to/index.npz
```

`CAMPUS` is `gcu` or `uncc-main-campus`. The builder accepts `scans.json` or `meta.json`. When replacement panoramas include `registration.json`, it uses original mesh coordinates by scan ID. GCU has 990 scans; UNCC has 3,668.

## Shared hosting after pushing

Deploy **one free Python web service** from the GCU repository using `deployment.json`. Its `maps.json` registry includes GCU and UNCC, with separate index manifests from the existing NavMe 2.0 storage bucket. The build verifies the downloads and prepares disk-backed arrays plus a compact lookup index. At runtime it retains only one active campus matcher; requests specify the `building` slug. No app database settings change.

1. Push the shared-service commit manually. Render auto-deploys the linked `main` branch.
2. Verify `/health` returns both campus slugs in `maps`.
3. Set **both static sites'** `VITE_PHOTO_LOCATE_URL` to the actual shared service's `https://.../localize` URL and rebuild them.
4. Add any custom frontend origins to `PHOTO_ALLOWED_ORIGINS`; wildcard origins are rejected.
5. For a new map, generate and upload its index, add its slug/manifest URL to `maps.json` (or the `PHOTO_MAPS` JSON environment variable), and redeploy the matching service. Unknown slugs are rejected; the browser cannot supply arbitrary index URLs.

No index downloads or feature matching run in the phone's browser. Photos are processed in memory, request size/rate are bounded, and one job is admitted at a time. This free deployment is a trial: it can sleep after inactivity, first requests can time out during wake-up, and resource/concurrent-user performance must be measured on Render. Local timing is not a production guarantee.

The generated matching data is ignored by Git. A static-site-only push cannot provision the Python service. If no HTTPS endpoint is configured, manual starting-point selection remains available.

## Validation

Cropped, brightness-adjusted and recompressed panorama samples matched their source scan IDs. Blank photos were rejected. Hosted dependency tests cover health, CORS preflight, wrong-origin rejection, wrong-campus rejection and matching. Viewer regression tests cover scan selection, floor-safe fallback, retaining the destination and discarding stale results. These are reference-image checks, not a field-accuracy guarantee.

## Live-photo matcher (optional; GCU local validation)

`learned.py` uses pinned XFeat features and LighterGlue verification. It searches
all indexed campus views, verifies distributed geometric correspondences, and
rejects competing rooms/floors. It estimates an existing scan location, **not a
6-DoF phone pose**. No visitor photo is added to the reference index.

The previous ORB index was tested on panorama-derived images and failed the
provided live MacPannel photo. The learned matcher identified scan 259 near
MacPannel 3 through the localhost viewer proxy, including JPEG recompression;
a darker photo variant also matched, a blank image was rejected, and the existing
scan-760 panorama still matched. These are limited regression samples, not a
campus-wide accuracy evaluation. More independently labeled phone photos are
needed before claiming production VPS reliability.

Install `requirements-learned.txt` into a separate virtual environment. Obtain
XFeat checkpoints from the pinned revision in `vendor/xfeat/NOTICE.md`, then build:

```sh
python platform/photo_locator/build_learned.py \
  --reference-index platform/var/data/gcu-photo-index.npz \
  --assets /path/to/gcu/assets --weights-dir /path/to/xfeat/weights \
  --output platform/var/data/gcu-live.npz
```

Use `shared.prepare(index, directory, 'gcu')` to prepare the archive for runtime.
A prepared local index is currently at `platform/var/data/gcu-live-index` (ignored
by Git). Start it using the Python environment containing learned dependencies:

```sh
python platform/photo_locator/server.py \
  --index platform/var/data/gcu-live-index --port 8792
```

The GCU Vite `/api/photo-localize` proxy already targets this port. Both the local
HTTP server and shared Flask API preserve RGB for learned matching; ORB keeps its
existing grayscale input. Existing `maps.json` manifests and base requirements
remain unchanged, so pushing code alone does **not** activate learned matching in
production or change UNCC's matcher.

For hosted activation, first validate resources on the target Linux runtime, then
package/upload the learned archive with `artifact.py`, set GCU's registry manifest
to that archive, and install `requirements-learned.txt` in the service build. Use
the CPU-only Torch distribution on Linux to avoid unused CUDA dependencies.
Measured local peak memory was about 509 MiB for the compact learned test process,
without full hosting overhead. The initial configuration peaked around 594 MiB.
This is not a safe fit for the current 512 MB free service. No paid service change
has been made. Local endpoint timing (~0.9–1.1 seconds) is not a hosted SLA.

Tests: `PYTHONPATH=platform/photo_locator python -m unittest discover -s platform/photo_locator/tests`.
