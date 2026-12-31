import { useState, useEffect } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "./ui/dialog";
import { Button } from "./ui/button";
import { Textarea } from "./ui/textarea";
import { sendRepairSmsPerso } from "../lib/api";
import { toast } from "sonner";

const GSM7 = "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà";
const DOUBLE = "^{}\\[~]|€";

// remplace les signes typographiques que le clavier ou Word ajoutent
const propre = (t) => t.replace(/[’‘]/g, "'").replace(/[“”«»]/g, '"').replace(/…/g, "...").replace(/[–—]/g, "-").replace(/[\u00a0\u202f]/g, " ");

const simplifier = (t) => Array.from(t).map((c) =>
  GSM7.includes(c) || DOUBLE.includes(c) ? c
    : c === "°" ? "o" : c === "œ" ? "oe" : c.normalize("NFD").replace(/[\u0300-\u036f]/g, "")
).join("");

export default function SmsPersoDialog({ reparation, onClose, onSuccess, texteInitial = "", envoyerSms = sendRepairSmsPerso }) {
  const [texte, setTexte] = useState("");
  const [envoi, setEnvoi] = useState(false);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => setTexte(propre(texteInitial)), [reparation?.id]);

  const car = Array.from(texte.trim());
  const gsm = car.every((c) => GSM7.includes(c) || DOUBLE.includes(c));
  const longueur = gsm ? car.reduce((n, c) => n + (DOUBLE.includes(c) ? 2 : 1), 0) : texte.trim().length;
  const limite = gsm ? 160 : 70;
  const bloquants = [...new Set(car.filter((c) => !GSM7.includes(c) && !DOUBLE.includes(c)))];

  const envoyer = async () => {
    setEnvoi(true);
    try {
      await envoyerSms(reparation.id, texte.trim());
      toast.success("SMS envoyé");
      onSuccess();
      onClose();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Erreur lors de l'envoi du SMS");
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <Dialog open={!!reparation} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md bg-white">
        <DialogHeader>
          <DialogTitle>SMS à {reparation?.client_telephone}</DialogTitle>
        </DialogHeader>
        <Textarea rows={5} autoFocus value={texte} placeholder="Votre message"
          onChange={(e) => setTexte(propre(e.target.value))} />
        <div className={`text-sm ${longueur > limite ? "text-red-600 font-semibold" : "text-slate-500"}`}>
          {longueur} / {limite} caractères
        </div>
        {!gsm && (
          <div className="text-sm text-amber-700">
            Limite réduite à 70 à cause de : {bloquants.join(" ")}
            <Button variant="outline" size="sm" className="ml-2" onClick={() => setTexte(simplifier(texte))}>
              Simplifier
            </Button>
          </div>
        )}
        <div className="text-xs text-slate-500">Le client ne peut pas répondre : pensez à indiquer votre numéro si besoin.</div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Annuler</Button>
          <Button onClick={envoyer} disabled={envoi || !car.length || longueur > limite}>
            {envoi ? "Envoi..." : "Envoyer"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
