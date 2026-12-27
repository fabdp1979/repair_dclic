import { useState, useEffect, useCallback, useRef } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { 
  Search, Plus, Edit, Trash2, FileText, Send, CheckCircle,
  Wrench, Download, Clock, AlertTriangle, Link as LinkIcon, QrCode,
  UserPlus, PenLine, Euro, Tag, MoreVertical
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { Textarea } from "../components/ui/textarea";
import { Checkbox } from "../components/ui/checkbox";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "../components/ui/dialog";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from "../components/ui/dropdown-menu";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "../components/ui/alert-dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";
import { Tabs, TabsList, TabsTrigger } from "../components/ui/tabs";
import { 
  getReparations, createReparation, updateReparation, deleteReparation,
  getClients, createClient, getClientPdfUrl, getInternalPdfUrl, getCompteRenduPdfUrl, getEtiquettePdfUrl,
  sendRepairEmail, sendRepairSms, exportReparationsExcelUrl, downloadFile
} from "../lib/api";
import { formatDateFR, formatDateTimeFR } from "../lib/date";
import { catalogueForfaits } from "../lib/tarifs";
import { detectAuto } from "../hooks/useDeviceMode";
import ClientCombobox from "../components/ClientCombobox";
import EncaisserDialog from "../components/EncaisserDialog";
import SmsPersoDialog from "../components/SmsPersoDialog";
import { toast } from "sonner";
import Fuse from "fuse.js";

const MATERIEL_OPTIONS = {
  pc_portable: "PC portable",
  pc_fixe: "PC fixe",
  sacoche: "Sacoche",
  imprimante: "Imprimante",
  chargeur_pc: "Chargeur PC portable",
  disque_dur_externe: "Disque dur externe",
  souris: "Souris",
  webcam: "Webcam",
  cd_dvd: "CD/DVD divers",
  clavier: "Clavier",
  cle_usb: "Clé USB",
  cables_divers: "Câbles divers",
  cle_wifi: "Clé Wifi",
  ecran: "Écran",
  onduleur: "Onduleur",
  enceintes: "Enceintes",
  documents_divers: "Documents divers",
  ipad: "iPad"
};

const STATUTS_CLIENT = [
  "Réparation enregistrée",
  "En cours de diagnostic",
  "En attente pièce/intervention",
  "En cours de réparation",
  "Appareil prêt"
];

// Catalogue des forfaits affichés sur la fiche réparation (tarif 2026)
// Note : express_10 et rapide_30 existent dans Encaissement/Caisse
// mais n'apparaissent PAS sur la fiche (saisie directe dans le prix).
const FORFAITS_CATALOG = [
  { key: "standard_63", label: "Réparation standard (>30 min)", prix: 63 },
  { key: "urgence_89", label: "Forfait urgence (dépannage 24h)", prix: 89 },
  { key: "apple_89", label: "Forfait Apple", prix: 89 },
  { key: "imprimante_45", label: "Forfait nettoyage imprimante", prix: 45 },
  { key: "recup_sain_63", label: "Récupération données — support sain", prix: 63 },
  { key: "recup_defectueux_79", label: "Récupération données — support défectueux", prix: 79 },
  { key: "sauvegarde_10", label: "Option sauvegarde", prix: 10 },
  { key: "devis_15", label: "Devis (offert si réparation acceptée)", prix: 15 },
];

const emptyReparation = {
  client_id: "",
  materiel_fourni: {},
  autre_materiel: "",
  forfaits: [],
  mot_de_passe: "",
  description_panne: "",
  observations_client: "",
  numero_serie: "",
  etat_depot: "",
  diagnostic: "",
  action_realisee: "",
  conseils: "Pensez à sauvegarder régulièrement vos données importantes. ",
  prix: "",
  statut: "Réparation enregistrée",
  statut_interne: "En cours"
};

const emptyClient = { nom: "", prenom: "", telephone: "", telephone2: "", email: "", adresse: "" };

export default function ReparationsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const retourClient = useRef(null);
  const [reparations, setReparations] = useState([]);
  const [filteredReparations, setFilteredReparations] = useState([]);
  const [clients, setClients] = useState([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [clientDialogOpen, setClientDialogOpen] = useState(false);
  const [selectedReparation, setSelectedReparation] = useState(null);
  const [encaisserDialogOpen, setEncaisserDialogOpen] = useState(false);
  const [repToEncaisser, setRepToEncaisser] = useState(null);
  const [formData, setFormData] = useState(emptyReparation);
  const [clientFormData, setClientFormData] = useState(emptyClient);
  const [saving, setSaving] = useState(false);
  const [sendingEmail, setSendingEmail] = useState(null);
  const [sendingSms, setSendingSms] = useState(null);
  const [smsPerso, setSmsPerso] = useState(null);
  const [forceEmailDialog, setForceEmailDialog] = useState({ open: false, reparation: null });
  const forfaitsDispo = catalogueForfaits(FORFAITS_CATALOG, selectedReparation?.date_creation);
  const isIpadDevice = detectAuto() === "ipad";

  useEffect(() => {
    loadData();
  }, []);

  // Ouverture d'une réparation depuis la fiche client (?open=id)
  useEffect(() => {
    const openId = searchParams.get("open");
    if (!openId || !reparations.length) return;
    const rep = reparations.find((x) => x.id === openId);
    if (rep) {
      retourClient.current = searchParams.get("retour") === "/relances" ? "/relances" : `/clients/${rep.client_id}`;
      handleOpenDialog(rep);
    } else {
      toast.error("Réparation introuvable");
    }
    setSearchParams({}, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reparations, searchParams, setSearchParams]);

  // Auto-open new repair dialog when navigating with ?newFor=clientId
  useEffect(() => {
    const newFor = searchParams.get("newFor");
    if (newFor && clients.length > 0) {
      setSelectedReparation(null);
      setFormData({ ...emptyReparation, client_id: newFor });
      setDialogOpen(true);
      // Clean URL
      setSearchParams({}, { replace: true });
    }
  }, [clients, searchParams, setSearchParams]);

  const loadData = async () => {
    try {
      const [repairsRes, clientsRes] = await Promise.all([
        getReparations(),
        getClients()
      ]);
      setReparations(repairsRes.data);
      setFilteredReparations(repairsRes.data);
      setClients(clientsRes.data);
    } catch (error) {
      toast.error("Erreur lors du chargement des données");
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  const applyFilters = useCallback((searchTerm, status) => {
    let filtered = [...reparations];

    if (status !== "all") {
      filtered = filtered.filter(r => r.statut_interne === status);
    }

    if (searchTerm.trim()) {
      const fuse = new Fuse(filtered, {
        keys: ['numero', 'client_nom', 'client_prenom'],
        threshold: 0.4,
        includeScore: true
      });
      filtered = fuse.search(searchTerm).map(r => r.item);
    }

    setFilteredReparations(filtered);
  }, [reparations]);

  useEffect(() => {
    applyFilters(search, statusFilter);
  }, [search, statusFilter, applyFilters]);

  const handleOpenDialog = (reparation = null) => {
    if (reparation) {
      setSelectedReparation(reparation);
      setFormData({
        client_id: reparation.client_id,
        materiel_fourni: reparation.materiel_fourni || {},
        autre_materiel: reparation.autre_materiel || "",
        forfaits: reparation.forfaits || (reparation.urgence ? ["urgence_89"] : []),
        mot_de_passe: reparation.mot_de_passe || "",
        description_panne: reparation.description_panne || "",
        observations_client: reparation.observations_client || "",
        numero_serie: reparation.numero_serie || "",
        etat_depot: reparation.etat_depot || "",
        diagnostic: reparation.diagnostic || "",
        action_realisee: reparation.action_realisee || "",
        conseils: reparation.conseils || "",
        prix: reparation.prix?.toString() || "",
        statut: reparation.statut,
        statut_interne: reparation.statut_interne
      });
    } else {
      setSelectedReparation(null);
      setFormData(emptyReparation);
    }
    setDialogOpen(true);
  };

  const handleCloseDialog = () => {
    // on revient sur la fiche client si on venait de là
    if (retourClient.current) {
      navigate(retourClient.current);
      retourClient.current = null;
    }
    setDialogOpen(false);
    setSelectedReparation(null);
    setFormData(emptyReparation);
  };

  const handleMaterielChange = (key, checked) => {
    setFormData({
      ...formData,
      materiel_fourni: { ...formData.materiel_fourni, [key]: checked }
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    if (!formData.client_id || !formData.description_panne.trim()) {
      toast.error("Veuillez sélectionner un client et décrire la panne");
      return;
    }

    setSaving(true);
    try {
      const dataToSend = {
        ...formData,
        prix: formData.prix ? parseFloat(formData.prix) : null
      };

      if (selectedReparation) {
        await updateReparation(selectedReparation.id, dataToSend);
        toast.success("Réparation modifiée avec succès");
      } else {
        await createReparation(dataToSend);
        toast.success("Réparation créée avec succès");
      }
      handleCloseDialog();
      loadData();
    } catch (error) {
      const msg = error.response?.data?.detail;
      toast.error(typeof msg === "string" ? msg : "Erreur lors de l'enregistrement");
      console.error(error);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!selectedReparation) return;
    
    try {
      await deleteReparation(selectedReparation.id);
      toast.success("Réparation supprimée");
      setDeleteDialogOpen(false);
      setSelectedReparation(null);
      loadData();
    } catch (error) {
      toast.error("Erreur lors de la suppression");
      console.error(error);
    }
  };

  const handleMarkComplete = async (reparation) => {
    try {
      await updateReparation(reparation.id, { 
        statut: "Appareil prêt", 
        statut_interne: "Terminé" 
      });
      toast.success("Réparation marquée comme terminée");
      loadData();
    } catch (error) {
      toast.error("Erreur lors de la mise à jour");
      console.error(error);
    }
  };

  const handleSendSms = async (reparation) => {
    if (!reparation.client_telephone) {
      toast.error("Ce client n'a pas de numéro de téléphone");
      return;
    }
    setSendingSms(reparation.id);
    try {
      await sendRepairSms(reparation.id);
      toast.success(`SMS envoyé à ${reparation.client_telephone}`);
      loadData();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Erreur lors de l'envoi du SMS");
    } finally {
      setSendingSms(null);
    }
  };

  const handleSendEmail = async (reparation, force = false) => {
    if (!reparation.client_email) {
      toast.error("Ce client n'a pas d'adresse email");
      return;
    }

    setSendingEmail(reparation.id);
    try {
      await sendRepairEmail(reparation.id, force);
      toast.success(`Email envoyé à ${reparation.client_email}`);
      setForceEmailDialog({ open: false, reparation: null });
      loadData();
    } catch (error) {
      if (error.response?.status === 409) {
        // Client n'a pas signé — proposer de forcer ou ouvrir la signature
        setForceEmailDialog({ open: true, reparation });
      } else {
        const message = error.response?.data?.detail || "Erreur lors de l'envoi";
        toast.error(typeof message === "string" ? message : "Erreur lors de l'envoi");
      }
    } finally {
      setSendingEmail(null);
    }
  };

  const openSignaturePage = (reparation) => {
    const url = `${window.location.origin}/signer/${reparation.id}`;
    window.open(url, "_blank", "noopener");
  };

  const openSignatureKiosque = (reparation) => {
    const url = `${window.location.origin}/signer/${reparation.id}?fullscreen=1`;
    window.open(url, "_blank", "noopener");
  };

  const copySignatureLink = async (reparation) => {
    const url = `${window.location.origin}/signer/${reparation.id}`;
    try {
      await navigator.clipboard.writeText(url);
      toast.success("Lien de signature copié");
    } catch {
      toast.error("Impossible de copier le lien");
    }
  };

  const handleCreateClient = async (e) => {
    e.preventDefault();
    if (!clientFormData.nom || !clientFormData.prenom || !clientFormData.telephone || !clientFormData.email) {
      toast.error("Veuillez remplir les champs obligatoires");
      return;
    }

    try {
      const payload = {
        ...clientFormData,
        telephone2: clientFormData.telephone2 || null,
        email: clientFormData.email || null,
      };
      const response = await createClient(payload);
      toast.success("Client créé avec succès");
      setClients([...clients, response.data]);
      setFormData({ ...formData, client_id: response.data.id });
      setClientDialogOpen(false);
      setClientFormData(emptyClient);
    } catch (error) {
      const msg = error.response?.data?.detail || "Erreur lors de la création du client";
      toast.error(typeof msg === "string" ? msg : "Erreur lors de la création du client");
      console.error(error);
    }
  };

  const copyTrackingLink = (reparation) => {
    const url = `${window.location.origin}/suivi/${reparation.tracking_id}`;
    navigator.clipboard.writeText(url);
    toast.success("Lien de suivi copié !");
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="spinner" />
      </div>
    );
  }

  return (
    <div className="space-y-6" data-testid="reparations-page">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="font-outfit text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight">
            Réparations
          </h1>
          <p className="text-slate-500 text-sm mt-1">
            {reparations.length} fiche{reparations.length > 1 ? 's' : ''}
          </p>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <Button variant="outline" onClick={async () => {
            try {
              await downloadFile(exportReparationsExcelUrl(), `reparations_${new Date().toISOString().slice(0,10)}.xlsx`);
              toast.success("Export Excel généré");
            } catch (e) {
              toast.error("Erreur lors de l'export Excel");
            }
          }}>
            <Download className="w-4 h-4 mr-2" />
            Export
          </Button>
          <Button 
            className="bg-[#84CC16] hover:bg-[#65A30D] text-white gap-2"
            onClick={() => handleOpenDialog()}
            data-testid="add-reparation-btn"
          >
            <Plus className="w-4 h-4" />
            Nouvelle fiche
          </Button>
        </div>
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="pt-6">
          <div className="flex flex-col sm:flex-row gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <Input
                type="text"
                placeholder="Rechercher par n°, client..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="pl-10"
              />
            </div>
            <Tabs value={statusFilter} onValueChange={setStatusFilter} className="w-full sm:w-auto">
              <TabsList>
                <TabsTrigger value="all">Toutes</TabsTrigger>
                <TabsTrigger value="En cours">En cours</TabsTrigger>
                <TabsTrigger value="Terminé">Terminées</TabsTrigger>
              </TabsList>
            </Tabs>
          </div>
        </CardContent>
      </Card>

      {/* Reparations List */}
      <Card>
        <CardContent className="pt-6">
          {filteredReparations.length === 0 ? (
            <div className="text-center py-8">
              <Wrench className="w-12 h-12 mx-auto text-slate-300 mb-3" />
              <p className="text-slate-500">Aucune réparation</p>
            </div>
          ) : (
            <div className="space-y-4">
              {filteredReparations.map((reparation) => {
                const isTerminee =
                  reparation.statut_interne === "Terminé" ||
                  reparation.statut_interne === "Réglé" ||
                  reparation.statut === "Appareil prêt";
                const isSav = isTerminee && !reparation.encaissement_id && reparation.prix === 0;
                const STATUT_CARD_COLORS = {
                  "Réparation enregistrée": "bg-slate-50 border-slate-200",
                  "En cours de diagnostic": "bg-sky-50 border-sky-200",
                  "En attente pièce/intervention": "bg-amber-50 border-amber-200",
                  "En cours de réparation": "bg-rose-50 border-rose-200",
                };
                const cardColorClass = isTerminee
                  ? (reparation.encaissement_id
                      ? "bg-[#ECFCCB] border-[#84CC16]/40"
                      : (isSav ? "bg-teal-50 border-teal-300" : "bg-violet-50 border-violet-300"))
                  : (STATUT_CARD_COLORS[reparation.statut] || "bg-white border-slate-200");
                return (
                <div 
                  key={reparation.id}
                  className={`border rounded-lg p-4 hover:shadow-sm transition-shadow ${cardColorClass}`}
                  data-testid={`reparation-card-${reparation.id}`}
                >
                  <div className="flex flex-col gap-4">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-2 flex-wrap">
                        <span className="font-mono text-sm font-semibold text-[#84CC16]">
                          {reparation.numero}
                        </span>
                        {reparation.urgence && (
                          <span className="text-xs bg-red-100 text-red-600 px-2 py-0.5 rounded-full flex items-center gap-1">
                            <AlertTriangle className="w-3 h-3" />
                            URGENT
                          </span>
                        )}
                        <span className={`text-xs px-2 py-0.5 rounded-full ${
                          reparation.statut === "Appareil prêt" 
                            ? "bg-green-100 text-green-700" 
                            : "bg-blue-100 text-blue-700"
                        }`}>
                          {reparation.statut}
                        </span>
                      </div>
                      
                      <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
                        <div>
                          <p className="text-slate-500 text-xs">Client</p>
                          <p className="font-medium text-slate-900">
                            {reparation.client_prenom} {reparation.client_nom}
                          </p>
                          <p className="text-xs text-slate-500">{reparation.client_telephone}</p>
                        </div>
                        <div>
                          <p className="text-slate-500 text-xs">Date</p>
                          <p className="text-slate-700">
                            {formatDateTimeFR(reparation.date_creation)}
                          </p>
                        </div>
                        <div>
                          <p className="text-slate-500 text-xs">Panne</p>
                          <p className="text-slate-700 truncate">{reparation.description_panne}</p>
                        </div>
                        <div>
                          <p className="text-slate-500 text-xs">Prix</p>
                          <p className="font-mono font-semibold text-slate-900">
                            {reparation.prix ? `${reparation.prix.toFixed(2)} €` : '-'}
                          </p>
                        </div>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2 items-center">
                      {/* Signature status badge */}
                      {reparation.signature_b64 ? (
                        <span className="inline-flex items-center gap-1 bg-green-50 text-green-700 px-2 py-1 rounded-full text-xs font-medium border border-green-200" title={`Signé le ${formatDateFR(reparation.date_signature)}`}>
                          <CheckCircle className="w-3 h-3" />
                          Signée
                        </span>
                      ) : reparation.envoye_sans_signature ? (
                        <span className="inline-flex items-center gap-1 bg-orange-50 text-orange-700 px-2 py-1 rounded-full text-xs font-medium border border-orange-200">
                          <AlertTriangle className="w-3 h-3" />
                          Sans signature
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 bg-slate-50 text-slate-600 px-2 py-1 rounded-full text-xs font-medium border border-slate-200">
                          Non signée
                        </span>
                      )}

                      {/* Paiement status badge */}
                      {reparation.encaissement_id ? (
                        <span className="inline-flex items-center gap-1 bg-[#84CC16]/10 text-[#65A30D] px-2 py-1 rounded-full text-xs font-medium border border-[#84CC16]/30" title={`Encaissé le ${formatDateFR(reparation.date_paiement)}`}>
                          <Euro className="w-3 h-3" />
                          Réglé
                        </span>
                      ) : null}

                      {isSav && (
                        <span className="inline-flex items-center gap-1 bg-teal-50 text-teal-700 px-2 py-1 rounded-full text-xs font-medium border border-teal-300" title="Prix à 0 € : aucun encaissement nécessaire">
                          Sans paiement (SAV)
                        </span>
                      )}

                      {reparation.statut_interne !== "Terminé" && reparation.statut_interne !== "Réglé" && (
                        <Button
                          variant="outline"
                          size="default"
                          className="text-green-600 border-green-200 hover:bg-green-50 text-base"
                          onClick={() => handleMarkComplete(reparation)}
                        >
                          <CheckCircle className="w-5 h-5 mr-1.5" />
                          Terminer
                        </Button>
                      )}

                      {isIpadDevice && (
                        <Button
                          variant="outline"
                          size="default"
                          className="text-[#84CC16] border-[#84CC16]/30 hover:bg-[#84CC16]/10 text-base"
                          onClick={() => openSignatureKiosque(reparation)}
                          title="Ouvrir la fiche en mode signature plein écran"
                          data-testid={`signature-client-btn-${reparation.id}`}
                        >
                          <PenLine className="w-5 h-5 mr-1.5" />
                          Signature client
                        </Button>
                      )}

                      <Button
                        variant="ghost"
                        size="default"
                        onClick={() => copySignatureLink(reparation)}
                        title="Copier le lien de signature"
                      >
                        <LinkIcon className="w-5 h-5" />
                      </Button>

                      <Button
                        variant="outline"
                        size="default"
                        className="text-base"
                        onClick={() => window.open(getClientPdfUrl(reparation.id), '_blank')}
                      >
                        <FileText className="w-5 h-5 mr-1.5" />
                        Client
                      </Button>

                      {/* Étiquette imprimable (Dymo / Brother QL) */}
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button
                            variant="outline"
                            size="default"
                            className="text-base"
                            data-testid={`etiquette-btn-${reparation.id}`}
                            title="Imprimer une étiquette 62×29 mm"
                          >
                            <Tag className="w-5 h-5 mr-1.5" />
                            Étiquette
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent className="bg-white">
                          <DropdownMenuItem
                            onClick={() => window.open(getEtiquettePdfUrl(reparation.id, 1), '_blank')}
                            data-testid={`etiquette-1-${reparation.id}`}
                          >
                            <Tag className="w-4 h-4 mr-2" />
                            1 étiquette
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            onClick={() => window.open(getEtiquettePdfUrl(reparation.id, 2), '_blank')}
                            data-testid={`etiquette-2-${reparation.id}`}
                          >
                            <Tag className="w-4 h-4 mr-2" />
                            2 étiquettes (PC + chargeur)
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>

                      <Button
                        variant="outline"
                        size="default"
                        className="text-[#84CC16] border-[#84CC16] hover:bg-[#84CC16]/10 text-base"
                        onClick={() => window.open(getCompteRenduPdfUrl(reparation.id), '_blank')}
                        title="Fiche compte rendu à remettre au client"
                        data-testid={`compte-rendu-btn-${reparation.id}`}
                      >
                        <FileText className="w-5 h-5 mr-1.5" />
                        Compte rendu
                      </Button>

                      {/* Encaisser / Déjà réglé */}
                      {!reparation.encaissement_id && reparation.prix !== 0 ? (
                        <Button
                          variant="outline"
                          size="default"
                          className="text-[#65A30D] border-[#84CC16] bg-[#84CC16]/5 hover:bg-[#84CC16]/15 text-base"
                          onClick={() => { setRepToEncaisser(reparation); setEncaisserDialogOpen(true); }}
                          disabled={!reparation.prix || reparation.prix <= 0}
                          title={!reparation.prix ? "Saisir un prix sur la fiche avant d'encaisser" : "Encaisser la réparation"}
                          data-testid={`encaisser-btn-${reparation.id}`}
                        >
                          <Euro className="w-5 h-5 mr-1.5" />
                          Encaisser
                        </Button>
                      ) : null}

                      <div className="flex flex-col items-start gap-0.5">
                        <Button
                          variant="outline"
                          size="default"
                          className="text-blue-600 border-blue-200 hover:bg-blue-50 text-base"
                          onClick={() => handleSendEmail(reparation)}
                          disabled={sendingEmail === reparation.id || !reparation.client_email}
                        >
                          <Send className="w-5 h-5 mr-1.5" />
                          Email
                          {reparation.email_log && reparation.email_log.length > 0 && (
                            <span className="ml-1 bg-blue-600 text-white text-xs rounded-full px-1.5 py-0.5 leading-none">
                              {reparation.email_log.length}
                            </span>
                          )}
                        </Button>
                        {reparation.email_log && reparation.email_log.length > 0 && (
                          <div className="text-xs text-slate-500 pl-1">
                            {reparation.email_log.map((s, i) => (
                              <div key={i} className="whitespace-nowrap">
                                ✓ {s.label} — {s.date} {s.heure}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>

                      <div className="flex flex-col items-start gap-0.5">
                        <Button
                          variant="outline"
                          size="default"
                          className="text-green-600 border-green-200 hover:bg-green-50 text-base"
                          onClick={() => handleSendSms(reparation)}
                          disabled={sendingSms === reparation.id || !reparation.client_telephone}
                        >
                          <Send className="w-5 h-5 mr-1.5" />
                          SMS
                          {reparation.sms_log && reparation.sms_log.length > 0 && (
                            <span className="ml-1 bg-green-600 text-white text-xs rounded-full px-1.5 py-0.5 leading-none">
                              {reparation.sms_log.length}
                            </span>
                          )}
                        </Button>
                        <Button
                          variant="outline"
                          size="default"
                          className="text-green-600 border-green-200 hover:bg-green-50 text-base"
                          onClick={() => setSmsPerso(reparation)}
                          disabled={!reparation.client_telephone}
                        >
                          <PenLine className="w-5 h-5 mr-1.5" />
                          SMS perso
                        </Button>
                        {reparation.sms_log && reparation.sms_log.length > 0 && (
                          <div className="text-xs text-slate-500 pl-1">
                            {reparation.sms_log.map((s, i) => (
                              <div key={i} className="whitespace-nowrap" title={s.message || ""}>
                                ✓ {s.label} — {s.date} {s.heure}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>

                      {/* Actions secondaires (peu utilisées) regroupées dans un menu */}
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button variant="ghost" size="default" title="Plus d'actions">
                            <MoreVertical className="w-5 h-5" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent className="bg-white">
                          <DropdownMenuItem onClick={() => window.open(getInternalPdfUrl(reparation.id), '_blank')}>
                            <FileText className="w-4 h-4 mr-2" />
                            Fiche interne
                          </DropdownMenuItem>
                          <DropdownMenuItem onClick={() => copyTrackingLink(reparation)}>
                            <QrCode className="w-4 h-4 mr-2" />
                            Copier lien de suivi (QR)
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            className="text-red-500 focus:text-red-700 focus:bg-red-50"
                            onClick={() => { setSelectedReparation(reparation); setDeleteDialogOpen(true); }}
                          >
                            <Trash2 className="w-4 h-4 mr-2" />
                            Supprimer
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>

                      <Button variant="ghost" size="default" onClick={() => handleOpenDialog(reparation)}>
                        <Edit className="w-5 h-5" />
                      </Button>
                    </div>
                  </div>
                </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Reparation Form Dialog */}
      <Dialog open={dialogOpen} onOpenChange={(o) => (o ? setDialogOpen(true) : handleCloseDialog())}>
        <DialogContent className="sm:max-w-3xl max-h-[90vh] overflow-y-auto bg-white">
          <DialogHeader>
            <DialogTitle className="font-outfit">
              {selectedReparation ? `Modifier ${selectedReparation.numero}` : "Nouvelle fiche de réparation"}
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={handleSubmit}>
            <div className="grid gap-6 py-4">
              {/* Bloc Client */}
              <div className="border border-slate-200 rounded-lg p-4 bg-slate-50">
                <h3 className="font-semibold text-slate-900 mb-3 flex items-center gap-2">
                  <span className="w-6 h-6 bg-[#84CC16] text-white rounded-full flex items-center justify-center text-xs">1</span>
                  Identité / Dépôt
                </h3>
                <div className="flex gap-2">
                  <div className="flex-1">
                    <Label>Client *</Label>
                    <ClientCombobox
                      clients={clients}
                      value={formData.client_id}
                      onChange={(id) => setFormData({ ...formData, client_id: id })}
                      onCreateNew={() => setClientDialogOpen(true)}
                    />
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setClientDialogOpen(true)}
                    className="mt-6"
                    data-testid="open-new-client-dialog"
                  >
                    <UserPlus className="w-4 h-4" />
                  </Button>
                </div>
              </div>

              {/* Bloc Matériel fourni */}
              <div className="border border-slate-200 rounded-lg p-4 bg-slate-50">
                <h3 className="font-semibold text-slate-900 mb-3 flex items-center gap-2">
                  <span className="w-6 h-6 bg-[#84CC16] text-white rounded-full flex items-center justify-center text-xs">2</span>
                  Matériel fourni
                </h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  {Object.entries(MATERIEL_OPTIONS).map(([key, label]) => (
                    <div key={key} className="flex items-center space-x-2">
                      <Checkbox
                        id={key}
                        checked={formData.materiel_fourni[key] || false}
                        onCheckedChange={(checked) => handleMaterielChange(key, checked)}
                      />
                      <Label htmlFor={key} className="text-sm cursor-pointer">{label}</Label>
                    </div>
                  ))}
                </div>
                <div className="mt-3">
                  <Label htmlFor="autre_materiel">Autre (précisez)</Label>
                  <Input
                    id="autre_materiel"
                    value={formData.autre_materiel}
                    onChange={(e) => setFormData({...formData, autre_materiel: e.target.value})}
                    placeholder="Autre matériel..."
                  />
                </div>
              </div>

              {/* Bloc Forfaits & Options */}
              <div className="border border-slate-200 rounded-lg p-4 bg-slate-50">
                <h3 className="font-semibold text-slate-900 mb-3 flex items-center gap-2">
                  <span className="w-6 h-6 bg-[#84CC16] text-white rounded-full flex items-center justify-center text-xs">3</span>
                  Forfaits & options
                </h3>
                <p className="text-xs text-slate-500 mb-3">
                  Sélectionnez les forfaits et options appliqués sur cette réparation. Le prix total reste à saisir manuellement plus bas.
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {forfaitsDispo.map((f) => {
                    const checked = formData.forfaits?.includes(f.key) || false;
                    return (
                      <div key={f.key} className="flex items-start gap-2 bg-white border border-slate-200 rounded p-2">
                        <Checkbox
                          id={`forfait-${f.key}`}
                          checked={checked}
                          onCheckedChange={(v) => {
                            const current = formData.forfaits || [];
                            const next = v
                              ? [...current, f.key]
                              : current.filter((k) => k !== f.key);
                            setFormData({ ...formData, forfaits: next });
                          }}
                          data-testid={`forfait-checkbox-${f.key}`}
                        />
                        <Label htmlFor={`forfait-${f.key}`} className="cursor-pointer flex-1 text-sm">
                          <div className="font-medium text-slate-900">{f.label}</div>
                          <div className="text-xs text-[#84CC16] font-semibold">
                            {f.prix.toFixed(2)} €
                          </div>
                        </Label>
                      </div>
                    );
                  })}
                </div>
                <div className="mt-3 text-sm text-slate-700 border-t border-slate-200 pt-2 flex justify-between items-center">
                  <span>Total forfaits sélectionnés :</span>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-[#84CC16]" data-testid="forfaits-total">
                      {(formData.forfaits || [])
                        .reduce((s, k) => s + (forfaitsDispo.find((f) => f.key === k)?.prix || 0), 0)
                        .toFixed(2)} €
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        const total = (formData.forfaits || [])
                          .reduce((s, k) => s + (forfaitsDispo.find((f) => f.key === k)?.prix || 0), 0);
                        setFormData({ ...formData, prix: total ? total.toFixed(2) : "" });
                      }}
                      disabled={!(formData.forfaits || []).length}
                      data-testid="use-forfait-total-btn"
                    >
                      Utiliser comme prix
                    </Button>
                  </div>
                </div>
              </div>

              {/* Bloc Technique */}
              <div className="border border-slate-200 rounded-lg p-4 bg-slate-50">
                <h3 className="font-semibold text-slate-900 mb-3 flex items-center gap-2">
                  <span className="w-6 h-6 bg-[#84CC16] text-white rounded-full flex items-center justify-center text-xs">4</span>
                  Informations techniques
                </h3>
                <div className="space-y-4">
                  <div>
                    <Label htmlFor="mot_de_passe">Mot de passe</Label>
                    <Input
                      id="mot_de_passe"
                      value={formData.mot_de_passe}
                      onChange={(e) => setFormData({...formData, mot_de_passe: e.target.value})}
                      placeholder="Mot de passe de session"
                    />
                    <p className="text-xs text-slate-500 mt-1">Visible uniquement sur la fiche interne</p>
                  </div>
                  <div>
                    <Label htmlFor="description_panne">Description de la panne *</Label>
                    <Textarea
                      id="description_panne"
                      value={formData.description_panne}
                      onChange={(e) => setFormData({...formData, description_panne: e.target.value})}
                      placeholder="Décrivez le problème signalé"
                      rows={3}
                      required
                    />
                  </div>
                  <div>
                    <Label htmlFor="observations_client">Observations du client</Label>
                    <Textarea
                      id="observations_client"
                      value={formData.observations_client}
                      onChange={(e) => setFormData({...formData, observations_client: e.target.value})}
                      placeholder="Notes ou demandes particulières du client"
                      rows={2}
                    />
                  </div>
                </div>
              </div>

              {/* Bloc État à la prise en charge (protection juridique) */}
              <div className="border-2 border-amber-200 rounded-lg p-4 bg-amber-50">
                <h3 className="font-semibold text-slate-900 mb-1 flex items-center gap-2">
                  <span className="w-6 h-6 bg-amber-500 text-white rounded-full flex items-center justify-center text-xs">5</span>
                  État du matériel à la prise en charge
                </h3>
                <p className="text-xs text-amber-800 mb-3">
                  À remplir devant le client : notez le n° de série et tout défaut visible (rayures, fissures, chocs, traces d'usure, accessoires manquants…). Ce constat sera imprimé sur la fiche signée par le client.
                </p>
                <div className="space-y-4">
                  <div>
                    <Label htmlFor="numero_serie">Modèle de l'appareil</Label>
                    <Input
                      id="numero_serie"
                      data-testid="repair-numero-serie-input"
                      value={formData.numero_serie}
                      onChange={(e) => setFormData({...formData, numero_serie: e.target.value})}
                      placeholder="Ex : Dell Inspiron 15, iPhone 14, HP LaserJet..."
                    />
                  </div>
                  <div>
                    <Label htmlFor="etat_depot">Observations / état constaté</Label>
                    <Textarea
                      id="etat_depot"
                      data-testid="repair-etat-depot-input"
                      value={formData.etat_depot}
                      onChange={(e) => setFormData({...formData, etat_depot: e.target.value})}
                      placeholder="Ex : rayure de 2 cm sur l'écran en haut à droite, coque légèrement enfoncée côté gauche, pas de chargeur fourni…"
                      rows={4}
                    />
                  </div>
                </div>
              </div>

              {/* Bloc Diagnostic & Action */}
              <div className="border border-slate-200 rounded-lg p-4 bg-slate-50">
                <h3 className="font-semibold text-slate-900 mb-3 flex items-center gap-2">
                  <span className="w-6 h-6 bg-[#84CC16] text-white rounded-full flex items-center justify-center text-xs">6</span>
                  Diagnostic & Intervention
                </h3>
                <div className="space-y-4">
                  <div>
                    <Label htmlFor="diagnostic">Diagnostic</Label>
                    <Textarea
                      id="diagnostic"
                      value={formData.diagnostic}
                      onChange={(e) => setFormData({...formData, diagnostic: e.target.value})}
                      placeholder="Votre diagnostic technique"
                      rows={2}
                    />
                  </div>
                  <div>
                    <Label htmlFor="action_realisee">Action réalisée</Label>
                    <Textarea
                      id="action_realisee"
                      value={formData.action_realisee}
                      onChange={(e) => setFormData({...formData, action_realisee: e.target.value})}
                      placeholder="Actions effectuées"
                      rows={2}
                    />
                  </div>
                  <div>
                    <Label htmlFor="conseils">Conseils au client (affichés sur la fiche compte-rendu)</Label>
                    <Textarea
                      id="conseils"
                      data-testid="repair-conseils-input"
                      value={formData.conseils}
                      onChange={(e) => setFormData({...formData, conseils: e.target.value})}
                      placeholder="Ex : pensez à sauvegarder vos données régulièrement, évitez d'exposer l'appareil à la chaleur, nettoyez la grille de ventilation tous les 3 mois…"
                      rows={3}
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-4">
                    <div>
                      <Label htmlFor="prix">Prix (€)</Label>
                      <Input
                        id="prix"
                        type="number"
                        step="0.01"
                        min="0"
                        value={formData.prix}
                        onChange={(e) => setFormData({...formData, prix: e.target.value})}
                        placeholder="0.00"
                      />
                    </div>
                    <div>
                      <Label>Statut client</Label>
                      <Select
                        value={formData.statut}
                        onValueChange={(value) => setFormData({...formData, statut: value})}
                      >
                        <SelectTrigger>
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {STATUTS_CLIENT.map((s) => (
                            <SelectItem key={s} value={s}>{s}</SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={handleCloseDialog}>
                Annuler
              </Button>
              <Button
                type="submit"
                className="bg-[#84CC16] hover:bg-[#65A30D] text-white"
                disabled={saving}
              >
                {saving ? "Enregistrement..." : "Enregistrer"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* New Client Dialog */}
      <Dialog open={clientDialogOpen} onOpenChange={setClientDialogOpen}>
        <DialogContent className="sm:max-w-md bg-white">
          <DialogHeader>
            <DialogTitle className="font-outfit">Nouveau client rapide</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleCreateClient}>
            <div className="grid gap-4 py-4">
              <div>
                <Label htmlFor="new-societe">Société (optionnel)</Label>
                <Input
                  id="new-societe"
                  value={clientFormData.societe || ""}
                  onChange={(e) => setClientFormData({...clientFormData, societe: e.target.value})}
                  placeholder="Nom de la société"
                />
              </div>
            <div className="grid grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="new-nom">Nom *</Label>
                  <Input
                    id="new-nom"
                    value={clientFormData.nom}
                    onChange={(e) => setClientFormData({...clientFormData, nom: e.target.value})}
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="new-prenom">Prénom *</Label>
                  <Input
                    id="new-prenom"
                    value={clientFormData.prenom}
                    onChange={(e) => setClientFormData({...clientFormData, prenom: e.target.value})}
                    required
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="new-telephone">Téléphone *</Label>
                  <Input
                    id="new-telephone"
                    value={clientFormData.telephone}
                    onChange={(e) => setClientFormData({...clientFormData, telephone: e.target.value})}
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="new-telephone2">Téléphone 2</Label>
                  <Input
                    id="new-telephone2"
                    value={clientFormData.telephone2}
                    onChange={(e) => setClientFormData({...clientFormData, telephone2: e.target.value})}
                    placeholder="Optionnel"
                  />
                </div>
              </div>
              <div>
                <Label htmlFor="new-email">Email *</Label>
                <Input
                  id="new-email"
                  type="email"
                  value={clientFormData.email}
                  onChange={(e) => setClientFormData({...clientFormData, email: e.target.value})}
                  required
                />
              </div>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setClientDialogOpen(false)}>
                Annuler
              </Button>
              <Button type="submit" className="bg-[#84CC16] hover:bg-[#65A30D] text-white">
                Créer et sélectionner
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Delete Dialog */}
      <AlertDialog open={deleteDialogOpen} onOpenChange={setDeleteDialogOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Supprimer la réparation ?</AlertDialogTitle>
            <AlertDialogDescription>
              Cette action est irréversible. La fiche "{selectedReparation?.numero}" sera supprimée.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction onClick={handleDelete} className="bg-red-500 hover:bg-red-600">
              Supprimer
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Force send email dialog (no signature) */}
      <AlertDialog
        open={forceEmailDialog.open}
        onOpenChange={(o) => !o && setForceEmailDialog({ open: false, reparation: null })}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Le client n'a pas signé</AlertDialogTitle>
            <AlertDialogDescription>
              Impossible d'envoyer : le client n'a pas signé. Vous pouvez :
              <br /><br />
              <strong>• Faire signer le client</strong> (recommandé) : ouvrez la page de signature sur tablette.
              <br />
              <strong>• Envoyer sans signature (cas exceptionnel)</strong> : le PDF mentionnera « Document envoyé sans signature du client ».
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter className="flex-col sm:flex-row gap-2">
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <Button
              variant="outline"
              onClick={() => {
                openSignaturePage(forceEmailDialog.reparation);
                setForceEmailDialog({ open: false, reparation: null });
              }}
            >
              Ouvrir la signature
            </Button>
            <AlertDialogAction
              onClick={() => handleSendEmail(forceEmailDialog.reparation, true)}
              className="bg-orange-500 hover:bg-orange-600"
              data-testid="force-send-email-btn"
            >
              Envoyer sans signature
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <SmsPersoDialog reparation={smsPerso} onClose={() => setSmsPerso(null)} onSuccess={loadData} />

      {/* Dialog d'encaissement */}
      <EncaisserDialog
        open={encaisserDialogOpen}
        onOpenChange={setEncaisserDialogOpen}
        reparation={repToEncaisser}
        onSuccess={loadData}
      />
    </div>
  );
}
