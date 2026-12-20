# DRAFT — KSNDMC Rainfall & Station Data Request Letter

> **STATUS: DRAFT FOR HUMAN REVIEW — NOT SENT.**
> Complete all `[PLACEHOLDER]` fields, place on official institutional letterhead (Shri Madhwa Vadiraja Institute of Technology and Management — SMVITM, Bantakal, Udupi, or your institution), obtain the faculty guide / Head of Department / Principal signature, and email as a signed PDF from an institutional address to **`dmc.kar@nic.in`**.

---

**To:**  
The Director,  
Karnataka State Natural Disaster Monitoring Centre (KSNDMC),  
Major Sandeep Unnikrishnan Road,  
Near Attur Layout, Yelahanka,  
Bengaluru – 560064, Karnataka  
**Email:** `dmc.kar@nic.in`

**Date:** `[DD Month YYYY]`  
**Ref. No.:** `[INSTITUTION/DEPT/REF/YYYY-NN]`

**Subject:** Request for historical and daily telemetric rain gauge (TRG) / telemetric weather station (TWS) data for Karnataka for student academic research project (*FloodPulse*)

---

Respected Sir/Madam,

We are writing from the Department of `[DEPARTMENT NAME]`, `[INSTITUTION NAME, e.g., Shri Madhwa Vadiraja Institute of Technology and Management (SMVITM), Bantakal, Udupi]`, to respectfully request access to KSNDMC rainfall observations and station metadata for an academic, strictly non-commercial student engineering project titled **FloodPulse** (`https://floodpulse-smvitm.duckdns.org`).

### 1. Project Purpose & Academic Scope
FloodPulse is an open, student-built flood and urban-drainage risk research prototype for Karnataka. It displays official warnings issued by IMD and NDMA SACHET alongside transparent, experimental risk indices and shelter-information tools. FloodPulse does **not** issue official warnings and is clearly labelled as an academic prototype unaffiliated with any government disaster-management authority.

Currently, our experimental risk index relies on global numerical weather forecasts (Open-Meteo / ERA5) and coarse `0.25°` (~28 km) gridded climatology, which smooths sharp coastal and Western Ghats rainfall gradients. Access to KSNDMC's Gram Panchayat-level telemetric rain gauge (TRG) and Hobli-level telemetric weather station (TWS) records will allow us to:
1. Evaluate and bias-correct global forecast rainfall against ground-truth Karnataka gauges across Coastal, Malnad, North Interior, and South Maidan regimes;
2. Compute locally accurate daily and sub-daily (hourly) rainfall exceedance percentiles per taluk/zone; and
3. Validate experimental heavy-rainfall and drainage-risk indicators honestly, publishing full error metrics and limitations.

### 2. Data Requested
We kindly request the following datasets for **all 31 districts of Karnataka** under KSNDMC's academic/student research provision:
1. **Station Metadata:** Master list of TRG (Gram Panchayat) and TWS (Hobli) stations with station ID, Gram Panchayat / Hobli / Taluk / District names (and LGD codes if available), latitude, longitude, and operational start/end dates.
2. **Historical Rainfall Records (`2015–present`, or longest available digital archive):**
   - Gram Panchayat-wise daily realised rainfall (CSV/Excel); and
   - Sub-daily (15-minute or hourly) TRG/TWS rainfall totals, particularly for heavy-rain monsoon periods (June–October) to calibrate hourly urban-drainage intensity thresholds.
3. **Ongoing Daily Realised Rainfall (optional, if a structured academic feed/portal login is available):** Access method for daily GP-wise realised weather reports during the monsoon research period.

### 3. Non-Commercial Use, Attribution & Data Governance
We formally undertake that:
- The data will be used **exclusively for academic research, validation, and non-commercial educational demonstration**;
- Raw KSNDMC station records will **not** be redistributed publicly or used for any commercial product without separate written permission;
- KSNDMC will be prominently credited as the authoritative source in all project documentation, UI attribution panels, and academic reports;
- All derived indicators will carry explicit disclaimers distinguishing them from official IMD/KSNDMC advisories; and
- We are happy to share our validation methodology, bias-correction findings, and evaluation reports back with KSNDMC upon completion.

We have attached `[optional: Project Brief / Institutional ID / Bonafide Certificate]` for your reference. We would be grateful if you could advise us on the required formal application form, data-sharing agreement, or transfer procedure.

Thank you for your time and for maintaining Karnataka's exemplary weather-monitoring network.

Yours faithfully,

| | |
|---|---|
| **Student Lead:** `[STUDENT FULL NAME]` | **Faculty Guide:** `[FACULTY GUIDE NAME & DESIGNATION]` |
| **USN / Roll No.:** `[USN]` | **Department:** `[DEPARTMENT NAME]` |
| **Email:** `[STUDENT INSTITUTIONAL EMAIL]` | **Email:** `[FACULTY INSTITUTIONAL EMAIL]` |
| **Phone:** `[PHONE NUMBER]` | **Signature & Seal:** `_______________________` |

**Forwarded & Recommended by:**  
`[HEAD OF DEPARTMENT / PRINCIPAL NAME & DESIGNATION]`  
`[INSTITUTION NAME]`  
**Signature & Institutional Seal:** `_______________________`

---

### Immediate No-Wait Starting Point (While Awaiting KSNDMC Response)
While this request is pending, engineers can begin immediately with public KSNDMC-attributed CSVs already mirrored on OpenCity CKAN (`https://data.opencity.in`, KSNDMC organisation — district/taluk/hobli annual rainfall CSVs 2020–2025 and station lists) and daily realised reports on `https://ksndmc.org` (subject to verifying exact terms/redistribution rules before ingestion in WS6).
