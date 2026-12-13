#!/usr/bin/env python3
"""Is the next posting slot already taken?  python3 tools/slot_check.py short|long
Timed runs start several times before each slot (GitHub's timed starts can come late or not at all).
The first run that gets through posts; every later run sees the slot taken and stops before rendering.
Writes skip=true/false to $GITHUB_OUTPUT. Reads only; never fails the run."""
import json, os, sys
sys.path.insert(0, "tools")
os.environ["SCHEDULED"] = "true"
import publish_youtube as P

kind = sys.argv[1] if len(sys.argv) > 1 else "short"
when = P.publish_at(kind == "long")
skip, why = False, ""
if not when:
    why = "no upcoming slot to fill right now"
    skip = True
else:
    try:
        posted = json.load(open("state/posted.json")) if os.path.exists("state/posted.json") else {}
    except Exception:
        posted = {}
    hit = [k for k, v in posted.items() if isinstance(v, dict) and v.get("publish_at") == when]
    if hit:
        skip, why = True, f"{hit[0]} is already set for {when}"
    else:
        try:
            vid = P.slot_taken(P.access_token(), when)
        except BaseException as e:
            vid = None; print("::warning::could not read the channel:", str(e)[:200])
        if vid:
            skip, why = True, f"https://youtu.be/{vid} is already set for {when}"
msg = f"Slot {when or '-'}: " + (f"taken ({why}); this run stops here" if skip else "free; this run posts")
print(msg)
if os.environ.get("GITHUB_STEP_SUMMARY"): open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(msg + "\n")
if os.environ.get("GITHUB_OUTPUT"): open(os.environ["GITHUB_OUTPUT"], "a").write(f"skip={'true' if skip else 'false'}\n")
