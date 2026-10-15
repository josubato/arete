"""
Wskazniki liczone z pomiarow ciala.

Przy redukcji z zachowaniem miesni sama waga nie wystarcza: spadek moze byc
woda, glikogenem albo miesniami. Dlatego z obwodow szacujemy procent tkanki
tluszczowej i rozkladamy wage na mase tluszczu i mase beztluszczowa. Jesli
waga spada, a masa beztluszczowa stoi - redukcja idzie dobrze.
"""
import math

# Wzor US Navy (Hodgdon i Beckett, 1984) dla mezczyzn, wersja w cm.
# Obwod brzucha na wysokosci pepka i szyi pod krtania. Blad wzgledem
# DEXA to typowo +-3-4 pkt proc., ale trend przy tym samym sposobie
# mierzenia jest wiarygodny - i o trend tu chodzi.


def navy_body_fat_pct(belly_cm: float, neck_cm: float, height_cm: float) -> float | None:
    if not (belly_cm and neck_cm and height_cm) or belly_cm <= neck_cm:
        return None
    density = (1.0324
               - 0.19077 * math.log10(belly_cm - neck_cm)
               + 0.15456 * math.log10(height_cm))
    return round(495 / density - 450, 1)


def derive(m: dict, height_cm: float | None) -> dict:
    """
    Wskazniki dla jednego wpisu. Do mas bierzemy procent z wagi, jesli go
    podano, w przeciwnym razie szacunek z obwodow.
    """
    est = None
    if height_cm and m.get("belly_cm") and m.get("neck_cm"):
        est = navy_body_fat_pct(m["belly_cm"], m["neck_cm"], height_cm)

    bf = m.get("body_fat_pct") or est
    weight = m.get("weight_kg")
    fat = round(weight * bf / 100, 1) if weight and bf else None
    lean = round(weight - fat, 1) if fat is not None else None

    # obwod w talii / wzrost: < 0.5 to granica zdrowego zakresu
    waist = m.get("waist_cm") or m.get("belly_cm")
    wthr = round(waist / height_cm, 3) if waist and height_cm else None

    return {"est_body_fat_pct": est, "fat_mass_kg": fat,
            "lean_mass_kg": lean, "waist_to_height": wthr}
