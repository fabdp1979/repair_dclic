import { useState, useEffect } from "react";
import { Trash2, Pencil, Plus, Check, X } from "lucide-react";
import { Button } from "../components/ui/button";
import { Textarea } from "../components/ui/textarea";
import { toast } from "sonner";
import axios from "axios";
import { formatDateTimeFR } from "../lib/date";

const API = process.env.REACT_APP_API_URL || "";

async function getNotes() {
  const r = await axios.get(`${API}/api/notes`);
  return r.data;
}
async function createNote(data) {
  const r = await axios.post(`${API}/api/notes`, data);
  return r.data;
}
async function updateNote(id, data) {
  const r = await axios.put(`${API}/api/notes/${id}`, data);
  return r.data;
}
async function deleteNote(id) {
  await axios.delete(`${API}/api/notes/${id}`);
}

export default function NotesPage() {
  const [notes, setNotes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [texte, setTexte] = useState("");
  const [aCocher, setACocher] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [editTexte, setEditTexte] = useState("");
  const [editACocher, setEditACocher] = useState(false);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, []);

  const load = async () => {
    try {
      setNotes(await getNotes());
    } catch {
      toast.error("Erreur de chargement des notes");
    } finally {
      setLoading(false);
    }
  };

  const handleAdd = async () => {
    if (!texte.trim()) {
      toast.error("Écris d'abord ta note");
      return;
    }
    setSaving(true);
    try {
      await createNote({ texte, a_cocher: aCocher });
      setTexte("");
      setACocher(false);
      await load();
    } catch {
      toast.error("Erreur lors de l'enregistrement");
    } finally {
      setSaving(false);
    }
  };

  const handleToggle = async (note) => {
    try {
      await updateNote(note.id, { fait: !note.fait });
      await load();
    } catch {
      toast.error("Erreur lors de la mise à jour");
    }
  };

  const startEdit = (note) => {
    setEditingId(note.id);
    setEditTexte(note.texte);
    setEditACocher(!!note.a_cocher);
  };

  const handleSaveEdit = async (id) => {
    if (!editTexte.trim()) {
      toast.error("La note ne peut pas être vide");
      return;
    }
    try {
      await updateNote(id, { texte: editTexte, a_cocher: editACocher });
      setEditingId(null);
      await load();
    } catch {
      toast.error("Erreur lors de la modification");
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm("Supprimer cette note ?")) return;
    try {
      await deleteNote(id);
      await load();
    } catch {
      toast.error("Erreur lors de la suppression");
    }
  };

  const enCours = notes.filter((n) => !(n.a_cocher && n.fait));
  const terminees = notes.filter((n) => n.a_cocher && n.fait);

  const renderNote = (note) => {
    const termine = note.a_cocher && note.fait;
    if (editingId === note.id) {
      return (
        <div key={note.id} className="bg-white border border-[#84CC16] rounded-lg p-4 space-y-3">
          <Textarea
            value={editTexte}
            onChange={(e) => setEditTexte(e.target.value)}
            rows={4}
            className="bg-white"
            autoFocus
          />
          <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              className="h-4 w-4 accent-[#84CC16]"
              checked={editACocher}
              onChange={(e) => setEditACocher(e.target.checked)}
            />
            Tâche à cocher
          </label>
          <div className="flex gap-2">
            <Button size="sm" className="bg-[#84CC16] hover:bg-[#65A30D] text-white" onClick={() => handleSaveEdit(note.id)}>
              <Check className="w-4 h-4 mr-1" />
              Enregistrer
            </Button>
            <Button size="sm" variant="outline" onClick={() => setEditingId(null)}>
              <X className="w-4 h-4 mr-1" />
              Annuler
            </Button>
          </div>
        </div>
      );
    }
    return (
      <div
        key={note.id}
        className={`border border-slate-200 rounded-lg p-4 flex gap-3 items-start ${termine ? "bg-slate-50" : "bg-white"}`}
      >
        {note.a_cocher && (
          <input
            type="checkbox"
            className="h-5 w-5 mt-0.5 accent-[#84CC16] cursor-pointer flex-shrink-0"
            checked={!!note.fait}
            onChange={() => handleToggle(note)}
            title="Marquer comme fait"
          />
        )}
        <div className="flex-1 min-w-0">
          <p className={`whitespace-pre-wrap break-words ${termine ? "line-through text-slate-400" : "text-slate-900"}`}>
            {note.texte}
          </p>
          <p className="text-xs text-slate-400 mt-2">{formatDateTimeFR(note.date_creation)}</p>
        </div>
        <div className="flex gap-1 flex-shrink-0">
          <Button variant="ghost" size="sm" onClick={() => startEdit(note)} title="Modifier">
            <Pencil className="w-4 h-4" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="text-red-500 hover:text-red-700"
            onClick={() => handleDelete(note.id)}
            title="Supprimer"
          >
            <Trash2 className="w-4 h-4" />
          </Button>
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-6 max-w-4xl" data-testid="notes-page">
      <div>
        <h1 className="font-outfit text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight">Notes</h1>
        <p className="text-slate-500 text-sm mt-1">Pense-bête et choses à faire</p>
      </div>

      <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
        <Textarea
          placeholder="Écris une note… (Ctrl + Entrée pour ajouter)"
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          onKeyDown={(e) => { if (e.ctrlKey && e.key === "Enter") handleAdd(); }}
          rows={3}
          className="bg-white"
          data-testid="note-input"
        />
        <div className="flex items-center justify-between flex-wrap gap-2">
          <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              className="h-4 w-4 accent-[#84CC16]"
              checked={aCocher}
              onChange={(e) => setACocher(e.target.checked)}
            />
            Tâche à cocher
          </label>
          <Button onClick={handleAdd} disabled={saving} className="bg-[#84CC16] hover:bg-[#65A30D] text-white gap-2">
            <Plus className="w-4 h-4" />
            Ajouter
          </Button>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-32">
          <div className="spinner" />
        </div>
      ) : (
        <>
          {notes.length === 0 && (
            <p className="text-slate-500 text-center py-8">Aucune note pour l'instant</p>
          )}
          <div className="space-y-3">{enCours.map(renderNote)}</div>
          {terminees.length > 0 && (
            <div className="space-y-3">
              <h2 className="text-sm font-semibold text-slate-500">Terminées ({terminees.length})</h2>
              {terminees.map(renderNote)}
            </div>
          )}
        </>
      )}
    </div>
  );
}
