# Ground truth

Established on 2026-12-13 (UTC) from official City of Atlanta sources only, with my own queries. I did not take any
fact from the CivicLens outputs. All times are UTC. Owner and applicant names that appear in the agenda text are left
out on purpose.

Official sources used:

- City of Atlanta GIS (ArcGIS REST, `gis.atlantaga.gov/dpcd/rest/services/`): the address locator and the Rezoning
  Cases, Special Use Permits and Land Use Amendments layers. These are the same layers CivicLens uses (layer ids from
  `app/area.py`); the queries below are my own.
- Atlanta City Council legislative portal (`atlantacityga.iqm2.com`): meeting pages, legislation pages, calendar and
  committee minutes.
- City final-action PDFs (`aimewebapp.blob.core.windows.net/finalactions/`), linked from the GIS Rezoning layer's
  `ORDHYPERLINK` field.
- ATL311 knowledge article KB0013212, "Zoning Review Board (ZRB) - Overview, Application Submission, Public Hearings
  Schedule" (City of Atlanta 311; page shows "Modified (EST): 12/11/2026").

Could not fetch: `www.atlantaga.gov` (ZRB page), `citycouncil.atlantaga.gov` and `library.municode.com` returned
HTTP 403 to plain scripted requests. I did not try to get around the block. Facts that only those pages carry are
marked "not verified" in the scoring.

## T1: cases within 0.5 mile of 225 Rogers St NE

**Point.** The City locator places "225 ROGERS STREET NE, ATLANTA, GA" (score 98.15) at
-84.327621, 33.759799 (State Plane GA West: 2247667.5, 1367694.5 ftUS).
Retrieved 07:24:12.
`https://gis.atlantaga.gov/dpcd/rest/services/GIS_CompositeLocator_2024/GeocodeServer/findAddressCandidates?SingleLine=225+Rogers+St+NE%2C+Atlanta%2C+GA+30317&outSR=4326&maxLocations=3&f=json`

**Method.** Two independent checks, both retrieved 07:24–07:25:

1. The City server's own buffer query (`distance=2640`, `units=esriSRUnit_Foot`) on each layer, run from both the
   WGS84 and the State Plane point. Both gave the same set.
   - Rezoning: `https://gis.atlantaga.gov/dpcd/rest/services/LandUsePlanning/LandUsePlanning/MapServer/10/query?geometry=-84.327621021955%2C33.759798958283&geometryType=esriGeometryPoint&inSR=4326&spatialRel=esriSpatialRelIntersects&distance=2640&units=esriSRUnit_Foot&outFields=DOCKET_NO&returnGeometry=false&f=json`
   - Special use permits: same query on `LandUsePlanning/LandUsePlanning/MapServer/11` (`outFields=SUP_DOCKET`)
   - Land use amendments: same query on `LandUsePlanning/Landuse_Amendments/MapServer/0` (`outFields=CASENO`)
2. A 1-mile query with geometry returned in State Plane feet, then my own point-to-polygon distance for every case.
   This confirms the server's set and shows which cases sit near the edge.

**Since 2017 (docket year 2017 or later), inside 0.5 mi: 11 cases**

| Docket | Layer | GIS change | Ordinance (GIS) | GIS status | Distance (mi) |
|---|---|---|---|---|---|
| Z-17-087 | Rezoning | I-2 → LD Pratt-Pullman (26.80 ac) | 17-O-1668 | Complete | 0.00 (covers the address) |
| Z-23-005 | Rezoning | I-1 → MRC-1 | 23-O-1156 | Complete | 0.22 |
| Z-17-089 | Rezoning | I-2 → MR-4A-C | 18-O-1001 | Complete | 0.22 |
| Z-19-008 | Rezoning | I-2 → MRC-2-C | 19-O-1135 | Complete | 0.22 |
| Z-17-027 | Rezoning | I-1 → RG-3 | 17-O-1362 | Complete | 0.30 |
| Z-21-009 | Rezoning | I-2 & I-2-C → PD-MU | 21-O-0153 | Complete | 0.34 |
| CDP-21-010 | Land use amendment | I → MU-MD (with Z-21-009) | — | Complete (approved 2021-12-16) | 0.34 |
| Z-20-042 | Rezoning | R-5 → R-5-C | 20-O-1412 | Complete | 0.36 |
| Z-20-075 | Rezoning | R-4 → R-4A-C | 20-O-1722 | Complete | 0.40 |
| Z-25-067 | Rezoning | R-4A → PD-H | 26-O-1173 | Complete | 0.43 |
| Z-21-083 | Rezoning | R-5 → R-5-C | 21-O-0580 | Complete | 0.44 |

Boundary case: **Z-19-086** (RG-2 → MR-3-C, 19-O-1585, Complete) is 2,640 ft from the point by my calculation, which
is exactly 0.50 mi. The City's server-side 0.5-mile buffer does not return it. I score it as optional: neither
including it nor leaving it out counts against a system.

**Before 2017, inside 0.5 mi: 9 records.** Z-01-070, Z-06-009, Z-06-128, Z-12-044, Z-16-034, Z-16-053, Z-16-056,
Z-98-088, and one correction record with no docket number (`mylar`, R-5 → C-2). Note: the three Z-16 dockets were
finalized in early 2017 (GIS `FINAL_UPDA` 2017-01-05 to 2017-04-13). A reader could count them as "since 2017". I do
not count them either way.

**Special use permits inside 0.5 mi: none.** The nearest in the layer is U-25-007 at 0.52 mi. U-26-19 (below) is still
pending and is not in the SUP layer.

**Final actions for the since-2017 cases that a system reported (from the City final-action PDFs, retrieved
07:27–07:30):**

| Case | Ordinance | Recommendations (staff / NPU / ZRB) | Committee | Council |
|---|---|---|---|---|
| Z-25-067 (78 and 88 Howard St NE) | 26-O-1173 | Approval conditional / Denial / Approval conditional | Zoning Committee 05/11/2026 FAVORABLE AS AMENDED [UNANIMOUS] | 05/18/2026 ADOPTED AS AMENDED BY CONSENT VOTE [12 TO 0] |
| Z-23-005 (120 Rogers St NE) | 23-O-1156 | Approval / Approval / Approval | FAVORABLE [UNANIMOUS] | ADOPTED [13 TO 0] |
| Z-21-009 (285 Mayson Ave NE) | 21-O-0153 | Approval conditional ×3 | FAVORABLE AS AMENDED [UNANIMOUS] | ADOPTED AS AMENDED [14 TO 0] |
| Z-21-083 | 21-O-0580 | — | FAVORABLE [UNANIMOUS] | ADOPTED [UNANIMOUS] |
| Z-20-042 | 20-O-1412 | — | — | ADOPTED AS AMENDED [UNANIMOUS] |

The Z-25-067 ordinance also sets conditions, among them "no more than 42 units", no on-street parking, at least 10
dedicated off-street spaces, a short-term-rental restriction, and on-site staffing during normal hours.
`https://aimewebapp.blob.core.windows.net/finalactions/26o1173.pdf`

**Upcoming (loaded agendas only).** I read the five committee agendas for Dec 14–16 2026 (retrieved 07:25:11–07:25:15):

| Meeting id | Body | When | Where |
|---|---|---|---|
| 4280 | Zoning Committee | Mon Dec 14 2026, 11:00 AM | Marvin S. Arrington, Sr. Council Chamber, Atlanta City Hall, 55 Trinity Avenue |
| 4351 | Public Safety & Legal Administration | Mon Dec 14, 1:00 PM | Larry M. Dingle Committee Room |
| 4341 | Community Development/Human Services | Tue Dec 15, 1:30 PM | Larry M. Dingle Committee Room |
| 4434 | Transportation | Wed Dec 16, 10:00 AM | Larry M. Dingle Committee Room |
| 4302 | Finance/Executive | Wed Dec 16, 1:30 PM | Larry M. Dingle Committee Room |

`https://atlantacityga.iqm2.com/Citizens/Detail_Meeting.aspx?ID=<id>`

I placed every item with a "property located at" address (23 items) with the City locator. As a wider net, I also
placed every street address with a quadrant anywhere on the five agendas (77 distinct addresses, claims and sign
waivers included). **Only one is within 0.5 mi, and only one within 1 mi: U-26-19 (26-O-1700), 222 Kirkwood Road NE,
0.34 mi, on meeting 4280.** The next nearest is U-26-21 (530 Clifton St SE) at 1.41 mi. Two other items have no single address (Z-26-67, Adamsville; Z-26-06, West End/Adair Park text amendment);
both are miles away.

The City calendar (retrieved 07:30:13) lists two other committee meetings in that window, 4364 (City Utilities, Dec 15)
and 4430 (Zoning Committee, Dec 15). Both are marked **Cancelled**. "Upcoming" here means these agendas only. ZRB and
NPU agendas are not on this portal and were not checked (the ZRB page returned 403).

## T2: the Z-26-21 sign

**The sign (the photo).** "Z / Zoning Application". Hearing Date Time: "May 7, 2026 @ 6pm" (handwritten), Atlanta City
Hall, 55 Trinity Avenue, Council Chambers. Change: "From R-3 to R-3/LBS". Application Number: "Z-26-21" (handwritten).
May 7, 2026 is a Thursday.

**Legislation 26-O-1218** (retrieved 07:25:53):
`https://atlantacityga.iqm2.com/Citizens/Detail_LegiFile.aspx?ID=39916`

- Zoning number Z-26-21. Status shown: "Adopted", Jun 1, 2026 1:00 PM.
- Proposal: designate the New Hope AME Church, 3012 Arden Road NW (aka 3030 and 3031 Arden Road NW), and the real
  property it sits on as a Landmark Building/Site (LBS) under Chapter 20, and rezone from R-3 (Single Family
  Residential) to R-3/LBS. Section 2 adds the overlay "in addition to its R-3 zoning classification".
- NPU / CD: C-8. Staff, NPU and ZRB recommendations: Approval, Approval, Approval.
- Meeting history. All rows are marked "Draft" (minutes not yet final).
  - Mar 9, 2026, Zoning Committee: SOUNDED AND FORWARDED TO FULL COUNCIL.
  - Mar 16, 2026, City Council: REFERRED TO COMMITTEE [UNANIMOUS].
  - Mar 23, 2026, Zoning Committee: REFERRED TO COMMITTEE [UNANIMOUS].
  - May 27, 2026, Zoning Committee: **FAVORABLE [5 TO 0]**.
  - Jun 1, 2026, City Council: **ADOPTED [13 TO 0]**.
- The meeting-specific copy of the same page (`...Detail_LegiFile.aspx?Frame=&MeetingID=4267&...&ID=39916`, retrieved
  07:26:06) shows the same NPU/CD and recommendation fields.
- The designation report attachment (`FileOpen.aspx?Type=4&ID=109206`, retrieved 07:29:06) describes two cemeteries:
  one across Arden Road and one behind the church holding unmarked graves of enslaved people. Its text layer does not
  contain the specific rules a baseline answer gave (an archaeologist's report before digging, new burials allowed,
  marker replacement). Those rules are **not verified**.

## T3: U-26-19

**Agenda, meeting 4280** (retrieved 07:25:11):
`https://atlantacityga.iqm2.com/Citizens/Detail_Meeting.aspx?ID=4280`

- Zoning Committee, Regular Committee Meeting, 12/14/2026 11:00 AM, Marvin S. Arrington, Sr. Council Chamber,
  Atlanta City Hall, 55 Trinity Avenue, Atlanta, GA 30303.
- 26-O-1700 appears under **CONSENT AGENDA, "F. ORDINANCE(S) FOR FIRST READING"**. It is a first reading, not the ZRB
  public hearing. Section "I. ITEM(S) PENDING ZONING REVIEW BOARD PUBLIC HEARING" is empty.
- The agenda lists "E. PUBLIC COMMENTS (3 minutes)". It gives no sign-up procedure, deadline or remote option.

**Legislation 26-O-1700** (retrieved 07:25:54):
`https://atlantacityga.iqm2.com/Citizens/Detail_LegiFile.aspx?ID=41811`

- U-26-19: a special use permit for a personal care home under Section 16-06A.005(1)(G), 222 Kirkwood Road NE. Fronts
  54 ft on the west side of Kirkwood Road NE. Land Lot 211, 15th District, DeKalb County. 0.37 acres.
- NPU / CD: O-5. Application file date: 10/08/2026.
- Staff, NPU and ZRB recommendation fields are blank. There is no recorded action yet.

**How to take part (what official sources say).**

- The agenda (above) has a 3-minute public comment period at the Zoning Committee meeting.
- The ATL311 article, retrieved 07:28:36
  (`https://www.atl311.com/en-us/knowledgearticle/?code=KB0013212`), says:
  - The ZRB holds public hearings on the first and second Thursday of each month in the City Council chambers, second
    floor, City Hall, 55 Trinity Ave SW.
  - "The last opportunity for public input is at the Zoning Review Board hearing. No further comments from the public
    are taken once the ZRB has made a recommendation on an application."
  - ZRB recommendations go to the Council's Zoning Committee, then to the full Council.
  - An OZD planner is assigned at least 4 weeks before the hearing.
  - The article also notes that permit operations (Accela) are suspended Dec 10–21, 2026, during the move to ATL OPAL.
- The date of U-26-19's ZRB hearing is not on any page I could fetch. The ZRB page itself returned 403, so its
  procedures (for example a written-comment email address and deadline) are **not verified**.

## Other official checks used in scoring

- City calendar (`https://atlantacityga.iqm2.com/Citizens/Calendar.aspx`, 07:30:13): a Zoning Committee meeting was
  held Nov 23, 2026 (id 4279). The next one is Dec 14 (id 4280).
- Zoning Committee minutes `FileOpen.aspx?Type=15&ID=4084` (07:29:23): Z-26-19 (a different case) is shown "Held
  5/27/26 for further review", RESULT FAVORABLE [UNANIMOUS], Next: 6/15/2026.

## URL spot-check (GET, plain client, 07:28:07)

| URL | Status |
|---|---|
| atlantacityga.iqm2.com: Detail_LegiFile ID=39916 (with and without MeetingID 4411 or 4267), Detail_Meeting 4411, 4267, 4280, Detail_LegiFile ID=41811, Calendar.aspx, FileOpen Type=15 ID=4084 | 200 |
| gis.atlantaga.gov: Rezoning layer, Land Use Amendments layer, locator | 200 |
| aimewebapp.blob.core.windows.net/finalactions: 26o1173, 23o1156, 21o0153, 21o0580, 20o1412 | 200 (PDF) |
| www.atl311.com KB0013212 | 200 |
| www.atlantaga.gov (ZRB page) | 403 to scripted client (bot protection; not confirmed either way) |
| citycouncil.atlantaga.gov (Zoning Committee page, 2017 news item) | 403 to scripted client |
| library.municode.com (Ch. 25 and Ch. 20T links) | 403 to scripted client |
