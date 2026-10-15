"""
Arete - warstwa zgodnosci dla surowych zapytan do Garmin Connect.

Biblioteka garminconnect miedzy wersjami zmieniala sposob dostepu do
niskopoziomowego klienta: raz atrybut `garth`, raz metoda `connectapi`,
raz `modern_rest_client`. Zamiast zakladac jedna z nich, wykrywamy przy
starcie, ktora jest dostepna.

Uzycie:
    from garmin_api import raw_get, raw_post
    data = raw_get(client, "/workout-service/workouts")
    created = raw_post(client, "/workout-service/workout", payload)
"""
from __future__ import annotations


def _garth_module():
    try:
        import garth
        return garth
    except ImportError:
        return None


def raw_get(client, path: str):
    """Zapytanie GET do Connect API. Zwraca sparsowany JSON."""
    errors = []

    if hasattr(client, "connectapi"):
        try:
            return client.connectapi(path)
        except Exception as e:
            errors.append(f"client.connectapi: {e}")

    if hasattr(client, "garth"):
        g = client.garth
        for attr in ("connectapi",):
            if hasattr(g, attr):
                try:
                    return getattr(g, attr)(path)
                except Exception as e:
                    errors.append(f"client.garth.{attr}: {e}")
        if hasattr(g, "get"):
            try:
                return g.get("connectapi", path).json()
            except Exception as e:
                errors.append(f"client.garth.get: {e}")

    if hasattr(client, "modern_rest_client"):
        try:
            return client.modern_rest_client.get(path).json()
        except Exception as e:
            errors.append(f"modern_rest_client: {e}")

    g = _garth_module()
    if g is not None:
        if hasattr(g, "connectapi"):
            try:
                return g.connectapi(path)
            except Exception as e:
                errors.append(f"garth.connectapi: {e}")
        if hasattr(g, "client") and hasattr(g.client, "connectapi"):
            try:
                return g.client.connectapi(path)
            except Exception as e:
                errors.append(f"garth.client.connectapi: {e}")

    raise RuntimeError("Brak dzialajacej metody GET. Proby:\n  " + "\n  ".join(errors))


def raw_post(client, path: str, payload: dict):
    """Zapytanie POST do Connect API z cialem JSON."""
    errors = []

    if hasattr(client, "connectapi"):
        try:
            return client.connectapi(path, method="POST", json=payload)
        except Exception as e:
            errors.append(f"client.connectapi: {e}")

    if hasattr(client, "garth"):
        g = client.garth
        if hasattr(g, "connectapi"):
            try:
                return g.connectapi(path, method="POST", json=payload)
            except Exception as e:
                errors.append(f"client.garth.connectapi: {e}")
        if hasattr(g, "post"):
            try:
                return g.post("connectapi", path, json=payload).json()
            except Exception as e:
                errors.append(f"client.garth.post: {e}")

    if hasattr(client, "modern_rest_client"):
        try:
            return client.modern_rest_client.post(path, json=payload).json()
        except Exception as e:
            errors.append(f"modern_rest_client: {e}")

    g = _garth_module()
    if g is not None:
        if hasattr(g, "connectapi"):
            try:
                return g.connectapi(path, method="POST", json=payload)
            except Exception as e:
                errors.append(f"garth.connectapi: {e}")
        if hasattr(g, "client") and hasattr(g.client, "post"):
            try:
                return g.client.post("connectapi", path, json=payload).json()
            except Exception as e:
                errors.append(f"garth.client.post: {e}")

    raise RuntimeError("Brak dzialajacej metody POST. Proby:\n  " + "\n  ".join(errors))


def describe(client) -> str:
    """Ktore sposoby dostepu sa w tej wersji dostepne - do diagnostyki."""
    found = []
    if hasattr(client, "connectapi"):
        found.append("client.connectapi")
    if hasattr(client, "garth"):
        g = client.garth
        found.append("client.garth" + (" (.connectapi)" if hasattr(g, "connectapi") else ""))
    if hasattr(client, "modern_rest_client"):
        found.append("client.modern_rest_client")
    g = _garth_module()
    if g is not None and hasattr(g, "connectapi"):
        found.append("garth.connectapi")
    return ", ".join(found) if found else "brak rozpoznanych metod"
