import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, AlertTriangle, Thermometer, Gauge, Droplets, Pencil, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, STATUTS, errMsg } from "@/lib/api";
import { useMillesime } from "@/context/MillesimeContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";

const btn = "bg-primary hover:bg-[hsl(344,64%,42%)] text-primary-foreground hover:text-white transition-colors";
const EMPTY = { nom: "", capacite_hl: "", materiau: "inox" };

const Stat = ({ label, value, unit }) => (
  <div className="p-4 sm:p-6 border border-border rounded-lg bg-card">
    <div className="label-xs">{label}</div>
    <div className="mt-2 num text-2xl sm:text-3xl">
      {value}
      {unit && <span className="text-sm text-muted-foreground ml-1">{unit}</span>}
    </div>
  </div>
);

export default function Cuves() {
  const { millesime } = useMillesime();
  const [data, setData] = useState(null);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [toDelete, setToDelete] = useState(null);

  const load = useCallback(async () => {
    const { data } = await api.get("/dashboard", { params: { millesime } });
    setData(data);
  }, [millesime]);
  useEffect(() => { load(); }, [load]);

  const openCreate = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const openEdit = (c) => {
    setEditing(c);
    setForm({ nom: c.nom, capacite_hl: String(c.capacite_hl), materiau: c.materiau });
    setOpen(true);
  };

  const save = async () => {
    if (!form.nom || !form.capacite_hl) return toast.error("Nom et capacité requis");
    const body = { ...form, capacite_hl: parseFloat(form.capacite_hl) };
    try {
      if (editing) await api.put(`/cuves/${editing.id}`, body);
      else await api.post("/cuves", body);
      setOpen(false);
      toast.success(editing ? "Cuve modifiée" : "Cuve créée");
      load();
    } catch (e) {
      toast.error(errMsg(e));
    }
  };

  const remove = async () => {
    try {
      await api.delete(`/cuves/${toDelete.id}`);
      toast.success("Cuve supprimée");
      load();
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setToDelete(null);
    }
  };

  if (!data) return <div className="h-64 rounded-lg bg-muted animate-pulse" />;

  return (
    <div data-testid="cuves-page">
      <div className="flex items-end justify-between gap-4 mb-8">
        <div>
          <div className="label-xs">Chai · Millésime <span className="num">{millesime}</span></div>
          <h1 className="mt-2 text-4xl sm:text-5xl font-semibold tracking-tight">Mes cuves</h1>
        </div>
        <Button data-testid="add-cuve-button" onClick={openCreate} className={`h-12 rounded-full px-5 ${btn}`}>
          <Plus className="h-4 w-4 mr-2" /> Cuve
        </Button>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="bg-popover" data-testid="cuve-dialog">
          <DialogHeader>
            <DialogTitle>{editing ? `Modifier ${editing.nom}` : "Nouvelle cuve"}</DialogTitle>
            <DialogDescription>Caractéristiques physiques de la cuve.</DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div>
              <Label>Nom / repère</Label>
              <Input data-testid="cuve-nom-input" value={form.nom} placeholder="Cuve 12"
                onChange={(e) => setForm({ ...form, nom: e.target.value })} />
            </div>
            <div>
              <Label>Capacité (hL)</Label>
              <Input data-testid="cuve-capacite-input" className="num" type="number" value={form.capacite_hl}
                onChange={(e) => setForm({ ...form, capacite_hl: e.target.value })} />
            </div>
            <div>
              <Label>Matériau</Label>
              <Select value={form.materiau} onValueChange={(v) => setForm({ ...form, materiau: v })}>
                <SelectTrigger data-testid="cuve-materiau-select"><SelectValue /></SelectTrigger>
                <SelectContent className="bg-popover">
                  <SelectItem value="inox">Inox</SelectItem>
                  <SelectItem value="beton">Béton</SelectItem>
                  <SelectItem value="bois">Bois</SelectItem>
                  <SelectItem value="resine">Résine</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button data-testid="cuve-submit-button" onClick={save} className={btn}>
              {editing ? "Enregistrer" : "Créer"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <AlertDialog open={!!toDelete} onOpenChange={(o) => !o && setToDelete(null)}>
        <AlertDialogContent className="bg-popover">
          <AlertDialogHeader>
            <AlertDialogTitle>Supprimer {toDelete?.nom} ?</AlertDialogTitle>
            <AlertDialogDescription>
              Les relevés, analyses, opérations et vendanges de cette cuve seront également supprimés.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="cancel-delete-cuve">Annuler</AlertDialogCancel>
            <AlertDialogAction data-testid="confirm-delete-cuve" onClick={remove}
              className="bg-destructive hover:bg-red-700 text-white transition-colors">Supprimer</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-10" data-testid="dashboard-stats">
        <Stat label="Cuves" value={data.nb_cuves} />
        <Stat label="En FA" value={data.en_fa} />
        <Stat label="Volume" value={data.volume_total_hl} unit="hL" />
        <Stat label="Alertes" value={data.total_alertes} />
      </div>

      {data.cuves.length === 0 && (
        <div className="border border-border rounded-lg overflow-hidden" data-testid="cuves-empty">
          <img src="https://images.unsplash.com/photo-1528823872057-9c018a7a7553" alt="Cuves inox"
            className="w-full h-48 object-cover opacity-60" />
          <div className="p-6">
            <h3 className="text-xl font-medium">Aucune cuve</h3>
            <p className="mt-2 text-sm text-muted-foreground">Créez votre première cuve pour démarrer le suivi.</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {data.cuves.map((c, i) => {
          const st = STATUTS[c.statut] || STATUTS.vide;
          const fill = Math.min(100, ((c.volume_hl || 0) / c.capacite_hl) * 100);
          const pleine = (c.volume_hl || 0) >= c.capacite_hl;
          return (
            <div key={c.id} data-testid={`cuve-card-${c.nom}`}
              className="lift h-full p-5 rounded-lg border border-border bg-card rise"
              style={{ animationDelay: `${i * 45}ms` }}>
              <div className="flex items-start justify-between gap-2">
                <Link to={`/cuves/${c.id}`} data-testid={`cuve-link-${c.nom}`} className="min-w-0">
                  <h3 className="text-xl font-medium tracking-tight truncate">{c.nom}</h3>
                  <div className="mt-1.5 flex items-center gap-2">
                    <span className={`h-2 w-2 rounded-full ${st.dot}`} />
                    <span className={`text-xs ${st.color}`}>{st.label}</span>
                    {pleine && <span className="text-xs text-accent">· pleine</span>}
                  </div>
                </Link>
                <div className="flex items-center gap-1 shrink-0">
                  {c.alertes.length > 0 && (
                    <span className="flex items-center gap-1 text-xs text-red-400 mr-1" data-testid={`cuve-alert-${c.nom}`}>
                      <AlertTriangle className="h-3.5 w-3.5" />{c.alertes.length}
                    </span>
                  )}
                  <button data-testid={`edit-cuve-${c.nom}`} onClick={() => openEdit(c)} aria-label="Modifier"
                    className="h-9 w-9 grid place-items-center rounded-md text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button data-testid={`delete-cuve-${c.nom}`} onClick={() => setToDelete(c)} aria-label="Supprimer"
                    className="h-9 w-9 grid place-items-center rounded-md text-muted-foreground hover:text-red-400 hover:bg-muted transition-colors">
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <Link to={`/cuves/${c.id}`} className="block">
                <div className="mt-5 grid grid-cols-3 gap-3 border-t border-border pt-4">
                  <div>
                    <div className="label-xs flex items-center gap-1"><Gauge className="h-3 w-3" />Dens.</div>
                    <div className="num mt-1 text-lg">{c.dernier_releve ? c.dernier_releve.densite.toFixed(0) : "—"}</div>
                  </div>
                  <div>
                    <div className="label-xs flex items-center gap-1"><Thermometer className="h-3 w-3" />Temp.</div>
                    <div className="num mt-1 text-lg">{c.dernier_releve ? `${c.dernier_releve.temperature.toFixed(1)}°` : "—"}</div>
                  </div>
                  <div>
                    <div className="label-xs flex items-center gap-1"><Droplets className="h-3 w-3" />TAV</div>
                    <div className="num mt-1 text-lg">{c.tav_estime != null ? `${c.tav_estime}` : "—"}</div>
                  </div>
                </div>

                <div className="mt-4">
                  <div className="flex justify-between text-xs text-muted-foreground">
                    <span className="num">{c.volume_hl || 0} hL</span>
                    <span className="num">{c.capacite_hl} hL</span>
                  </div>
                  <div className="mt-1.5 h-1.5 bg-muted rounded-full overflow-hidden">
                    <div className={`h-full ${pleine ? "bg-accent" : "bg-primary"}`} style={{ width: `${fill}%` }} />
                  </div>
                </div>
              </Link>
            </div>
          );
        })}
      </div>
    </div>
  );
}
