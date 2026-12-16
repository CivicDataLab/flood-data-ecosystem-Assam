# New tender scraper (`scraper_assam_api.py`)

The old Tender Status page on assamtenders.gov.in (`nicgep/app?page=WebTenderStatusLists`)
has been retired. The new portal (https://assamtenders.gov.in/#/TenderStatus) is a
single page app backed by a JSON API, so `scraper_assam_api.py` calls that API
directly instead of driving a browser with Selenium.

## How it works

1. **List tenders.** `POST /rightmenu/tender-status-list` runs one search per
   month and status (default: `AOC`). The first request needs a captcha.
   After that, the session cookie is enough to page through the results, 70
   rows at a time.
2. **Fetch details.** For each tender, two calls are made, keyed by `workItemId`
   and run in parallel (4 workers by default):
   - `/home/get-tender-summary-list`: stage summary, bids list, AOC
   - `/home/tender-info-details`: "View More Details" (dates, value, location,
     fees, EMD, covers, ...)
3. **Write CSVs.** Each tender is written to
   `scraped_recent_tenders/<YYYY_MM>/final_<TenderID>.csv`. The columns are
   the ones the old Selenium scraper produced, so `concatinate_raw_tenders.py`
   and the rest of the pipeline work unchanged. Some columns that appeared in
   the old Assam files are not written: the corrigendum table (`Corrigendum
   Title`, `Corrigendum Type`, `View`), `Processing Fee in ₹`, the duplicate
   header block (`Organisation Chain :`, `Tender ID :`, `Tender Ref No :`,
   `Tender Title :`), and stray columns the old scraper picked up from
   misaligned tables. Nothing downstream reads them. Four new columns are
   added at the end: `No. of Bids`, `Tender Status`, `workItemId` and
   `Scraped On`. A manifest of what was listed, fetched and failed goes to
   `scraped_recent_tenders/manifests/`.

   **Changed meaning of `Bidder Name`, `Bid Number` and `Status`.** In the old
   Assam files, row 0's `Bid Number`, `Bidder Name` and `Status` came from the
   bids list, so they described whichever bidder was listed first. `Awarded
   Value` came from the AOC table, whose bidder was in `Bidder Name.1`. The
   concatenated data therefore often paired one bidder's name with another
   bidder's award; in October 2026 that happened for 190 of 319 tenders.
   Now `Bid Number` and `Bidder Name` come from the AOC table, like `Awarded
   Value`, so the pair matches. The bids list's bidder is in `S.No.1`,
   `Bid Number.1` and `Bidder Name.1`. The other bids-list columns (`Submitted
   Date`, `Status`, `Remarks`, `Status Updated On`) stay unsuffixed, and the
   accepted bid is listed first. Row 0's `Status` therefore describes the
   award, and filters such as `Status == 'Accepted-AOC'` match more tenders
   than they did with the old files.

As with the old scraper, the date range filters on the date the tender reached
its current stage (for AOC: the award date), not on the publish date.

## Manifest

Every run writes `scraped_recent_tenders/manifests/<YYYY_MM>_<status>.json`.
Check it before concatenating a month:

| Field | Meaning |
|---|---|
| `portal_count` | How many tenders the portal says match the search |
| `listed` | How many tenders paging actually returned |
| `max_tenders` | The `--max-tenders` cap for this run (`null` = no cap) |
| `selected` | Tenders this run worked on (`listed`, or the cap) |
| `already_on_disk` | Selected tenders skipped because their CSV already existed |
| `fetched_this_run` / `failed_this_run` | Results of this run's detail calls |
| `on_disk_total` | Listed tenders that now have a CSV, from any run |
| `complete` | `true` only when `listed` and `on_disk_total` both equal `portal_count` |
| `failures` | Tender ID, workItemId and error for each failure in this run |
| `tenders` | Every listed tender, with an `on_disk` flag |

The run also ends with a line like `(1363/1365 of the portal's tenders on disk,
INCOMPLETE)`. Rerun the same command to fetch whatever is missing; tenders that
already have a CSV are skipped.

## Captcha

The portal asks for a captcha on the first search and again every few pages
(on Himachal Pradesh's portal, about every 280 rows). The script solves it with
Tesseract OCR:

- It keeps only the opaque near-black text pixels. This drops the blue specks
  and the coloured lines.
- It removes the solid black noise squares with a 3×3 morphological opening.
  The letter strokes are only 2 px wide, so the opening leaves them intact.
- It regrows the strokes into the gaps the squares left.
- It enlarges the image 4× and reads it with `--psm 8`, limited to letters and
  digits.

A read that isn't exactly 6 characters is discarded and a fresh image is
fetched, without submitting anything (up to 20 times). Up to 5 rejected
answers are allowed. After that the script falls back to manual entry: the
image is saved to your temp folder, it is opened in the browser, and you type
the text in.

On Himachal Pradesh's portal, which uses the same captcha, roughly 1 in 2
auto-solved answers was accepted. On Assam's portal, the first test run
(1–7 Nov 2026) got in on the third auto-solved answer. Use
`--manual-captcha` to skip OCR completely.

## Setup

The Python packages: `requests`, `numpy`, `scipy`, `Pillow`, `pytesseract`.

The Tesseract binary must also be installed, e.g. `sudo apt install tesseract-ocr`.

## Usage

Run from the repository root:

```bash
python Sources/TENDERS/scripts/scraper/scraper_assam_api.py 2026 11
python Sources/TENDERS/scripts/scraper/scraper_assam_api.py 2026 11 --status AOC --status Concluded
python Sources/TENDERS/scripts/scraper/scraper_assam_api.py 2026 11 --max-tenders 20   # quick test
```

| Option | Meaning |
|---|---|
| `--status NAME` | Tender status to search; repeatable. Default `AOC`. |
| `--from-date`, `--to-date` | Override the month's date range (`YYYY-MM-DD`). |
| `--page-size` | Rows per list request, 10–70. Default 70. |
| `--workers` | Tenders fetched in parallel. Default 4; keep it modest. |
| `--max-tenders N` | Fetch only the first N tenders (testing). |
| `--overwrite` | Re-fetch tenders that already have a CSV. |
| `--save-json` | Also keep raw API responses under `raw_json/<YYYY_MM>/`. |
| `--manual-captcha` | Don't use OCR; prompt for every captcha. |
| `--no-open` | Don't open the captcha image automatically on manual entry. |

Tenders that already have a CSV are skipped, so if a run has failures,
rerunning the same command retries only the missing ones.
