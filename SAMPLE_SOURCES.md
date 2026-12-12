# Sample image sources

Every sample is either a **real published photo** (with the page it came from and a hash check) or a **labelled recreation**.
Files live in `demo/samples/` (git-ignored); this list and `app/static/sample-sources.json` are committed.

How they were found: Google Images, query `City of Atlanta rezoning sign "Zoning Review Board" public hearing sign` (Dec 12 2026).

**How we proved each one is real.** We re-downloaded the published image and compared its SHA-256 hash with our file.
- **SaportaReport and the two Dezeen templates** are byte-identical to what the publishers serve today.
- **The six `dezeen_col_*` files** differ from what Dezeen serves today because Cloudflare now sends a recompressed copy. Its response header `cf-polished: ok, orig_size=N` reports the original's byte size, and N equals our file's size exactly, so ours is the original upload.

## Real photos

| File | Shows | Source page (published) | Direct image | Credit | Check |
|---|---|---|---|---|---|
| `z-26-21_sign_crop_1400.jpg` (gallery, featured) | **A real posted 'Z / Zoning Application' sign, filled in by hand:** Application Number Z-26-21, Change "From R-3 to R-3/LBS", Hearing "May 7, 2026 @ 6pm", New Hope AME Church, Arden Rd NW, Buckhead. Photographed still posted in Sept 2026 | [WABE: 157 years later, one of Buckhead's last Black communities finally recognized as a historical landmark](https://www.wabe.org/157-years-later-one-of-buckheads-last-black-communities-finally-recognized-as-a-historical-landmark/) (2026-09-17) | [original 4000×3000](https://imagedelivery.net/NnAlC-9876HVVqBQoPI2BA/www.wabe.org/2026/09/IMG_9925.jpg/w=4000,h=3000) | Photo: DorMiya Vance / WABE | Original (4000x3000, 1,288,743 bytes, sha256 fb6f9716…25fb) is byte-identical to WABE's published copy at the image URL, re-fetched 2026-12-12. This gallery file is a 1026x1400 crop of that original |
| `carey-park-Z-sign-2018-saportareport.jpg` | A real City of Atlanta 'Z / Zoning Application' notice staked in a Carey Park front yard (NW Atlanta), beside a 'We Buy Houses' sign | [SaportaReport: Atlanta may turn to zoning to spark affordable homes, renew a neighborhood](https://saportareport.com/atlanta-may-turn-to-zoning-to-spark-affordable-homes-renew-a-neighborhood/columnists/david/) (2018-05-07) | [image](https://i0.wp.com/saportareport.com/wp-content/uploads/2018/05/Carey-Park-boarded-house-e1525720329661.jpg) | File/Credit: David Pendered (SaportaReport) | Byte-identical to the publisher's image URL (re-downloaded 2026-12-12). Embedded Apple color profile, consistent with an iPhone photo |
| `template-U-special-use-permit-dezeen.jpg` | Official 'U / Special Use Permit' sign design on a brick wall (fields blank) | [Dezeen: Matchstic reworks Atlanta's zoning signs to make them more readable](https://www.dezeen.com/2017/09/03/matchstic-reworks-atlanta-zoning-signs-make-them-readable-graphic-design/) (2017-09-03) | [image](https://static-2026.dezeen.com/uploads/2017/09/atlanta-department-city-planning-matchstic-design-poster_dezeen_2364_col_5-1704x1193.jpg) | Photo: Aaron Coury Photography for Matchstic / City of Atlanta Dept. of City Planning (via Dezeen) | Byte-identical to the publisher's image URL (re-downloaded 2026-12-12) |
| `template-V-variance-dezeen.jpg` | Official 'V / Variance / Special Exception / Appeal' sign design (fields blank) | [Dezeen: Matchstic reworks Atlanta's zoning signs to make them more readable](https://www.dezeen.com/2017/09/03/matchstic-reworks-atlanta-zoning-signs-make-them-readable-graphic-design/) (2017-09-03) | [image](https://static-2026.dezeen.com/uploads/2017/09/atlanta-department-city-planning-matchstic-design-poster_dezeen_hero2-1704x959.jpg) | Photo: Aaron Coury Photography for Matchstic / City of Atlanta Dept. of City Planning (via Dezeen) | Byte-identical to the publisher's image URL (re-downloaded 2026-12-12) |
| `dezeen_col_0.jpg` | Older green notice sign hanging on a chain-link gate | [Dezeen: Matchstic reworks Atlanta's zoning signs to make them more readable](https://www.dezeen.com/2017/09/03/matchstic-reworks-atlanta-zoning-signs-make-them-readable-graphic-design/) (2017-09-03) | [image](https://static-2026.dezeen.com/uploads/2017/09/atlanta-department-city-planning-matchstic-design-poster_dezeen_2364_col_0.jpg) | Photo: Aaron Coury Photography for Matchstic / City of Atlanta Dept. of City Planning (via Dezeen) | Cloudflare serves a recompressed copy now; its header cf-polished reports orig_size equal to this file's exact byte size, so this is the original upload. EXIF copyright: AARON COURY PHOTOGRAPHY |
| `dezeen_col_2.jpg` | 'V / Variance / Special Exception / Appeal' sign in ivy | [Dezeen: Matchstic reworks Atlanta's zoning signs to make them more readable](https://www.dezeen.com/2017/09/03/matchstic-reworks-atlanta-zoning-signs-make-them-readable-graphic-design/) (2017-09-03) | [image](https://static-2026.dezeen.com/uploads/2017/09/atlanta-department-city-planning-matchstic-design-poster_dezeen_2364_col_2.jpg) | Photo: Aaron Coury Photography for Matchstic / City of Atlanta Dept. of City Planning (via Dezeen) | Cloudflare serves a recompressed copy now; its header cf-polished reports orig_size equal to this file's exact byte size, so this is the original upload |
| `dezeen_col_3.jpg` | 'S / Proposed Land Subdivision' sign with the Atlanta skyline behind | [Dezeen: Matchstic reworks Atlanta's zoning signs to make them more readable](https://www.dezeen.com/2017/09/03/matchstic-reworks-atlanta-zoning-signs-make-them-readable-graphic-design/) (2017-09-03) | [image](https://static-2026.dezeen.com/uploads/2017/09/atlanta-department-city-planning-matchstic-design-poster_dezeen_2364_col_3.jpg) | Photo: Aaron Coury Photography for Matchstic / City of Atlanta Dept. of City Planning (via Dezeen) | Cloudflare serves a recompressed copy now; its header cf-polished reports orig_size equal to this file's exact byte size, so this is the original upload |
| `dezeen_col_6.jpg` | 'T / Tree Appeal: Notice of Public Hearing Affecting This Property' sign on a street tree | [Dezeen: Matchstic reworks Atlanta's zoning signs to make them more readable](https://www.dezeen.com/2017/09/03/matchstic-reworks-atlanta-zoning-signs-make-them-readable-graphic-design/) (2017-09-03) | [image](https://static-2026.dezeen.com/uploads/2017/09/atlanta-department-city-planning-matchstic-design-poster_dezeen_2364_col_6.jpg) | Photo: Aaron Coury Photography for Matchstic / City of Atlanta Dept. of City Planning (via Dezeen) | Cloudflare serves a recompressed copy now; its header cf-polished reports orig_size equal to this file's exact byte size, so this is the original upload |
| `dezeen_col_8.jpg` | 'U / Special Use Permit' sign on a construction fence | [Dezeen: Matchstic reworks Atlanta's zoning signs to make them more readable](https://www.dezeen.com/2017/09/03/matchstic-reworks-atlanta-zoning-signs-make-them-readable-graphic-design/) (2017-09-03) | [image](https://static-2026.dezeen.com/uploads/2017/09/atlanta-department-city-planning-matchstic-design-poster_dezeen_2364_col_8.jpg) | Photo: Aaron Coury Photography for Matchstic / City of Atlanta Dept. of City Planning (via Dezeen) | Cloudflare serves a recompressed copy now; its header cf-polished reports orig_size equal to this file's exact byte size, so this is the original upload |
| `dezeen_col_10.jpg` | 'B / Bike Share Station' sign on a dark brick wall | [Dezeen: Matchstic reworks Atlanta's zoning signs to make them more readable](https://www.dezeen.com/2017/09/03/matchstic-reworks-atlanta-zoning-signs-make-them-readable-graphic-design/) (2017-09-03) | [image](https://static-2026.dezeen.com/uploads/2017/09/atlanta-department-city-planning-matchstic-design-poster_dezeen_2364_col_10.jpg) | Photo: Aaron Coury Photography for Matchstic / City of Atlanta Dept. of City Planning (via Dezeen) | Cloudflare serves a recompressed copy now; its header cf-polished reports orig_size equal to this file's exact byte size, so this is the original upload |

Corroborating article on the same 2017 sign redesign: [Modern Cities: Atlanta Creates A Better Zoning Sign](https://www.moderncities.com/article/2017-sep-atlanta-creates-a-better-zoning-sign).

## The real Z-26-21 sign, traced end to end

- **The photo:** WABE, Sep 17 2026. Caption: "New Hope AME Church was officially designated as a historic landmark in the City of Atlanta in June 2026. (DorMiya Vance/WABE)".
- **The sign:** handwritten on the city's Z template: Hearing May 7, 2026 @ 6pm, Atlanta City Hall, 55 Trinity Ave, Council Chambers; Change From R-3 to R-3/LBS; Application Number Z-26-21.
- **The record:** legislation 26-O-1218 (`fixtures/z26_21_card.json`, verbatim history from atlantacityga.iqm2.com):
  - Zoning Committee: sounded and forwarded, Mar 9 2026.
  - City Council: referred to committee, Mar 16.
  - Zoning Committee: referred to committee, Mar 23.
  - Zoning Committee: favorable [5 to 0], May 27.
  - **City Council: adopted [13 to 0], Jun 1 2026.**
- **So in September** the sign was still showing a May hearing for a case the Council had adopted three months earlier. That's the stale-sign problem in one real photo.
- **Proof of the image:** the 4000×3000 original matches WABE's published copy byte for byte (`https://imagedelivery.net/NnAlC-9876HVVqBQoPI2BA/www.wabe.org/2026/09/IMG_9925.jpg/w=4000,h=3000`, sha256 `fb6f9716571957a1a60acbc4f524315bf85546064a036b51724a306dd09325fb`). The gallery file is a crop of it (sha256 `006b2b02f90357ba6964354667d4d8c8ed1df3cdf67eadb01106e57a582b4e09`).
- **Use:** news photo; show it with "Photo: DorMiya Vance / WABE". Originals and the full-scene version are in `~/claude-build-day/sign-samples/`.

## Recreations (not photos)

| File | What it is | Built from |
|---|---|---|
| `recreated-U-26-019.png` (also `app/static/sample-notice-U-26-019.png`) | RECREATION: the City's official 'U' sign layout filled only with verified data for U-26-019 (222 Kirkwood Rd NE); banner reads 'Recreation for demo · not an official notice' | layout: [Dezeen template](https://www.dezeen.com/2017/09/03/matchstic-reworks-atlanta-zoning-signs-make-them-readable-graphic-design/); data: [Detail_Meeting.aspx?ID=4280](https://atlantacityga.iqm2.com/Citizens/Detail_Meeting.aspx?ID=4280), [Detail_LegiFile.aspx?MeetingID=4280&ID=4](https://atlantacityga.iqm2.com/Citizens/Detail_LegiFile.aspx?MeetingID=4280&ID=41811) |
| `sample-notice-U-26-19-recreated.png` (also `app/static/sample-notice-U-26-19.png`) | RECREATION made earlier by the other build session (commit 605cd48); not a photo | see commit 605cd48 |

SHA-256 of every file:

```
006b2b02f90357ba6964354667d4d8c8ed1df3cdf67eadb01106e57a582b4e09  z-26-21_sign_crop_1400.jpg (crop of the WABE original)
fb6f9716571957a1a60acbc4f524315bf85546064a036b51724a306dd09325fb  wabe_9925.jpg (WABE original, ~/claude-build-day/sign-samples/)
3a384e94024342653f0ec6507abd93b4a96e336128a51c5035ddea91f61d8366  carey-park-Z-sign-2018-saportareport.jpg
ca58ab180c44fc8d4388080939819c83dda4b67a785b51166478968696bf8263  template-U-special-use-permit-dezeen.jpg
35cb6f9e09417ecdb23fa363e207bf9c03e0c6cc56690231b4050bb2a51a1408  template-V-variance-dezeen.jpg
140e19f3f5ac6e7bbf83f370e23d2f03bf2d4b4e461b5f6ce469f21611b66965  dezeen_col_0.jpg
cb400e535ed9042cc8aab170a4f9e0118ce68b7c63257f860d5da9b9192e3f56  dezeen_col_2.jpg
aece5ec9ebed4b17ca405a34fda42e59c61911adb9a2ee613ba99594b5291e8f  dezeen_col_3.jpg
c71e588f9e809eb85bcddb6d48eb1bb3fe4b9869505d0c56e07cea62b4b6cc41  dezeen_col_6.jpg
d599857bd0cca11d0a2e9d95ef2773305e7e1cbf77967ce5aee432a1627a6e1b  dezeen_col_8.jpg
29a503396c3a0e6f7468e1f9aad2357b552f76ae5b3840cf0ceaefe27d90fbfd  dezeen_col_10.jpg
174fbe7724274b09d431ba5ebc5425f528d81d8b8aa2c4dae7e9d64b1d3f0d3b  recreated-U-26-019.png
0020623d0c92f81c2c5918822471c2edc3a2ad14ffd36871823d8e2244f25cff  sample-notice-U-26-19-recreated.png
```

Use: these are press/editorial photos. Show them with the credit line, as evidence of what Atlanta's notices look like. Don't redistribute or present them as our own.
