"""
Fusion du journal de caisse.

- Les mois ANTÉRIEURS à `start_key` sont repris tels quels du fichier de référence
  (le dernier fichier corrigé / envoyé au comptable).
- Les mois À PARTIR de `start_key` viennent de l'export frais de l'application.
- Le report M-1 du premier mois recalculé et l'onglet TOTAUX sont reconstruits.

Aucune dépendance à l'application : uniquement openpyxl.
"""
import io
import re
import copy
from datetime import datetime, date

import openpyxl
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import DataBarRule

MONTH_ABBR = {
    1: "Jan", 2: "Fév", 3: "Mars", 4: "Avril", 5: "Mai", 6: "Juin",
    7: "Juillet", 8: "Aout", 9: "Sept", 10: "Oct", 11: "Nov", 12: "Déc",
}
_ABBR_TO_MONTH = {v.lower(): k for k, v in MONTH_ABBR.items()}


def default_start_key(today=None):
    """Premier mois à recalculer par défaut : le mois précédent."""
    today = today or datetime.now().date()
    y, m = today.year, today.month - 1
    if m == 0:
        y, m = y - 1, 12
    return (y, m)


def sheet_month_key(ws):
    """(année, mois) d'un onglet mensuel, ou None (onglet TOTAUX, autre...)."""
    for r in range(3, min(ws.max_row, 45) + 1):
        v = ws.cell(r, 1).value
        if isinstance(v, (datetime, date)):
            return (v.year, v.month)
    m = re.match(r"^\s*(\S+)\s+(\d{2})\s*$", ws.title)
    if m and m.group(1).lower() in _ABBR_TO_MONTH:
        return (2000 + int(m.group(2)), _ABBR_TO_MONTH[m.group(1).lower()])
    return None


def find_total_row(ws):
    for r in range(3, ws.max_row + 1):
        v = ws.cell(r, 1).value
        if isinstance(v, str) and v.strip().upper() == "TOTAL MOIS":
            return r
    return None


def copy_sheet(src, dst_wb):
    """Copie un onglet (valeurs, formules, styles, fusions, largeurs) dans un autre classeur."""
    dst = dst_wb.create_sheet(title=src.title)
    for row in src.iter_rows():
        for c in row:
            if c.__class__.__name__ == "MergedCell":
                continue
            d = dst.cell(row=c.row, column=c.column, value=c.value)
            if c.has_style:
                d.font = copy.copy(c.font)
                d.fill = copy.copy(c.fill)
                d.border = copy.copy(c.border)
                d.alignment = copy.copy(c.alignment)
                d.number_format = c.number_format
                d.protection = copy.copy(c.protection)
    for rng in src.merged_cells.ranges:
        dst.merge_cells(str(rng))
    for row in src.iter_rows():
        for c in row:
            if c.__class__.__name__ == "MergedCell" and c.has_style:
                try:
                    d = dst.cell(row=c.row, column=c.column)
                    d.border = copy.copy(c.border)
                    d.fill = copy.copy(c.fill)
                except Exception:
                    pass
    for key, dim in src.column_dimensions.items():
        if dim.width:
            dst.column_dimensions[key].width = dim.width
        if dim.hidden:
            dst.column_dimensions[key].hidden = True
    for key, dim in src.row_dimensions.items():
        if dim.height:
            dst.row_dimensions[key].height = dim.height
    dst.freeze_panes = src.freeze_panes
    return dst


# ---------- Onglet TOTAUX (même présentation que l'export de l'application) ----------
_header_fill = PatternFill(start_color="84CC16", end_color="84CC16", fill_type="solid")
_header_font = Font(bold=True, color="FFFFFF", size=10)
_bold = Font(bold=True, size=10)
_thin = Side(style="thin", color="94A3B8")
_border = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
_auto_fill = PatternFill(start_color="ECFCCB", end_color="ECFCCB", fill_type="solid")
_manual_fill = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
_total_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
_gray_fill = PatternFill(start_color="E5E7EB", end_color="E5E7EB", fill_type="solid")
_beige_fill = PatternFill(start_color="F5E6CA", end_color="F5E6CA", fill_type="solid")


def exercice_bounds(latest_key):
    """Exercice comptable (1er juillet -> 30 juin) qui contient le mois `latest_key` = (année, mois).
    Retourne ((année, 7), (année+1, 6))."""
    y, m = latest_key
    sy = y if m >= 7 else y - 1
    return (sy, 7), (sy + 1, 6)


# Onglet TOTAUX : (titre ligne 3, sous-titre ligne 4, colonne source dans l'onglet mensuel)
# -> même présentation que l'ancien journal ; le CA estimatif = TOTAL CA + clients facturés (chèques, CB) + virements
_TOTAUX_COLS = [
    ("ESPECES", None, "B"), ("CHEQUES", None, "C"), ("CB", None, "D"), ("PNF", None, "E"),
    ("TOTAL CA", None, "F"), ("ENCAISSEM", "clients", "G"), ("DEPENSES", "fourniss", "H"),
    ("CLIENTS FACTURÉS", "chèques", "J"), (None, "CB", "K"),
    ("TOTAL", "REM CHQ", "L"), ("TOTAL", "VIREMENTS", "O"),
]

# Mise en forme reprise de l'ancien journal de caisse
_EURO = '_-* #,##0.00\\ "€"_-;\\-* #,##0.00\\ "€"_-;_-* "-"??\\ "€"_-;_-@_-'
_K = "000000"


def _side(style):
    return Side(style=style, color=_K)


def _box(top="thin", bottom="thin", left="thin", right="thin"):
    return Border(top=_side(top), bottom=_side(bottom), left=_side(left), right=_side(right))


def _fill(rgb):
    return PatternFill(start_color=rgb, end_color=rgb, fill_type="solid")


_T_HEAD = _fill("E6B9B8")      # titres (rose clair)
_T_MOIS = _fill("92D050")      # colonne des mois (vert)
_T_AMBRE = _fill("FFC000")     # totaux simples
_T_ORANGE = _fill("E46C0A")    # totaux des colonnes à barres
_T_ROUGE = _fill("FF0000")     # CA estimatif / total général
# Barres de données (couleurs de l'ancien journal) : colonne -> couleur
_TOTAUX_BARRES = {"F": "FFFF555A", "I": "FFFFB628", "J": "FF63C384",
                  "K": "FF7030A0", "L": "FFD6007B", "M": "FF008AEF"}


def build_totaux(wb, months):
    """Onglet TOTAUX de l'exercice en cours (1er juillet -> 30 juin), présentation de l'ancien journal.
    months : liste [(année, mois, titre_onglet, ligne_total_mois)] de TOUS les onglets mensuels.
    Les mois d'avant l'exercice (ex. Juin 26, qui sert seulement de report M-1) n'entrent pas dans les totaux."""
    ws = wb.create_sheet(title="TOTAUX")
    months = sorted(months)
    if months:
        (sy, sm), (ey, em) = exercice_bounds((months[-1][0], months[-1][1]))
        months = [t for t in months if (sy, sm) <= (t[0], t[1]) <= (ey, em)]
        titre = f"SOMME EXERCICE {sy}-{ey}"
    else:
        titre = "SOMME EXERCICE"
    ws.cell(row=1, column=5, value=titre).font = Font(size=18)
    ws.row_dimensions[1].height = 23.25
    ws.cell(row=1, column=15, value="LÉGENDE :").font = _bold
    for col, (txt, fill) in zip(range(16, 20), [
        ("  Auto-rempli  ", _auto_fill), ("  À remplir  ", _manual_fill),
        ("  Règlement  ", _gray_fill), ("  Facturation ext.  ", _beige_fill)]):
        c = ws.cell(row=1, column=col, value=txt)
        c.fill = fill
        c.border = _border
        c.alignment = _center
    for letter, w in {"O": 12, "P": 14, "Q": 14, "R": 14, "S": 20}.items():
        ws.column_dimensions[letter].width = w

    # En-têtes sur deux lignes (3 et 4), comme l'ancien journal
    heads = [("MOIS", None)] + [(t, s) for t, s, _ in _TOTAUX_COLS] + [("CA ESTIMATIF", None)]
    for col_i, (t, s) in enumerate(heads, start=1):
        for row_i, txt in ((3, t), (4, s)):
            c = ws.cell(row=row_i, column=col_i, value=txt)
            c.fill = _T_HEAD
            c.font = _bold
            c.alignment = _center
            c.border = _box()
    for col_i in (1, 2, 3, 4, 5, 6, 13):          # MOIS, ESPECES..TOTAL CA, CA ESTIMATIF : titre sur 2 lignes
        ws.merge_cells(start_row=3, start_column=col_i, end_row=4, end_column=col_i)
    ws.merge_cells("I3:J3")                        # CLIENTS FACTURÉS (chèques | CB)
    ws.row_dimensions[4].height = 15.75

    for i, (y, m, title, total_row) in enumerate(months):
        r = 5 + i
        ws.row_dimensions[r].height = 16.5
        c = ws.cell(row=r, column=1, value=f"{MONTH_ABBR[m]} {y}")
        c.fill = _T_MOIS
        c.border = _box("thick", "thick", "thick", "thick")
        for col_i, (_, _, letter) in enumerate(_TOTAUX_COLS, start=2):
            c = ws.cell(row=r, column=col_i, value=f"='{title}'!{letter}{total_row}")
            c.number_format = _EURO
            c.border = _box()
        c = ws.cell(row=r, column=13, value=f"=F{r}+I{r}+J{r}+L{r}")
        c.number_format = _EURO
        c.border = _box(top="double" if i == 0 else "thin", bottom="thin", left="double", right="double")

    if months:
        last = 5 + len(months) - 1
        tot_row = last + 1
        ws.row_dimensions[tot_row].height = 17.25
        c = ws.cell(row=tot_row, column=1, value="TOTAUX :")
        c.font = Font(bold=True, size=12)
        c.border = _box("thick", "thick", "thick", "thick")
        for col_i in range(2, 14):
            letter = get_column_letter(col_i)
            c = ws.cell(row=tot_row, column=col_i, value=f"=SUM({letter}5:{letter}{last})")
            c.number_format = _EURO
            if letter == "M":
                c.fill, c.font = _T_ROUGE, Font(bold=True, size=12)
                c.border = _box("thin", "double", "double", "double")
            elif letter in ("F", "I", "J", "L"):
                c.fill, c.font = _T_ORANGE, _bold
                c.border = _box("thick", "thick", "thick", "thick")
            else:
                c.fill = _T_AMBRE
                c.border = _box()
        # Barres de données (une couleur par colonne), de la plus petite à la plus grande valeur
        for letter, rgb in _TOTAUX_BARRES.items():
            ws.conditional_formatting.add(
                f"{letter}5:{letter}{last}",
                DataBarRule(start_type="min", end_type="max", color=rgb, showValue=True,
                            minLength=0, maxLength=100))
        # Grand total estimatif, encadré en rouge
        r1, r2 = tot_row + 2, tot_row + 3
        ws.row_dimensions[r1].height = 18.75
        ws.row_dimensions[r2].height = 15.75
        e1 = ws.cell(row=r1, column=5, value="TOTAL CA :")
        e1.font = Font(bold=True, size=14)
        e2 = ws.cell(row=r2, column=5, value="(ESTIMATIF)")
        f1 = ws.cell(row=r1, column=6, value=f"=F{tot_row}+I{tot_row}+J{tot_row}+L{tot_row}")
        f1.font = Font(bold=True, size=14)
        f1.number_format = _EURO
        ws.merge_cells(start_row=r1, start_column=6, end_row=r2, end_column=6)
        for cell in (e1, e2, f1, ws.cell(row=r2, column=6)):
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.fill = _T_ROUGE
        e1.border = _box("medium", None, "medium", "medium")
        e2.border = _box(None, "medium", "medium", "medium")
        f1.border = _box("medium", "medium", None, "medium")
        ws.cell(row=r2, column=6).border = _box(None, "medium", None, "medium")

    for letter, w in {"A": 14, "B": 14, "C": 14, "D": 14, "E": 15.3, "F": 18.9, "G": 14,
                      "H": 14, "I": 14, "J": 14, "K": 14, "L": 14, "M": 17.2}.items():
        ws.column_dimensions[letter].width = w
    ws.freeze_panes = "B5"
    return ws


def merge_journal(master_bytes, generated_bytes, start_key):
    """
    master_bytes    : dernier fichier corrigé (référence)
    generated_bytes : export frais de l'application (tous les mois)
    start_key       : (année, mois) du premier mois à recalculer
    Retourne (octets du fichier fusionné, infos).
    """
    master = openpyxl.load_workbook(io.BytesIO(master_bytes))
    gen = openpyxl.load_workbook(io.BytesIO(generated_bytes))

    kept, removed = [], []
    for ws in list(master.worksheets):
        if ws.title.strip().upper() == "TOTAUX":
            master.remove(ws)
            continue
        key = sheet_month_key(ws)
        if key is None:
            continue  # onglet inconnu : laissé tel quel
        if key >= start_key:
            removed.append(ws.title)
            master.remove(ws)
        else:
            kept.append((key, ws.title))

    gen_sheets = sorted(
        [(sheet_month_key(ws), ws) for ws in gen.worksheets
         if ws.title.strip().upper() != "TOTAUX" and sheet_month_key(ws) and sheet_month_key(ws) >= start_key],
        key=lambda t: t[0],
    )
    regenerated = []
    for key, ws in gen_sheets:
        copy_sheet(ws, master)
        regenerated.append(ws.title)

    # Report M-1 du premier mois recalculé = solde final du dernier mois conservé
    if kept and gen_sheets:
        prev_title = sorted(kept)[-1][1]
        prev_total = find_total_row(master[prev_title])
        first_title = gen_sheets[0][1].title
        if prev_total:
            master[first_title]["I2"] = f"='{prev_title}'!I{prev_total}"

    # Onglet TOTAUX reconstruit sur tous les mois présents
    months = []
    for ws in master.worksheets:
        key = sheet_month_key(ws)
        if key is None:
            continue
        tr = find_total_row(ws)
        if tr:
            months.append((key[0], key[1], ws.title, tr))
    months.sort()
    build_totaux(master, months)

    out = io.BytesIO()
    master.save(out)
    return out.getvalue(), {
        "kept": [t for _, t in sorted(kept)],
        "regenerated": regenerated,
        "replaced": removed,
    }


# ======================================================================
#  ANALYSE AVANT FUSION (garde-fous) — ajoutée sans modifier la fusion
# ======================================================================
def key_label(key):
    return f"{MONTH_ABBR[key[1]]} {key[0]}"


def key_str(key):
    return f"{key[0]}-{key[1]:02d}"


def parse_key(txt):
    """'2026-10' -> (2026, 10). Lève ValueError si le format est mauvais."""
    m = re.match(r"^\s*(\d{4})-(\d{1,2})\s*$", txt or "")
    if not m or not (1 <= int(m.group(2)) <= 12):
        raise ValueError("Mois invalide")
    return (int(m.group(1)), int(m.group(2)))


def _norm(v):
    """Valeur normalisée pour comparaison ; vide / 0 / '' sont équivalents."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        v = round(float(v), 2)
        return None if v == 0 else v
    if isinstance(v, str):
        s = v.strip()
        if s == "":
            return None
        if s.startswith("="):
            return "=formule"
        return s
    return v


def _rows_by_date(ws):
    """{date: {colonne: valeur}} pour les lignes de données (hors report et TOTAL MOIS),
    + liste des lignes sans date mais avec du contenu."""
    total = find_total_row(ws) or (ws.max_row + 1)
    by_date, undated = {}, []
    for r in range(3, total):
        a = ws.cell(r, 1).value
        vals = {c: ws.cell(r, c).value for c in range(2, 22)}
        if isinstance(a, (datetime, date)):
            d = a.date() if isinstance(a, datetime) else a
            by_date[d] = vals
        elif a not in (None, "") or any(_norm(v) is not None for v in vals.values()):
            undated.append(r)
    return by_date, undated


def count_manual_changes(ws_master, ws_fresh):
    """Compte ce que l'utilisateur a saisi ou modifié dans le fichier de référence
    par rapport à ce que l'application recalculerait. Retourne (nb_cellules, [colonnes])."""
    m_rows, m_undated = _rows_by_date(ws_master)
    g_rows, _ = _rows_by_date(ws_fresh)
    n, cols = 0, set()
    for d, mvals in m_rows.items():
        gvals = g_rows.get(d, {})
        for c, mv in mvals.items():
            nm = _norm(mv)
            if nm is None or nm == "=formule":
                continue
            if nm != _norm(gvals.get(c)):
                n += 1
                cols.add(c)
    n += len(m_undated)
    letters = [get_column_letter(c) for c in sorted(cols)]
    return n, letters


def analyze_journal(master_bytes, generated_bytes, start_key):
    """
    Prépare l'écran de confirmation SANS rien fusionner.
    Retourne un dict :
      ok          : False s'il y a au moins une erreur bloquante
      errors      : raisons bloquantes
      kept        : mois repris tels quels  [{"key","title"}]
      recalculated: mois recalculés [{"key","title","statut","modifications","colonnes"}]
                    statut = "nouveau" | "identique" | "corrige"
      overwrites  : True si au moins un mois corrigé à la main va être écrasé
    """
    master = openpyxl.load_workbook(io.BytesIO(master_bytes))
    gen = openpyxl.load_workbook(io.BytesIO(generated_bytes))

    m_sheets = sorted(
        [(sheet_month_key(ws), ws) for ws in master.worksheets
         if ws.title.strip().upper() != "TOTAUX" and sheet_month_key(ws)],
        key=lambda t: t[0])
    g_sheets = {sheet_month_key(ws): ws for ws in gen.worksheets
                if ws.title.strip().upper() != "TOTAUX" and sheet_month_key(ws)}

    res = {"ok": True, "errors": [], "kept": [], "recalculated": [], "overwrites": False,
           "start": key_str(start_key)}

    if not m_sheets:
        res["errors"].append("Aucun onglet mensuel reconnu dans ce fichier (attendu : « Juin 26 », « Juillet 26 »…).")
    else:
        first, last = m_sheets[0][0], m_sheets[-1][0]
        nxt = (last[0] + 1, 1) if last[1] == 12 else (last[0], last[1] + 1)
        if start_key <= first:
            res["errors"].append(
                f"Impossible de recalculer {key_label(first)} : c'est le premier mois du fichier, "
                "vous perdriez le solde de départ. Choisissez un mois plus récent.")
        elif start_key > nxt:
            res["errors"].append(
                f"Le fichier s'arrête à {key_label(last)} : choisissez au plus {key_label(nxt)}, "
                "sinon des mois manqueraient dans le résultat.")

    if res["errors"]:
        res["ok"] = False
        return res

    for key, ws in m_sheets:
        if key < start_key:
            res["kept"].append({"key": key_str(key), "title": ws.title})

    master_by_key = {k: ws for k, ws in m_sheets}
    for key in sorted(k for k in g_sheets if k >= start_key):
        gws = g_sheets[key]
        item = {"key": key_str(key), "title": gws.title, "statut": "nouveau",
                "modifications": 0, "colonnes": []}
        if key in master_by_key:
            n, cols = count_manual_changes(master_by_key[key], gws)
            item["statut"] = "corrige" if n else "identique"
            item["modifications"], item["colonnes"] = n, cols
            if n:
                res["overwrites"] = True
        res["recalculated"].append(item)

    if not res["recalculated"]:
        res["ok"] = False
        res["errors"].append("L'application n'a aucune donnée à partir de ce mois : rien à recalculer.")
    return res
