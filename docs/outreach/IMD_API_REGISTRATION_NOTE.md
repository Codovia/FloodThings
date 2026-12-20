# IMD Official API Registration Note (Human Action Required)

> **STATUS: DRAFT / ACTION GUIDE — REQUIRES HUMAN REGISTRATION & STATIC IP CONFIRMATION.**

---

## 1. Why This Note Exists
FloodPulse currently ingests IMD 5-day district warnings and 3-hour district nowcasts from IMD's public GeoServer WFS endpoint (`https://reactjs.imd.gov.in/geoserver/wfs`, see `backend/app/official.py:44-48`). Moving to (or pairing with) IMD's official REST API (`https://api.imd.gov.in/api/v1/districtnowcast` and `/api/v1/districtwarning`) provides a documented, versioned JSON contract with colour-coded categories — **but IMD binds every `X-API-KEY` to a static public IP address.**

---

## 2. Phase 0 Static-IP Finding (Blocker to Verify First)

Verified on `2026-12-20`:
- `dig +short floodpulse-smvitm.duckdns.org` → **`16.176.0.72`**
- `dig -x 16.176.0.72 +short` → **`ec2-16-176-0-72.ap-southeast-2.compute.amazonaws.com.`** (AWS EC2, Sydney region `ap-southeast-2`)
- `curl -sI https://floodpulse-smvitm.duckdns.org/` → **timed out (15 s)** — live reachability is currently unverified (instance may be stopped or firewalled).
- Repository hosting docs (`docs/AWS_HOSTING.md:22,31`) specify AWS Lightsail in Mumbai (`ap-south-1`) with a Lightsail Static IP, and `docs/AZURE_HOSTING.md:33` specifies an Azure Static Public IP — neither matches `ap-southeast-2`.

**Hard constraint:** Do **not** submit an ephemeral EC2 public IP to IMD. If the instance stops/starts or moves regions, the IP changes and the IMD `X-API-KEY` will stop working until re-registered.

### Operator Check Needed Before Registering
1. Log in to the AWS Console (or Azure Portal if migrating) and check whether `16.176.0.72` is an attached **Elastic IP / Static IP** or an ephemeral public IP.
2. Decide the permanent production host/region (e.g. keep `ap-southeast-2` with an Elastic IP, move to Lightsail/EC2 `ap-south-1` Mumbai with a Static/Elastic IP, or move to Azure Central India with a Static IP).
3. Verify outbound egress IP from the production container itself:
   ```bash
   curl -4 -s https://ifconfig.me
   ```
   Confirm this IP is static and matches the IP you will register with IMD.

---

## 3. IMD API Registration & Auth Procedure (Once Static IP Is Confirmed)

1. **Portal registration:** Visit `https://api.imd.gov.in/public` and register an account/application for academic/public-interest use (FloodPulse, Karnataka).
2. **Bind static public IP:** Enter the confirmed static IPv4 egress address of the production server during API key registration.
3. **Request access to endpoints:**
   - `GET https://api.imd.gov.in/api/v1/districtnowcast` (3-hourly category-coded district nowcasts)
   - `GET https://api.imd.gov.in/api/v1/districtwarning` (5-day colour-coded district warnings)
4. **Authentication mechanics (to be implemented in WS6 once credentials exist):**
   - Store `IMD_API_KEY` (and registration username/password or client secret, if required by IMD's OAuth flow) strictly in `deploy/.env` — **never** commit to Git or pass to Vite.
   - Obtain short-lived JWT bearer tokens via `POST https://api.imd.gov.in/api/oauth/token.php` (**1-hour expiry**; refresh proactively before expiry, never log tokens).
   - Send both `X-API-KEY` and `Authorization: Bearer <jwt>` on API requests, keeping strict 8–10 s timeouts, circuit breakers, and "as issued" verbatim display.

---

## 4. Fallback Decision If Static IP Is Not Available / While Waiting
If the production host cannot maintain a fixed static public IP (or while IMD registration approval is pending):
- **Keep `backend/app/official.py`'s existing IMD GeoServer WFS integration (`reactjs.imd.gov.in/geoserver/wfs`)** as the documented active fallback — it already fetches both `imd:district_warnings_india` (5-day warnings) and `imd:NowcastWarningDistrict` (3-hour nowcasts) in structured GeoJSON without IP whitelisting, using the pinned eMudhra `emSign Root CA - G1` certificate (`backend/app/certs/emsign-root-ca-g1.pem`).
- Record the final status (`active` / `requested` / `blocked on static IP`) in `DATA_SOURCES.md` during WS6.
