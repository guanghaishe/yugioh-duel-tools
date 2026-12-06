"""Manual integration probe; --live opts into real map navigation and one scan.

Run from the package root with the project's .venv Python. It returns the game
to WORLD and ends immediately after the first real passer search, before a duel.
"""

import sys
from pathlib import Path
from types import SimpleNamespace


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    if "--live" not in sys.argv:
        raise SystemExit("Use --live to run against the open Duel Links window")

    from config.RuntimeContext import RuntimeContext
    from duel_module.BaseDuel import BaseDuel
    from duel_module.PasserDuelV2 import PasserDuelV2
    from util.MapPageDetector import read_map_page

    config = SimpleNamespace(
        if_special_event_duel=False, use_duel_orb=False, duel_orb_count=0,
        passer_duel_return_world_idx=1, special_event_duel_return_world_idx=1,
    )
    context = RuntimeContext()
    base = BaseDuel(config, context)
    base.prepare_task()
    base._ensure_map_page("world")
    base._ensure_map_page("home")
    base._ensure_map_page("world")
    print("LIVE MAP ROUNDTRIP:", read_map_page().summary)

    bot = PasserDuelV2(config, context)
    original_search = bot.get_passer_loc

    class ProbeComplete(Exception):
        pass

    if "--world-selector" in sys.argv:
        # Force the current-world-empty branch, then run the actual selector
        # branch until its first real candidate scan. Do not enter a duel.
        original_find = bot._find_passer_loc
        bot.get_passer_loc = lambda: None

        def scan_selector_once():
            state = read_map_page()
            assert state.overlay == "world_selector", state.summary
            result = original_find()
            assert read_map_page().overlay == "world_selector"
            print("LIVE SELECTOR SCAN PASSED:", result, state.summary)
            raise ProbeComplete()

        bot._find_passer_loc = scan_selector_once
        try:
            bot.run()
        except ProbeComplete:
            print("LIVE OTHER-WORLD BRANCH PASSED")
        finally:
            base._ensure_map_page("world")
        assert read_map_page().mode == "world"
        print("LIVE SELECTOR RECOVERY PASSED")
        return

    def search_once():
        state = read_map_page()
        assert state.mode == "world", f"Passer search requires WORLD: {state.summary}"
        result = original_search()
        state = read_map_page()
        assert state.mode == "world", f"Passer search left WORLD: {state.summary}"
        print("LIVE PASSER SEARCH REACHED:", result, state.summary)
        raise ProbeComplete()

    bot.get_passer_loc = search_once
    try:
        bot.run()
    except ProbeComplete:
        print("LIVE STARTUP CHECK PASSED")


if __name__ == "__main__":
    main()
