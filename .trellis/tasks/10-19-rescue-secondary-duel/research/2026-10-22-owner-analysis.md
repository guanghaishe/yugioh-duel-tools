# Bug analysis: rescue page ownership with the lower section clipped

## Root cause

- Category E (implicit assumption) and D (test coverage gap): the owner detector assumed the bottom `救援决斗` control was always visible whenever the ordinary entry was visible.
- The 2026-10-22 attachment shows a valid RAID page with an additional mission row above the rescue section. The ordinary entry is visible, while the old owner button is below the visible section.
- Exact attachment: `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-4e0ad942-0e2f-474a-80f9-52f0ae611b63.png`, 2506 x 1091 pixels. Grayscale OpenCV `TM_CCOEFF_NORMED` gives ordinary `duel.png` score 0.985771 at top-left (427, 677), but old `rescue duel.png` only 0.579996. The ordinary center is (450, 691).
- `select_rescue_entry(required=True)` correctly refuses unknown pages; the missing piece is positive recognition of this valid page layout. Weakening its failure handling would hide the recognition bug.

## Why earlier coverage missed it

The earlier native fixture and generated tests represented the legacy lower owner button. The support-item follow-up added overlay coverage, but kept that same ownership assumption. Neither proved ownership for a visible rescue section whose button was clipped.

## Prevention and scope

- Recognize independently aligned rescue-section features as an additional ownership path, with a search region specific to this layout. Keep the old button path for existing layouts.
- Ordinary entry matching alone, a single generic heading, and mismatched feature geometry must not authorize rescue input.
- Keep the extra entry free of template/OCR/pixel inspection. Only its previously approved relative position is probed once.
- Preserve overlay priority, no resource use, bounded transition checks, cancellation and pause relocalization.
- Retain a native game-area fixture from this attachment and regress the missing-owner case, malformed geometry and lower shared-suffix false positives.

## Verification boundary

This diagnosis used the supplied image and source inspection. Automated/offline results are recorded in `verification.md`; live game progress requires separate verification.
