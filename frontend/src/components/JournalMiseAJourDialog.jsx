import { useState } from "react";
import { FileSpreadsheet, Lock, RefreshCw, AlertTriangle, XCircle } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "./ui/dialog";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { toast } from "sonner";
import api from "../lib/api";

const XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

// Mois précédent au format AAAA-MM (valeur par défaut du sélecteur de mois)
function moisPrecedent() {
  const d = new Date();
  d.setDate(1);
  d.setMonth(d.getMonth() - 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

// Extrait un message lisible d'une erreur (y compris quand la réponse est un fichier "blob")
async function messageErreur(error) {
  let data = error?.response?.data;
  try {
    if (data instanceof Blob) data = JSON.parse(await data.text());
  } catch (e) {
    data = null;
  }
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (error?.response?.status === 401) return "Session expirée : reconnectez-vous.";
  return "Une erreur est survenue. Réessayez.";
}

/**
 * Fenêtre « Mettre à jour mon journal ».
 * Étape 1 : choix du fichier de référence (dernier journal envoyé au comptable) + premier mois à recalculer.
 * Étape 2 : « Vérifier » → liste des mois repris tels quels / recalculés + avertissements.
 * Étape 3 : « Mettre à jour et télécharger » → fichier fusionné.
 */
export default function JournalMiseAJourDialog({ open, onOpenChange }) {
  const [fichier, setFichier] = useState(null);
  const [premierMois, setPremierMois] = useState(moisPrecedent());
  const [analyse, setAnalyse] = useState(null);
  const [verification, setVerification] = useState(false);
  const [fusion, setFusion] = useState(false);
  const [confirme, setConfirme] = useState(false);

  const reinitialiserAnalyse = () => {
    setAnalyse(null);
    setConfirme(false);
  };

  const handleOpenChange = (value) => {
    if (!value) {
      setFichier(null);
      setPremierMois(moisPrecedent());
      reinitialiserAnalyse();
    }
    onOpenChange(value);
  };

  const construireFormulaire = (avecConfirmation) => {
    const fd = new FormData();
    fd.append("fichier", fichier);
    fd.append("premier_mois", premierMois);
    if (avecConfirmation) fd.append("confirmer_ecrasement", confirme ? "true" : "false");
    return fd;
  };

  const handleVerifier = async () => {
    setVerification(true);
    reinitialiserAnalyse();
    try {
      const response = await api.post("/journal/analyser", construireFormulaire(false), {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setAnalyse(response.data);
    } catch (error) {
      toast.error(await messageErreur(error));
    } finally {
      setVerification(false);
    }
  };

  const handleMettreAJour = async () => {
    setFusion(true);
    try {
      const response = await api.post("/journal/mettre-a-jour", construireFormulaire(true), {
        headers: { "Content-Type": "multipart/form-data" },
        responseType: "blob",
      });
      const blob = new Blob([response.data], { type: XLSX_MIME });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `journal_caisse_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
      toast.success("Journal mis à jour : vérifiez-le avant de l'envoyer au comptable");
      handleOpenChange(false);
    } catch (error) {
      toast.error(await messageErreur(error));
    } finally {
      setFusion(false);
    }
  };

  const peutLancer =
    analyse && analyse.ok && (!analyse.overwrites || confirme) && !fusion && !verification;

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent
        className="sm:max-w-2xl bg-white max-h-[90vh] overflow-y-auto"
        data-testid="journal-maj-dialog"
      >
        <DialogHeader>
          <DialogTitle className="font-outfit flex items-center gap-2">
            <FileSpreadsheet className="w-5 h-5 text-green-600" />
            Mettre à jour mon journal
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-5">
          <p className="text-sm text-slate-600">
            Choisissez le dernier journal envoyé au comptable. Les mois plus anciens que le mois
            choisi sont repris tels quels (vos corrections sont conservées) ; les autres sont
            recalculés par l'application.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="journal-fichier">Fichier de référence (.xlsx)</Label>
              <Input
                id="journal-fichier"
                type="file"
                accept=".xlsx"
                data-testid="journal-fichier"
                onChange={(e) => {
                  setFichier(e.target.files && e.target.files[0] ? e.target.files[0] : null);
                  reinitialiserAnalyse();
                }}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="journal-mois">Premier mois à recalculer</Label>
              <Input
                id="journal-mois"
                type="month"
                value={premierMois}
                data-testid="journal-mois"
                onChange={(e) => {
                  setPremierMois(e.target.value);
                  reinitialiserAnalyse();
                }}
              />
              <p className="text-xs text-slate-500">Par défaut : le mois précédent.</p>
            </div>
          </div>

          <Button
            variant="outline"
            onClick={handleVerifier}
            disabled={!fichier || !premierMois || verification || fusion}
            data-testid="journal-verifier"
          >
            <RefreshCw className={`w-4 h-4 mr-2 ${verification ? "animate-spin" : ""}`} />
            {verification ? "Vérification…" : "Vérifier"}
          </Button>

          {analyse && !analyse.ok && (
            <div
              className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800 space-y-1"
              data-testid="journal-erreurs"
            >
              <div className="flex items-center gap-2 font-semibold">
                <XCircle className="w-4 h-4" /> Mise à jour impossible
              </div>
              {analyse.errors.map((message, i) => (
                <p key={i}>{message}</p>
              ))}
            </div>
          )}

          {analyse && analyse.ok && (
            <div className="space-y-4" data-testid="journal-resume">
              <div className="rounded-lg border border-slate-200 p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-800 mb-2">
                  <Lock className="w-4 h-4 text-slate-500" />
                  Repris tels quels (non modifiés)
                </div>
                <div className="flex flex-wrap gap-2">
                  {analyse.kept.map((m) => (
                    <span
                      key={m.key}
                      className="px-2.5 py-1 rounded-md bg-slate-100 text-slate-700 text-sm"
                    >
                      {m.title}
                    </span>
                  ))}
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-800 mb-2">
                  <RefreshCw className="w-4 h-4 text-green-600" />
                  Recalculés par l'application
                </div>
                <ul className="space-y-2">
                  {analyse.recalculated.map((m) => (
                    <li key={m.key} className="text-sm flex flex-wrap items-baseline gap-x-2">
                      <span className="font-medium text-slate-800">{m.title}</span>
                      {m.statut === "nouveau" && (
                        <span className="text-slate-500">nouveau mois</span>
                      )}
                      {m.statut === "identique" && (
                        <span className="text-slate-500">aucune correction de votre part détectée</span>
                      )}
                      {m.statut === "corrige" && (
                        <span className="text-amber-700 font-medium">
                          corrigé à la main : {m.modifications}{" "}
                          {m.modifications > 1 ? "saisies ou corrections seront remplacées" : "saisie ou correction sera remplacée"}
                          {m.colonnes && m.colonnes.length > 0 ? ` (colonnes ${m.colonnes.join(", ")})` : ""}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </div>

              {analyse.overwrites && (
                <div
                  className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 space-y-3"
                  data-testid="journal-avertissement"
                >
                  <div className="flex items-center gap-2 font-semibold">
                    <AlertTriangle className="w-4 h-4" />
                    Attention : des corrections faites à la main vont être écrasées
                  </div>
                  <p>
                    Les mois signalés ci-dessus sont refaits à partir de la base de l'application.
                    Ce que vous y avez saisi ou corrigé dans le fichier sera perdu. Pour les
                    conserver, choisissez un mois de départ plus récent.
                  </p>
                  <label className="flex items-start gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={confirme}
                      onChange={(e) => setConfirme(e.target.checked)}
                      data-testid="journal-confirmer"
                    />
                    <span>Je comprends, ces corrections seront remplacées.</span>
                  </label>
                </div>
              )}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => handleOpenChange(false)}>
            Fermer
          </Button>
          <Button
            type="button"
            className="bg-green-600 hover:bg-green-700 text-white"
            onClick={handleMettreAJour}
            disabled={!peutLancer}
            data-testid="journal-lancer"
          >
            {fusion ? "Mise à jour…" : "Mettre à jour et télécharger"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
