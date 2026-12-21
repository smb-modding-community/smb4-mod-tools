"""soundnames: guess Wwise event names (FNV-1 hashes) for the Sound Tool's labels.

  python -I tools/soundnames.py guess [--words FILE] [--depth N] [--write]
  python -I tools/soundnames.py add NAME [NAME ...]        (hand-picked: each must hash to an event or switch state)

Tries <prefix><WORD>[_<WORD>...] (up to --depth words, default 3) for every prefix and word below (plus --words, one
per line) against every event id in the game's banks. Hits not yet in tools/smb4/soundnames.json are printed;
--write adds the ones of 1-2 words (longer hits are mostly chance: ~40M guesses vs ~650 events; pick real ones by
eye and `add` them). These are our own guesses, never names read from the exe.
"""
import json
import os
import site
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(site.getusersitepackages())
import numpy as np  # noqa: E402

PREFIXES = ("PLAY_", "PLAY_SFX_", "PLAY_VO_", "PLAY_MUSIC_", "PLAY_AMB_", "PLAY_UI_", "PLAY_HUD_", "PLAY_CROWD_",
            "PLAY_STADIUM_", "STOP_", "STOP_SFX_", "STOP_VO_", "STOP_MUSIC_", "STOP_AMB_", "STOP_CROWD_")
WORDS = """BAT BALL IMPACT HIT BUNT BREAK DROP DIRT SWING THROW CATCH GLOVE MITT POP FOUL HOMERUN HOME RUN GRANDSLAM
SLAM STRIKE STRIKEOUT OUT SAFE BALL WALK BASE BASES FIRST SECOND THIRD PLATE PITCH PITCHER BATTER CATCHER UMPIRE
UMP CALL CROWD CHEER CHEERS BOO BOOS CLAP CLAPS APPLAUSE ROAR GASP OOH AAH AMBIENCE AMBIENT AMB LOOP START STOP END
ORGAN JINGLE MUSIC MENU MAIN TITLE THEME INNING WIN LOSE VICTORY DEFEAT ANNOUNCER INTRO OUTRO LINEUP NAME NUMBER
PLAYER PLAYERS VO VOICE GRUNT EFFORT HURT SLIDE DIVE JUMP LAND RUNNING STEP FOOTSTEP FOOTSTEPS WALL FENCE POLE
DUGOUT BULLPEN STADIUM PARK WIND BIRDS TRAIN PLANE HORN FIREWORKS SCOREBOARD JUMBOTRON BUZZER CLICK HOVER SELECT
BACK CONFIRM CANCEL ERROR OPEN CLOSE TICK SCROLL SLIDER TOGGLE NAV NAVIGATE TAB PAGE POPUP NOTIFICATION REWARD UNLOCK
LEVEL UP DOWN COIN COINS CASH SCORE RUNS RBI DOUBLE TRIPLE SINGLE ERROR STEAL TAG FORCE PLAY GROUND FLY LINE DRIVE
CHARGE POWER CONTACT SWEET SPOT MISS WHIFF FASTBALL CURVE SLIDER CHANGEUP KNUCKLE WINDUP RELEASE CATCHER_MITT
PRESSURE EGO MOJO CINEMATIC REPLAY CAMERA TRANSITION WHOOSH SWOOSH STINGER UI HUD SFX ALL GAME OVER PAUSE RESUME""".split()


def _step(states, b):
    for c in b:
        states = (states * np.uint32(16777619)) ^ np.uint32(c)
    return states


def _start(prefix):
    h = np.array([2166136261], np.uint32)
    return _step(h, prefix.lower().encode())


def guess(targets, words=WORDS, prefixes=PREFIXES, depth=3):
    """{hash: name} for every <prefix><W1>[_<W2>...] (<= depth words) whose FNV-1 hash is in `targets`."""
    words = list(dict.fromkeys(w.upper() for w in words))
    t = np.array(sorted(targets), np.uint32)
    found = {}
    with np.errstate(over="ignore"):
        for pre in prefixes:
            states, sizes = _start(pre), []
            for level in range(depth):
                sep = b"_" if level else b""
                blocks = [_step(states, sep + w.lower().encode()) for w in words]
                n = len(states)
                states = np.concatenate(blocks)
                sizes.append(n)
                for idx in np.nonzero(np.isin(states, t))[0]:
                    parts, i = [], int(idx)
                    for m in reversed(sizes):
                        i, j = i % m, i // m
                        parts.append(words[j])
                    found[int(states[idx])] = pre + "_".join(reversed(parts))
    return found


def _prefix_len(name):
    """Underscores in the longest PREFIXES entry `name` starts with."""
    return max((p.count("_") for p in PREFIXES if name.startswith(p)), default=0)


def _bank_ids():
    import wwbank
    from smb4 import sounds
    ids = set()
    for _, _, bs in sounds.TABS:
        for b in bs:
            p = wwbank.bank_path(b)
            if os.path.isfile(p):
                ids |= {oid for ty, oid, _, _ in wwbank.read(p)["hirc"] if ty == 4}   # events: named; objects: random ids
    return ids


def _save(names):
    from smb4 import sounds
    with open(sounds.NAMES, "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in sorted(names.items(), key=lambda kv: kv[1])}, f, indent=1)
    print("written to", sounds.NAMES)


def main(argv):
    from smb4 import sounds
    import wwbank
    if argv[:1] == ["add"] and len(argv) > 1:
        have, ev = sounds.load_names(), _bank_ids() | sounds.switch_ids(wwbank.WW)
        for n in argv[1:]:
            h = wwbank.fnv1(n)
            if h not in ev:
                print("not an event or switch state in the banks: %s (%d)" % (n, h))
                return 1
            have[h] = n.upper()
        _save(have)
        return 0
    if argv[:1] != ["guess"]:
        print(__doc__)
        return 1
    words, depth = list(WORDS), 3
    if "--words" in argv:
        with open(argv[argv.index("--words") + 1], encoding="utf-8") as f:
            words += [w.strip() for w in f if w.strip()]
    if "--depth" in argv:
        depth = int(argv[argv.index("--depth") + 1])
    have = sounds.load_names()
    hits = guess(_bank_ids(), words, depth=depth)
    new = {k: v for k, v in hits.items() if k not in have}
    for k, v in sorted(new.items(), key=lambda kv: kv[1]):
        print("%10d  %s" % (k, v))
    print("%d names found, %d new" % (len(hits), len(new)))
    short = {k: v for k, v in new.items() if v.count("_") - _prefix_len(v) <= 1}
    if "--write" in argv and short:
        have.update(short)
        _save(have)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
