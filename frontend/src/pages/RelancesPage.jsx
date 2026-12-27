import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Send, CheckCircle } from "lucide-react";
import { Card, CardContent } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import SmsPersoDialog from "../components/SmsPersoDialog";
import { getReparations, updateReparation } from "../lib/api";
import { toast } from "sonner";

// date "jj/mm/aaaa" d'un envoi enregistré
const dateJournal = (d) => {
  const [j, m, a] = (d || "").split("/");
  return a ? new Date(+a, +m - 1, +j) : null;
};

// depuis quand l'appareil est prêt : SMS ou mail "Appareil prêt", sinon dernière modification
const datePret = (r) => {
  const envoi = [...(r.sms_log || []), ...(r.email_log || [])]
    .filter((e) => e.label === "Appareil prêt").map((e) => dateJournal(e.date)).filter(Boolean)
    .sort((a, b) => b - a)[0];
  return envoi || new Date(r.date_modification || r.date_creation);
};

export default function RelancesPage() {
  const navigate = useNavigate();
  const [liste, setListe] = useState([]);
  const [chargement, setChargement] = useState(true);
  const [delai, setDelai] = useState(15);
  const [sms, setSms] = useState(null);

  const charger = async () => {
    try {
      const { data } = await getReparations();
      setListe(data.filter((r) => r.statut === "Appareil prêt" && !r.encaissement_id
        && !["Terminé", "Réglé"].includes(r.statut_interne)));
    } catch {
      toast.error("Erreur lors du chargement");
    } finally {
      setChargement(false);
    }
  };
  useEffect(() => { charger(); }, []);

  const recupere = async (r) => {
    if (!window.confirm(`Fiche ${r.numero} : marquer comme déjà récupérée (statut interne « Terminé ») ?`)) return;
    try {
      await updateReparation(r.id, { statut_interne: "Terminé" });
      charger();
    } catch {
      toast.error("Erreur lors de la mise à jour");
    }
  };

  const lignes = liste
    .map((r) => {
      const depuis = datePret(r);
      return { ...r, depuis, jours: Math.floor((Date.now() - depuis) / 86400000) };
    })
    .filter((r) => r.jours >= delai)
    .sort((a, b) => b.jours - a.jours);

  const message = (r) =>
    `Bonjour ${r.client_prenom || ""}, votre appareil (fiche ${r.numero}) est disponible depuis le ${r.depuis.toLocaleDateString("fr-FR")}. Merci de venir le récupérer chez D-Clic Informatique.`;

  return (
    <div className="space-y-4">
      <h1 className="font-outfit text-2xl font-bold text-slate-900">Appareils à récupérer ({lignes.length})</h1>
      <div className="flex items-center gap-2 text-slate-600">
        Prêts depuis au moins
        <Input type="number" min="0" className="w-20" value={delai} onChange={(e) => setDelai(Number(e.target.value))} />
        jours
      </div>
      {chargement ? <p className="text-slate-500">Chargement...</p> : lignes.length === 0 ? (
        <p className="text-slate-500">Aucun appareil à relancer.</p>
      ) : lignes.map((r) => {
        const dernier = (r.sms_log || []).slice(-1)[0];
        return (
          <Card key={r.id}>
            <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <button type="button" className="text-left" onClick={() => navigate(`/reparations?open=${r.id}&retour=/relances`)}>
                <span className="font-mono text-[#84CC16]">{r.numero}</span>{" "}
                <span className="font-semibold">{r.client_prenom} {r.client_nom}</span>
                <p className="text-sm text-slate-600">{r.client_telephone || "Pas de téléphone"} · prêt depuis {r.jours} jours{r.prix ? ` · ${r.prix.toFixed(2)} €` : ""}</p>
                <p className="text-xs text-slate-400">{dernier ? `Dernier SMS : ${dernier.date}` : "Aucun SMS envoyé"}</p>
              </button>
              <div className="flex gap-2">
                <Button variant="outline" className="text-green-600" disabled={!r.client_telephone} onClick={() => setSms(r)}>
                  <Send className="w-4 h-4 mr-1.5" />Relancer
                </Button>
                <Button variant="ghost" onClick={() => recupere(r)}>
                  <CheckCircle className="w-4 h-4 mr-1.5" />Déjà récupéré
                </Button>
              </div>
            </CardContent>
          </Card>
        );
      })}
      <SmsPersoDialog reparation={sms} texteInitial={sms ? message(sms) : ""} onClose={() => setSms(null)} onSuccess={charger} />
    </div>
  );
}
