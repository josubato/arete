"""
Pobiera istniejacy trening z biblioteki Garmina i zapisuje jego pelna strukture.
Sluzy do porownania z tym, co budujemy - zeby dopasowac format zamiast zgadywac.

Uzycie:
  python dump_workout.py            # lista treningow w bibliotece
  python dump_workout.py <id>       # pelny JSON wybranego treningu
"""
import json
import os
import sys

from dotenv import load_dotenv
from garminconnect import Garmin

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))
TOKEN_DIR = os.path.expanduser("~/.garth")

client = Garmin(os.getenv("GARMIN_EMAIL"), os.getenv("GARMIN_PASSWORD"))
try:
    client.login(TOKEN_DIR)
except Exception:
    client.login()

if len(sys.argv) < 2:
    print("TRENINGI W BIBLIOTECE:\n")
    for w in client.get_workouts(0, 30):
        sport = (w.get("sportType") or {}).get("sportTypeKey", "?")
        print(f"  {w.get('workoutId'):>12}  {sport:20} {w.get('workoutName','')[:45]}")
    print("\nOdpal ponownie z id, np.: python dump_workout.py 123456789")
    sys.exit()

wid = sys.argv[1]
w = client.get_workout_by_id(wid)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"workout_{wid}.json")
json.dump(w, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"Zapisano: {out}\n")

# skrocony podglad struktury
def shape(o, indent=0, max_depth=4):
    pad = "  " * indent
    if indent > max_depth:
        return
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, (dict, list)):
                print(f"{pad}{k}:")
                shape(v, indent + 1, max_depth)
            else:
                print(f"{pad}{k}: {v}")
    elif isinstance(o, list):
        print(f"{pad}[{len(o)} elementow]")
        if o:
            shape(o[0], indent + 1, max_depth)

shape(w)
