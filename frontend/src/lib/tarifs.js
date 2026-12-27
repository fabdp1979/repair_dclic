// Tarifs 2027 : à partir du 01/01/2027 (les fiches antérieures gardent leurs prix)
const NOUVEAUX = { rapide_30: 35, standard_63: 65, urgence_89: 99, imprimante_45: 50, recup_sain_63: 65, recup_defectueux_79: 99 };

export const estTarif2027 = (date) =>
  (date ? new Date(date) : new Date()) >= new Date("2027-01-01T00:00:00+01:00");

export const catalogueForfaits = (catalogue, date) =>
  estTarif2027(date) ? catalogue.map((f) => ({ ...f, prix: NOUVEAUX[f.key] ?? f.prix })) : catalogue;

export const typesRecette = (types) =>
  estTarif2027()
    ? types.map((t) => {
        const p = NOUVEAUX[t.value];
        return p ? { ...t, ttc: p, ht: Math.round((p / 1.2) * 100) / 100, label: t.label.replace(/\d+€/, `${p}€`) } : t;
      })
    : types;
