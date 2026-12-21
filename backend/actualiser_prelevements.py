import asyncio
import os
import sys
import time

sys.path.insert(0, "/opt/dclic/backend")
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/opt/dclic/backend/.env")
import gocardless_sync
import henrri_match


async def main():
    quand = time.strftime("%Y-%m-%d %H:%M")
    token = os.environ.get("GOCARDLESS_TOKEN", "").strip()
    if not token:
        print(quand, "ERREUR : clé GoCardless absente du .env")
        return 1
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    try:
        db = client[os.environ["DB_NAME"]]
        r = await gocardless_sync.synchroniser(db, token)
        h = await henrri_match.rapprocher(db)
        texte = "OK : %d nouveau(x) versement(s) GoCardless ; %d facture(s) Henrri proposée(s)" % (r["nouveaux"], h["trouvees"])
        if not h["ok"]:
            texte += " (Henrri indisponible : %s)" % h["message"]
        if r["ecarts"]:
            texte += " ; ECARTS A VERIFIER : %s" % r["ecarts"]
        print(quand, texte)
        return 0
    except Exception as e:
        print(quand, "ERREUR :", e)
        return 1
    finally:
        client.close()


sys.exit(asyncio.run(main()))
