"""Wypisuje sygnatury metod treningowych w zainstalowanej wersji biblioteki."""
import inspect
from garminconnect import Garmin

for name in ["upload_running_workout", "upload_strength_workout", "upload_workout",
             "schedule_workout", "unschedule_workout", "push_workout_to_device",
             "get_workouts", "update_workout", "delete_workout",
             "get_activity_types"]:
    fn = getattr(Garmin, name, None)
    if fn is None:
        print(f"{name}: BRAK")
        continue
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        sig = "(nie da sie odczytac)"
    print(f"\n{name}{sig}")
    doc = inspect.getdoc(fn)
    if doc:
        for line in doc.splitlines()[:6]:
            print(f"    {line}")
