"""Read-only production observation with an optional retained physical frame."""

from pathlib import Path
import sys


WORKSPACE = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(WORKSPACE / "yugioh_auto_duel"))

from util import RescueDuelEntry as entry


original_detect = entry.detect_entry


def retain_frame(frame, *args, **kwargs):
    filename = Path(sys.argv[1]).name if len(sys.argv) > 1 else "rescue_rotation_physical.png"
    if not filename.endswith(".png"):
        raise ValueError("Capture filename must end with .png")
    destination = Path(__file__).parent / "screenshots" / filename
    destination.parent.mkdir(exist_ok=True)
    frame.save(destination)
    print(f"Physical frame: {frame.size}, saved to {destination}")
    return original_detect(frame, *args, **kwargs)


entry.detect_entry = retain_frame
print(entry._observe())
