"""
Wylacznik awaryjny kosztow Arete.

Budzet "arete-kredyty" (cala pula kredytow do konca triala) wysyla co kilka
godzin komunikat na Pub/Sub z aktualnym kosztem. Gdy koszt przekroczy
THRESHOLD (98%) kwoty budzetu, funkcja odpina konto rozliczeniowe od projektu.

Odpiecie billingu = Google natychmiast zatrzymuje wszystko, co kosztuje
(maszyny, Cloud SQL, load balancer). To odwracalne: ponowne podpiecie
(`gcloud billing projects link`) i `terraform apply` przywracaja calosc.
Dane w Cloud SQL i na dyskach Google trzyma jeszcze przez jakis czas,
ale bez billingu nie da sie ich wyeksportowac - stad mail przy 95%.
"""
import base64
import json
import os

import functions_framework
from googleapiclient import discovery

PROJECT_ID = os.environ["PROJECT_ID"]
BUDGET_NAME = os.environ.get("BUDGET_NAME", "arete-kredyty")
THRESHOLD = float(os.environ.get("THRESHOLD", "0.98"))
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"


@functions_framework.cloud_event
def kill(event):
    msg = json.loads(base64.b64decode(event.data["message"]["data"]))
    name = msg.get("budgetDisplayName")
    if name != BUDGET_NAME:
        print(f"pomijam budzet {name!r}")
        return

    cost, budget = float(msg["costAmount"]), float(msg["budgetAmount"])
    ratio = cost / budget if budget else 0.0
    print(f"budzet {name}: {cost:.2f} / {budget:.2f} {msg.get('currencyCode', '')} = {ratio:.1%}")
    if ratio < THRESHOLD:
        return

    billing = discovery.build("cloudbilling", "v1", cache_discovery=False)
    project = f"projects/{PROJECT_ID}"
    info = billing.projects().getBillingInfo(name=project).execute()
    if not info.get("billingEnabled"):
        print("billing juz odpiety")
        return
    if DRY_RUN:
        print(f"DRY_RUN: odpialbym billing od {PROJECT_ID}")
        return

    billing.projects().updateBillingInfo(name=project, body={"billingAccountName": ""}).execute()
    print(f"ODPIETO BILLING od {PROJECT_ID} - koszt {ratio:.1%} budzetu")
