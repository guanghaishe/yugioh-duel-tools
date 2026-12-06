# Portal ready-page diagnostic, 2026-10-18

`portal_ready_live.png` is a Computer Use snapshot of the actual portal page,
with the level-40 opponent selected and the ordinary yellow duel button visible.
It is a remote-view frame (839 x 648), not a raw PyAutoGUI desktop screenshot.

The regression was narrowing the accepted button templates from the existing
duel-template set to `portalDuel.png` alone. When it missed, preparation tried
the portal entry even though the portal page was already open.

Offline grayscale normalized-correlation diagnostics, with this frame resized
by 1.5 to approximate native DPI, found these maximum scores:

| Existing template | Score |
| --- | --- |
| portalDuel.png | 0.9087 |
| duel 01.png | 0.9409 |
| duel 02.png | 0.9358 |

These are diagnostic measurements on a resampled remote frame; they do not
prove the production desktop match scores. They show why visual inspection
alone cannot establish that the legacy complete-button template is reliable.
Keep the existing ordinary-duel template variants for both preparation and
post-duel completion, exclude auto-duel templates, and bound entry retries.
The behavioral regressions are in `test_portal_duel.py`. A complete live duel
has not been run as part of this diagnostic.
