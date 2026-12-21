import { useState, useEffect, useMemo, useCallback } from "react";
import { RefreshCw, Check, AlertTriangle } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { toast } from "sonner";
import api from "../lib/api";
import { formatDateFR, formatDateTimeFR } from "../lib/date";

const MOIS = [
  "janvier", "février", "mars", "avril", "mai", "juin",
  "juillet", "août", "septembre", "octobre", "novembre", "décembre",
];

const euros = (v) =>
  Number(v || 0).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €";

const libelleMois = (cle) => {
  const [a, m] = cle.split("-");
  return `${MOIS[Number(m) - 1]} ${a}`;
};

export default function PrelevementsPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [mois, setMois] = useState("tous");
  const [seulementManquants, setSeulementManquants] = useState(false);
  const [saisies, setSaisies] = useState({});
  const [enregistres, setEnregistres] = useState({});

  const charger = useCallback(async () => {
    try {
      const r = await api.get("/gocardless/versements");
      setData(r.data);
    } catch (e) {
      toast.error("Impossible de charger les prélèvements");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    charger();
  }, [charger]);

  const actualiser = async () => {
    setSyncing(true);
    try {
      const r = await api.post("/gocardless/synchroniser");
      const n = r.data.nouveaux || 0;
      if (n > 0) {
        toast.success(`${n} nouveau${n > 1 ? "x" : ""} versement${n > 1 ? "s" : ""} récupéré${n > 1 ? "s" : ""}`);
      } else {
        toast.success("Rien de nouveau chez GoCardless");
      }
      if (r.data.ecarts && r.data.ecarts.length > 0) {
        toast.warning("Un écart de montant a été détecté sur un versement : à vérifier");
      }
      if (r.data.factures_henrri && r.data.factures_henrri.trouvees > 0) {
        toast.success(`${r.data.factures_henrri.trouvees} n° de facture Henrri retrouvé(s) : à vérifier`);
      }
      await charger();
    } catch (e) {
      toast.error((e.response && e.response.data && e.response.data.detail) || "L'actualisation a échoué");
    } finally {
      setSyncing(false);
    }
  };

  // Une ligne = ce qui sera une ligne du journal de caisse (un libellé d'un versement)
  const lignes = useMemo(() => {
    const sortie = [];
    ((data && data.versements) || []).forEach((v) => {
      v.groupes.forEach((g) => {
        sortie.push({ ...g, cle: `${v.id}|${g.libelle}`, payout_id: v.id, arrivee: v.arrivee, ecart: v.ecart });
      });
    });
    return sortie;
  }, [data]);

  const listeMois = useMemo(
    () => Array.from(new Set(lignes.map((l) => l.arrivee.slice(0, 7)))).sort().reverse(),
    [lignes]
  );

  const affichees = useMemo(
    () =>
      lignes.filter(
        (l) =>
          (mois === "tous" || l.arrivee.startsWith(mois)) &&
          (!seulementManquants || !l.numero_facture)
      ),
    [lignes, mois, seulementManquants]
  );

  const manquants = lignes.filter((l) => !l.numero_facture).length;
  const totalNet = affichees.reduce((s, l) => s + l.net, 0);
  const totalFrais = affichees.reduce((s, l) => s + l.frais, 0);

  const enregistrer = async (l) => {
    if (saisies[l.cle] === undefined) return;
    const valeur = saisies[l.cle].trim();
    if (valeur === (l.numero_facture || "").trim()) {
      setSaisies((p) => {
        const n = { ...p };
        delete n[l.cle];
        return n;
      });
      return;
    }
    try {
      await api.put("/gocardless/facture", {
        payout_id: l.payout_id,
        libelle: l.libelle,
        numero_facture: valeur,
      });
      setData((d) => ({
        ...d,
        versements: d.versements.map((v) =>
          v.id !== l.payout_id
            ? v
            : {
                ...v,
                groupes: v.groupes.map((g) =>
                  g.libelle !== l.libelle ? g : { ...g, numero_facture: valeur, facture_auto: false }
                ),
              }
        ),
      }));
      setSaisies((p) => {
        const n = { ...p };
        delete n[l.cle];
        return n;
      });
      setEnregistres((p) => ({ ...p, [l.cle]: true }));
      setTimeout(() => setEnregistres((p) => ({ ...p, [l.cle]: false })), 2500);
    } catch (e) {
      toast.error("Le numéro de facture n'a pas pu être enregistré");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Prélèvements GoCardless</h1>
          <p className="text-slate-500 text-sm mt-1">
            Versements reçus sur le compte, regroupés comme dans le journal de caisse (colonnes R à U).
          </p>
          {data && data.derniere_synchro && (
            <p className="text-slate-400 text-xs mt-1">
              Dernière actualisation : {formatDateTimeFR(data.derniere_synchro)}
            </p>
          )}
        </div>
        <Button
          className="bg-[#84CC16] hover:bg-[#65a30d] text-white"
          onClick={actualiser}
          disabled={syncing}
        >
          <RefreshCw className={`w-4 h-4 mr-2 ${syncing ? "animate-spin" : ""}`} />
          {syncing ? "Actualisation..." : "Actualiser depuis GoCardless"}
        </Button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6">
        <div className="flex flex-wrap items-center gap-3 mb-4">
          <select
            className="border border-slate-200 rounded-md px-3 py-2 text-sm"
            value={mois}
            onChange={(e) => setMois(e.target.value)}
          >
            <option value="tous">Tous les mois</option>
            {listeMois.map((m) => (
              <option key={m} value={m}>
                {libelleMois(m)}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-2 text-sm text-slate-600 cursor-pointer">
            <input
              type="checkbox"
              checked={seulementManquants}
              onChange={(e) => setSeulementManquants(e.target.checked)}
            />
            Seulement ceux sans n° de facture
          </label>
          <span
            className={`ml-auto px-3 py-1 rounded-full text-xs font-medium ${
              manquants > 0 ? "bg-amber-100 text-amber-800" : "bg-green-100 text-green-700"
            }`}
          >
            {manquants > 0 ? `${manquants} n° de facture à saisir` : "Tous les n° de facture sont saisis"}
          </span>
        </div>

        {loading ? (
          <p className="text-slate-400 text-sm">Chargement...</p>
        ) : lignes.length === 0 ? (
          <p className="text-slate-400 text-sm">
            Aucun versement chargé pour l'instant. Clique sur « Actualiser depuis GoCardless ».
          </p>
        ) : affichees.length === 0 ? (
          <p className="text-slate-400 text-sm">Aucune ligne pour ce filtre.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-slate-500 border-b">
                  <th className="pb-2 pr-3">Arrivée sur le compte</th>
                  <th className="pb-2 pr-3">Client(s)</th>
                  <th className="pb-2 pr-3">Abonnement</th>
                  <th className="pb-2 pr-3 text-right">Net</th>
                  <th className="pb-2 pr-3 text-right">Frais</th>
                  <th className="pb-2">N° de facture</th>
                </tr>
              </thead>
              <tbody>
                {affichees.map((l) => {
                  const valeur = saisies[l.cle] !== undefined ? saisies[l.cle] : l.numero_facture || "";
                  const vide = !l.numero_facture && saisies[l.cle] === undefined;
                  return (
                    <tr key={l.cle} className={`border-b last:border-0 ${vide ? "bg-amber-50" : "hover:bg-slate-50"}`}>
                      <td className="py-2 pr-3 whitespace-nowrap">
                        {formatDateFR(l.arrivee)}
                        {Math.abs(l.ecart || 0) > 0.009 && (
                          <AlertTriangle
                            className="inline w-4 h-4 ml-1 text-amber-600"
                            title="Écart de montant sur ce versement"
                          />
                        )}
                      </td>
                      <td className="py-2 pr-3 font-medium">{l.noms}</td>
                      <td className="py-2 pr-3 text-slate-500">{l.libelle}</td>
                      <td className={`py-2 pr-3 text-right font-semibold whitespace-nowrap ${l.net < 0 ? "text-red-600" : ""}`}>
                        {euros(l.net)}
                      </td>
                      <td className="py-2 pr-3 text-right text-slate-500 whitespace-nowrap">{euros(l.frais)}</td>
                      <td className="py-2 min-w-[200px]">
                        <div className="flex items-center gap-2">
                          <Input
                            className={vide ? "border-amber-300" : ""}
                            placeholder="Ex : F26-11-123 ou FC4780"
                            value={valeur}
                            onChange={(e) => setSaisies((p) => ({ ...p, [l.cle]: e.target.value }))}
                            onBlur={() => enregistrer(l)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") e.currentTarget.blur();
                            }}
                          />
                          {enregistres[l.cle] && <Check className="w-4 h-4 text-green-600 shrink-0" />}
                        </div>
                        {l.facture_auto && saisies[l.cle] === undefined && (
                          <p className="text-xs text-slate-400 mt-1">Proposé automatiquement : à vérifier</p>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot>
                <tr className="border-t-2 font-semibold">
                  <td className="pt-3" colSpan={3}>
                    Total affiché ({affichees.length} ligne{affichees.length > 1 ? "s" : ""})
                  </td>
                  <td className="pt-3 pr-3 text-right whitespace-nowrap">{euros(totalNet)}</td>
                  <td className="pt-3 pr-3 text-right text-slate-500 whitespace-nowrap">{euros(totalFrais)}</td>
                  <td></td>
                </tr>
              </tfoot>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
