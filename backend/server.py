from fastapi import FastAPI, APIRouter, HTTPException, Query, Response, Request, Depends
from fastapi.responses import FileResponse, HTMLResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict, Any, Tuple
import uuid
from datetime import datetime, timezone, timedelta
import asyncio
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import bcrypt
import jwt as pyjwt
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak
from reportlab.lib.units import cm, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from unidecode import unidecode
import io
import base64
from openpyxl import Workbook
import openpyxl.utils
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from Levenshtein import ratio as levenshtein_ratio
import qrcode

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# SMTP IONOS configuration
SMTP_HOST = os.environ.get('SMTP_HOST', 'smtp.ionos.fr')

# Sweego SMS configuration
SWEEGO_API_KEY = os.environ.get('SWEEGO_API_KEY', '')
SWEEGO_SENDER = os.environ.get('SWEEGO_SENDER', 'DCLIC INFO')
SMTP_PORT = int(os.environ.get('SMTP_PORT', '465'))
SMTP_USER = os.environ.get('SMTP_USER', 'suividepannage@d-clic-informatique.fr')
SMTP_PASSWORD = os.environ.get('SMTP_PASSWORD', '')
SENDER_EMAIL = os.environ.get('SENDER_EMAIL', 'suividepannage@d-clic-informatique.fr')

# PDF storage directory
PDF_DIR = ROOT_DIR / 'pdfs'
PDF_DIR.mkdir(exist_ok=True)

# Company info
COMPANY_INFO = {
    "name": "DCLIC INFORMATIQUE",
    "address": "30 AVENUE DU GENERAL DE GAULLE, 19140 UZERCHE",
    "phone": "05.55.73.57.20",
    "email": "contact@d-clic-informatique.fr"
}

# Conditions de réparation (mises à jour avec RGPD)
CONDITIONS_REPARATION = {
    "prise_en_charge": (
        "Dclic Informatique est responsable du matériel confié en cas de détérioration "
        "ou de vol survenu pendant sa prise en charge. Le matériel est pris en charge "
        "dans l'état constaté lors du dépôt. Dclic Informatique ne pourra être tenu "
        "responsable d'une aggravation d'une panne préexistante ni de défauts non visibles "
        "lors du dépôt."
    ),
    "donnees": (
        "Le client reste entièrement responsable de ses données. Aucune garantie n'est "
        "apportée quant à leur conservation lors d'une intervention. Une option de "
        "sauvegarde avant réparation, facturée 10 €, peut être proposée et est fortement "
        "recommandée. En l'absence de sauvegarde demandée par le client, aucune réclamation "
        "liée à une perte de données ne pourra être acceptée."
    ),
    "tarifs": (
        "Les réparations sont facturées en fonction du temps d'intervention. "
        "Une intervention inférieure à 10 minutes est facturée 10 €, une intervention "
        "inférieure à 30 minutes est facturée 30 €, et toute intervention supérieure à "
        "30 minutes est facturée 63 €. Les réparations sur matériel Apple ainsi que les "
        "réparations urgentes avec prise en charge sous 24 heures sont facturées 89 €. "
        "Toute intervention commencée est due."
    ),
    "devis": (
        "Le diagnostic initial est gratuit uniquement dans le cadre d'une récupération de "
        "données. Pour les autres prestations, un devis peut être proposé et est facturé "
        "15 €. Ce montant est déduit si le devis est accepté par le client. En cas de "
        "refus, le devis reste dû."
    ),
    "recuperation": (
        "La récupération de données est facturée 63 € lorsque le support est sain et 79 € "
        "lorsque le support est défectueux. Dans ce dernier cas, la prestation est payable "
        "à l'avance. Aucune garantie de résultat ne peut être apportée."
    ),
    "imprimantes": (
        "Le nettoyage d'imprimante est facturé 45 € et est payable à l'avance. Cette "
        "prestation est réalisée sans garantie de résultat. Les cartouches nécessaires au "
        "nettoyage sont fournies par Dclic Informatique et facturées en supplément si "
        "nécessaire."
    ),
    "montage": (
        "Le montage d'un PC acheté chez Dclic Informatique est gratuit. Le dépannage d'un "
        "PC monté par Dclic Informatique est offert pendant une durée d'un an à compter de "
        "la date d'achat, hors casse, mauvaise utilisation ou problème indépendant du "
        "montage. Le montage d'un ordinateur avec des pièces fournies par le client est "
        "facturé 63 €."
    ),
    "domicile": (
        "Les interventions à domicile sont facturées 69 € par heure, avec une première "
        "heure indivisible. Le déplacement est gratuit sur Uzerche, puis facturé 1 € par "
        "kilomètre au-delà."
    ),
    "delais": (
        "Les délais de réparation sont donnés à titre indicatif et dépendent de la charge "
        "de travail ainsi que de la disponibilité des pièces. Aucun dédommagement ne pourra "
        "être demandé en cas de retard."
    ),
    "garantie": (
        "La garantie couvre uniquement l'intervention réalisée. Elle ne s'applique pas en "
        "cas de nouvelle panne, de mauvaise utilisation, d'usure normale ou de défaut "
        "matériel indépendant."
    ),
    "abandon": (
        "En l'absence de récupération du matériel dans un délai de 1 an à compter de la "
        "date de dépôt, et après au moins une tentative de contact restée sans réponse, "
        "le matériel pourra être considéré comme abandonné conformément aux dispositions "
        "du Code civil. Dclic Informatique se réserve alors le droit d'en disposer "
        "librement, notamment en vue de sa destruction ou de sa revente, sans indemnisation."
    ),
    "paiement": (
        "Le paiement est exigible à la restitution du matériel. Certaines prestations "
        "peuvent être demandées à l'avance, notamment celles sans garantie de résultat."
    ),
    "acceptation": (
        "Le client reconnaît avoir pris connaissance des présentes conditions, accepter "
        "les tarifs appliqués et rester responsable de ses données. "
        "Lu et approuvé, bon pour accord."
    ),
    "donnees_personnelles": (
        "Les informations collectées sont nécessaires à la gestion des réparations et à la "
        "relation client. Elles sont utilisées uniquement dans ce cadre et ne sont en aucun "
        "cas transmises à des tiers sans consentement. Conformément à la réglementation en "
        "vigueur, le client dispose d'un droit d'accès, de rectification et de suppression "
        "de ses données, qu'il peut exercer sur simple demande auprès de Dclic Informatique. "
        "Consultez notre politique de confidentialité pour plus d'informations."
    ),
}

# Politique de confidentialité (RGPD)
PRIVACY_POLICY = {
    "title": "Politique de confidentialité",
    "sections": [
        {"title": "1. Responsable du traitement", "content": "Les données personnelles collectées sont traitées par :\n\nDclic Informatique\n30 avenue du Général De Gaulle\n19140 UZERCHE"},
        {"title": "2. Données collectées", "content": "Dans le cadre de l'activité de réparation informatique, les données suivantes peuvent être collectées :\n\n• Nom et prénom\n• Numéro de téléphone\n• Adresse email\n• Informations relatives au matériel confié\n• Signature du client"},
        {"title": "3. Finalité du traitement", "content": "Ces données sont collectées uniquement pour :\n\n• la gestion des réparations\n• la communication avec le client\n• l'édition de documents (fiches, factures, etc.)\n\nElles ne sont en aucun cas utilisées à des fins commerciales sans consentement."},
        {"title": "4. Conservation des données", "content": "Les données sont conservées pendant la durée nécessaire à la gestion des réparations et au suivi client, puis archivées."},
        {"title": "5. Partage des données", "content": "Les données ne sont pas transmises à des tiers, sauf obligation légale ou nécessité technique liée à la réparation."},
        {"title": "6. Sécurité", "content": "Dclic Informatique met en œuvre des mesures techniques et organisationnelles pour protéger les données contre tout accès non autorisé, perte ou divulgation."},
        {"title": "7. Droits du client", "content": "Conformément à la réglementation en vigueur, le client dispose des droits suivants :\n\n• droit d'accès\n• droit de rectification\n• droit de suppression\n\nToute demande peut être adressée directement à Dclic Informatique."},
        {"title": "8. Acceptation", "content": "En confiant son matériel, le client reconnaît avoir pris connaissance de la présente politique de confidentialité."},
    ],
}

# Matériel fourni options
MATERIEL_OPTIONS = [
    "pc_portable", "pc_fixe", "sacoche", "imprimante", "chargeur_pc", "disque_dur_externe",
    "souris", "webcam", "cd_dvd", "clavier", "cle_usb", "cables_divers",
    "cle_wifi", "ecran", "onduleur", "enceintes", "documents_divers", "ipad"
]

# Statuts client (simplifié pour suivi public)
STATUTS_CLIENT = [
    "Réparation enregistrée",
    "En cours de diagnostic", 
    "En attente pièce/intervention",
    "En cours de réparation",
    "Appareil prêt"
]

# Statuts commande
STATUTS_COMMANDE = [
    "En attente de commande",
    "Commandé",
    "En attente réception",
    "Reçu",
    "Livré/Récupéré",
    "Réglé",
    "Annulé"
]

# Create the main app
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ===================== MODELS =====================

# Client Models
class ClientBase(BaseModel):
    nom: str
    prenom: str
    societe: Optional[str] = None
    telephone: str
    telephone2: Optional[str] = None
    email: Optional[EmailStr] = None
    adresse: Optional[str] = None

class ClientCreate(ClientBase):
    email: EmailStr  # obligatoire à la création (surcharge du champ optionnel de ClientBase)

class ClientUpdate(BaseModel):
    nom: Optional[str] = None
    prenom: Optional[str] = None
    societe: Optional[str] = None
    telephone: Optional[str] = None
    telephone2: Optional[str] = None
    email: Optional[EmailStr] = None
    adresse: Optional[str] = None

class Client(ClientBase):
    sms_log: Optional[list] = None
    id: str
    created_at: str
    updated_at: str

# Repair Models - Extended
class ReparationBase(BaseModel):
    client_id: str
    # Matériel fourni (cases à cocher)
    materiel_fourni: Optional[Dict[str, bool]] = None
    autre_materiel: Optional[str] = None
    # Forfaits & options (cases à cocher — tarif 2026)
    # Clés possibles : express_10, rapide_30, standard_63, urgence_89, apple_89,
    # imprimante_45, recup_sain_63, recup_defectueux_79, sauvegarde_10, devis_15
    forfaits: Optional[List[str]] = None
    # Technique
    mot_de_passe: Optional[str] = None
    description_panne: str
    observations_client: Optional[str] = None
    # Protection juridique : N° série + état du matériel à la prise en charge
    numero_serie: Optional[str] = None
    etat_depot: Optional[str] = None
    # Diagnostic et action
    diagnostic: Optional[str] = None
    action_realisee: Optional[str] = None
    # Conseils au client (affichés sur la fiche compte-rendu)
    conseils: Optional[str] = None
    prix: Optional[float] = None
    # Statuts
    statut: str = "Réparation enregistrée"
    statut_interne: str = "En cours"

class ReparationCreate(ReparationBase):
    pass

class ReparationUpdate(BaseModel):
    client_id: Optional[str] = None
    materiel_fourni: Optional[Dict[str, bool]] = None
    autre_materiel: Optional[str] = None
    forfaits: Optional[List[str]] = None
    mot_de_passe: Optional[str] = None
    description_panne: Optional[str] = None
    observations_client: Optional[str] = None
    numero_serie: Optional[str] = None
    etat_depot: Optional[str] = None
    diagnostic: Optional[str] = None
    action_realisee: Optional[str] = None
    conseils: Optional[str] = None
    prix: Optional[float] = None
    statut: Optional[str] = None
    statut_interne: Optional[str] = None

class Reparation(BaseModel):
    id: str
    numero: str
    client_id: str
    tracking_id: Optional[str] = None
    date_creation: str
    heure_creation: Optional[str] = None
    date_modification: str
    # Legacy field support
    marque: Optional[str] = None
    modele: Optional[str] = None
    probleme_declare: Optional[str] = None
    # New fields
    materiel_fourni: Optional[Dict[str, bool]] = None
    autre_materiel: Optional[str] = None
    forfaits: Optional[List[str]] = None
    urgence: Optional[bool] = False  # legacy, déduit de forfaits contenant "urgence_89"
    mot_de_passe: Optional[str] = None
    description_panne: Optional[str] = None
    observations_client: Optional[str] = None
    numero_serie: Optional[str] = None
    etat_depot: Optional[str] = None
    diagnostic: Optional[str] = None
    action_realisee: Optional[str] = None
    conseils: Optional[str] = None
    prix: Optional[float] = None
    statut: str = "Réparation enregistrée"
    statut_interne: Optional[str] = "En cours"
    # Client info
    client_nom: Optional[str] = None
    client_prenom: Optional[str] = None
    client_email: Optional[str] = None
    client_telephone: Optional[str] = None
    # Signature client
    signature_b64: Optional[str] = None
    date_signature: Optional[str] = None
    nom_signataire: Optional[str] = None
    envoye_sans_signature: Optional[bool] = False
    # Encaissement
    encaissement_id: Optional[str] = None
    date_paiement: Optional[str] = None
    sms_log: Optional[List[dict]] = None
    email_log: Optional[List[dict]] = None

# Reglement Differe Models
class ReglementDiffereCreate(BaseModel):
    date: str
    client_nom: str
    numero_facture: str
    montant: float
    mode_paiement: str
    remarque: Optional[str] = None

class ReglementDiffere(BaseModel):
    id: str
    date: str
    client_nom: str
    numero_facture: str
    montant: float
    mode_paiement: str
    remarque: Optional[str] = None
    date_creation: str

# Notes Models
class NoteCreate(BaseModel):
    texte: str
    a_cocher: bool = False

class NoteUpdate(BaseModel):
    texte: Optional[str] = None
    a_cocher: Optional[bool] = None
    fait: Optional[bool] = None

# Commande Models
class CommandeBase(BaseModel):
    client_id: str
    reference_produit: Optional[str] = None
    designation: str
    fournisseur: Optional[str] = None
    quantite: int = 1
    prix_achat: Optional[float] = None
    prix_vente: Optional[float] = None
    statut: str = "En attente de commande"
    remarques: Optional[str] = None
    encaissement_id: Optional[str] = None
    date_paiement: Optional[str] = None

class CommandeCreate(CommandeBase):
    pass

class CommandeUpdate(BaseModel):
    client_id: Optional[str] = None
    reference_produit: Optional[str] = None
    designation: Optional[str] = None
    fournisseur: Optional[str] = None
    quantite: Optional[int] = None
    prix_achat: Optional[float] = None
    prix_vente: Optional[float] = None
    statut: Optional[str] = None
    remarques: Optional[str] = None

class Commande(CommandeBase):
    sms_log: Optional[list] = None
    id: str
    numero: str
    date_creation: str
    date_modification: str
    montant_total: Optional[float] = None
    client_nom: Optional[str] = None
    client_prenom: Optional[str] = None
    client_societe: Optional[str] = None
    client_telephone: Optional[str] = None

# Cash Register Models (Caisse)
class CaisseEntryBase(BaseModel):
    type: str  # "entree" or "sortie"
    montant: float
    description: str
    mode_paiement: Optional[str] = None
    reparation_id: Optional[str] = None
    client_id: Optional[str] = None
    reference: Optional[str] = None

class CaisseEntryCreate(CaisseEntryBase):
    pass

class CaisseEntry(CaisseEntryBase):
    id: str
    date: str

# Encaissement Models (entrées uniquement)
# Types correspondant aux forfaits du tarif 2026
TYPES_RECETTE = {
    "standard_63": {"label": "Réparation standard", "ttc": 63.0, "ht": 52.50},
    "rapide_30": {"label": "Réparation rapide", "ttc": 30.0, "ht": 25.0},
    "express_10": {"label": "Réparation express", "ttc": 10.0, "ht": 8.33},
    "urgence_89": {"label": "Forfait urgence (24h)", "ttc": 89.0, "ht": 74.17},
    "apple_89": {"label": "Forfait Apple", "ttc": 89.0, "ht": 74.17},
    "imprimante_45": {"label": "Forfait imprimante", "ttc": 45.0, "ht": 37.50},
    "recup_sain_63": {"label": "Récup. données (support sain)", "ttc": 63.0, "ht": 52.50},
    "recup_defectueux_79": {"label": "Récup. données (support défectueux)", "ttc": 79.0, "ht": 65.83},
    "sauvegarde_10": {"label": "Option sauvegarde", "ttc": 10.0, "ht": 8.33},
    "devis_15": {"label": "Devis", "ttc": 15.0, "ht": 12.50},
    "ventes": {"label": "Ventes", "ttc": None, "ht": None},
    "autre": {"label": "Autre", "ttc": None, "ht": None},
    "mixte": {"label": "Mixte (plusieurs lignes)", "ttc": None, "ht": None},
    # Legacy
    "forfait_63": {"label": "Réparation standard", "ttc": 63.0, "ht": 52.50},
}

# ===================== TARIFS 2027 =====================
_NOUVEAUX_PRIX = {"rapide_30": 35.0, "standard_63": 65.0, "forfait_63": 65.0, "urgence_89": 99.0,
                  "imprimante_45": 50.0, "recup_sain_63": 65.0, "recup_defectueux_79": 99.0}

def est_tarif_2027(date_iso=None) -> bool:
    """Vrai à partir du 01/01/2027 00:00 (heure de Paris). Sans date : maintenant."""
    d = str(date_iso) if date_iso else datetime.now(timezone.utc).isoformat()
    return d[:19] >= "2026-12-31T23:00:00"

def conditions_pour(date_iso=None) -> dict:
    """Conditions de réparation avec les prix en vigueur à la date de la fiche."""
    c = dict(CONDITIONS_REPARATION)
    if not est_tarif_2027(date_iso):
        return c
    for cle, ancien, nouveau in [
        ("tarifs", "facturée 30 €", "facturée 35 €"), ("tarifs", "facturée 63 €", "facturée 65 €"),
        ("tarifs", "Les réparations sur matériel Apple ainsi que les réparations urgentes avec prise en charge sous 24 heures sont facturées 89 €.",
                   "Les réparations sur matériel Apple sont facturées 89 € et les réparations urgentes avec prise en charge sous 24 heures 99 €."),
        ("recuperation", "63 €", "65 €"), ("recuperation", "79 €", "99 €"),
        ("imprimantes", "45 €", "50 €"), ("montage", "63 €", "65 €"),
    ]:
        c[cle] = c[cle].replace(ancien, nouveau)
    return c

def type_recette_depuis(prix, forfaits) -> str:
    """Type de recette d'une fiche : le forfait coché s'il est seul, sinon d'après le prix."""
    table = {10: "express_10", 30: "rapide_30", 35: "rapide_30", 63: "standard_63", 65: "standard_63",
             45: "imprimante_45", 50: "imprimante_45", 79: "recup_defectueux_79",
             89: "apple_89" if est_tarif_2027() else "urgence_89", 99: "urgence_89", 15: "devis_15"}
    forfaits = forfaits or []
    if len(forfaits) == 1:
        k = forfaits[0]
        anciens = {"express_10": 10, "rapide_30": 30, "standard_63": 63, "urgence_89": 89, "apple_89": 89,
                   "imprimante_45": 45, "recup_sain_63": 63, "recup_defectueux_79": 79, "devis_15": 15}
        if any(abs(prix - p) < 0.01 for p in (anciens.get(k, -1), _NOUVEAUX_PRIX.get(k, -1))):
            return k
    return next((t for p, t in table.items() if abs(prix - p) < 0.01), "autre")

# Catalogue des forfaits applicables sur une fiche réparation
FORFAITS_CATALOG = [
    {"key": "express_10", "label": "Réparation express (<10 min)", "prix": 10.0},
    {"key": "rapide_30", "label": "Réparation rapide (<30 min)", "prix": 30.0},
    {"key": "standard_63", "label": "Réparation standard (>30 min)", "prix": 63.0},
    {"key": "urgence_89", "label": "Forfait urgence (dépannage 24h)", "prix": 89.0},
    {"key": "apple_89", "label": "Forfait Apple", "prix": 89.0},
    {"key": "imprimante_45", "label": "Forfait nettoyage imprimante", "prix": 45.0},
    {"key": "recup_sain_63", "label": "Récupération données — support sain", "prix": 63.0},
    {"key": "recup_defectueux_79", "label": "Récupération données — support défectueux", "prix": 79.0},
    {"key": "sauvegarde_10", "label": "Option sauvegarde", "prix": 10.0},
    {"key": "devis_15", "label": "Devis (offert si réparation acceptée)", "prix": 15.0},
]
FORFAIT_LABELS = {f["key"]: f["label"] for f in FORFAITS_CATALOG}

def format_forfaits_list(forfaits_keys: Optional[List[str]]) -> List[str]:
    """Transforme une liste de clés en labels lisibles."""
    if not forfaits_keys:
        return []
    return [FORFAIT_LABELS.get(k, k) for k in forfaits_keys]

class PaiementDetail(BaseModel):
    mode: str  # especes, cb, cheque, virement
    montant: float

class LigneRecette(BaseModel):
    """Ligne unitaire d'un encaissement multi-produits (ex : forfait + vente)."""
    type_recette: str
    montant_ttc: float
    montant_ht: Optional[float] = None
    description: Optional[str] = None

class EncaissementBase(BaseModel):
    type_recette: str
    montant_ttc: float
    montant_ht: Optional[float] = None
    paiements: List[PaiementDetail]  # Permet plusieurs modes de paiement
    lignes: Optional[List[LigneRecette]] = None  # Détail multi-produits (facultatif)
    client_id: Optional[str] = None
    reference: Optional[str] = None
    remarque: Optional[str] = None
    reparation_id: Optional[str] = None  # si créé depuis une fiche réparation
    commande_id: Optional[str] = None  # si créé depuis une commande

class EncaissementCreate(EncaissementBase):
    date: Optional[str] = None  # facultatif : vide = maintenant

class Encaissement(EncaissementBase):
    id: str
    date: str
    client_nom: Optional[str] = None
    client_prenom: Optional[str] = None

class DashboardStats(BaseModel):
    total_clients: int
    total_reparations: int
    reparations_en_cours: int
    reparations_terminees: int
    total_commandes: int
    commandes_en_attente: int
    total_caisse_jour: float
    total_entrees_jour: float
    total_sorties_jour: float

# ===================== HELPER FUNCTIONS =====================

async def get_next_repair_number():
    """Generate next repair number in format REP-YYYY-XXXX"""
    year = datetime.now(timezone.utc).year
    prefix = f"REP-{year}-"
    
    last_repair = await db.reparations.find_one(
        {"numero": {"$regex": f"^{prefix}"}},
        sort=[("numero", -1)]
    )
    
    if last_repair:
        try:
            last_num = int(last_repair["numero"].split("-")[-1])
            next_num = last_num + 1
        except:
            next_num = 1
    else:
        next_num = 1
    
    return f"{prefix}{next_num:04d}"

async def get_next_commande_number():
    """Generate next commande number in format cmd-DD-MM-YYYY-XXXX"""
    now = datetime.now(timezone.utc)
    date_str = now.strftime("%d-%m-%Y")
    prefix = f"cmd-{date_str}-"
    
    last_commande = await db.commandes.find_one(
        {"numero": {"$regex": f"^{prefix}"}},
        sort=[("numero", -1)]
    )
    
    if last_commande:
        try:
            last_num = int(last_commande["numero"].split("-")[-1])
            next_num = last_num + 1
        except:
            next_num = 1
    else:
        next_num = 1
    
    return f"{prefix}{next_num:04d}"

def sanitize_filename(filename):
    """Remove problematic characters from filename"""
    filename = unidecode(filename)
    filename = filename.replace(" ", "_")
    filename = "".join(c for c in filename if c.isalnum() or c in "._-")
    return filename

def generate_qr_code(data: str) -> bytes:
    """Generate QR code as PNG bytes"""
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    return buffer.getvalue()


def generate_etiquette_pdf(reparation: dict, client: dict, count: int = 1) -> bytes:
    """Étiquette imprimable 62×29 mm (Dymo LabelWriter / Brother QL).
    Layout :
      - QR code à gauche (~20×20 mm) — fallback : pas de QR si génération échoue
      - À droite : numéro réparation (gras), nom client, type matériel
      - Bas : date de dépôt en petit
    `count` permet d'imprimer plusieurs étiquettes identiques (PC + chargeur).
    """
    from reportlab.lib.pagesizes import landscape
    from reportlab.pdfgen import canvas as _canvas

    LABEL_W = 62 * mm
    LABEL_H = 29 * mm
    MARGIN = 1 * mm  # marge de sécurité d'impression

    # Données
    numero = reparation.get("numero", "REP-XXXX")
    tracking_id = reparation.get("tracking_id") or reparation.get("id", "")
    client_name = f"{client.get('prenom', '') or ''} {client.get('nom', '') or ''}".strip() or "Client"

    materiel_list = get_materiel_fourni_list(
        reparation.get("materiel_fourni", {}),
        reparation.get("autre_materiel"),
    )
    materiel_str = ", ".join(materiel_list[:2]) if materiel_list else "Matériel"
    if len(materiel_str) > 28:
        materiel_str = materiel_str[:27] + "…"

    date_depot = _fr_date(reparation.get("date_creation"))

    # URL de tracking pour le QR — utilise la même logique que les autres endpoints PDF
    frontend_url = os.environ.get(
        "FRONTEND_URL",
        "https://fiche-repair.preview.emergentagent.com"
    )
    qr_url = f"{frontend_url.rstrip('/')}/suivi/{tracking_id}"

    # QR code (avec fallback silencieux)
    qr_buf = None
    try:
        qr = qrcode.QRCode(version=None, box_size=10, border=1, error_correction=qrcode.constants.ERROR_CORRECT_M)
        qr.add_data(qr_url)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white")
        qr_buf = io.BytesIO()
        qr_img.save(qr_buf, format="PNG")
        qr_buf.seek(0)
    except Exception as exc:
        logger.error(f"QR generation failed for label: {exc}")
        qr_buf = None

    # Génération PDF — autant de pages que de copies demandées
    buffer = io.BytesIO()
    c = _canvas.Canvas(buffer, pagesize=(LABEL_W, LABEL_H))

    for _ in range(max(1, min(count, 10))):
        # Pas de fond, pas de bordure (impression thermique noir/blanc)
        # === QR code à gauche
        qr_size = 20 * mm
        qr_x = MARGIN
        qr_y = (LABEL_H - qr_size) / 2  # vertical center
        if qr_buf:
            qr_buf.seek(0)
            try:
                c.drawImage(
                    ImageReader(qr_buf),
                    qr_x, qr_y,
                    width=qr_size, height=qr_size,
                    preserveAspectRatio=True,
                    mask="auto",
                )
            except Exception as exc:
                logger.error(f"drawImage QR failed: {exc}")
                qr_buf = None  # fallback : on n'essaye plus pour les copies suivantes

        # === Bloc texte à droite
        text_x = MARGIN + qr_size + 2 * mm
        # Largeur dispo pour le texte (reste de l'étiquette)
        text_w = LABEL_W - text_x - MARGIN

        def _fit_text(txt: str, font: str, max_w: float, max_size: float, min_size: float = 5.0) -> float:
            size = max_size
            while size > min_size:
                if c.stringWidth(txt, font, size) <= max_w:
                    return size
                size -= 0.5
            return min_size

        # Ligne 1 — Numéro de fiche (gras)
        size1 = _fit_text(numero, "Helvetica-Bold", text_w, 11.5, 7.0)
        y1 = LABEL_H - MARGIN - size1
        c.setFont("Helvetica-Bold", size1)
        c.drawString(text_x, y1, numero)

        # Ligne 2 — Nom client
        size2 = _fit_text(client_name, "Helvetica", text_w, 9.5, 6.0)
        y2 = y1 - (size2 + 1.5)
        c.setFont("Helvetica", size2)
        c.drawString(text_x, y2, client_name)

        # Ligne 3 — Matériel
        size3 = _fit_text(materiel_str, "Helvetica", text_w, 8.5, 5.5)
        y3 = y2 - (size3 + 1)
        c.setFont("Helvetica", size3)
        c.drawString(text_x, y3, materiel_str)

        # Ligne 4 — Date de dépôt en petit en bas
        if date_depot:
            date_label = f"Dépôt : {date_depot}"
            size_date = _fit_text(date_label, "Helvetica-Oblique", text_w, 7.0, 5.0)
            c.setFont("Helvetica-Oblique", size_date)
            c.setFillGray(0.25)
            c.drawString(text_x, 2.5 * mm, date_label)  # remontée : le bas des lettres était coupé
            c.setFillGray(0)

        c.showPage()

    c.save()
    buffer.seek(0)
    return buffer.getvalue()

def get_materiel_fourni_list(materiel: Dict[str, bool], autre: str = None) -> List[str]:
    """Convert materiel dict to readable list"""
    labels = {
        "pc_portable": "PC portable",
        "pc_fixe": "PC fixe",
        "sacoche": "Sacoche",
        "imprimante": "Imprimante",
        "chargeur_pc": "Chargeur PC portable",
        "disque_dur_externe": "Disque dur externe",
        "souris": "Souris",
        "webcam": "Webcam",
        "cd_dvd": "CD/DVD divers",
        "clavier": "Clavier",
        "cle_usb": "Clé USB",
        "cables_divers": "Câbles divers",
        "cle_wifi": "Clé Wifi",
        "ecran": "Écran",
        "onduleur": "Onduleur",
        "enceintes": "Enceintes",
        "documents_divers": "Documents divers",
        "ipad": "iPad"
    }
    result = []
    if materiel:
        for key, checked in materiel.items():
            if checked and key in labels:
                result.append(labels[key])
    if autre:
        result.append(f"Autre: {autre}")
    return result

def _heure_locale(iso_value, fallback=""):
    """Heure HH:MM (fuseau du serveur = Paris) calculée depuis une date ISO avec fuseau."""
    try:
        dt = datetime.fromisoformat(str(iso_value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return fallback
        return dt.astimezone().strftime("%H:%M")
    except Exception:
        return fallback


def _fr_date(iso_str: Optional[str]) -> str:
    """Convertit une date ISO (YYYY-MM-DD[T...]) en jj/mm/aaaa."""
    if not iso_str:
        return ""
    raw = iso_str[:10]
    try:
        return datetime.strptime(raw, "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return raw

def generate_client_pdf(reparation: dict, client: dict, tracking_url: str = None, force_no_signature: bool = False) -> bytes:
    """Generate PDF for client (without password, with conditions)"""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, 
                           leftMargin=1.5*cm, rightMargin=1.5*cm,
                           topMargin=1.5*cm, bottomMargin=1.5*cm)
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'],
        fontSize=14, spaceAfter=3, textColor=colors.HexColor('#84CC16'), alignment=1)
    header_style = ParagraphStyle('Header', parent=styles['Normal'],
        fontSize=8, textColor=colors.HexColor('#64748B'), alignment=1)
    section_style = ParagraphStyle('Section', parent=styles['Heading2'],
        fontSize=10, spaceBefore=5, spaceAfter=2, textColor=colors.HexColor('#0F172A'))
    normal_style = ParagraphStyle('CustomNormal', parent=styles['Normal'],
        fontSize=8.5, spaceAfter=2)
    small_style = ParagraphStyle('Small', parent=styles['Normal'],
        fontSize=6.5, textColor=colors.HexColor('#64748B'), spaceAfter=1)
    condition_title = ParagraphStyle('ConditionTitle', parent=styles['Normal'],
        fontSize=7, fontName='Helvetica-Bold', textColor=colors.HexColor('#0F172A'), spaceAfter=1)
    condition_text = ParagraphStyle('ConditionText', parent=styles['Normal'],
        fontSize=6.5, textColor=colors.HexColor('#374151'), spaceAfter=2)
    
    elements = []
    
    # Header
    elements.append(Paragraph(COMPANY_INFO["name"], title_style))
    elements.append(Paragraph(COMPANY_INFO["address"], header_style))
    elements.append(Paragraph(f"Tél: {COMPANY_INFO['phone']} | Email: {COMPANY_INFO['email']}", header_style))
    elements.append(Spacer(1, 6))
    
    # Title with number and date
    elements.append(Paragraph(f"<b>FICHE DE RÉPARATION N° {reparation['numero']}</b>", section_style))
    elements.append(Paragraph(f"Date: {_fr_date(reparation.get('date_creation'))} - Heure: {_heure_locale(reparation.get('date_creation'), reparation.get('heure_creation', ''))}", normal_style))
    if reparation.get('urgence'):
        elements.append(Paragraph("<font color='red'><b>⚠ RÉPARATION URGENTE</b></font>", normal_style))
    elements.append(Spacer(1, 10))
    
    # Client info
    elements.append(Paragraph("<b>INFORMATIONS CLIENT</b>", section_style))
    client_data = [
        ["Nom:", f"{client.get('prenom', '')} {client.get('nom', '')}"],
        ["Téléphone:", client.get('telephone', '-')],
        ["Email:", client.get('email', '-') or '-'],
    ]
    client_table = Table(client_data, colWidths=[3*cm, 13*cm])
    client_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(client_table)
    elements.append(Spacer(1, 5))
    
    # Matériel fourni
    materiel_list = get_materiel_fourni_list(
        reparation.get('materiel_fourni', {}),
        reparation.get('autre_materiel')
    )
    if materiel_list:
        elements.append(Paragraph("<b>MATÉRIEL FOURNI</b>", section_style))
        elements.append(Paragraph(", ".join(materiel_list), normal_style))
        elements.append(Spacer(1, 4))

    # Forfaits appliqués
    forfaits_labels = format_forfaits_list(reparation.get('forfaits'))
    if forfaits_labels:
        elements.append(Paragraph("<b>FORFAITS / OPTIONS</b>", section_style))
        elements.append(Paragraph(", ".join(forfaits_labels), normal_style))
        elements.append(Spacer(1, 4))

    # État du matériel à la prise en charge (protection juridique)
    numero_serie = reparation.get('numero_serie') or ''
    etat_depot = reparation.get('etat_depot') or ''
    if numero_serie or etat_depot:
        elements.append(Paragraph("<b>ÉTAT DU MATÉRIEL À LA PRISE EN CHARGE</b>", section_style))
        if numero_serie:
            elements.append(Paragraph(f"<b>Modèle :</b> {numero_serie}", normal_style))
        if etat_depot:
            elements.append(Paragraph(f"<b>Observations :</b> {etat_depot}", normal_style))
        elements.append(Spacer(1, 4))

    # Description
    elements.append(Paragraph("<b>DESCRIPTION DE LA PANNE</b>", section_style))
    elements.append(Paragraph(reparation.get('description_panne', '-'), normal_style))
    
    if reparation.get('observations_client'):
        elements.append(Spacer(1, 5))
        elements.append(Paragraph("<b>Observations du client:</b>", normal_style))
        elements.append(Paragraph(reparation.get('observations_client', ''), normal_style))
    elements.append(Spacer(1, 4))
    
    # Diagnostic et action
    if reparation.get('diagnostic') or reparation.get('action_realisee'):
        elements.append(Paragraph("<b>DIAGNOSTIC ET INTERVENTION</b>", section_style))
        if reparation.get('diagnostic'):
            elements.append(Paragraph(f"<b>Diagnostic:</b> {reparation.get('diagnostic')}", normal_style))
        if reparation.get('action_realisee'):
            elements.append(Paragraph(f"<b>Action réalisée:</b> {reparation.get('action_realisee')}", normal_style))
        elements.append(Spacer(1, 4))
    
    # Prix et statut
    elements.append(Paragraph("<b>STATUT ET TARIF</b>", section_style))
    status_data = [
        ["Statut:", reparation.get('statut', '-')],
    ]
    if reparation.get('prix'):
        status_data.append(["Prix:", f"{reparation['prix']:.2f} €"])
    status_table = Table(status_data, colWidths=[3*cm, 13*cm])
    status_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(status_table)
    elements.append(Spacer(1, 6))
    
    # QR Code for tracking
    if tracking_url:
        elements.append(Paragraph("<b>SUIVI DE VOTRE RÉPARATION</b>", section_style))
        elements.append(Paragraph(f"Scannez le QR code ou visitez:", small_style))
        elements.append(Paragraph(f"<font color='blue'>{tracking_url}</font>", small_style))
        
        # Generate QR code
        qr_bytes = generate_qr_code(tracking_url)
        qr_img = Image(io.BytesIO(qr_bytes), width=2.5*cm, height=2.5*cm)
        elements.append(qr_img)
        elements.append(Spacer(1, 5))
    
    # Conditions de réparation
    from reportlab.platypus import PageBreak
    elements.append(PageBreak())
    elements.append(Paragraph("<b>CONDITIONS DE RÉPARATION</b>", section_style))
    elements.append(Paragraph("<b>Prise en charge du matériel :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["prise_en_charge"], condition_text))
    elements.append(Paragraph("<b>Données et sauvegarde :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["donnees"], condition_text))
    elements.append(Paragraph("<b>Tarifs des réparations :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["tarifs"], condition_text))
    elements.append(Paragraph("<b>Devis et diagnostic :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["devis"], condition_text))
    elements.append(Paragraph("<b>Récupération de données :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["recuperation"], condition_text))
    elements.append(Paragraph("<b>Imprimantes :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["imprimantes"], condition_text))
    elements.append(Paragraph("<b>Montage et matériel Dclic :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["montage"], condition_text))
    elements.append(Paragraph("<b>Intervention à domicile :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["domicile"], condition_text))
    elements.append(Paragraph("<b>Délais :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["delais"], condition_text))
    elements.append(Paragraph("<b>Garantie :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["garantie"], condition_text))
    elements.append(Paragraph("<b>Abandon du matériel :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["abandon"], condition_text))
    elements.append(Paragraph("<b>Paiement :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["paiement"], condition_text))
    elements.append(Paragraph("<b>Acceptation :</b>", condition_title))
    elements.append(Paragraph(conditions_pour(reparation.get("date_creation"))["acceptation"], condition_text))
    
    elements.append(Spacer(1, 6))
    # Bloc signature
    if reparation.get("signature_b64"):
        signataire = reparation.get("nom_signataire") or f"{client.get('prenom','')} {client.get('nom','')}".strip()
        date_sig_iso = reparation.get("date_signature", "")[:10]
        # Format jj/mm/aaaa
        if date_sig_iso and len(date_sig_iso) == 10:
            try:
                date_sig = datetime.strptime(date_sig_iso, "%Y-%m-%d").strftime("%d/%m/%Y")
            except Exception:
                date_sig = date_sig_iso
        else:
            date_sig = date_sig_iso
        elements.append(Paragraph("<b>Lu et approuvé, bon pour accord</b>", normal_style))
        elements.append(Paragraph(f"Nom : {signataire}    —    Date : {date_sig}", normal_style))
        elements.append(Spacer(1, 6))
        try:
            raw = reparation["signature_b64"]
            if raw.startswith("data:"):
                raw = raw.split(",", 1)[1]
            sig_bytes = base64.b64decode(raw)
            # Signature triplée : 15cm × 6cm (était 5cm × 2cm)
            sig_img = Image(io.BytesIO(sig_bytes), width=8 * cm, height=3 * cm)
            elements.append(sig_img)
        except Exception as exc:
            logger.error(f"Failed to embed signature: {exc}")
            elements.append(Paragraph("<i>[Signature non affichable]</i>", small_style))
    elif reparation.get("envoye_sans_signature") or force_no_signature:
        elements.append(Paragraph(
            "<font color='#DC2626'><b>Document envoyé sans signature du client</b></font>",
            normal_style,
        ))
    else:
        elements.append(Paragraph("Signature du client (lu et approuvé) :", normal_style))
        elements.append(Spacer(1, 20))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()

def generate_compte_rendu_pdf(reparation: dict, client: dict, ad_banner_bytes: Optional[bytes] = None) -> bytes:
    """Fiche compte rendu — tout sur UNE seule page A4.
    Le bandeau publicitaire est dessiné directement sur le canvas au bas de la page
    (via onFirstPage), avec réservation d'un bottomMargin adapté pour que le texte
    ne déborde jamais dessus.
    """
    buffer = io.BytesIO()

    # Préparation du bandeau (sanitization + dimensions finales) AVANT doc
    banner_draw = None
    banner_h = 0
    if ad_banner_bytes:
        try:
            from PIL import Image as PILImage
            pil = PILImage.open(io.BytesIO(ad_banner_bytes))
            pil.verify()
            pil = PILImage.open(io.BytesIO(ad_banner_bytes))
            if pil.mode in ("P", "RGBA"):
                pil = pil.convert("RGB")
            clean = io.BytesIO()
            pil.save(clean, format="JPEG", quality=85)
            clean.seek(0)
            iw, ih = pil.size
            max_w = 17 * cm
            max_h = 5 * cm  # bandeau plus compact pour garantir 1 page
            ratio = min(max_w / iw, max_h / ih)
            banner_w = iw * ratio
            banner_h = ih * ratio
            banner_draw = (clean, banner_w, banner_h)
        except Exception as exc:
            logger.error(f"Failed to prepare ad banner: {exc}")

    # Marge basse = hauteur bandeau + petit padding (si pas de bandeau, marge standard)
    bottom_margin = (banner_h + 0.8 * cm) if banner_h else 1.2 * cm

    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.2 * cm, bottomMargin=bottom_margin)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('Title', parent=styles['Heading1'],
                                 fontSize=16, spaceAfter=4,
                                 textColor=colors.HexColor('#84CC16'), alignment=1)
    header_style = ParagraphStyle('Header', parent=styles['Normal'],
                                  fontSize=8, textColor=colors.HexColor('#64748B'), alignment=1)
    section_style = ParagraphStyle('Section', parent=styles['Heading2'],
                                   fontSize=10.5, spaceBefore=8, spaceAfter=3,
                                   textColor=colors.HexColor('#0F172A'))
    normal_style = ParagraphStyle('Normal', parent=styles['Normal'],
                                  fontSize=9.5, spaceAfter=2, leading=12)
    thank_style = ParagraphStyle('Thank', parent=styles['Normal'],
                                 fontSize=10, fontName='Helvetica-Oblique',
                                 textColor=colors.HexColor('#0F172A'), alignment=1, spaceAfter=4)
    tip_style = ParagraphStyle('Tip', parent=styles['Normal'],
                               fontSize=9.5, textColor=colors.HexColor('#374151'),
                               leading=13, spaceAfter=2)

    elements = []

    # En-tête
    elements.append(Paragraph(COMPANY_INFO["name"], title_style))
    elements.append(Paragraph(COMPANY_INFO["address"], header_style))
    elements.append(Paragraph(
        f"Tél : {COMPANY_INFO['phone']} | Email : {COMPANY_INFO['email']}",
        header_style))
    elements.append(Spacer(1, 6))

    elements.append(Paragraph(
        f"<b>COMPTE RENDU DE RÉPARATION — N° {reparation['numero']}</b>",
        section_style))
    elements.append(Paragraph(
        f"Date de dépôt : {_fr_date(reparation.get('date_creation'))} — "
        f"Date d'édition : {datetime.now().strftime('%d/%m/%Y')}",
        normal_style))
    elements.append(Spacer(1, 3))

    # Remerciement
    elements.append(Paragraph(
        f"Bonjour {client.get('prenom', '')} {client.get('nom', '')},<br/>"
        "Merci pour votre confiance. Voici le récapitulatif de l'intervention réalisée.",
        thank_style))

    # Client + matériel (compact)
    materiel_list = get_materiel_fourni_list(
        reparation.get('materiel_fourni', {}),
        reparation.get('autre_materiel'))
    info_data = [
        ["Client :", f"{client.get('prenom', '')} {client.get('nom', '')}"],
        ["Téléphone :", client.get('telephone', '-') or '-'],
        ["Matériel :", ", ".join(materiel_list) if materiel_list else "-"],
    ]
    if reparation.get('numero_serie'):
        info_data.append(["Modèle :", reparation.get('numero_serie', '-')])
    info_table = Table(info_data, colWidths=[3.5 * cm, 14.5 * cm])
    info_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9.5),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('LINEBELOW', (0, 0), (-1, -1), 0.3, colors.HexColor('#E5E7EB')),
    ]))
    elements.append(info_table)

    # Ce qui a été fait
    elements.append(Paragraph("<b>PROBLÈME SIGNALÉ</b>", section_style))
    elements.append(Paragraph((reparation.get('description_panne') or '-').replace('\n', '<br/>'), normal_style))

    if reparation.get('diagnostic'):
        elements.append(Paragraph("<b>DIAGNOSTIC</b>", section_style))
        elements.append(Paragraph(reparation['diagnostic'].replace('\n', '<br/>'), normal_style))

    if reparation.get('action_realisee'):
        elements.append(Paragraph("<b>INTERVENTION RÉALISÉE</b>", section_style))
        elements.append(Paragraph(reparation['action_realisee'].replace('\n', '<br/>'), normal_style))

    # Prix
    prix = reparation.get('prix')
    if prix is not None:
        prix_table = Table(
            [["Montant total de l'intervention :", f"{float(prix):.2f} €"]],
            colWidths=[12 * cm, 6 * cm],
        )
        prix_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (0, 0), 10.5),
            ('FONTNAME', (1, 0), (1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (1, 0), (1, 0), 13),
            ('TEXTCOLOR', (1, 0), (1, 0), colors.HexColor('#84CC16')),
            ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F1F5F9')),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 5),
            ('TOPPADDING', (0, 0), (-1, 0), 5),
        ]))
        elements.append(Spacer(1, 6))
        elements.append(prix_table)

    # Conseils
    conseils = (reparation.get('conseils') or '').strip()
    if conseils:
        elements.append(Paragraph("<b>NOS CONSEILS</b>", section_style))
        tip_table = Table([[Paragraph(conseils.replace('\n', '<br/>'), tip_style)]],
                          colWidths=[18 * cm])
        tip_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F7FEE7')),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#84CC16')),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        elements.append(tip_table)

    # Message de fin
    elements.append(Spacer(1, 6))
    elements.append(Paragraph(
        "Nous restons à votre disposition pour toute question concernant cette intervention. "
        "N'hésitez pas à nous recommander auprès de vos proches !",
        normal_style))

    # Callback canvas : dessine le bandeau publicitaire en bas, fixe
    def _draw_banner(canvas, _doc):
        if not banner_draw:
            return
        clean_buf, bw, bh = banner_draw
        clean_buf.seek(0)
        page_w, _ = A4
        x = (page_w - bw) / 2
        y = 0.6 * cm  # 6 mm du bord inférieur
        try:
            canvas.drawImage(
                ImageReader(clean_buf), x, y,
                width=bw, height=bh,
                preserveAspectRatio=True, mask='auto')
        except Exception as exc:
            logger.error(f"Failed to draw banner on canvas: {exc}")

    doc.build(elements, onFirstPage=_draw_banner, onLaterPages=_draw_banner)
    buffer.seek(0)
    return buffer.getvalue()



def generate_internal_pdf(reparation: dict, client: dict) -> bytes:
    """Generate internal PDF (with password and all details)"""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                           leftMargin=1.5*cm, rightMargin=1.5*cm,
                           topMargin=1.5*cm, bottomMargin=1.5*cm)
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'],
        fontSize=16, spaceAfter=10, textColor=colors.HexColor('#0F172A'), alignment=1)
    internal_badge = ParagraphStyle('InternalBadge', parent=styles['Normal'],
        fontSize=10, textColor=colors.white, backColor=colors.HexColor('#DC2626'),
        alignment=1, spaceBefore=5, spaceAfter=10)
    section_style = ParagraphStyle('Section', parent=styles['Heading2'],
        fontSize=11, spaceBefore=12, spaceAfter=6, textColor=colors.HexColor('#0F172A'))
    normal_style = ParagraphStyle('CustomNormal', parent=styles['Normal'],
        fontSize=9, spaceAfter=3)
    
    elements = []
    
    # Internal badge
    elements.append(Paragraph("*** DOCUMENT INTERNE - NE PAS TRANSMETTRE AU CLIENT ***", internal_badge))
    
    # Header
    elements.append(Paragraph(f"FICHE INTERNE N° {reparation['numero']}", title_style))
    elements.append(Paragraph(f"Date: {_fr_date(reparation.get('date_creation'))} - Heure: {_heure_locale(reparation.get('date_creation'), reparation.get('heure_creation', ''))}", normal_style))
    if reparation.get('urgence'):
        elements.append(Paragraph("<font color='red'><b>⚠ RÉPARATION URGENTE</b></font>", normal_style))
    elements.append(Spacer(1, 10))
    
    # Client info
    elements.append(Paragraph("<b>CLIENT</b>", section_style))
    client_data = [
        ["Nom:", f"{client.get('prenom', '')} {client.get('nom', '')}"],
        ["Téléphone:", client.get('telephone', '-')],
        ["Email:", client.get('email', '-') or '-'],
        ["Adresse:", client.get('adresse', '-') or '-'],
    ]
    client_table = Table(client_data, colWidths=[3*cm, 13*cm])
    client_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(client_table)
    elements.append(Spacer(1, 10))
    
    # Matériel fourni
    materiel_list = get_materiel_fourni_list(
        reparation.get('materiel_fourni', {}),
        reparation.get('autre_materiel')
    )
    if materiel_list:
        elements.append(Paragraph("<b>MATÉRIEL FOURNI</b>", section_style))
        elements.append(Paragraph(", ".join(materiel_list), normal_style))
        elements.append(Spacer(1, 10))

    # Forfaits appliqués
    forfaits_labels = format_forfaits_list(reparation.get('forfaits'))
    if forfaits_labels:
        elements.append(Paragraph("<b>FORFAITS / OPTIONS</b>", section_style))
        elements.append(Paragraph(", ".join(forfaits_labels), normal_style))
        elements.append(Spacer(1, 10))

    # MOT DE PASSE (visible only on internal) + N° série
    elements.append(Paragraph("<b>INFORMATIONS TECHNIQUES</b>", section_style))
    tech_data = [
        ["Mot de passe:", reparation.get('mot_de_passe', '-') or '-'],
        ["Modèle:", reparation.get('numero_serie', '-') or '-'],
    ]
    tech_table = Table(tech_data, colWidths=[3*cm, 13*cm])
    tech_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('BACKGROUND', (1, 0), (1, -1), colors.HexColor('#E5E7EB')),
    ]))
    elements.append(tech_table)
    elements.append(Spacer(1, 10))

    # État à la prise en charge
    if reparation.get('etat_depot'):
        elements.append(Paragraph("<b>ÉTAT DU MATÉRIEL À LA PRISE EN CHARGE</b>", section_style))
        elements.append(Paragraph(reparation.get('etat_depot', ''), normal_style))
        elements.append(Spacer(1, 10))
    
    # Description
    elements.append(Paragraph("<b>DESCRIPTION DE LA PANNE</b>", section_style))
    elements.append(Paragraph(reparation.get('description_panne', '-'), normal_style))
    
    if reparation.get('observations_client'):
        elements.append(Spacer(1, 5))
        elements.append(Paragraph(f"<b>Observations client:</b> {reparation.get('observations_client')}", normal_style))
    elements.append(Spacer(1, 10))
    
    # Diagnostic et action
    elements.append(Paragraph("<b>DIAGNOSTIC ET INTERVENTION</b>", section_style))
    elements.append(Paragraph(f"<b>Diagnostic:</b> {(reparation.get('diagnostic', '-') or '-').replace(chr(10), '<br/>')}", normal_style))
    elements.append(Paragraph(f"<b>Action réalisée:</b> {(reparation.get('action_realisee', '-') or '-').replace(chr(10), '<br/>')}", normal_style))
    elements.append(Spacer(1, 10))
    
    # Status
    elements.append(Paragraph("<b>STATUT</b>", section_style))
    status_data = [
        ["Statut client:", reparation.get('statut', '-')],
        ["Statut interne:", reparation.get('statut_interne', '-')],
        ["Prix:", f"{reparation.get('prix', 0):.2f} €" if reparation.get('prix') else '-'],
    ]
    status_table = Table(status_data, colWidths=[3*cm, 13*cm])
    status_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(status_table)
    
    elements.append(Spacer(1, 20))
    elements.append(Paragraph(f"Créé le: {_fr_date(reparation.get('date_creation'))}", normal_style))
    elements.append(Paragraph(f"Modifié le: {reparation['date_modification']}", normal_style))
    elements.append(Paragraph(f"Tracking ID: {reparation.get('tracking_id', '-')}", normal_style))
    
    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()

# ===================== API ROUTES =====================

@api_router.get("/")
async def root():
    return {"message": "DCLIC Informatique API", "status": "running"}

# Dashboard
@api_router.get("/dashboard/stats", response_model=DashboardStats)
async def get_dashboard_stats():
    """Get dashboard statistics"""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    total_clients = await db.clients.count_documents({})
    total_reparations = await db.reparations.count_documents({})
    reparations_en_cours = await db.reparations.count_documents({"statut_interne": "En cours"})
    reparations_terminees = await db.reparations.count_documents({"statut_interne": "Terminé"})
    total_commandes = await db.commandes.count_documents({})
    commandes_en_attente = await db.commandes.count_documents({"statut": {"$nin": ["Livré/Récupéré", "Réglé", "Annulé"]}})
    
    # Cash register for today
    today_entries = await db.caisse.find(
        {"date": {"$regex": f"^{today}"}},
        {"_id": 0}
    ).to_list(1000)
    
    total_entrees = sum(e["montant"] for e in today_entries if e["type"] == "entree")
    total_sorties = sum(e["montant"] for e in today_entries if e["type"] == "sortie")
    
    # Also add encaissements
    today_encaissements = await db.encaissements.find(
        {"date": {"$regex": f"^{today}"}},
        {"_id": 0}
    ).to_list(1000)
    total_entrees += sum(e.get("montant_ttc", e.get("montant", 0)) or 0 for e in today_encaissements)
    
    return DashboardStats(
        total_clients=total_clients,
        total_reparations=total_reparations,
        reparations_en_cours=reparations_en_cours,
        reparations_terminees=reparations_terminees,
        total_commandes=total_commandes,
        commandes_en_attente=commandes_en_attente,
        total_caisse_jour=total_entrees - total_sorties,
        total_entrees_jour=total_entrees,
        total_sorties_jour=total_sorties
    )

# ===================== CLIENTS CRUD =====================

@api_router.post("/clients", response_model=Client)
async def create_client(client: ClientCreate):
    """Create a new client"""
    now = datetime.now(timezone.utc).isoformat()
    client_doc = {
        "id": str(uuid.uuid4()),
        "nom": client.nom,
        "prenom": client.prenom,
        "societe": client.societe,
        "telephone": client.telephone,
        "telephone2": client.telephone2,
        "email": client.email,
        "adresse": client.adresse,
        "created_at": now,
        "updated_at": now
    }
    await db.clients.insert_one(client_doc)
    client_doc.pop("_id", None)
    return client_doc

@api_router.get("/clients", response_model=List[Client])
async def get_clients(
    search: Optional[str] = Query(None, description="Search by name or phone"),
    limit: int = Query(2500, le=5000)
):
    """Get all clients with optional search"""
    if search:
        all_clients = await db.clients.find({}, {"_id": 0}).to_list(500)
        search_lower = search.lower()
        search_normalized = unidecode(search_lower)
        
        matched_clients = []
        for c in all_clients:
            nom_normalized = unidecode(c.get("nom", "").lower())
            prenom_normalized = unidecode(c.get("prenom", "").lower())
            societe_normalized = unidecode((c.get("societe") or "").lower())
            full_name = f"{prenom_normalized} {nom_normalized}"
            telephone = c.get("telephone", "")
            
            if search in telephone:
                matched_clients.append(c)
                continue
            
            if (levenshtein_ratio(search_normalized, nom_normalized) > 0.7 or
                levenshtein_ratio(search_normalized, prenom_normalized) > 0.7 or
                levenshtein_ratio(search_normalized, full_name) > 0.6 or
                search_normalized in nom_normalized or
                search_normalized in prenom_normalized or
                (societe_normalized and search_normalized in societe_normalized)):
                matched_clients.append(c)
        
        return matched_clients[:limit]
    
    clients = await db.clients.find({}, {"_id": 0}).to_list(limit)
    return clients

@api_router.get("/clients/{client_id}", response_model=Client)
async def get_client(client_id: str):
    """Get a specific client"""
    client = await db.clients.find_one({"id": client_id}, {"_id": 0})
    if not client:
        raise HTTPException(status_code=404, detail="Client non trouvé")
    return client

@api_router.get("/clients/{client_id}/reparations")
async def get_client_reparations(client_id: str):
    """Get all repairs for a specific client"""
    reparations = await db.reparations.find({"client_id": client_id}, {"_id": 0}).sort("date_creation", -1).to_list(100)
    return reparations

@api_router.get("/clients/{client_id}/commandes")
async def get_client_commandes(client_id: str):
    """Get all orders for a specific client"""
    commandes = await db.commandes.find({"client_id": client_id}, {"_id": 0}).sort("date_creation", -1).to_list(100)
    return commandes

@api_router.put("/clients/{client_id}", response_model=Client)
async def update_client(client_id: str, update: ClientUpdate):
    """Update a client"""
    existing = await db.clients.find_one({"id": client_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Client non trouvé")
    
    update_data = {k: v for k, v in update.model_dump().items() if v is not None}
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.clients.update_one({"id": client_id}, {"$set": update_data})
    
    updated = await db.clients.find_one({"id": client_id}, {"_id": 0})
    return updated

@api_router.delete("/clients/{client_id}")
async def delete_client(client_id: str):
    """Delete a client"""
    result = await db.clients.delete_one({"id": client_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Client non trouvé")
    return {"message": "Client supprimé"}

# ===================== REPARATIONS CRUD =====================

@api_router.get("/reparations/statuts-client")
async def get_statuts_client():
    """Get available client statuses"""
    return {"statuts": STATUTS_CLIENT}

@api_router.get("/reparations/materiel-options")
async def get_materiel_options():
    """Get available equipment options"""
    labels = {
        "pc_portable": "PC portable", "pc_fixe": "PC fixe", "sacoche": "Sacoche",
        "imprimante": "Imprimante", "chargeur_pc": "Chargeur PC portable",
        "disque_dur_externe": "Disque dur externe", "souris": "Souris", "webcam": "Webcam",
        "cd_dvd": "CD/DVD divers", "clavier": "Clavier", "cle_usb": "Clé USB",
        "cables_divers": "Câbles divers", "cle_wifi": "Clé Wifi", "ecran": "Écran",
        "onduleur": "Onduleur", "enceintes": "Enceintes", "documents_divers": "Documents divers",
        "ipad": "iPad"
    }
    return {"options": labels}

@api_router.post("/reparations", response_model=Reparation)
async def create_reparation(reparation: ReparationCreate):
    """Create a new repair"""
    client = await db.clients.find_one({"id": reparation.client_id}, {"_id": 0})
    if not client:
        raise HTTPException(status_code=404, detail="Client non trouvé")
    
    now = datetime.now(timezone.utc)
    numero = await get_next_repair_number()
    tracking_id = str(uuid.uuid4())[:8].upper()
    
    rep_doc = {
        "id": str(uuid.uuid4()),
        "numero": numero,
        "tracking_id": tracking_id,
        "client_id": reparation.client_id,
        "materiel_fourni": reparation.materiel_fourni or {},
        "autre_materiel": reparation.autre_materiel,
        "forfaits": reparation.forfaits or [],
        "urgence": "urgence_89" in (reparation.forfaits or []),
        "mot_de_passe": reparation.mot_de_passe,
        "description_panne": reparation.description_panne,
        "observations_client": reparation.observations_client,
        "numero_serie": reparation.numero_serie,
        "etat_depot": reparation.etat_depot,
        "diagnostic": reparation.diagnostic,
        "action_realisee": reparation.action_realisee,
        "conseils": reparation.conseils,
        "prix": reparation.prix,
        "statut": reparation.statut,
        "statut_interne": reparation.statut_interne,
        "date_creation": now.isoformat(),
        "heure_creation": now.astimezone().strftime("%H:%M"),
        "date_modification": now.isoformat()
    }
    
    await db.reparations.insert_one(rep_doc)
    rep_doc.pop("_id", None)
    rep_doc["client_nom"] = client.get("nom")
    rep_doc["client_prenom"] = client.get("prenom")
    rep_doc["client_email"] = client.get("email")
    rep_doc["client_telephone"] = client.get("telephone")
    # Mail de création supprimé : l'e-mail part après la signature du client (voir save_signature)
    return rep_doc

@api_router.get("/reparations", response_model=List[Reparation])
async def get_reparations(
    search: Optional[str] = Query(None),
    statut: Optional[str] = Query(None),
    statut_interne: Optional[str] = Query(None),
    limit: int = Query(2500, le=5000)
):
    """Get all repairs with optional filters"""
    query = {}
    
    if statut:
        query["statut"] = statut
    if statut_interne:
        query["statut_interne"] = statut_interne
    
    reparations = await db.reparations.find(query, {"_id": 0}).sort("date_creation", -1).to_list(limit)
    
    for rep in reparations:
        # Migrate old data: if description_panne doesn't exist, use probleme_declare
        if "description_panne" not in rep and "probleme_declare" in rep:
            rep["description_panne"] = rep.get("probleme_declare", "")
        
        # Add missing fields for old records
        if "tracking_id" not in rep:
            rep["tracking_id"] = str(uuid.uuid4())[:8].upper()
        if "heure_creation" not in rep:
            rep["heure_creation"] = ""
        if "statut_interne" not in rep:
            rep["statut_interne"] = "Terminé" if rep.get("statut") == "Terminé" else "En cours"
        
        client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
        if client:
            rep["client_nom"] = client.get("nom")
            rep["client_prenom"] = client.get("prenom")
            rep["client_email"] = client.get("email")
            rep["client_telephone"] = client.get("telephone")
    
    if search:
        search_normalized = unidecode(search.lower())
        filtered = []
        for rep in reparations:
            client_name = f"{rep.get('client_prenom', '')} {rep.get('client_nom', '')}".lower()
            client_name_normalized = unidecode(client_name)
            numero = rep.get("numero", "").lower()
            
            if (search_normalized in client_name_normalized or
                search_normalized in numero or
                levenshtein_ratio(search_normalized, client_name_normalized) > 0.6):
                filtered.append(rep)
        
        return filtered
    
    return reparations

@api_router.get("/reparations/{reparation_id}", response_model=Reparation)
async def get_reparation(reparation_id: str):
    """Get a specific repair"""
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    
    # Migrate old data
    if "description_panne" not in rep and "probleme_declare" in rep:
        rep["description_panne"] = rep.get("probleme_declare", "")
    if "tracking_id" not in rep:
        rep["tracking_id"] = str(uuid.uuid4())[:8].upper()
    if "heure_creation" not in rep:
        rep["heure_creation"] = ""
    if "statut_interne" not in rep:
        rep["statut_interne"] = "Terminé" if rep.get("statut") == "Terminé" else "En cours"
    
    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
    if client:
        rep["client_nom"] = client.get("nom")
        rep["client_prenom"] = client.get("prenom")
        rep["client_email"] = client.get("email")
        rep["client_telephone"] = client.get("telephone")
    
    return rep

@api_router.put("/reparations/{reparation_id}", response_model=Reparation)
async def update_reparation(reparation_id: str, update: ReparationUpdate):
    """Update a repair"""
    existing = await db.reparations.find_one({"id": reparation_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    
    update_data = {k: v for k, v in update.model_dump().items() if v is not None}
    update_data["date_modification"] = datetime.now(timezone.utc).isoformat()

    # Synchronise le legacy "urgence" avec la présence de "urgence_89" dans forfaits
    if "forfaits" in update_data:
        update_data["urgence"] = "urgence_89" in (update_data["forfaits"] or [])

    await db.reparations.update_one({"id": reparation_id}, {"$set": update_data})
    
    updated = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    
    # Migrate old data
    if "description_panne" not in updated and "probleme_declare" in updated:
        updated["description_panne"] = updated.get("probleme_declare", "")
    if "tracking_id" not in updated:
        updated["tracking_id"] = str(uuid.uuid4())[:8].upper()
    if "heure_creation" not in updated:
        updated["heure_creation"] = ""
    if "statut_interne" not in updated:
        updated["statut_interne"] = "Terminé" if updated.get("statut") == "Terminé" else "En cours"
    
    client = await db.clients.find_one({"id": updated["client_id"]}, {"_id": 0})
    if client:
        updated["client_nom"] = client.get("nom")
        updated["client_prenom"] = client.get("prenom")
        updated["client_email"] = client.get("email")
        updated["client_telephone"] = client.get("telephone")
    statut_changed = "statut" in update_data and update_data["statut"] != existing.get("statut")
    if statut_changed and client and client.get("email"):
        try:
            frontend_url = os.environ.get('FRONTEND_URL', 'https://app.d-clic-informatique.fr')
            tracking_url = f"{frontend_url}/suivi/{updated.get('tracking_id', '')}"
            pdf_content = generate_client_pdf(updated, client, tracking_url, force_no_signature=True)
            filename = sanitize_filename(f"Reparation_n{updated['numero']}.pdf")
            html_content = _build_email_html(client, updated, tracking_url)
            subject = f"Mise à jour réparation n°{updated['numero']} - {COMPANY_INFO['name']}"
            await asyncio.to_thread(_send_email_smtp, client["email"], subject, html_content, pdf_content, filename)
            await db.reparations.update_one({"id": reparation_id}, {"$set": {"email_envoye": True, "date_email": datetime.now(timezone.utc).isoformat()}, "$push": {"email_log": {"type": "statut", "label": update_data.get("statut") or "Statut", "date": datetime.now(timezone.utc).astimezone().strftime("%d/%m/%Y"), "heure": datetime.now(timezone.utc).astimezone().strftime("%H:%M"), "email": client["email"]}}})
            logger.info(f"Mail statut envoyé à {client['email']}")
        except Exception as e:
            logger.error(f"Echec mail statut: {e}")
    nouveau_statut = update_data.get("statut","")
    if statut_changed and nouveau_statut == "Appareil prêt" and client and client.get("telephone") and SWEEGO_API_KEY:
        try:
            frontend_url = os.environ.get('FRONTEND_URL', 'https://app.d-clic-informatique.fr')
            tracking_url = f"{frontend_url}/suivi/{updated.get('tracking_id', '')}"
            sms_msg = f"Bonjour {client.get('prenom','')}, votre appareil (reparation n°{updated['numero']}) est pret a etre recupere chez D-Clic Informatique. Suivi : {tracking_url}"
            await asyncio.to_thread(_send_sms_sweego, client["telephone"], sms_msg)
            logger.info(f"SMS pret envoye a {client['telephone']}")
            from datetime import datetime as _dt2
            _now2 = _dt2.now()
            await db.reparations.update_one({"id": updated["id"]}, {"$push": {"sms_log": {"type": "pret", "label": "Appareil prêt", "date": _now2.strftime("%d/%m/%Y"), "heure": _now2.strftime("%H:%M"), "telephone": client["telephone"]}}})
        except Exception as e:
            logger.error(f"Echec SMS statut: {e}")
    return updated

@api_router.delete("/reparations/{reparation_id}")
async def delete_reparation(reparation_id: str):
    """Delete a repair"""
    result = await db.reparations.delete_one({"id": reparation_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    return {"message": "Réparation supprimée"}

# ===================== SIGNATURE CLIENT =====================

class SignatureInput(BaseModel):
    signature_b64: str
    nom_signataire: Optional[str] = None
    accepte_conditions: bool = True

@api_router.get("/reparations/{reparation_id}/public")
async def get_reparation_public(reparation_id: str):
    """Fiche simplifiée pour le mode signature client (pas de données sensibles)"""
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
    materiel_list = get_materiel_fourni_list(rep.get("materiel_fourni", {}), rep.get("autre_materiel"))
    return {
        "id": rep["id"],
        "numero": rep.get("numero"),
        "date_creation": _fr_date(rep.get("date_creation")),
        "client_nom": client.get("nom") if client else "",
        "client_prenom": client.get("prenom") if client else "",
        "client_telephone": client.get("telephone") if client else "",
        "materiel": materiel_list,
        "description_panne": rep.get("description_panne", ""),
        "numero_serie": rep.get("numero_serie", ""),
        "etat_depot": rep.get("etat_depot", ""),
        "urgence": rep.get("urgence", False),
        "forfaits": rep.get("forfaits", []),
        "signature_b64": rep.get("signature_b64"),
        "date_signature": rep.get("date_signature"),
        "nom_signataire": rep.get("nom_signataire"),
        "conditions": conditions_pour(rep.get("date_creation")),
        "company": COMPANY_INFO,
    }

@api_router.post("/reparations/{reparation_id}/signature")
async def save_signature(reparation_id: str, payload: SignatureInput):
    """Enregistre la signature du client (écrase la précédente si présente)"""
    if not payload.accepte_conditions:
        raise HTTPException(status_code=400, detail="Les conditions de réparation doivent être acceptées")
    if not payload.signature_b64 or len(payload.signature_b64) < 100:
        raise HTTPException(status_code=400, detail="Signature invalide")

    rep = await db.reparations.find_one({"id": reparation_id})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")

    now = datetime.now(timezone.utc).isoformat()
    await db.reparations.update_one(
        {"id": reparation_id},
        {"$set": {
            "signature_b64": payload.signature_b64,
            "nom_signataire": payload.nom_signataire,
            "date_signature": now,
            "envoye_sans_signature": False,
            "date_modification": now,
        }}
    )
    # Libère l'iPad terminal si cette fiche y était assignée
    state = await db.ipad_state.find_one({"_id": "current"})
    if state and state.get("reparation_id") == reparation_id:
        await db.ipad_state.update_one(
            {"_id": "current"},
            {"$set": {"reparation_id": None, "assigned_at": None}},
        )
    # Envoi du mail au client avec la fiche SIGNEE
    try:
        rep_signee = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
        client_sig = await db.clients.find_one({"id": rep_signee["client_id"]}, {"_id": 0}) if rep_signee else None
        if client_sig and client_sig.get("email"):
            frontend_url = os.environ.get('FRONTEND_URL', 'https://app.d-clic-informatique.fr')
            tracking_url = f"{frontend_url}/suivi/{rep_signee.get('tracking_id', '')}"
            pdf_content = generate_client_pdf(rep_signee, client_sig, tracking_url)
            filename = sanitize_filename(f"Reparation_n{rep_signee['numero']}.pdf")
            html_content = _build_email_html(client_sig, rep_signee, tracking_url)
            subject = f"Réparation enregistrée n°{rep_signee['numero']} - {COMPANY_INFO['name']}"
            await asyncio.to_thread(_send_email_smtp, client_sig["email"], subject, html_content, pdf_content, filename)
            await db.reparations.update_one({"id": reparation_id}, {"$set": {"email_envoye": True, "date_email": datetime.now(timezone.utc).isoformat()}, "$push": {"email_log": {"type": "signature", "label": "Signature", "date": datetime.now(timezone.utc).astimezone().strftime("%d/%m/%Y"), "heure": datetime.now(timezone.utc).astimezone().strftime("%H:%M"), "email": client_sig["email"]}}})
            logger.info(f"Mail fiche signée envoyé à {client_sig['email']}")
    except Exception as e:
        logger.error(f"Echec mail après signature: {e}")
    # SMS de dépôt : après la signature, une seule fois par fiche
    try:
        rep_sms = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
        client_sms = await db.clients.find_one({"id": rep_sms["client_id"]}, {"_id": 0}) if rep_sms else None
        deja = any(e.get("type") == "depot" for e in (rep_sms or {}).get("sms_log") or [])
        if client_sms and client_sms.get("telephone") and SWEEGO_API_KEY and not deja:
            frontend_url = os.environ.get('FRONTEND_URL', 'https://app.d-clic-informatique.fr')
            sms_msg = f"Bonjour {client_sms.get('prenom','')}, votre reparation no {rep_sms['numero']} est enregistree chez D-Clic Informatique. Suivi : {frontend_url}/suivi/{rep_sms.get('tracking_id', '')}"
            await asyncio.to_thread(_send_sms_sweego, client_sms["telephone"], sms_msg)
            _now = datetime.now().astimezone()
            await db.reparations.update_one({"id": reparation_id}, {"$push": {"sms_log": {"type": "depot", "label": "Dépôt", "date": _now.strftime("%d/%m/%Y"), "heure": _now.strftime("%H:%M"), "telephone": client_sms["telephone"]}}})
    except Exception as e:
        logger.error(f"Echec SMS apres signature: {e}")
    return {"ok": True, "date_signature": now}

@api_router.delete("/reparations/{reparation_id}/signature")
async def delete_signature(reparation_id: str):
    """Supprime la signature (permet une re-signature)"""
    rep = await db.reparations.find_one({"id": reparation_id})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    await db.reparations.update_one(
        {"id": reparation_id},
        {"$set": {
            "signature_b64": None,
            "nom_signataire": None,
            "date_signature": None,
            "date_modification": datetime.now(timezone.utc).isoformat(),
        }}
    )
    return {"ok": True}


class EncaisserReparationPayload(BaseModel):
    paiements: List[PaiementDetail]
    type_recette: Optional[str] = None  # par défaut déduit du prix
    remarque: Optional[str] = None


@api_router.post("/reparations/{reparation_id}/encaisser")
async def encaisser_reparation(reparation_id: str, payload: EncaisserReparationPayload):
    """Marque une réparation comme encaissée et crée automatiquement l'encaissement correspondant."""
    rep = await db.reparations.find_one({"id": reparation_id})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    if rep.get("encaissement_id"):
        raise HTTPException(status_code=400, detail="Cette réparation a déjà été encaissée")

    prix = float(rep.get("prix") or 0)
    if prix <= 0:
        raise HTTPException(status_code=400, detail="Veuillez saisir un prix sur la fiche avant d'encaisser")

    # Somme des paiements
    valid_paiements = [p for p in payload.paiements if p.mode and p.montant and p.montant > 0]
    if not valid_paiements:
        raise HTTPException(status_code=400, detail="Au moins un mode de paiement avec montant requis")
    total_pay = round(sum(p.montant for p in valid_paiements), 2)
    if abs(total_pay - prix) > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"La somme des paiements ({total_pay:.2f} €) ne correspond pas au prix ({prix:.2f} €)"
        )

    # Type de recette : fourni OU déduit du prix
    type_recette = payload.type_recette
    if not type_recette:
        type_recette = type_recette_depuis(prix, rep.get("forfaits"))

    now = datetime.now(timezone.utc).isoformat()
    enc_id = str(uuid.uuid4())
    ht = round(prix / 1.2, 2)
    remarque = (payload.remarque or "").strip() or f"Encaissement fiche {rep.get('numero', '')}"

    enc_doc = {
        "id": enc_id,
        "type_recette": type_recette,
        "montant_ttc": prix,
        "montant_ht": ht,
        "paiements": [p.model_dump() for p in valid_paiements],
        "lignes": None,
        "client_id": rep.get("client_id"),
        "reparation_id": reparation_id,
        "reference": rep.get("numero"),
        "remarque": remarque,
        "date": now,
    }
    await db.encaissements.insert_one(enc_doc)
    enc_doc.pop("_id", None)

    # Met à jour la fiche réparation
    await db.reparations.update_one(
        {"id": reparation_id},
        {"$set": {
            "encaissement_id": enc_id,
            "date_paiement": now,
            "statut_interne": "Terminé",
            "statut": "Appareil prêt",
            "date_modification": now,
        }}
    )

    return {"ok": True, "encaissement": enc_doc}


@api_router.delete("/reparations/{reparation_id}/encaisser")
async def annuler_encaissement_reparation(reparation_id: str):
    """Annule l'encaissement d'une réparation (supprime l'encaissement lié)."""
    rep = await db.reparations.find_one({"id": reparation_id})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    enc_id = rep.get("encaissement_id")
    if not enc_id:
        raise HTTPException(status_code=400, detail="Cette réparation n'est pas encaissée")
    await db.encaissements.delete_one({"id": enc_id})
    await db.reparations.update_one(
        {"id": reparation_id},
        {"$set": {
            "encaissement_id": None,
            "date_paiement": None,
            "statut_interne": "En cours",
            "date_modification": datetime.now(timezone.utc).isoformat(),
        }}
    )
    return {"ok": True}

# ===================== PUBLIC TRACKING =====================

@api_router.get("/suivi/{tracking_id}")
async def get_public_tracking(tracking_id: str):
    """Get public tracking info for a repair (no sensitive data)"""
    rep = await db.reparations.find_one({"tracking_id": tracking_id.upper()}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    
    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
    
    # Return only public info
    materiel_list = get_materiel_fourni_list(
        rep.get('materiel_fourni', {}),
        rep.get('autre_materiel')
    )
    
    return {
        "numero": rep.get("numero"),
        "client_nom": client.get("nom") if client else "",
        "client_prenom": client.get("prenom") if client else "",
        "date_depot": rep.get("date_creation", "")[:10],
        "materiel": materiel_list,
        "statut": rep.get("statut"),
        "urgence": rep.get("urgence", False)
    }

# ===================== AUTH (JWT + bcrypt) =====================

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15

def _jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET non configuré")
    return secret

def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def _verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False

def _create_access_token(user_id: str, email: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "exp": datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS),
        "type": "access",
    }
    return pyjwt.encode(payload, _jwt_secret(), algorithm=JWT_ALGORITHM)

class LoginInput(BaseModel):
    email: str
    password: str

async def get_current_user(request: Request) -> dict:
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else None
    if not token:
        raise HTTPException(status_code=401, detail="Non authentifié")
    try:
        payload = pyjwt.decode(token, _jwt_secret(), algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Token invalide")
        user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
        if not user:
            raise HTTPException(status_code=401, detail="Utilisateur introuvable")
        return user
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expirée")
    except pyjwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token invalide")

@api_router.post("/auth/login")
async def login(payload: LoginInput, request: Request):
    email = payload.email.strip().lower()
    ip = request.client.host if request.client else "unknown"
    identifier = f"{ip}:{email}"

    # Brute-force lockout check
    attempt = await db.login_attempts.find_one({"identifier": identifier})
    if attempt and attempt.get("locked_until"):
        try:
            locked_until = datetime.fromisoformat(attempt["locked_until"])
            if locked_until > datetime.now(timezone.utc):
                raise HTTPException(
                    status_code=429,
                    detail=f"Trop de tentatives. Réessayez dans {LOCKOUT_MINUTES} minutes.",
                )
        except (ValueError, TypeError):
            pass

    user = await db.users.find_one({"email": email})
    if not user or not _verify_password(payload.password, user.get("password_hash", "")):
        # Increment failed attempts
        new_count = (attempt.get("count", 0) if attempt else 0) + 1
        update = {"count": new_count, "last_attempt": datetime.now(timezone.utc).isoformat()}
        if new_count >= MAX_LOGIN_ATTEMPTS:
            update["locked_until"] = (datetime.now(timezone.utc) + timedelta(minutes=LOCKOUT_MINUTES)).isoformat()
        await db.login_attempts.update_one(
            {"identifier": identifier}, {"$set": {"identifier": identifier, **update}}, upsert=True,
        )
        raise HTTPException(status_code=401, detail="Identifiant ou mot de passe incorrect")

    # Success — reset attempts
    await db.login_attempts.delete_one({"identifier": identifier})

    token = _create_access_token(user["id"], user["email"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user["id"], "email": user["email"], "name": user.get("name", "")},
    }

@api_router.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return {"id": user["id"], "email": user["email"], "name": user.get("name", "")}

@api_router.post("/auth/logout")
async def logout(_: dict = Depends(get_current_user)):
    # Avec JWT stateless, le logout côté backend = no-op (le client supprime son token)
    return {"ok": True}

class ChangePasswordInput(BaseModel):
    current_password: str
    new_password: str

@api_router.post("/auth/change-password")
async def change_password(payload: ChangePasswordInput, user: dict = Depends(get_current_user)):
    if len(payload.new_password) < 8:
        raise HTTPException(status_code=400, detail="Le nouveau mot de passe doit contenir au moins 8 caractères")
    full = await db.users.find_one({"id": user["id"]})
    if not full or not _verify_password(payload.current_password, full.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Mot de passe actuel incorrect")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="Le nouveau mot de passe doit être différent de l'actuel")
    await db.users.update_one(
        {"id": user["id"]},
        {"$set": {"password_hash": _hash_password(payload.new_password), "password_updated_at": datetime.now(timezone.utc).isoformat()}},
    )
    return {"ok": True, "message": "Mot de passe mis à jour"}


class SetupAdminInput(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = None


@api_router.get("/auth/setup-required")
async def setup_required():
    """Indique si l'application a besoin du flow d'installation initial.
    Renvoie {required: true} tant qu'aucun compte admin n'existe en base.
    Endpoint public — utilisé par la page de connexion pour rediriger.
    """
    count = await db.users.count_documents({})
    return {"required": count == 0}


@api_router.post("/auth/setup")
async def setup_admin(payload: SetupAdminInput):
    """Crée le tout premier compte administrateur — accessible UNIQUEMENT
    s'il n'existe encore aucun utilisateur. Devient inutilisable dès qu'un
    compte existe (sécurité)."""
    count = await db.users.count_documents({})
    if count > 0:
        raise HTTPException(
            status_code=403,
            detail="Un compte administrateur existe déjà. Cet endpoint n'est plus disponible.",
        )
    if len(payload.password) < 8:
        raise HTTPException(status_code=400, detail="Le mot de passe doit contenir au moins 8 caractères")

    email = payload.email.strip().lower()
    user_doc = {
        "id": str(uuid.uuid4()),
        "email": email,
        "name": payload.name or "Administrateur",
        "password_hash": _hash_password(payload.password),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.users.insert_one(user_doc)

    # Auto-login après setup
    token = _create_access_token(user_doc["id"], user_doc["email"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user_doc["id"], "email": user_doc["email"], "name": user_doc["name"]},
    }


# ===================== PRIVACY POLICY =====================

@api_router.get("/privacy-policy")
async def get_privacy_policy():
    return PRIVACY_POLICY

# ===================== IPAD TERMINAL STATE =====================

class IpadAssignInput(BaseModel):
    reparation_id: str
    kiosk: bool = True

ASSIGNMENT_TTL_SECONDS = 30 * 60  # 30 minutes

async def _get_ipad_state() -> dict:
    state = await db.ipad_state.find_one({"_id": "current"})
    if not state:
        state = {
            "_id": "current",
            "reparation_id": None,
            "assigned_at": None,
            "kiosk": True,
            "last_heartbeat_at": None,
        }
        await db.ipad_state.insert_one(state)
    return state

def _ipad_is_online(state: dict) -> bool:
    hb = state.get("last_heartbeat_at")
    if not hb:
        return False
    try:
        last = datetime.fromisoformat(hb.replace("Z", "+00:00")) if isinstance(hb, str) else hb
        now = datetime.now(timezone.utc)
        return (now - last).total_seconds() < 30
    except Exception:
        return False

@api_router.get("/ipad/current")
async def ipad_current():
    """iPad polling endpoint — renvoie la fiche assignée, ou null."""
    state = await _get_ipad_state()
    reparation_id = state.get("reparation_id")
    assigned_at = state.get("assigned_at")

    # Auto-expire stale assignments
    if reparation_id and assigned_at:
        try:
            ts = datetime.fromisoformat(assigned_at.replace("Z", "+00:00")) if isinstance(assigned_at, str) else assigned_at
            age = (datetime.now(timezone.utc) - ts).total_seconds()
            if age > ASSIGNMENT_TTL_SECONDS:
                await db.ipad_state.update_one(
                    {"_id": "current"},
                    {"$set": {"reparation_id": None, "assigned_at": None}},
                )
                reparation_id = None
                assigned_at = None
        except Exception:
            pass

    return {
        "reparation_id": reparation_id,
        "assigned_at": assigned_at,
        "kiosk": state.get("kiosk", True),
    }

@api_router.post("/ipad/assign")
async def ipad_assign(payload: IpadAssignInput):
    """PC → iPad : envoyer une fiche de réparation à signer."""
    rep = await db.reparations.find_one({"id": payload.reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    now = datetime.now(timezone.utc).isoformat()
    await db.ipad_state.update_one(
        {"_id": "current"},
        {"$set": {
            "reparation_id": payload.reparation_id,
            "assigned_at": now,
            "kiosk": bool(payload.kiosk),
        }},
        upsert=True,
    )
    return {"ok": True, "assigned_at": now, "kiosk": payload.kiosk}

@api_router.post("/ipad/release")
async def ipad_release():
    """Libère l'iPad (retour écran d'accueil)."""
    await db.ipad_state.update_one(
        {"_id": "current"},
        {"$set": {"reparation_id": None, "assigned_at": None}},
        upsert=True,
    )
    return {"ok": True}

@api_router.put("/ipad/heartbeat")
async def ipad_heartbeat():
    """L'iPad signale qu'il est connecté (toutes les 3-10 s)."""
    now = datetime.now(timezone.utc).isoformat()
    await db.ipad_state.update_one(
        {"_id": "current"},
        {"$set": {"last_heartbeat_at": now}},
        upsert=True,
    )
    return {"ok": True, "at": now}

@api_router.get("/ipad/status")
async def ipad_status():
    """PC → indicateur 'iPad en ligne' + infos assignation courante."""
    state = await _get_ipad_state()
    return {
        "online": _ipad_is_online(state),
        "last_heartbeat_at": state.get("last_heartbeat_at"),
        "reparation_id": state.get("reparation_id"),
        "assigned_at": state.get("assigned_at"),
        "kiosk": state.get("kiosk", True),
    }

# ===================== PDF GENERATION =====================

@api_router.get("/reparations/{reparation_id}/pdf/client")
async def get_client_pdf(reparation_id: str):
    """Generate and return client PDF"""
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    
    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
    if not client:
        raise HTTPException(status_code=404, detail="Client non trouvé")
    
    # Generate tracking URL
    frontend_url = os.environ.get('FRONTEND_URL', 'https://fiche-repair.preview.emergentagent.com')
    tracking_url = f"{frontend_url}/suivi/{rep.get('tracking_id', '')}"
    
    pdf_content = generate_client_pdf(rep, client, tracking_url)
    
    filename = sanitize_filename(f"Reparation_n{rep['numero']}_client.pdf")
    filepath = PDF_DIR / filename
    with open(filepath, 'wb') as f:
        f.write(pdf_content)
    
    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'}
    )

@api_router.get("/reparations/{reparation_id}/pdf/interne")
async def get_internal_pdf(reparation_id: str):
    """Generate and return internal PDF"""
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    
    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
    if not client:
        raise HTTPException(status_code=404, detail="Client non trouvé")
    
    pdf_content = generate_internal_pdf(rep, client)
    
    filename = sanitize_filename(f"Reparation_n{rep['numero']}_interne.pdf")
    filepath = PDF_DIR / filename
    with open(filepath, 'wb') as f:
        f.write(pdf_content)
    
    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'}
    )


# ---------- Paramètres : bannière publicitaire du compte-rendu ----------

class AdBannerPayload(BaseModel):
    image_b64: str  # data URI ou base64 brut (JPG/PNG)


async def _get_ad_banner_bytes() -> Optional[bytes]:
    doc = await db.settings.find_one({"key": "ad_banner"}, {"_id": 0})
    if not doc or not doc.get("image_b64"):
        return None
    raw = doc["image_b64"]
    if raw.startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        return base64.b64decode(raw)
    except Exception:
        return None


@api_router.get("/settings/ad-banner")
async def get_ad_banner():
    """Retourne la bannière publicitaire stockée (métadonnées + image base64)."""
    doc = await db.settings.find_one({"key": "ad_banner"}, {"_id": 0})
    if not doc:
        return {"exists": False, "image_b64": None, "updated_at": None}
    return {
        "exists": bool(doc.get("image_b64")),
        "image_b64": doc.get("image_b64"),
        "updated_at": doc.get("updated_at"),
    }


@api_router.put("/settings/ad-banner")
async def put_ad_banner(payload: AdBannerPayload, user: dict = Depends(get_current_user)):
    """Upload/remplace la bannière publicitaire. Limite ~3 Mo."""
    raw = payload.image_b64 or ""
    if len(raw) > 4_500_000:  # ~3.3 Mo après base64
        raise HTTPException(status_code=413, detail="Image trop lourde (limite ~3 Mo)")
    if len(raw) < 100:
        raise HTTPException(status_code=400, detail="Image invalide")
    now_iso = datetime.now(timezone.utc).isoformat()
    await db.settings.update_one(
        {"key": "ad_banner"},
        {"$set": {"key": "ad_banner", "image_b64": raw, "updated_at": now_iso}},
        upsert=True,
    )
    return {"success": True, "updated_at": now_iso}


@api_router.delete("/settings/ad-banner")
async def delete_ad_banner(user: dict = Depends(get_current_user)):
    await db.settings.delete_one({"key": "ad_banner"})
    return {"success": True}


@api_router.get("/reparations/{reparation_id}/pdf/compte-rendu")
async def get_compte_rendu_pdf(reparation_id: str):
    """Fiche compte rendu à remettre au client après la réparation."""
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")

    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
    if not client:
        raise HTTPException(status_code=404, detail="Client non trouvé")

    ad_bytes = await _get_ad_banner_bytes()
    pdf_content = generate_compte_rendu_pdf(rep, client, ad_banner_bytes=ad_bytes)

    filename = sanitize_filename(f"Reparation_n{rep['numero']}_compte_rendu.pdf")
    filepath = PDF_DIR / filename
    with open(filepath, 'wb') as f:
        f.write(pdf_content)

    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'}
    )


@api_router.get("/reparations/{reparation_id}/qrcode")
async def get_qrcode(reparation_id: str):
    """Generate QR code for repair tracking"""
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    
    frontend_url = os.environ.get('FRONTEND_URL', 'https://fiche-repair.preview.emergentagent.com')
    tracking_url = f"{frontend_url}/suivi/{rep.get('tracking_id', '')}"
    
    qr_bytes = generate_qr_code(tracking_url)
    
    return Response(
        content=qr_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="qr_{rep["numero"]}.png"'}
    )


@api_router.get("/reparations/{reparation_id}/pdf/etiquette")
async def get_etiquette_pdf(reparation_id: str, count: int = Query(1, ge=1, le=10)):
    """Étiquette imprimable 62×29 mm (Dymo / Brother QL).
    `count` permet d'imprimer 1 à 10 étiquettes identiques (ex: PC + chargeur)."""
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")

    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0}) or {}

    pdf_content = generate_etiquette_pdf(rep, client, count=count)
    filename = sanitize_filename(f"Etiquette_{rep.get('numero', 'rep')}.pdf")

    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'}
    )

# ==================== NOTES ====================

@api_router.get("/notes")
async def get_notes():
    """Toutes les notes, les plus récentes en premier"""
    return await db.notes.find({}, {"_id": 0}).sort("date_creation", -1).to_list(2000)

@api_router.post("/notes")
async def create_note(data: NoteCreate):
    texte = (data.texte or "").strip()
    if not texte:
        raise HTTPException(status_code=400, detail="La note est vide")
    now = datetime.now(timezone.utc).isoformat()
    doc = {
        "id": str(uuid.uuid4()),
        "texte": texte,
        "a_cocher": bool(data.a_cocher),
        "fait": False,
        "date_creation": now,
        "date_modification": now,
    }
    await db.notes.insert_one(doc)
    doc.pop("_id", None)
    return doc

@api_router.put("/notes/{note_id}")
async def update_note(note_id: str, data: NoteUpdate):
    existing = await db.notes.find_one({"id": note_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Note non trouvée")
    changes = data.model_dump(exclude_unset=True)
    if "texte" in changes:
        texte = (changes["texte"] or "").strip()
        if not texte:
            raise HTTPException(status_code=400, detail="La note est vide")
        changes["texte"] = texte
    if changes.get("a_cocher") is False:
        changes["fait"] = False
    if changes:
        changes["date_modification"] = datetime.now(timezone.utc).isoformat()
        await db.notes.update_one({"id": note_id}, {"$set": changes})
    return await db.notes.find_one({"id": note_id}, {"_id": 0})

@api_router.delete("/notes/{note_id}")
async def delete_note(note_id: str):
    result = await db.notes.delete_one({"id": note_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Note non trouvée")
    return {"status": "deleted"}

# ==================== REGLEMENTS DIFFERES ====================

@api_router.get("/reglements-differes")
async def get_reglements_differes(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    query = {}
    if date_from or date_to:
        d = {}
        if date_from: d["$gte"] = date_from
        if date_to: d["$lte"] = date_to
        query["date"] = d
    items = await db.reglements_differes.find(query, {"_id": 0}).sort("date", -1).to_list(1000)
    return items

@api_router.post("/reglements-differes")
async def create_reglement_differe(data: ReglementDiffereCreate):
    from datetime import datetime as _dt
    now = _dt.now()
    doc = {
        "id": str(uuid.uuid4()),
        "date": data.date,
        "client_nom": data.client_nom,
        "numero_facture": data.numero_facture,
        "montant": data.montant,
        "mode_paiement": data.mode_paiement,
        "remarque": data.remarque or "",
        "date_creation": now.isoformat(),
    }
    await db.reglements_differes.insert_one(doc)
    doc.pop("_id", None)
    return doc

@api_router.delete("/reglements-differes/{reglement_id}")
async def delete_reglement_differe(reglement_id: str):
    result = await db.reglements_differes.delete_one({"id": reglement_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Règlement non trouvé")
    return {"status": "deleted"}

# ===================== EMAIL =====================

from zoneinfo import ZoneInfo
class SmsPersoInput(BaseModel):
    message: str

_GSM7 = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
_GSM7_DOUBLE = set("^{}\\[~]|€")

@api_router.post("/reparations/{reparation_id}/send-sms-perso")
async def send_repair_sms_perso(reparation_id: str, payload: SmsPersoInput, user: dict = Depends(get_current_user)):
    """Envoi d'un SMS au texte libre, limité à un seul SMS"""
    message = payload.message.replace("\r\n", "\n").strip()
    if not message:
        raise HTTPException(status_code=400, detail="Le message est vide")
    if all(c in _GSM7 or c in _GSM7_DOUBLE for c in message):
        longueur, limite = sum(2 if c in _GSM7_DOUBLE else 1 for c in message), 160
    else:
        longueur, limite = len(message.encode("utf-16-le")) // 2, 70
    if longueur > limite:
        raise HTTPException(status_code=400, detail=f"Message trop long ({longueur}/{limite})")
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
    if not client or not client.get("telephone"):
        raise HTTPException(status_code=400, detail="Le client n'a pas de numéro de téléphone")
    try:
        await asyncio.to_thread(_send_sms_sweego, client["telephone"], message)
    except Exception as e:
        logger.error(f"Echec SMS personnalise: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur SMS: {str(e)}")
    now = datetime.now(ZoneInfo("Europe/Paris"))
    await db.reparations.update_one({"id": reparation_id}, {"$push": {"sms_log": {"type": "perso", "label": "Perso", "date": now.strftime("%d/%m/%Y"), "heure": now.strftime("%H:%M"), "telephone": client["telephone"], "message": message}}})
    return {"status": "success"}


async def _sms_libre(collection, doc_id: str, client_id: str, texte: str):
    """SMS libre depuis une fiche client ou une commande, limité à un seul SMS"""
    message = texte.replace("\r\n", "\n").strip()
    if not message:
        raise HTTPException(status_code=400, detail="Le message est vide")
    if all(c in _GSM7 or c in _GSM7_DOUBLE for c in message):
        longueur, limite = sum(2 if c in _GSM7_DOUBLE else 1 for c in message), 160
    else:
        longueur, limite = len(message.encode("utf-16-le")) // 2, 70
    if longueur > limite:
        raise HTTPException(status_code=400, detail=f"Message trop long ({longueur}/{limite})")
    client = await db.clients.find_one({"id": client_id}, {"_id": 0})
    if not client or not client.get("telephone"):
        raise HTTPException(status_code=400, detail="Le client n'a pas de numéro de téléphone")
    try:
        await asyncio.to_thread(_send_sms_sweego, client["telephone"], message)
    except Exception as e:
        logger.error(f"Echec SMS libre: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur SMS: {str(e)}")
    now = datetime.now().astimezone()
    await collection.update_one({"id": doc_id}, {"$push": {"sms_log": {"date": now.strftime("%d/%m/%Y"), "heure": now.strftime("%H:%M"), "telephone": client["telephone"], "message": message}}})
    return {"status": "success"}

@api_router.post("/clients/{client_id}/send-sms-perso")
async def send_client_sms_perso(client_id: str, payload: SmsPersoInput, user: dict = Depends(get_current_user)):
    return await _sms_libre(db.clients, client_id, client_id, payload.message)

@api_router.post("/commandes/{commande_id}/send-sms-perso")
async def send_commande_sms_perso(commande_id: str, payload: SmsPersoInput, user: dict = Depends(get_current_user)):
    commande = await db.commandes.find_one({"id": commande_id}, {"_id": 0})
    if not commande:
        raise HTTPException(status_code=404, detail="Commande non trouvée")
    return await _sms_libre(db.commandes, commande_id, commande["client_id"], payload.message)


@api_router.post("/reparations/{reparation_id}/send-sms")
async def send_repair_sms(reparation_id: str):
    """Envoi manuel SMS au client"""
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
    if not client or not client.get("telephone"):
        raise HTTPException(status_code=400, detail="Le client n'a pas de numéro de téléphone")
    if not SWEEGO_API_KEY:
        raise HTTPException(status_code=500, detail="Service SMS non configuré")
    frontend_url = os.environ.get("FRONTEND_URL", "https://app.d-clic-informatique.fr")
    tracking_url = f"{frontend_url}/suivi/{rep.get('tracking_id', '')}"
    sms_msg = (
        f"Bonjour {client.get('prenom','')}, votre reparation n°{rep['numero']} "
        f"- statut : {rep.get('statut','')}. Suivi : {tracking_url}"
    )
    try:
        await asyncio.to_thread(_send_sms_sweego, client["telephone"], sms_msg)
        from datetime import datetime as _dt3
        _now3 = _dt3.now()
        await db.reparations.update_one({"id": reparation_id}, {"$push": {"sms_log": {"type": "manuel", "label": "Manuel", "date": _now3.strftime("%d/%m/%Y"), "heure": _now3.strftime("%H:%M"), "telephone": client["telephone"]}}})
        return {"status": "success", "message": f"SMS envoyé à {client['telephone']}"}
    except Exception as e:
        logger.error(f"Echec SMS manuel: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur SMS: {str(e)}")


def _send_email_smtp(to, subject, html_body, pdf_bytes=None, pdf_filename=None):
    msg = MIMEMultipart("mixed")
    msg["From"] = SENDER_EMAIL
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    if pdf_bytes and pdf_filename:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(pdf_bytes)
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f"attachment; filename={pdf_filename}")
        msg.attach(part)
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.starttls()
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SENDER_EMAIL, [to], msg.as_string())


def _send_sms_sweego(to, message):
    import urllib.request, json as _json
    if not SWEEGO_API_KEY:
        raise ValueError("SWEEGO_API_KEY non configure")
    phone = to.strip().replace(" ","").replace(".","").replace("-","")
    if phone.startswith("0"):
        phone = "+33" + phone[1:]
    payload = _json.dumps({"channel":"sms","provider":"sweego","campaign-type":"transac","recipients":[{"num":phone,"region":"FR"}],"from":SWEEGO_SENDER,"message-txt":message}).encode("utf-8")
    req = urllib.request.Request("https://api.sweego.io/send",data=payload,headers={"Content-Type":"application/json","Accept":"application/json","Api-Key":SWEEGO_API_KEY},method="POST")
    with urllib.request.urlopen(req,timeout=10) as resp:
        return _json.loads(resp.read())

def _build_email_html(client, rep, tracking_url):
    prenom = client.get("prenom", "")
    nom = client.get("nom", "")
    statut = rep.get("statut", "")
    numero = rep.get("numero", "")
    return f"""
    <html><body style="font-family:Arial,sans-serif;color:#333;max-width:600px;margin:auto;">
        <div style="background:#84CC16;padding:20px;text-align:center;border-radius:8px 8px 0 0;">
            <h1 style="color:white;margin:0;">D-Clic Informatique</h1>
        </div>
        <div style="padding:30px;background:#f9f9f9;">
            <p>Bonjour <strong>{prenom} {nom}</strong>,</p>
            <p>Votre réparation <strong>n°{numero}</strong> a été mise à jour.</p>
            <p><strong>Statut :</strong> {statut}</p>
            <p>Suivez l'avancement en cliquant ci-dessous :</p>
            <div style="text-align:center;margin:30px 0;">
                <a href="{tracking_url}" style="background:#84CC16;color:white;padding:14px 28px;text-decoration:none;border-radius:6px;font-weight:bold;font-size:16px;">Suivre ma réparation</a>
            </div>
            <p>La fiche complète est jointe à ce mail.</p>
            <hr style="border:none;border-top:1px solid #ddd;margin:20px 0;">
            <p style="font-size:13px;color:#666;">
                <strong>{COMPANY_INFO["name"]}</strong><br>
                {COMPANY_INFO["address"]}<br>
                Tél : {COMPANY_INFO["phone"]}<br>
                Email : {COMPANY_INFO["email"]}
            </p>
        </div>
    </body></html>
    """


@api_router.post("/reparations/{reparation_id}/send-email")
async def send_repair_email(reparation_id: str, force: bool = Query(False, description="Forcer l'envoi sans signature")):
    """Send repair email to client with PDF attachment. Blocks if no signature unless force=true."""
    # First, check reparation and signature status BEFORE checking Resend config
    rep = await db.reparations.find_one({"id": reparation_id}, {"_id": 0})
    if not rep:
        raise HTTPException(status_code=404, detail="Réparation non trouvée")
    rep.pop("_id", None)

    client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
    if not client:
        raise HTTPException(status_code=404, detail="Client non trouvé")
    client.pop("_id", None)

    if not client.get("email"):
        raise HTTPException(status_code=400, detail="Le client n'a pas d'adresse email")

    # Check signature BEFORE checking Resend API key (per requirements)
    has_signature = bool(rep.get("signature_b64"))
    if not has_signature and not force:
        raise HTTPException(
            status_code=409,
            detail="Impossible d'envoyer : le client n'a pas signé. Utilisez force=true pour envoyer sans signature.",
        )

    # Marquer l'envoi forcé sans signature (do this BEFORE checking Resend)
    if not has_signature and force:
        await db.reparations.update_one(
            {"id": reparation_id},
            {"$set": {"envoye_sans_signature": True, "date_modification": datetime.now(timezone.utc).isoformat()}},
        )
        rep["envoye_sans_signature"] = True

    # Now check Resend configuration
    rep.pop("_id", None)
    client.pop("_id", None)
    frontend_url = os.environ.get('FRONTEND_URL', 'https://app.d-clic-informatique.fr')
    tracking_url = f"{frontend_url}/suivi/{rep.get('tracking_id', '')}"
    pdf_content = generate_client_pdf(rep, client, tracking_url)
    filename = sanitize_filename(f"Reparation_n{rep['numero']}.pdf")
    html_content = _build_email_html(client, rep, tracking_url)
    subject = f"Fiche de réparation n°{rep['numero']} - {COMPANY_INFO['name']}"
    try:
        await asyncio.to_thread(_send_email_smtp, client["email"], subject, html_content, pdf_content, filename)
        await db.reparations.update_one({"id": reparation_id}, {"$set": {"email_envoye": True, "date_email": datetime.now(timezone.utc).isoformat()}, "$push": {"email_log": {"type": "manuel", "label": "Manuel", "date": datetime.now(timezone.utc).astimezone().strftime("%d/%m/%Y"), "heure": datetime.now(timezone.utc).astimezone().strftime("%H:%M"), "email": client["email"]}}})
        return {"status": "success", "message": f"Email envoyé à {client['email']}"}
    except Exception as e:
        logger.error(f"Failed to send email: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Erreur lors de l'envoi: {str(e)}")

# ===================== COMMANDES CRUD =====================

@api_router.get("/commandes/statuts")
async def get_statuts_commande():
    """Get available order statuses"""
    return {"statuts": STATUTS_COMMANDE}

@api_router.post("/commandes", response_model=Commande)
async def create_commande(commande: CommandeCreate):
    """Create a new order"""
    client = await db.clients.find_one({"id": commande.client_id}, {"_id": 0})
    if not client:
        raise HTTPException(status_code=404, detail="Client non trouvé")
    
    now = datetime.now(timezone.utc).isoformat()
    numero = await get_next_commande_number()
    
    montant_total = None
    if commande.prix_vente and commande.quantite:
        montant_total = commande.prix_vente * commande.quantite
    
    cmd_doc = {
        "id": str(uuid.uuid4()),
        "numero": numero,
        "client_id": commande.client_id,
        "reference_produit": commande.reference_produit,
        "designation": commande.designation,
        "fournisseur": commande.fournisseur,
        "quantite": commande.quantite,
        "prix_achat": commande.prix_achat,
        "prix_vente": commande.prix_vente,
        "montant_total": montant_total,
        "statut": commande.statut,
        "remarques": commande.remarques,
        "date_creation": now,
        "date_modification": now
    }
    
    await db.commandes.insert_one(cmd_doc)
    cmd_doc.pop("_id", None)
    
    cmd_doc["client_nom"] = client.get("nom")
    cmd_doc["client_prenom"] = client.get("prenom")
    cmd_doc["client_societe"] = client.get("societe")
    cmd_doc["client_telephone"] = client.get("telephone")
    
    return cmd_doc

@api_router.get("/commandes", response_model=List[Commande])
async def get_commandes(
    search: Optional[str] = Query(None),
    statut: Optional[str] = Query(None),
    limit: int = Query(2500, le=5000)
):
    """Get all orders with optional filters"""
    query = {}
    if statut:
        query["statut"] = statut
    
    commandes = await db.commandes.find(query, {"_id": 0}).sort("date_creation", -1).to_list(limit)
    
    for cmd in commandes:
        client = await db.clients.find_one({"id": cmd["client_id"]}, {"_id": 0})
        if client:
            cmd["client_nom"] = client.get("nom")
            cmd["client_prenom"] = client.get("prenom")
            cmd["client_societe"] = client.get("societe")
            cmd["client_telephone"] = client.get("telephone")
    
    if search:
        search_normalized = unidecode(search.lower())
        filtered = []
        for cmd in commandes:
            client_name = f"{cmd.get('client_prenom', '')} {cmd.get('client_nom', '')}".lower()
            client_name_normalized = unidecode(client_name)
            numero = cmd.get("numero", "").lower()
            designation = unidecode(cmd.get("designation", "").lower())
            
            if (search_normalized in client_name_normalized or
                search_normalized in numero or
                search_normalized in designation):
                filtered.append(cmd)
        return filtered
    
    return commandes

@api_router.get("/commandes/{commande_id}", response_model=Commande)
async def get_commande(commande_id: str):
    """Get a specific order"""
    cmd = await db.commandes.find_one({"id": commande_id}, {"_id": 0})
    if not cmd:
        raise HTTPException(status_code=404, detail="Commande non trouvée")
    
    client = await db.clients.find_one({"id": cmd["client_id"]}, {"_id": 0})
    if client:
        cmd["client_nom"] = client.get("nom")
        cmd["client_prenom"] = client.get("prenom")
        cmd["client_societe"] = client.get("societe")
        cmd["client_telephone"] = client.get("telephone")
    
    return cmd

@api_router.put("/commandes/{commande_id}", response_model=Commande)
async def update_commande(commande_id: str, update: CommandeUpdate):
    """Update an order"""
    existing = await db.commandes.find_one({"id": commande_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Commande non trouvée")
    
    update_data = {k: v for k, v in update.model_dump().items() if v is not None}
    update_data["date_modification"] = datetime.now(timezone.utc).isoformat()
    
    # Recalculate total
    prix_vente = update_data.get("prix_vente", existing.get("prix_vente"))
    quantite = update_data.get("quantite", existing.get("quantite"))
    if prix_vente and quantite:
        update_data["montant_total"] = prix_vente * quantite
    
    await db.commandes.update_one({"id": commande_id}, {"$set": update_data})
    
    updated = await db.commandes.find_one({"id": commande_id}, {"_id": 0})
    
    client = await db.clients.find_one({"id": updated["client_id"]}, {"_id": 0})
    if client:
        updated["client_nom"] = client.get("nom")
        updated["client_prenom"] = client.get("prenom")
        updated["client_societe"] = client.get("societe")
        updated["client_telephone"] = client.get("telephone")
    
    return updated

@api_router.delete("/commandes/{commande_id}")
async def delete_commande(commande_id: str):
    """Delete an order"""
    result = await db.commandes.delete_one({"id": commande_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Commande non trouvée")
    return {"message": "Commande supprimée"}

@api_router.post("/commandes/{commande_id}/encaisser")
async def encaisser_commande(commande_id: str, payload: EncaisserReparationPayload):
    """Marque une commande comme encaissée et crée automatiquement l'encaissement correspondant."""
    cmd = await db.commandes.find_one({"id": commande_id})
    if not cmd:
        raise HTTPException(status_code=404, detail="Commande non trouvée")
    if cmd.get("encaissement_id"):
        raise HTTPException(status_code=400, detail="Cette commande a déjà été encaissée")

    prix = float(cmd.get("prix_vente") or 0)
    if prix <= 0:
        raise HTTPException(status_code=400, detail="Veuillez saisir un prix de vente avant d'encaisser")

    valid_paiements = [p for p in payload.paiements if p.mode and p.montant and p.montant > 0]
    if not valid_paiements:
        raise HTTPException(status_code=400, detail="Au moins un mode de paiement avec montant requis")
    total_pay = round(sum(p.montant for p in valid_paiements), 2)
    if abs(total_pay - prix) > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"La somme des paiements ({total_pay:.2f} €) ne correspond pas au prix ({prix:.2f} €)"
        )

    now = datetime.now(timezone.utc).isoformat()
    enc_id = str(uuid.uuid4())
    ht = round(prix / 1.2, 2)
    remarque = (payload.remarque or "").strip() or f"Encaissement commande {cmd.get('numero', '')}"

    enc_doc = {
        "id": enc_id,
        "type_recette": payload.type_recette or "commande",
        "montant_ttc": prix,
        "montant_ht": ht,
        "paiements": [p.model_dump() for p in valid_paiements],
        "lignes": None,
        "client_id": cmd.get("client_id"),
        "reparation_id": None,
        "commande_id": commande_id,
        "reference": cmd.get("numero"),
        "remarque": remarque,
        "date": now,
    }
    await db.encaissements.insert_one(enc_doc)
    enc_doc.pop("_id", None)

    await db.commandes.update_one(
        {"id": commande_id},
        {"$set": {
            "encaissement_id": enc_id,
            "date_paiement": now,
            "statut": "Réglé",
        }}
    )

    return {"ok": True, "encaissement": enc_doc}


@api_router.delete("/commandes/{commande_id}/encaisser")
async def annuler_encaissement_commande(commande_id: str):
    """Annule l'encaissement d'une commande (supprime l'encaissement lié)."""
    cmd = await db.commandes.find_one({"id": commande_id})
    if not cmd:
        raise HTTPException(status_code=404, detail="Commande non trouvée")
    enc_id = cmd.get("encaissement_id")
    if not enc_id:
        raise HTTPException(status_code=400, detail="Cette commande n'est pas encaissée")
    await db.encaissements.delete_one({"id": enc_id})
    await db.commandes.update_one(
        {"id": commande_id},
        {"$set": {
            "encaissement_id": None,
            "date_paiement": None,
            "statut": "Livré/Récupéré",
        }}
    )
    return {"ok": True}


@api_router.delete("/commandes/purge/completed")
async def purge_completed_commandes():
    """Delete all completed orders (Livré/Récupéré, Réglé)"""
    result = await db.commandes.delete_many({
        "statut": {"$in": ["Livré/Récupéré", "Réglé"]}
    })
    return {"message": f"{result.deleted_count} commandes supprimées"}

# ===================== ENCAISSEMENT =====================

class EncaissementUpdate(BaseModel):
    type_recette: Optional[str] = None
    montant_ttc: Optional[float] = None
    paiements: Optional[List[PaiementDetail]] = None
    lignes: Optional[List[LigneRecette]] = None
    client_id: Optional[str] = None
    reference: Optional[str] = None
    remarque: Optional[str] = None
    date: Optional[str] = None


def _normalize_entry_date(value):
    """Convertit une date ISO saisie en ISO UTC. Retourne None si vide."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=400, detail="Date invalide")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if dt.timestamp() > datetime.now(timezone.utc).timestamp() + 600:
        raise HTTPException(status_code=400, detail="La date ne peut pas être dans le futur")
    return dt.astimezone(timezone.utc).isoformat()


@api_router.get("/encaissements/types")
async def get_types_recette():
    """Get available receipt types"""
    types = {k: dict(v) for k, v in TYPES_RECETTE.items()}
    if est_tarif_2027():
        for k, p in _NOUVEAUX_PRIX.items():
            if k in types:
                types[k].update(ttc=p, ht=round(p / 1.2, 2))
    return {"types": types}

@api_router.post("/encaissements", response_model=Encaissement)
async def create_encaissement(encaissement: EncaissementCreate):
    """Create a new receipt entry with multiple payment methods and optional multi-line detail."""
    now = datetime.now(timezone.utc).isoformat()

    # Lignes : si fournies, on calcule / valide les totaux depuis les lignes
    lignes_dump = None
    type_recette = encaissement.type_recette
    montant_ttc = encaissement.montant_ttc
    montant_ht = encaissement.montant_ht

    if encaissement.lignes and len(encaissement.lignes) > 0:
        lignes_dump = [l.model_dump() for l in encaissement.lignes]
        sum_ttc = round(sum(l["montant_ttc"] for l in lignes_dump), 2)
        # La somme des lignes doit correspondre au montant TTC global
        if abs(sum_ttc - montant_ttc) > 0.01:
            raise HTTPException(
                status_code=400,
                detail=f"La somme des lignes ({sum_ttc:.2f} €) ne correspond pas au total TTC ({montant_ttc:.2f} €)"
            )
        # Si plusieurs lignes et type non spécifique → marquer "mixte"
        if len(lignes_dump) > 1 and type_recette not in (None, "", "mixte"):
            # Si une seule catégorie utilisée, on garde ; sinon on force "mixte"
            categories = {l["type_recette"] for l in lignes_dump}
            if len(categories) > 1:
                type_recette = "mixte"
        elif len(lignes_dump) == 1:
            type_recette = lignes_dump[0]["type_recette"]

    # Calculate HT if not provided (assuming 20% TVA)
    if not montant_ht:
        montant_ht = round(montant_ttc / 1.2, 2)

    entry_doc = {
        "id": str(uuid.uuid4()),
        "type_recette": type_recette,
        "montant_ttc": montant_ttc,
        "montant_ht": montant_ht,
        "paiements": [p.model_dump() for p in encaissement.paiements],
        "lignes": lignes_dump,
        "client_id": encaissement.client_id,
        "reparation_id": encaissement.reparation_id,
        "commande_id": encaissement.commande_id,
        "reference": encaissement.reference,
        "remarque": encaissement.remarque,
        "date": _normalize_entry_date(encaissement.date) or now
    }

    await db.encaissements.insert_one(entry_doc)
    entry_doc.pop("_id", None)

    if encaissement.client_id:
        client = await db.clients.find_one({"id": encaissement.client_id}, {"_id": 0})
        if client:
            entry_doc["client_nom"] = client.get("nom")
            entry_doc["client_prenom"] = client.get("prenom")

    return entry_doc

@api_router.get("/encaissements")
async def get_encaissements(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    limit: int = Query(2500, le=5000)
):
    """Get receipt entries"""
    query = {}
    if date_from or date_to:
        date_query = {}
        if date_from:
            date_query["$gte"] = date_from
        if date_to:
            date_query["$lte"] = date_to + "T23:59:59"
        if date_query:
            query["date"] = date_query
    
    entries = await db.encaissements.find(query, {"_id": 0}).sort("date", -1).to_list(limit)
    
    for entry in entries:
        # Migration for old entries
        if "montant" in entry and "montant_ttc" not in entry:
            entry["montant_ttc"] = entry["montant"]
            entry["montant_ht"] = round(entry["montant"] / 1.2, 2)
        if "mode_paiement" in entry and "paiements" not in entry:
            entry["paiements"] = [{"mode": entry["mode_paiement"], "montant": entry.get("montant_ttc", entry.get("montant", 0))}]
        
        if entry.get("client_id"):
            client = await db.clients.find_one({"id": entry["client_id"]}, {"_id": 0})
            if client:
                entry["client_nom"] = client.get("nom")
                entry["client_prenom"] = client.get("prenom")
    
    return entries

@api_router.put("/encaissements/{entry_id}")
async def update_encaissement(entry_id: str, update: EncaissementUpdate):
    """Modifier un encaissement existant sans le supprimer."""
    existing = await db.encaissements.find_one({"id": entry_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Entrée non trouvée")

    data = update.model_dump(exclude_unset=True)
    new_doc = {}

    if data.get("date"):
        new_doc["date"] = _normalize_entry_date(data["date"])

    for field in ("client_id", "reference", "remarque"):
        if field in data:
            new_doc[field] = data[field] or None

    old_ttc = float(existing.get("montant_ttc", existing.get("montant", 0)) or 0)
    ttc = old_ttc
    if data.get("montant_ttc") is not None:
        ttc = round(float(data["montant_ttc"]), 2)
        new_doc["montant_ttc"] = ttc
        new_doc["montant_ht"] = round(ttc / 1.2, 2)

    if (existing.get("reparation_id") or existing.get("commande_id")) and abs(ttc - old_ttc) > 0.01:
        raise HTTPException(
            status_code=400,
            detail="Encaissement lié à une fiche/commande : le montant ne peut pas être modifié ici (modifiez le prix sur la fiche)"
        )

    if data.get("type_recette"):
        new_doc["type_recette"] = data["type_recette"]

    if "lignes" in data:
        lignes = data["lignes"] or None
        if lignes:
            categories = {l["type_recette"] for l in lignes}
            new_doc["type_recette"] = "mixte" if len(categories) > 1 else lignes[0]["type_recette"]
        new_doc["lignes"] = lignes

    final_lignes = new_doc["lignes"] if "lignes" in new_doc else existing.get("lignes")
    if final_lignes:
        sum_lignes = round(sum(l["montant_ttc"] for l in final_lignes), 2)
        if abs(sum_lignes - ttc) > 0.01:
            raise HTTPException(
                status_code=400,
                detail=f"La somme des lignes ({sum_lignes:.2f} €) ne correspond pas au total TTC ({ttc:.2f} €)"
            )

    if data.get("paiements") is not None:
        paiements = [p for p in data["paiements"] if p.get("mode") and (p.get("montant") or 0) > 0]
        if not paiements:
            raise HTTPException(status_code=400, detail="Au moins un mode de paiement avec montant requis")
        new_doc["paiements"] = paiements

    final_paiements = new_doc.get("paiements") or existing.get("paiements")
    if final_paiements:
        total_pay = round(sum(p["montant"] for p in final_paiements), 2)
        if abs(total_pay - ttc) > 0.01:
            raise HTTPException(
                status_code=400,
                detail=f"La somme des paiements ({total_pay:.2f} €) ne correspond pas au total TTC ({ttc:.2f} €)"
            )

    if not new_doc:
        raise HTTPException(status_code=400, detail="Aucune modification fournie")

    await db.encaissements.update_one({"id": entry_id}, {"$set": new_doc})

    # Garder la date de paiement de la fiche/commande liée cohérente
    if "date" in new_doc:
        if existing.get("reparation_id"):
            await db.reparations.update_one({"id": existing["reparation_id"]}, {"$set": {"date_paiement": new_doc["date"]}})
        if existing.get("commande_id"):
            await db.commandes.update_one({"id": existing["commande_id"]}, {"$set": {"date_paiement": new_doc["date"]}})

    return await db.encaissements.find_one({"id": entry_id}, {"_id": 0})


@api_router.delete("/encaissements/{entry_id}")
async def delete_encaissement(entry_id: str):
    """Delete a receipt entry"""
    result = await db.encaissements.delete_one({"id": entry_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Entrée non trouvée")
    return {"message": "Entrée supprimée"}

# ===================== CAISSE (JOURNAL COMPLET) =====================

@api_router.post("/caisse", response_model=CaisseEntry)
async def create_caisse_entry(entry: CaisseEntryCreate):
    """Create a new cash register entry"""
    now = datetime.now(timezone.utc).isoformat()
    
    entry_doc = {
        "id": str(uuid.uuid4()),
        "type": entry.type,
        "montant": entry.montant,
        "description": entry.description,
        "mode_paiement": entry.mode_paiement,
        "reparation_id": entry.reparation_id,
        "client_id": entry.client_id,
        "date": now
    }
    
    await db.caisse.insert_one(entry_doc)
    entry_doc.pop("_id", None)
    return entry_doc

@api_router.get("/caisse", response_model=List[CaisseEntry])
async def get_caisse_entries(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    limit: int = Query(500, le=2000)
):
    """Get cash register entries — unified view (caisse + encaissements)"""
    query = {}
    if date_from or date_to:
        date_query = {}
        if date_from:
            date_query["$gte"] = date_from
        if date_to:
            date_query["$lte"] = date_to + "T23:59:59"
        if date_query:
            query["date"] = date_query

    # Manual caisse entries
    entries = await db.caisse.find(query, {"_id": 0}).sort("date", -1).to_list(limit)

    # Also include encaissements (recettes quotidiennes) comme entrées de caisse automatiques
    encaissements = await db.encaissements.find(query, {"_id": 0}).sort("date", -1).to_list(limit)

    type_labels = {
        "forfait_63": "Forfait réparation 63€",
        "rapide_30": "Réparation rapide",
        "express_10": "Réparation express",
        "devis_15": "Devis",
        "ventes": "Ventes",
        "autre": "Autre recette",
    }

    for enc in encaissements:
        total_ttc = enc.get("montant_ttc", enc.get("montant", 0)) or 0
        paiements = enc.get("paiements") or ([{"mode": enc.get("mode_paiement"), "montant": total_ttc}] if enc.get("mode_paiement") else [])
        # Créer une ligne caisse par mode de paiement (vue unifiée)
        type_label = type_labels.get(enc.get("type_recette"), enc.get("type_recette", "Recette"))
        remarque = enc.get("remarque") or ""
        description_base = f"{type_label}" + (f" — {remarque}" if remarque else "")
        if paiements:
            for p in paiements:
                entries.append({
                    "id": f"enc-{enc['id']}-{p.get('mode','')}",
                    "type": "entree",
                    "montant": float(p.get("montant") or 0),
                    "description": description_base,
                    "mode_paiement": p.get("mode"),
                    "reparation_id": None,
                    "client_id": enc.get("client_id"),
                    "reference": enc.get("reference"),
                    "date": enc.get("date"),
                })
        else:
            entries.append({
                "id": f"enc-{enc['id']}",
                "type": "entree",
                "montant": float(total_ttc),
                "description": description_base,
                "mode_paiement": None,
                "reparation_id": None,
                "client_id": enc.get("client_id"),
                "reference": enc.get("reference"),
                "date": enc.get("date"),
            })

    # Tri décroissant par date
    entries.sort(key=lambda e: e.get("date") or "", reverse=True)
    return entries[:limit]

@api_router.delete("/caisse/{entry_id}")
async def delete_caisse_entry(entry_id: str):
    """Delete a cash register entry (or underlying encaissement if id starts with 'enc-')"""
    if entry_id.startswith("enc-"):
        # id format: enc-{encaissement_id} ou enc-{encaissement_id}-{mode}
        parts = entry_id.split("-")
        # UUID4 has 5 parts separated by '-', so we rebuild it
        if len(parts) >= 6:
            enc_id = "-".join(parts[1:6])
        else:
            enc_id = "-".join(parts[1:])
        result = await db.encaissements.delete_one({"id": enc_id})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Encaissement non trouvé")
        return {"message": "Encaissement supprimé"}

    result = await db.caisse.delete_one({"id": entry_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Entrée non trouvée")
    return {"message": "Entrée supprimée"}

# ===================== EXPORTS =====================

@api_router.get("/export/reparations/excel")
async def export_reparations_excel(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None)
):
    """Export repairs to Excel"""
    query = {}
    if date_from:
        query["date_creation"] = {"$gte": date_from}
    if date_to:
        if "date_creation" in query:
            query["date_creation"]["$lte"] = date_to + "T23:59:59"
        else:
            query["date_creation"] = {"$lte": date_to + "T23:59:59"}
    
    reparations = await db.reparations.find(query, {"_id": 0}).sort("date_creation", -1).to_list(1000)
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Réparations"
    
    header_fill = PatternFill(start_color="84CC16", end_color="84CC16", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    headers = ["N°", "Date", "Client", "Téléphone", "Matériel", "Description", "Diagnostic", "Action", "Prix", "Statut", "Urgence"]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = thin_border
        cell.alignment = Alignment(horizontal='center')
    
    for row_idx, rep in enumerate(reparations, 2):
        client = await db.clients.find_one({"id": rep["client_id"]}, {"_id": 0})
        client_name = f"{client.get('prenom', '')} {client.get('nom', '')}" if client else "-"
        client_phone = client.get("telephone", "-") if client else "-"
        materiel_list = get_materiel_fourni_list(rep.get('materiel_fourni', {}), rep.get('autre_materiel'))
        
        data = [
            rep.get("numero", ""),
            rep.get("date_creation", "")[:10],
            client_name,
            client_phone,
            ", ".join(materiel_list),
            rep.get("description_panne", ""),
            rep.get("diagnostic", "") or "",
            rep.get("action_realisee", "") or "",
            rep.get("prix", "") or "",
            rep.get("statut", ""),
            "Oui" if rep.get("urgence") else "Non"
        ]
        
        for col, value in enumerate(data, 1):
            cell = ws.cell(row=row_idx, column=col, value=value)
            cell.border = thin_border
    
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        ws.column_dimensions[column].width = min(max_length + 2, 50)
    
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    
    filename = f"reparations_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

def _jours_du_mois_sans_dimanche(month_key, jours_avec_donnees, date_from=None, date_to=None):
    """Tous les jours du mois sauf dimanche (même sans mouvement), plus les
    dimanches qui ont des mouvements. Le mois en cours s'arrête à aujourd'hui ;
    une période demandée (date_from / date_to) est respectée."""
    from calendar import monthrange
    y, m = map(int, month_key.split("-"))
    debut = datetime(y, m, 1).date()
    fin = datetime(y, m, monthrange(y, m)[1]).date()
    aujourd_hui = datetime.now().date()
    if debut <= aujourd_hui <= fin:
        fin = aujourd_hui
    if date_from:
        try:
            debut = max(debut, datetime.fromisoformat(date_from[:10]).date())
        except ValueError:
            pass
    if date_to:
        try:
            fin = min(fin, datetime.fromisoformat(date_to[:10]).date())
        except ValueError:
            pass
    jours = set(jours_avec_donnees)
    if debut <= fin:
        for n in range(debut.day, fin.day + 1):
            d = datetime(y, m, n).date()
            if d.weekday() != 6:  # 6 = dimanche
                jours.add(d.isoformat())
    return sorted(jours)


@api_router.get("/export/caisse/excel")
async def export_caisse_excel(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    year: Optional[int] = Query(None),
    month: Optional[int] = Query(None),
    include_empty_months: bool = Query(True, description="Create a tab for every month between first and last entry, even empty ones"),
):
    """
    Export Journal de caisse Excel — UN SEUL FICHIER avec UN ONGLET PAR MOIS.
    Structure identique au modèle DCLIC : colonnes A-S, formules Excel actives
    (TOTAL CA, SOLDE CAISSE, report M-1, TOTAL MOIS, HT/TVA) + onglet TOTAUX.
    """
    # ---------- 1. Récupération des données ----------
    query = {}
    if date_from or date_to:
        d = {}
        if date_from:
            d["$gte"] = date_from
        if date_to:
            d["$lte"] = date_to + "T23:59:59"
        query["date"] = d
    elif year and month:
        start = f"{year}-{month:02d}-01"
        end = f"{year+1}-01-01" if month == 12 else f"{year}-{month+1:02d}-01"
        query["date"] = {"$gte": start, "$lt": end}

    caisse_entries = await db.caisse.find(query, {"_id": 0}).sort("date", 1).to_list(10000)
    encaissement_entries = await db.encaissements.find(query, {"_id": 0}).sort("date", 1).to_list(10000)
    reglements_entries = await db.reglements_differes.find(query, {"_id": 0}).sort("date", 1).to_list(10000)

    TYPE_LABELS = {
        "forfait_63": "Forfait réparation 63€",
        "rapide_30": "Réparation rapide",
        "express_10": "Réparation express",
        "devis_15": "Devis",
        "ventes": "Ventes",
        "autre": "Autre recette",
    }

    # ---------- 2. Agrégation par (mois -> date -> totaux) ----------
    # {month_key: {date_str: {especes, cheques, cb, virement, depenses, remarques, reglement, numero, nom}}}
    months_data: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def ensure_day(month_key: str, d: str):
        months_data.setdefault(month_key, {})
        months_data[month_key].setdefault(d, {
            "especes": 0.0, "cheques": 0.0, "cb": 0.0, "virement": 0.0,
            "depenses": 0.0, "remarques": [], "reglement": [],
            "numero": [], "nom": [],
        })
        return months_data[month_key][d]

    for e in caisse_entries:
        date_iso = e.get("date", "")
        if not date_iso:
            continue
        mk = date_iso[:7]
        d = date_iso[:10]
        row = ensure_day(mk, d)
        amount = float(e.get("montant") or 0)
        mode = (e.get("mode_paiement") or "").lower()
        if e.get("type") == "entree":
            if mode == "especes":
                row["especes"] += amount
            elif mode == "cheque":
                row["cheques"] += amount
            elif mode == "cb":
                row["cb"] += amount
            elif mode == "virement":
                row["virement"] += amount
        else:  # sortie
            row["depenses"] += amount
        if e.get("description"):
            row["remarques"].append(e["description"])

    for enc in encaissement_entries:
        date_iso = enc.get("date", "")
        if not date_iso:
            continue
        mk = date_iso[:7]
        d = date_iso[:10]
        row = ensure_day(mk, d)
        paiements = enc.get("paiements")
        total_ttc = float(enc.get("montant_ttc", enc.get("montant", 0)) or 0)
        if isinstance(paiements, list) and paiements:
            for p in paiements:
                mode = (p.get("mode") or "").lower()
                montant = float(p.get("montant") or 0)
                if mode == "especes":
                    row["especes"] += montant
                elif mode == "cheque":
                    row["cheques"] += montant
                elif mode == "cb":
                    row["cb"] += montant
                elif mode == "virement":
                    row["virement"] += montant
        else:
            mode = (enc.get("mode_paiement") or "").lower()
            if mode == "especes":
                row["especes"] += total_ttc
            elif mode == "cheque":
                row["cheques"] += total_ttc
            elif mode == "cb":
                row["cb"] += total_ttc
            elif mode == "virement":
                row["virement"] += total_ttc
        # Libellé : type + remarque
        label = TYPE_LABELS.get(enc.get("type_recette"), enc.get("type_recette") or "Recette")
        if enc.get("remarque"):
            label = f"{label} — {enc['remarque']}"
        row["remarques"].append(label)
        if enc.get("reference"):
            row["numero"].append(enc["reference"])
        if enc.get("client_prenom") or enc.get("client_nom"):
            row["nom"].append(f"{enc.get('client_prenom','')} {enc.get('client_nom','')}".strip())

    for reg in reglements_entries:
        date_iso = reg.get("date", "")
        if not date_iso:
            continue
        mk = date_iso[:7]
        d = date_iso[:10]
        row = ensure_day(mk, d)
        montant = float(reg.get("montant") or 0)
        mode = (reg.get("mode_paiement") or "").lower()
        if mode == "cheque":
            row["reglement_cheque"] = row.get("reglement_cheque", 0.0) + montant
        elif mode == "cb":
            row["reglement_cb"] = row.get("reglement_cb", 0.0) + montant
        # Colonne N : "Client NOM - Facture N°XXX"
        client_nom = reg.get("client_nom", "")
        num_facture = reg.get("numero_facture", "")
        row["reglement_remarques"] = row.get("reglement_remarques", [])
        row["reglement_remarques"].append(f"{client_nom} - Facture {num_facture}")

    # ---------- 3. Si include_empty_months : créer une clé vide pour chaque mois entre min et max ----------
    if months_data and include_empty_months:
        from calendar import monthrange
        keys = sorted(months_data.keys())
        y, m = map(int, keys[0].split("-"))
        y2, m2 = map(int, keys[-1].split("-"))
        while (y, m) <= (y2, m2):
            months_data.setdefault(f"{y}-{m:02d}", {})
            m += 1
            if m > 12:
                m = 1
                y += 1

    # ---------- 4. Création du classeur ----------
    wb = Workbook()
    wb.remove(wb.active)  # on crée tous les onglets manuellement

    MONTH_ABBR = {
        1: "Jan", 2: "Fév", 3: "Mars", 4: "Avril", 5: "Mai", 6: "Juin",
        7: "Juillet", 8: "Aout", 9: "Sept", 10: "Oct", 11: "Nov", 12: "Déc",
    }

    def sheet_name_for(month_key: str) -> str:
        y, m = map(int, month_key.split("-"))
        return f"{MONTH_ABBR[m]} {str(y)[-2:]}"

    header_fill = PatternFill(start_color="84CC16", end_color="84CC16", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    sub_font = Font(italic=True, size=9, color="475569")
    bold_font = Font(bold=True, size=10)
    thin = Side(style="thin", color="94A3B8")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # Fonds distinctifs (demande user msg 181) :
    # - Vert pâle  = cellule remplie automatiquement (calculée ou importée depuis Encaissement/Caisse)
    # - Bleu pâle  = cellule à remplir manuellement par le gérant
    # - Gris clair = colonnes "Règlement" (O, P, Q)
    # - Beige      = colonnes "Facturation externe" (R, S, T, U)
    auto_fill = PatternFill(start_color="ECFCCB", end_color="ECFCCB", fill_type="solid")   # vert pâle
    manual_fill = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid") # bleu pâle
    total_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")  # gris très clair
    gray_fill = PatternFill(start_color="E5E7EB", end_color="E5E7EB", fill_type="solid")   # gris
    beige_fill = PatternFill(start_color="F5E6CA", end_color="F5E6CA", fill_type="solid")  # beige

    # Header (ligne 1 & 2) : vert DCLIC par défaut, sauf colonnes spécifiques
    GRAY_COLS = {15, 16, 17}          # O, P, Q
    BEIGE_COLS = {18, 19, 20, 21}     # R, S, T, U

    # Colonnes calculées/auto-remplies (A..U)
    AUTO_COLS = {1, 2, 3, 4, 6, 9, 12, 13}  # A,B,C,D,F,I,L,M
    # Colonnes à remplir manuellement (hors gray/beige)
    MANUAL_COLS = {5, 7, 8, 10, 11, 14}
    # E,G,H,J,K,N

    # Colonnes de la feuille (A..U)
    HEADERS_ROW1 = [
        "DATE", "ESPECES", "CHEQUES", "CB", "PNF", "TOTAL CA",
        "ENCAISSEM", "DEPENSES", "SOLDE CAISSE",
        "CLIENTS FACTURéS", "",  # J:K fusionnées
        "TOTAL ", "TOTAL",        # L:M fusionnées
        "REMARQUES",
        "Virements",              # O1
        "N° facture",             # P1
        "NOM\nFACTURE",
        "GoCardLess\nmontant net", "Frais de\ncommission",
        "Nom", "Facture/échéancier",  # T, U
    ]
    HEADERS_ROW2 = [
        "REPORT M-1", "", "", "", "", "",
        "clients", "fourniss", "",     # I2 sera rempli par formule
        "chèques", "CB",
        "REM CHQ", "REM CB",
        "",
        "",   # O2 vide
        "",   # P2 vide
        "",
        "", "",
        "", "",  # T2, U2
    ]
    COL_WIDTHS = {
        "A": 22, "B": 10, "C": 10, "D": 10, "E": 8, "F": 12,
        "G": 12, "H": 12, "I": 14,
        "J": 10, "K": 10, "L": 10, "M": 10,
        "N": 24, "O": 12, "P": 14, "Q": 20, "R": 12, "S": 12,
        "T": 18, "U": 22,
    }

    ordered_month_keys = sorted(months_data.keys())
    month_totals_by_sheet: List[Tuple[str, str, int]] = []  # [(month_key, sheet_name, total_mois_row_idx)]

    for idx, month_key in enumerate(ordered_month_keys):
        sname = sheet_name_for(month_key)[:31]
        ws = wb.create_sheet(title=sname)

        # Row 1 headers
        for col_i, h in enumerate(HEADERS_ROW1, start=1):
            c = ws.cell(row=1, column=col_i, value=h)
            if col_i in GRAY_COLS:
                c.fill = gray_fill
                c.font = Font(bold=True, color="111827", size=10)
            elif col_i in BEIGE_COLS:
                c.fill = beige_fill
                c.font = Font(bold=True, color="111827", size=10)
            else:
                c.fill = header_fill
                c.font = header_font
            c.alignment = center
            c.border = border
        # Fusions ligne 1
        ws.merge_cells("J1:K1")
        ws.merge_cells("L1:M1")

        # Row 2 sub-headers
        for col_i, h in enumerate(HEADERS_ROW2, start=1):
            c = ws.cell(row=2, column=col_i, value=h)
            if col_i in GRAY_COLS:
                c.fill = gray_fill
            elif col_i in BEIGE_COLS:
                c.fill = beige_fill
            c.font = sub_font
            c.alignment = center
            c.border = border
        # I2 = report du solde caisse du mois précédent — format monétaire, aligné à droite
        if idx == 0:
            i2_cell = ws.cell(row=2, column=9, value=0)
        else:
            prev_month_key, prev_sname, prev_total_row = month_totals_by_sheet[idx - 1]
            i2_cell = ws.cell(row=2, column=9, value=f"='{prev_sname}'!I{prev_total_row}")
        i2_cell.number_format = '#,##0.00 €'
        i2_cell.alignment = Alignment(horizontal="right", vertical="center")
        i2_cell.font = bold_font

        # Rows 3.. : une ligne par jour trié
        days = _jours_du_mois_sans_dimanche(month_key, months_data[month_key].keys(), date_from, date_to)
        # ===== GOCARDLESS_EXPORT : lignes GoCardless du mois (colonnes R à U) =====
        # Une ligne par jour d'arrivée de l'argent sur le compte ; si le jour est pris, le jour suivant.
        gc_par_jour = {}
        if days:
            try:
                _gc_a, _gc_m = map(int, month_key.split("-"))
                _gc_lignes = [l for l in await gocardless_sync.lignes_du_mois(db, _gc_a, _gc_m)
                              if days[0] <= l["date"] <= days[-1]]
                gc_par_jour, _gc_non_places = gocardless_sync.placer_sur_jours(_gc_lignes, days)
            except Exception:
                logger.exception("Export journal : lignes GoCardless indisponibles pour %s", month_key)
        # ===== GOCARDLESS_EXPORT_FIN =====
        last_data_row = 2
        for i, d in enumerate(days):
            r = 3 + i
            day = months_data[month_key].get(d) or {
                "especes": 0.0, "cheques": 0.0, "cb": 0.0, "virement": 0.0,
                "depenses": 0.0, "remarques": [], "reglement": [],
                "numero": [], "nom": [],
            }
            # A: DATE au format "jeudi 4 janvier" (locale FR)
            try:
                cell_a = ws.cell(row=r, column=1, value=datetime.fromisoformat(d))
                cell_a.number_format = '[$-40C]dddd d mmmm'
            except Exception:
                ws.cell(row=r, column=1, value=d)
            # B/C/D: ESPECES/CHEQUES/CB
            if day["especes"]:
                ws.cell(row=r, column=2, value=round(day["especes"], 2))
            if day["cheques"]:
                ws.cell(row=r, column=3, value=round(day["cheques"], 2))
            if day["cb"]:
                ws.cell(row=r, column=4, value=round(day["cb"], 2))
            # F: TOTAL CA = SUM(B:D)
            ws.cell(row=r, column=6, value=f"=SUM(B{r}:D{r})")
            # H: DEPENSES
            if day["depenses"]:
                ws.cell(row=r, column=8, value=round(day["depenses"], 2))
            # I: SOLDE CAISSE = I_prev + B + G - H
            ws.cell(row=r, column=9, value=f"=I{r-1}+B{r}+G{r}-H{r}")
            # J: REGLEMENT CHEQUE différé
            if day.get("reglement_cheque"):
                ws.cell(row=r, column=10, value=round(day["reglement_cheque"], 2))
            # K: REGLEMENT CB différé
            if day.get("reglement_cb"):
                ws.cell(row=r, column=11, value=round(day["reglement_cb"], 2))
            # N: REMARQUES règlements différés
            if day.get("reglement_remarques"):
                ws.cell(row=r, column=14, value=" | ".join(day["reglement_remarques"]))
            # L: REM CHQ = C + J  ; M: REM CB = D + K
            ws.cell(row=r, column=12, value=f"=C{r}+J{r}")
            ws.cell(row=r, column=13, value=f"=D{r}+K{r}")
            # N: REMARQUES — laissé VIDE (demande user msg 181 : à remplir à la main)
            # O: REGLEMENT (virements)
            if day["virement"]:
                ws.cell(row=r, column=15, value=round(day["virement"], 2))
            # P: NUMERO
            # P: N° facture — laissé VIDE (colonne manuelle, demande user)
            # Q: NOM FACTURE
            if day["nom"]:
                ws.cell(row=r, column=17, value=", ".join(day["nom"]))

            # R à U : GoCardless (montant net, frais, nom, facture ou échéancier)
            _gc = gc_par_jour.get(d)
            if _gc:
                ws.cell(row=r, column=18, value=_gc["net"])
                ws.cell(row=r, column=19, value=_gc["frais"])
                ws.cell(row=r, column=20, value=_gc["nom"])
                _cell_u = ws.cell(row=r, column=21, value=_gc["facture"])
                if _gc.get("manque_numero"):
                    _cell_u.font = Font(italic=True, color="C00000")

            # Bordures + fond de couleur sur TOUTES les cellules de la ligne (A..U)
            for col_i in range(1, 22):
                cell = ws.cell(row=r, column=col_i)
                cell.border = border
                if col_i in GRAY_COLS:
                    cell.fill = gray_fill
                elif col_i in BEIGE_COLS:
                    cell.fill = beige_fill
                elif col_i in AUTO_COLS:
                    cell.fill = auto_fill
                elif col_i in MANUAL_COLS:
                    cell.fill = manual_fill
                if col_i in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 18, 19):
                    cell.number_format = "#,##0.00"
            last_data_row = r

        # Ligne TOTAL MOIS
        total_row = max(last_data_row + 1, 3)
        ws.cell(row=total_row, column=1, value="TOTAL MOIS").font = bold_font
        for col_letter, col_i in [("B", 2), ("C", 3), ("D", 4), ("E", 5), ("F", 6),
                                   ("G", 7), ("H", 8), ("J", 10), ("K", 11),
                                   ("L", 12), ("M", 13), ("O", 15), ("R", 18), ("S", 19)]:
            if last_data_row >= 3:
                cell = ws.cell(row=total_row, column=col_i,
                               value=f"=SUM({col_letter}3:{col_letter}{last_data_row})")
                cell.font = bold_font
                cell.number_format = "#,##0.00"
        # I TOTAL MOIS = solde caisse final
        if last_data_row >= 3:
            ws.cell(row=total_row, column=9, value=f"=I{last_data_row}").font = bold_font
        else:
            ws.cell(row=total_row, column=9, value=f"=I2").font = bold_font
        # Bordures + fond gris clair sur toute la ligne TOTAL MOIS
        for col_i in range(1, 22):
            cell = ws.cell(row=total_row, column=col_i)
            cell.border = border
            cell.fill = total_fill
            if not cell.font or not cell.font.bold:
                cell.font = bold_font

        # Ligne HT / TVA
        ht_row = total_row + 2
        tva_row = total_row + 3
        ws.cell(row=ht_row, column=5, value="HT").font = bold_font
        c = ws.cell(row=ht_row, column=6, value=f"=F{total_row}/1.2")
        c.font = bold_font
        c.number_format = "#,##0.00"
        ws.cell(row=tva_row, column=5, value="TVA").font = bold_font
        c = ws.cell(row=tva_row, column=6, value=f"=F{ht_row}*0.2")
        c.font = bold_font
        c.number_format = "#,##0.00"
        for rr in (ht_row, tva_row):
            for col_i in (5, 6):
                cell = ws.cell(row=rr, column=col_i)
                cell.border = border
                cell.fill = total_fill

        # Largeurs colonnes
        for col_letter, w in COL_WIDTHS.items():
            ws.column_dimensions[col_letter].width = w
        ws.row_dimensions[1].height = 28
        ws.row_dimensions[2].height = 18
        ws.freeze_panes = "A3"

        month_totals_by_sheet.append((month_key, sname, total_row))

    # ---------- 5. Onglet TOTAUX (exercice du 1er juillet au 30 juin, voir journal_merge.build_totaux) ----------
    ws = journal_merge.build_totaux(
        wb,
        [(int(k[:4]), int(k[5:7]), sname, trow) for k, sname, trow in month_totals_by_sheet],
    )

    # Pas de données -> on crée quand même un onglet courant
    if not ordered_month_keys:
        now = datetime.now()
        sname = f"{MONTH_ABBR[now.month]} {str(now.year)[-2:]}"
        wb.remove(ws)
        ws2 = wb.create_sheet(title=sname)
        for col_i, h in enumerate(HEADERS_ROW1, start=1):
            c = ws2.cell(row=1, column=col_i, value=h)
            c.fill = header_fill
            c.font = header_font
            c.alignment = center
        ws2.merge_cells("J1:K1")
        ws2.merge_cells("L1:M1")
        for col_letter, w in COL_WIDTHS.items():
            ws2.column_dimensions[col_letter].width = w
        wb.create_sheet(title="TOTAUX")

    # ---------- 6. Sortie ----------
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"journal_caisse_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

# ===== JOURNAL_MAJ_BEGIN — Mise à jour du journal de caisse à partir du dernier fichier envoyé au comptable =====
import sys as _sys
from fastapi import UploadFile, File, Form
if str(ROOT_DIR) not in _sys.path:
    _sys.path.insert(0, str(ROOT_DIR))
import journal_merge

JOURNAL_MAX_OCTETS = 15 * 1024 * 1024
JOURNAL_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def _journal_lire_fichier(fichier: UploadFile) -> bytes:
    data = await fichier.read()
    if not data:
        raise HTTPException(status_code=400, detail="Le fichier est vide.")
    if len(data) > JOURNAL_MAX_OCTETS:
        raise HTTPException(status_code=413, detail="Fichier trop volumineux (15 Mo maximum).")
    if data[:2] != b"PK":
        raise HTTPException(status_code=400, detail="Ce fichier n'est pas un classeur Excel (.xlsx).")
    return data


def _journal_lire_mois(txt: str):
    try:
        return journal_merge.parse_key(txt)
    except ValueError:
        raise HTTPException(status_code=400, detail="Mois de départ invalide (format attendu : AAAA-MM).")


async def _journal_export_frais() -> bytes:
    """Export frais de l'application : on réutilise export_caisse_excel (tous les paramètres sont passés
    explicitement car ce sont des Query(...) quand la fonction est appelée directement)."""
    rep = await export_caisse_excel(
        date_from=None, date_to=None, year=None, month=None, include_empty_months=True
    )
    return rep.body


async def _journal_analyser(ref: bytes, frais: bytes, start):
    try:
        return await asyncio.to_thread(journal_merge.analyze_journal, ref, frais, start)
    except Exception:
        logger.exception("Journal : lecture du fichier de référence impossible")
        raise HTTPException(
            status_code=400,
            detail="Impossible de lire ce fichier Excel. Est-ce bien le journal de caisse envoyé au comptable ?",
        )


@api_router.post("/journal/analyser")
async def journal_analyser(
    fichier: UploadFile = File(...),
    premier_mois: str = Form(...),
    user: dict = Depends(get_current_user),
):
    """Écran de confirmation : liste des mois repris tels quels / recalculés + garde-fous. Ne modifie rien."""
    ref = await _journal_lire_fichier(fichier)
    start = _journal_lire_mois(premier_mois)
    frais = await _journal_export_frais()
    return await _journal_analyser(ref, frais, start)


@api_router.post("/journal/mettre-a-jour")
async def journal_mettre_a_jour(
    fichier: UploadFile = File(...),
    premier_mois: str = Form(...),
    confirmer_ecrasement: bool = Form(False),
    user: dict = Depends(get_current_user),
):
    """Fusionne le fichier de référence et l'export frais, et renvoie le nouveau classeur."""
    ref = await _journal_lire_fichier(fichier)
    start = _journal_lire_mois(premier_mois)
    frais = await _journal_export_frais()
    analyse = await _journal_analyser(ref, frais, start)
    if not analyse["ok"]:
        raise HTTPException(status_code=400, detail=" ".join(analyse["errors"]))
    if analyse["overwrites"] and not confirmer_ecrasement:
        raise HTTPException(
            status_code=409,
            detail="Des mois corrigés à la main vont être écrasés : confirmation requise.",
        )
    try:
        contenu, _infos = await asyncio.to_thread(journal_merge.merge_journal, ref, frais, start)
    except Exception:
        logger.exception("Journal : échec de la fusion")
        raise HTTPException(status_code=500, detail="La fusion a échoué. Aucun fichier n'a été modifié.")
    nom = f"journal_caisse_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=contenu,
        media_type=JOURNAL_XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{nom}"'},
    )
# ===== JOURNAL_MAJ_END =====

# ===== GOCARDLESS_BEGIN : prélèvements GoCardless (lecture seule chez GoCardless) =====
import gocardless_sync
import henrri_match


class GCFactureInput(BaseModel):
    payout_id: str
    libelle: str
    numero_facture: str = ""


@api_router.get("/gocardless/versements")
async def gocardless_versements(limit: int = Query(120, ge=1, le=500), user: dict = Depends(get_current_user)):
    return await gocardless_sync.liste_pour_page(db, limit)


@api_router.post("/gocardless/synchroniser")
async def gocardless_synchroniser(user: dict = Depends(get_current_user)):
    token = os.environ.get("GOCARDLESS_TOKEN", "").strip()
    if not token:
        raise HTTPException(status_code=400, detail="La clé GoCardless n'est pas configurée sur le serveur.")
    try:
        resultat = await gocardless_sync.synchroniser(db, token)
        resultat["factures_henrri"] = await henrri_match.rapprocher(db)
        return resultat
    except gocardless_sync.GoCardlessErreur as e:
        raise HTTPException(status_code=502, detail=str(e))
    except Exception:
        logger.exception("GoCardless : échec de la synchronisation")
        raise HTTPException(status_code=500, detail="La synchronisation GoCardless a échoué.")


@api_router.put("/gocardless/facture")
async def gocardless_facture(payload: GCFactureInput, user: dict = Depends(get_current_user)):
    numero = " ".join((payload.numero_facture or "").split())[:200]
    trouve = await gocardless_sync.maj_numero_facture(db, payload.payout_id, payload.libelle, numero)
    if not trouve:
        raise HTTPException(status_code=404, detail="Versement introuvable.")
    return {"ok": True, "numero_facture": numero}
# ===== GOCARDLESS_END =====

# ===================== PROTECTION DE L'API =====================
import json as _jsonsec, re as _resec
from starlette.responses import JSONResponse as _JSONResponse

_PUBLIC = [("GET", r"/api/suivi/[^/]+"), ("GET", r"/api/privacy-policy"),
           ("GET", r"/api/auth/setup-required"), ("POST", r"/api/auth/(login|setup|logout)")]
_IPAD = [("GET", r"/api/ipad/current"), ("PUT", r"/api/ipad/heartbeat"), ("POST", r"/api/ipad/release"),
         ("GET", r"/api/reparations/[^/]+/public"), ("POST|DELETE", r"/api/reparations/[^/]+/signature")]

def _correspond(regles, methode, chemin):
    return any(_resec.fullmatch(m, methode) and _resec.fullmatch(c, chemin) for m, c in regles)

async def _utilisateur(jeton, type_attendu):
    if not jeton:
        return None
    try:
        p = pyjwt.decode(jeton, _jwt_secret(), algorithms=[JWT_ALGORITHM])
    except pyjwt.InvalidTokenError:
        return None
    if p.get("type") != type_attendu:
        return None
    return await db.users.find_one({"id": p["sub"]}, {"_id": 0, "password_hash": 0})

def _cookie(reponse, nom, jeton, duree):
    reponse.set_cookie(nom, jeton, max_age=duree, httponly=True, secure=True, samesite="lax", path="/api")

@app.middleware("http")
async def proteger_api(request: Request, call_next):
    chemin, methode = request.url.path.rstrip("/"), request.method
    if methode == "HEAD":
        methode = "GET"
    if not (chemin == "/api" or chemin.startswith("/api/")) or methode == "OPTIONS":
        return await call_next(request)

    auth = request.headers.get("Authorization", "")
    jeton = auth[7:] if auth.startswith("Bearer ") else None
    utilisateur = await _utilisateur(jeton, "access")
    if not utilisateur:
        jeton = request.cookies.get("dclic_session")
        utilisateur = await _utilisateur(jeton, "access")

    if not utilisateur and not _correspond(_PUBLIC, methode, chemin):
        ipad = _correspond(_IPAD, methode, chemin) and await _utilisateur(request.cookies.get("dclic_ipad"), "ipad")
        if not ipad:
            return _JSONResponse({"detail": "Non authentifié"}, status_code=401)

    reponse = await call_next(request)
    duree = ACCESS_TOKEN_EXPIRE_HOURS * 3600

    if chemin == "/api/auth/logout":
        reponse.delete_cookie("dclic_session", path="/api")
        reponse.delete_cookie("dclic_ipad", path="/api")
    elif chemin in ("/api/auth/login", "/api/auth/setup") and reponse.status_code == 200:
        corps = b"".join([morceau async for morceau in reponse.body_iterator])
        donnees = _jsonsec.loads(corps)
        reponse = _JSONResponse(donnees)
        _cookie(reponse, "dclic_session", donnees["access_token"], duree)
    elif utilisateur:
        _cookie(reponse, "dclic_session", jeton, duree)
        # l'iPad connecté une fois reste autorisé un an, pour la signature uniquement
        if chemin == "/api/ipad/current":
            an = 365 * 24 * 3600
            ipad = pyjwt.encode({"sub": utilisateur["id"], "type": "ipad",
                                 "exp": datetime.now(timezone.utc) + timedelta(seconds=an)},
                                _jwt_secret(), algorithm=JWT_ALGORITHM)
            _cookie(reponse, "dclic_ipad", ipad, an)
    return reponse

# Include the router
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def seed_admin_user():
    """Idempotent : crée le compte admin s'il n'existe pas encore."""
    admin_email = (os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    admin_password = os.environ.get("ADMIN_PASSWORD") or ""
    if not admin_email or not admin_password:
        logger.warning("ADMIN_EMAIL / ADMIN_PASSWORD non configurés — pas de seed")
        return
    existing = await db.users.find_one({"email": admin_email})
    if existing:
        logger.info(f"Admin already seeded: {admin_email}")
        return
    user_doc = {
        "id": str(uuid.uuid4()),
        "email": admin_email,
        "name": "Administrateur DCLIC",
        "password_hash": _hash_password(admin_password),
        "role": "admin",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.users.insert_one(user_doc)
    logger.info(f"Admin seeded: {admin_email}")

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
