# Design

Reuse MapPageDetector's game-window capture and same-scale menu evidence. Add a world-selection observation containing the foreground map observation, each geometrically validated menu logo match and the selected world from the bright row outline. Native logo variants supplement legacy crops; keep original IDs. Network overlays suppress world actions. DuelUtils.change_world consumes this observation with bounded menu and selection waits and an independent 15-click network budget; success requires selected-world proof. Passer callers require True for success; on failure send one best-effort Feishu alert, recover the map and continue (explicit user direction).

All nine images and names are checked against existing real fixtures. No screen-wide search or blind fallback coordinates.
