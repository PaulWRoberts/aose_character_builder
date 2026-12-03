# UX harness (2026-12-02 review)

Playwright scripts that ran the cases in [../TEST-PLAN.md](../TEST-PLAN.md). They drive the
installed Microsoft Edge through `channel: 'msedge'`, so no browser download is needed.

## Setup (once, outside the repo)

```powershell
mkdir $env:TEMP\aose-ux; cd $env:TEMP\aose-ux; npm init -y; npm install playwright@1
```

Copy these scripts into that folder and run node from there, so `require('playwright')` resolves.

## Run

1. Seed an isolated state directory. This wipes and recreates `<state>`; your own characters are not touched.
   ```powershell
   .venv\Scripts\python.exe <harness>\seed.py <repo root> <state dir>
   ```
2. Start a server on that state, on port 8150:
   ```powershell
   $env:AOSE_STATE_DIR='<state dir>'; .venv\Scripts\python.exe -m uvicorn aose.web.app:app --port 8150
   ```
3. Run the scripts:

| Script | What it does |
|---|---|
| `node run.js <out>` | All D01–D33 and P01–P10 cases. Prints PASS/FAIL/WARN, and writes screenshots plus `results.json` to `<out>` (it wipes `<out>` first). |
| `node hover.js <out>` | Off/on computed styles for about 20 hoverable surfaces. Flags ink slabs and light text. |
| `node sizes.js` | Font-size histogram for each sheet at the fitted scale, checked against the spec's 10px floor. |
| `node layout.js <out>` | Overlap and overflow in Sheet I's ability and XP blocks. |
| `node ref.js <out> <path to c5-scrolls.html>` | Captures the frozen C5 reference at the same viewports. |
| `node final.js <out>` | Takes the four sheets at 1440×900. |

Note: going from `/character/x` to `/character/x#sheet-N` only changes the hash and doesn't
reload. The scripts load `about:blank` first.
