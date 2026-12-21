"""
Rapprochement des prélèvements GoCardless avec les factures Henrri (LECTURE SEULE chez Henrri).
Pour chaque ligne GoCardless sans numéro de facture : même client (nom proche), même montant TTC,
facture datée dans une fenêtre autour du prélèvement, pas déjà utilisée ailleurs.
S'il y a exactement UNE facture possible, son numéro est proposé (« F26-10-464 ») et marqué « à vérifier ».
Ne remplace jamais un numéro déjà présent. Ne crée rien dans Henrri.
"""
import asyncio
import difflib
import json
import logging
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

import gocardless_sync as gs

logger = logging.getLogger(__name__)
URL = os.environ.get("HENRRI_URL", "https://api.henrri.io")
DEPUIS = "2026-01-01"
AVANT_JOURS = 180   # facture datée jusqu'à 6 mois AVANT le prélèvement
APRES_JOURS = 150   # ... ou jusqu'à 5 mois APRÈS (tu factures souvent après l'encaissement)
PREFIXE = "F"
MOTS_VIDES = {"de", "la", "le", "les", "du", "des", "et", "sarl", "eurl", "gaec", "ei", "sas", "sasu", "earl",
              "scea", "ets", "mr", "mme", "mlle", "m", "monsieur", "madame", "sci", "snc", "scp"}


class HenrriErreur(Exception):
    pass


def _appel(methode, chemin, jeton=None, params=None, corps=None):
    url = URL + chemin
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    entetes = {"Content-Type": "application/json", "Accept": "application/json", "X-Version": "1.0",
               "User-Agent": "dclic-appli/1.0"}
    if jeton:
        entetes["Authorization"] = "Bearer " + jeton
    donnees = json.dumps(corps).encode("utf-8") if corps is not None else None
    req = urllib.request.Request(url, data=donnees, headers=entetes, method=methode)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise HenrriErreur("Henrri a répondu %s" % e.code)
    except urllib.error.URLError as e:
        raise HenrriErreur("Impossible de joindre Henrri (%s)" % e)


def lire_factures(client_id, secret, depuis=DEPUIS):
    rep = _appel("POST", "/v1/users/authenticate", corps={"clientId": client_id, "clientSecret": secret})
    jeton = rep.get("accessToken") or rep.get("access_token")
    if not jeton:
        raise HenrriErreur("Connexion à Henrri refusée")
    sortie, page = [], 1
    while page <= 30:
        rep = _appel("GET", "/v1/documents", jeton, params={
            "documentTypes": "Invoice", "finalized": "true", "fromDate": depuis, "limit": 100, "page": page,
            "sortBy": "date", "sortOrder": "Descending"})
        elements = rep.get("elements") or []
        sortie.extend(elements)
        if len(elements) < 100:
            break
        page += 1
    return sortie


# ----------------------------------------------------------------------
def _mots(nom):
    s = unicodedata.normalize("NFD", str(nom or "")).encode("ascii", "ignore").decode().lower()
    return {w for w in re.split(r"[^a-z0-9]+", s) if len(w) >= 3 and w not in MOTS_VIDES}


def _mot_proche(a, b):
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def nom_proche(nom_gc, nom_henrri):
    """Tous les mots du nom le plus court doivent se retrouver dans l'autre (orthographe tolérée)."""
    a, b = _mots(nom_gc), _mots(nom_henrri)
    if not a or not b:
        return False
    court, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return all(any(_mot_proche(m, n) for n in long_) for m in court)


def _nom_facture(f):
    c = f.get("customer")
    return c.get("name") if isinstance(c, dict) else ""


def _normaliser(numero):
    return re.sub(r"^[A-Za-z]+", "", str(numero or "").strip()).strip()


def _jour(valeur):
    try:
        return datetime.fromisoformat(str(valeur)[:10])
    except ValueError:
        return None


def candidats(client, brut, date_prelevement, factures, utilisees):
    d0 = _jour(date_prelevement)
    sortie = []
    for f in factures:
        if _normaliser(f.get("identity")) in utilisees:
            continue
        if abs(float(f.get("priceAfterTax") or 0) - brut) > 0.005:
            continue
        if not nom_proche(client, _nom_facture(f)):
            continue
        df = _jour(f.get("date"))
        if d0 and df and not (d0 - timedelta(days=AVANT_JOURS) <= df <= d0 + timedelta(days=APRES_JOURS)):
            continue
        sortie.append(f)
    return sortie


def appliquer(docs, factures):
    """Cherche une facture pour chaque ligne sans numéro. Retourne la liste [(payout_id, libelle, numero)]."""
    utilisees = set()
    for d in docs:
        for g in gs.groupes(d):
            for n in g["numero_facture"].split("+"):
                if n.strip():
                    utilisees.add(_normaliser(n))
    trouvees = []
    for d in sorted(docs, key=lambda x: x["arrival_date"]):
        for g in gs.groupes(d):
            if g["numero_facture"]:
                continue
            paiements = [p for p in d["paiements"] if p["libelle"] == g["libelle"] and p.get("type") == "payment_paid_out"]
            clients = {p["client"] for p in paiements}
            if len(clients) != 1 or not paiements:
                continue        # ligne regroupant plusieurs clients : pas de rapprochement automatique
            brut = round(sum(p["brut"] for p in paiements), 2)
            cands = candidats(next(iter(clients)), brut, paiements[0].get("date_prelevement"), factures, utilisees)
            if len(cands) == 1:
                ident = cands[0].get("identity")
                trouvees.append((d["id"], g["libelle"], PREFIXE + str(ident)))
                utilisees.add(_normaliser(ident))
    return trouvees


async def rapprocher(db):
    """Ne lève jamais d'exception : le rapprochement est un bonus, il ne doit pas bloquer l'actualisation."""
    try:
        client_id = os.environ.get("HENRRI_CLIENT_ID", "").strip()
        secret = os.environ.get("HENRRI_CLIENT_SECRET", "").strip()
        if not client_id or not secret:
            return {"ok": False, "trouvees": 0, "message": "Clés Henrri absentes"}
        docs = await db.gocardless_versements.find({}, {"_id": 0}).to_list(5000)
        if not any(not g["numero_facture"] for d in docs for g in gs.groupes(d)):
            return {"ok": True, "trouvees": 0, "message": "Tous les numéros sont déjà renseignés"}
        factures = await asyncio.to_thread(lire_factures, client_id, secret)
        trouvees = appliquer(docs, factures)
        for payout_id, libelle, numero in trouvees:
            await db.gocardless_versements.update_one(
                {"id": payout_id},
                {"$set": {"paiements.$[p].numero_facture": numero, "paiements.$[p].facture_auto": True}},
                array_filters=[{"p.libelle": libelle}],
            )
        return {"ok": True, "trouvees": len(trouvees), "message": ""}
    except Exception as e:       # noqa
        logger.exception("Rapprochement Henrri indisponible")
        return {"ok": False, "trouvees": 0, "message": str(e)[:200]}


if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv
    from motor.motor_asyncio import AsyncIOMotorClient
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

    async def _main():
        cl = AsyncIOMotorClient(os.environ["MONGO_URL"])
        print(await rapprocher(cl[os.environ["DB_NAME"]]))
        cl.close()

    asyncio.run(_main())
