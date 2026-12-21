"""
Prélèvements GoCardless pour D-Clic : lecture seule chez GoCardless + préparation du journal de caisse.

- Un « versement » (payout) = un virement de GoCardless sur la banque ; il contient plusieurs paiements.
- Les paiements d'un même libellé (abonnement) dans un même versement forment UNE ligne du journal
  (colonnes R à U : montant net, frais, nom, facture/échéancier).
- La clé d'accès GOCARDLESS_TOKEN (lecture seule) est dans /opt/dclic/backend/.env.
- Aucune dépendance à l'application : urllib + les fonctions asynchrones reçoivent la base `db`.
"""
import asyncio
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

API_URL = "https://api.gocardless.com"
DEBUT_PAR_DEFAUT = "2026-06-15"
TYPES_FRAIS = ("gocardless_fee", "app_fee")
LIBELLES_TYPES = {
    "surcharge_fee": "Frais de rejet",
    "payment_failed": "Paiement échoué",
    "payment_charged_back": "Contestation",
    "payment_refunded": "Paiement remboursé",
    "refund": "Remboursement",
    "refund_funds_returned": "Remboursement retourné",
}


class GoCardlessErreur(Exception):
    pass


# ----------------------------------------------------------------------
#  Appels à GoCardless (lecture seule)
# ----------------------------------------------------------------------
def _appel(token, chemin, params=None):
    url = API_URL + chemin
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + token,
        "GoCardless-Version": "2015-07-06",
        "Accept": "application/json",
        "User-Agent": "dclic-appli/1.0",
    })
    derniere = None
    for essai in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                derniere = e
                time.sleep(2 * (essai + 1))
                continue
            corps = e.read().decode("utf-8", "replace")[:300]
            if e.code in (401, 403):
                raise GoCardlessErreur("GoCardless a refusé la clé d'accès (vérifier GOCARDLESS_TOKEN).")
            raise GoCardlessErreur("GoCardless a répondu %s : %s" % (e.code, corps))
        except (urllib.error.URLError, TimeoutError) as e:
            derniere = e
            time.sleep(2 * (essai + 1))
    raise GoCardlessErreur("Impossible de joindre GoCardless (%s)." % derniere)


def _pages(get, chemin, params, cle):
    p = dict(params)
    p["limit"] = 500
    sortie = []
    while True:
        rep = get(chemin, p)
        elements = rep.get(cle, [])
        sortie.extend(elements)
        apres = ((rep.get("meta") or {}).get("cursors") or {}).get("after")
        if not apres or not elements:
            break
        p["after"] = apres
    return sortie


def _euros(centimes):
    return round(centimes / 100.0, 2)


def _centimes(valeur):
    return int(round(float(valeur or 0)))


def _nettoyer(txt):
    return " ".join(str(txt or "").split())


def _nom_client(c):
    personne = _nettoyer((c.get("given_name") or "") + " " + (c.get("family_name") or ""))
    societe = _nettoyer(c.get("company_name"))
    if personne and societe:
        return personne + " / " + societe
    return personne or societe or "?"


def _repartir(centimes, poids):
    """Répartit `centimes` proportionnellement à `poids` (liste d'entiers), somme exacte."""
    total = sum(poids)
    if not poids:
        return []
    if total <= 0:
        base = [centimes // len(poids)] * len(poids)
    else:
        base = [centimes * p // total for p in poids]
    reste = centimes - sum(base)
    i = 0
    while reste > 0:
        base[i % len(base)] += 1
        reste -= 1
        i += 1
    return base


# ----------------------------------------------------------------------
#  Lecture d'un versement et de ses paiements
# ----------------------------------------------------------------------
def _precharger(cached, chemins):
    chemins = [c for c in dict.fromkeys(chemins)]
    if not chemins:
        return
    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(cached, chemins))


def _detail_versement(get, cached, po):
    items = _pages(get, "/payout_items", {"payout": po["id"]}, "payout_items")

    pm_ids = sorted({(it.get("links") or {}).get("payment") for it in items} - {None})
    _precharger(cached, ["/payments/" + i for i in pm_ids])
    pays = {i: cached("/payments/" + i)["payments"] for i in pm_ids}

    mandats = sorted({(p.get("links") or {}).get("mandate") for p in pays.values()} - {None})
    _precharger(cached, ["/mandates/" + m for m in mandats])
    client_de_mandat = {m: (cached("/mandates/" + m)["mandates"].get("links") or {}).get("customer") for m in mandats}

    clients = sorted({c for c in client_de_mandat.values() if c})
    subs = sorted({(p.get("links") or {}).get("subscription") for p in pays.values()} - {None})
    _precharger(cached, ["/customers/" + c for c in clients] + ["/subscriptions/" + s for s in subs])

    def nom_de_mandat(m):
        c = client_de_mandat.get(m)
        return _nom_client(cached("/customers/" + c)["customers"]) if c else "?"

    lignes, frais_items = [], []
    par_paiement, par_mandat = {}, {}
    for it in items:
        t = it.get("type")
        cts = _centimes(it.get("amount"))
        liens = it.get("links") or {}
        if t in TYPES_FRAIS:
            frais_items.append((abs(cts), liens))
            continue
        pm = liens.get("payment")
        p = pays.get(pm) if pm else None
        plinks = (p.get("links") if p else None) or {}
        mandat = plinks.get("mandate") or liens.get("mandate")
        desc = _nettoyer(p.get("description")) if p else ""
        abo = ""
        if plinks.get("subscription"):
            abo = _nettoyer(cached("/subscriptions/" + plinks["subscription"])["subscriptions"].get("name"))
        base = desc or abo or _nettoyer(p.get("reference") if p else "") or "Prélèvement"
        if t == "payment_paid_out":
            brut, frais = cts, 0
            libelle = base
        elif t == "surcharge_fee":
            brut, frais = 0, abs(cts)
            libelle = LIBELLES_TYPES[t] + " — " + base
        else:
            brut, frais = cts, 0
            libelle = LIBELLES_TYPES.get(t, t or "Autre") + " — " + base
        ligne = {
            "id": pm, "mandat": mandat, "type": t,
            "client": nom_de_mandat(mandat) if mandat else "?",
            "brut_c": brut, "frais_c": frais,
            "date_prelevement": (p or {}).get("charge_date"),
            "description": desc, "reference": _nettoyer(p.get("reference")) if p else "",
            "abonnement": abo, "libelle": libelle,
            "numero_facture": "", "facture_auto": False,
        }
        lignes.append(ligne)
        if t == "payment_paid_out":
            if pm:
                par_paiement.setdefault(pm, ligne)
            if mandat:
                par_mandat.setdefault(mandat, []).append(ligne)
        elif pm:
            par_paiement.setdefault(pm, ligne)

    # Frais GoCardless : au paiement près quand GoCardless indique le paiement ou le mandat concerné,
    # sinon répartis au prorata des montants (le total reste exact).
    non_attribues = 0
    for cts, liens in frais_items:
        cibles = []
        if liens.get("payment") in par_paiement:
            cibles = [par_paiement[liens["payment"]]]
        elif liens.get("mandate") in par_mandat:
            cibles = par_mandat[liens["mandate"]]
        if cibles:
            for l, part in zip(cibles, _repartir(cts, [1] * len(cibles))):
                l["frais_c"] += part
        else:
            non_attribues += cts
    if non_attribues:
        payes = [l for l in lignes if l["type"] == "payment_paid_out"]
        if payes:
            for l, part in zip(payes, _repartir(non_attribues, [max(l["brut_c"], 0) for l in payes])):
                l["frais_c"] += part
            non_attribues = 0

    net_calcule = sum(l["brut_c"] - l["frais_c"] for l in lignes)
    net_api = _centimes(po.get("amount"))
    paiements = []
    for l in lignes:
        d = dict(l)
        d["brut"] = _euros(d.pop("brut_c"))
        d["frais"] = _euros(d.pop("frais_c"))
        paiements.append(d)
    return {
        "id": po["id"],
        "arrival_date": po.get("arrival_date"),
        "net": _euros(net_api),
        "frais": _euros(_centimes(po.get("deducted_fees"))),
        "statut": po.get("status"),
        "devise": po.get("currency") or "EUR",
        "paiements": paiements,
        "ecart": _euros(net_calcule - net_api - non_attribues),
    }


def lire_versements(token, depuis, ids_connus=(), get=None):
    """Lit chez GoCardless les versements créés depuis `depuis` (AAAA-MM-JJ), sauf ceux déjà connus."""
    if get is None:
        def get(chemin, params=None):
            return _appel(token, chemin, params)
    cache = {}

    def cached(chemin):
        if chemin not in cache:
            cache[chemin] = get(chemin, None)
        return cache[chemin]

    versements = _pages(get, "/payouts", {"created_at[gte]": depuis + "T00:00:00Z"}, "payouts")
    docs = []
    for po in sorted(versements, key=lambda p: (p.get("arrival_date") or "", p.get("id"))):
        if po.get("status") != "paid" or po["id"] in ids_connus:
            continue
        docs.append(_detail_versement(get, cached, po))
    return docs


# ----------------------------------------------------------------------
#  Lignes du journal : un libellé = une ligne
# ----------------------------------------------------------------------
def _noms_groupe(clients):
    # Ordre alphabétique : le même groupe donne toujours le même texte d'un mois à l'autre
    nb = {}
    for c in clients:
        nb[c] = nb.get(c, 0) + 1
    ordre = sorted(nb, key=lambda x: x.lower())
    return " + ".join(c if nb[c] == 1 else "%s (x%d)" % (c, nb[c]) for c in ordre)


def groupes(doc):
    """Regroupe les paiements d'un versement par libellé. Retourne une liste de dicts."""
    ordre, g = [], {}
    for p in doc.get("paiements", []):
        k = p.get("libelle") or "Prélèvement"
        if k not in g:
            g[k] = {"libelle": k, "clients": [], "brut": 0.0, "frais": 0.0, "numeros": [], "auto": True, "nb": 0}
            ordre.append(k)
        e = g[k]
        e["clients"].append(p.get("client") or "?")
        e["brut"] += p.get("brut") or 0
        e["frais"] += p.get("frais") or 0
        e["nb"] += 1
        n = (p.get("numero_facture") or "").strip()
        if n and n not in e["numeros"]:
            e["numeros"].append(n)
        if n and not p.get("facture_auto"):
            e["auto"] = False
    sortie = []
    for k in sorted(ordre, key=lambda x: x.lower()):
        e = g[k]
        sortie.append({
            "libelle": k,
            "noms": _noms_groupe(e["clients"]),
            "nb": e["nb"],
            "brut": round(e["brut"], 2),
            "frais": round(e["frais"], 2),
            "net": round(e["brut"] - e["frais"], 2),
            "numero_facture": " + ".join(e["numeros"]),
            "facture_auto": bool(e["numeros"]) and e["auto"],
        })
    return sortie


def lignes_journal(docs):
    """Lignes prêtes pour les colonnes R à U : {date, net, frais, nom, facture}."""
    lignes = []
    for d in docs:
        for g in groupes(d):
            lignes.append({
                "date": d["arrival_date"],
                "net": g["net"],
                "frais": g["frais"],
                "nom": g["noms"],
                "facture": g["numero_facture"] or "N° à saisir (%s)" % g["libelle"],
                "manque_numero": not g["numero_facture"],
            })
    return lignes


def placer_sur_jours(lignes, jours):
    """Place chaque ligne sur le jour d'arrivée de l'argent ; une seule ligne GoCardless par jour :
    si le jour est pris, on passe au jour suivant (comme à la main). Retourne ({jour: ligne}, [lignes non placées])."""
    jours = sorted(jours)
    occupe, non_placees = {}, []
    for l in sorted(lignes, key=lambda x: (x["date"], x["nom"].lower(), x["facture"])):
        i = bisect_left(jours, l["date"])
        while i < len(jours) and jours[i] in occupe:
            i += 1
        if i >= len(jours):
            i = len(jours) - 1
            while i >= 0 and jours[i] in occupe:
                i -= 1
        if i < 0:
            non_placees.append(l)
            continue
        occupe[jours[i]] = l
    return occupe, non_placees


# ----------------------------------------------------------------------
#  Base de données (collection gocardless_versements)
# ----------------------------------------------------------------------
async def synchroniser(db, token):
    """Va chercher les nouveaux versements chez GoCardless et les enregistre. Ne modifie rien chez GoCardless."""
    col = db.gocardless_versements
    await col.create_index("id", unique=True)
    existants = await col.find({}, {"_id": 0}).sort("arrival_date", 1).to_list(5000)
    ids_connus = {d["id"] for d in existants if d.get("statut") == "paid"}
    if existants:
        dernier = max(d.get("arrival_date") or "" for d in existants)
        depuis = (datetime.fromisoformat(dernier) - timedelta(days=60)).date().isoformat()
    else:
        depuis = DEBUT_PAR_DEFAUT
    nouveaux = await asyncio.to_thread(lire_versements, token, depuis, ids_connus)

    # Numéros de facture : repris du versement précédent de la même ligne (même libellé, mêmes clients)
    memoire = {}
    for d in existants:
        for g in groupes(d):
            if g["numero_facture"]:
                memoire[(g["libelle"], g["noms"])] = g["numero_facture"]
    for d in nouveaux:
        for g in groupes(d):
            num = memoire.get((g["libelle"], g["noms"]))
            if num:
                for p in d["paiements"]:
                    if p["libelle"] == g["libelle"]:
                        p["numero_facture"] = num
                        p["facture_auto"] = True
        d["synchronise_le"] = datetime.now(timezone.utc).isoformat()
        await col.replace_one({"id": d["id"]}, d, upsert=True)
    await db.gocardless_meta.update_one(
        {"cle": "synchro"},
        {"$set": {"cle": "synchro", "date": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )
    return {
        "nouveaux": len(nouveaux),
        "deja_connus": len(ids_connus),
        "depuis": depuis,
        "ecarts": [{"id": d["id"], "arrivee": d["arrival_date"], "ecart": d["ecart"]}
                   for d in nouveaux if abs(d.get("ecart") or 0) > 0.009],
    }


async def liste_pour_page(db, limit=120):
    docs = await db.gocardless_versements.find({}, {"_id": 0}).sort("arrival_date", -1).to_list(limit)
    a_saisir = 0
    versements = []
    for d in docs:
        gr = groupes(d)
        a_saisir += sum(1 for g in gr if not g["numero_facture"])
        versements.append({
            "id": d["id"], "arrivee": d["arrival_date"], "net": d.get("net"), "frais": d.get("frais"),
            "ecart": d.get("ecart", 0), "groupes": gr,
        })
    meta = await db.gocardless_meta.find_one({"cle": "synchro"}, {"_id": 0})
    return {"versements": versements, "a_saisir": a_saisir, "derniere_synchro": (meta or {}).get("date")}


async def maj_numero_facture(db, payout_id, libelle, numero):
    res = await db.gocardless_versements.update_one(
        {"id": payout_id},
        {"$set": {"paiements.$[p].numero_facture": numero, "paiements.$[p].facture_auto": False}},
        array_filters=[{"p.libelle": libelle}],
    )
    return res.matched_count


async def lignes_du_mois(db, annee, mois):
    """Lignes GoCardless d'un mois (selon le jour d'arrivée sur la banque), pour l'export du journal."""
    debut = "%04d-%02d-01" % (annee, mois)
    fin = "%04d-01-01" % (annee + 1) if mois == 12 else "%04d-%02d-01" % (annee, mois + 1)
    docs = await db.gocardless_versements.find(
        {"arrival_date": {"$gte": debut, "$lt": fin}}, {"_id": 0}).sort("arrival_date", 1).to_list(500)
    return lignes_journal(docs)


if __name__ == "__main__":
    # Usage en ligne de commande : /opt/dclic/backend/venv/bin/python gocardless_sync.py
    import os
    import sys
    from dotenv import load_dotenv
    from motor.motor_asyncio import AsyncIOMotorClient
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    _tok = os.environ.get("GOCARDLESS_TOKEN")
    if not _tok:
        sys.exit("GOCARDLESS_TOKEN absent du .env")

    async def _main():
        cl = AsyncIOMotorClient(os.environ["MONGO_URL"])
        print(await synchroniser(cl[os.environ["DB_NAME"]], _tok))
        cl.close()

    asyncio.run(_main())
