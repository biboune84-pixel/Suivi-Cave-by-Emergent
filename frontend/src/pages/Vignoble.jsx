import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Sprout, FlaskConical, Trash2, Pencil, ChevronRight } from "lucide-react";
import { toast } from "sonner";
import { api, dateMillesime, errMsg, today as todayStr } from "@/lib/api";
import { useMillesime } from "@/context/MillesimeContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const btn = "bg-primary hover:bg-[hsl(344,64%,42%)] text-primary-foreground hover:text-white transition-colors";
const num = (x) => (x === "" || x == null ? null : parseFloat(x));

const F = ({ label, ...p }) => (
  <div>
    <Label className="text-xs text-muted-foreground">{label}</Label>
    <Input className="num" {...p} />
  </div>
);

const EMPTY_M = (m) => ({ parcelle_id: "", date: dateMillesime(m), sucre_gl: "", acidite_totale: "", ph: "", acide_malique: "", azote_assimilable: "", laboratoire: "", notes: "" });

export default function Vignoble() {
  const { millesime } = useMillesime();
  const [parcelles, setParcelles] = useState([]);
  const [maturites, setMaturites] = useState([]);
  const [cuves, setCuves] = useState([]);
  const [vendanges, setVendanges] = useState([]);
  const [vinifications, setVinifications] = useState([]);
  const [dlg, setDlg] = useState(null);
  const [editP, setEditP] = useState(null);
  const [editM, setEditM] = useState(null);
  const [p, setP] = useState({ nom: "", cepage: "", surface_ha: "" });
  const [m, setM] = useState(() => EMPTY_M(millesime));
  const [v, setV] = useState({ parcelle_id: "", cuve_id: "", date: dateMillesime(millesime), poids_kg: "", volume_hl: "", densite_initiale: "", notes: "" });

  const load = useCallback(async () => {
    const [a, b, c, d, e] = await Promise.all([
      api.get("/parcelles", { params: { millesime } }),
      api.get("/maturites"),
      api.get("/cuves", { params: { millesime } }),
      api.get("/vendanges", { params: { millesime } }),
      api.get("/vinifications", { params: { millesime } }),
    ]);
    setParcelles(a.data);
    const ids = new Set(a.data.map((x) => x.id));
    setMaturites(b.data.filter((x) => ids.has(x.parcelle_id)));
    setCuves(c.data);
    setVendanges(d.data);
    setVinifications(e.data);
  }, [millesime]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    setV((x) => ({ ...x, date: dateMillesime(millesime), parcelle_id: "", cuve_id: "" }));
    setM((x) => ({ ...x, date: dateMillesime(millesime), parcelle_id: "" }));
  }, [millesime]);

  const saveParcelle = async () => {
    if (!p.nom || !p.cepage) return toast.error("Nom et cépage requis");
    const body = { nom: p.nom, cepage: p.cepage, surface_ha: num(p.surface_ha), millesime };
    try {
      if (editP) await api.put(`/parcelles/${editP.id}`, body);
      else await api.post("/parcelles", body);
      setDlg(null);
      toast.success(editP ? "Parcelle modifiée" : "Parcelle ajoutée");
      load();
    } catch (e) { toast.error(errMsg(e)); }
  };

  const saveMaturite = async () => {
    if (!m.parcelle_id) return toast.error("Choisir une parcelle");
    const body = {
      ...m, sucre_gl: num(m.sucre_gl), acidite_totale: num(m.acidite_totale), ph: num(m.ph),
      acide_malique: num(m.acide_malique), azote_assimilable: num(m.azote_assimilable),
    };
    try {
      if (editM) await api.put(`/maturites/${editM.id}`, body);
      else await api.post("/maturites", body);
      setDlg(null);
      toast.success("Contrôle de maturité enregistré");
      load();
    } catch (e) { toast.error(errMsg(e)); }
  };

  const saveVendange = async () => {
    if (!v.parcelle_id || !v.cuve_id || !v.volume_hl)
      return toast.error("Parcelle, cuve et volume requis");
    try {
      await api.post("/vendanges", {
        parcelle_id: v.parcelle_id, cuve_id: v.cuve_id, date: v.date, millesime,
        volume_hl: num(v.volume_hl), poids_kg: num(v.poids_kg),
        densite_initiale: num(v.densite_initiale), notes: v.notes || null,
      });
      setDlg(null);
      setV({ parcelle_id: "", cuve_id: "", date: dateMillesime(millesime), poids_kg: "", volume_hl: "", densite_initiale: "", notes: "" });
      toast.success("Vendange mise en cuve");
      load();
    } catch (e) { toast.error(errMsg(e)); }
  };

  const del = async (url, label) => {
    try { await api.delete(url); toast.success(`${label} supprimé`); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };

  const parcelleNom = (id) => parcelles.find((x) => x.id === id)?.nom || "—";
  const dispo = (c) => Math.round((c.capacite_hl - (c.volume_hl || 0)) * 100) / 100;
  const cuvesDispo = cuves.filter((c) => dispo(c) > 0);

  return (
    <div data-testid="vignoble-page">
      <div className="label-xs">Parcellaire & maturité · Millésime <span className="num">{millesime}</span></div>
      <h1 className="mt-2 text-4xl sm:text-5xl font-semibold tracking-tight">Vignoble</h1>

      <Tabs defaultValue="parcelles" className="mt-8">
        <TabsList data-testid="vignoble-tabs">
          <TabsTrigger value="parcelles" data-testid="tab-parcelles">Parcelles</TabsTrigger>
          <TabsTrigger value="maturite" data-testid="tab-maturite">Maturité</TabsTrigger>
          <TabsTrigger value="vendanges" data-testid="tab-vendanges">Vendanges</TabsTrigger>
          <TabsTrigger value="vinifications" data-testid="tab-vinifications">Vinifications</TabsTrigger>
        </TabsList>

        <TabsContent value="parcelles" className="mt-6">
          <Button data-testid="add-parcelle-button" className={`h-12 rounded-full px-5 ${btn}`}
            onClick={() => { setEditP(null); setP({ nom: "", cepage: "", surface_ha: "" }); setDlg("p"); }}>
            <Plus className="h-4 w-4 mr-2" /> Parcelle
          </Button>

          <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {parcelles.map((x) => (
              <div key={x.id} className="p-5 rounded-lg border border-border bg-card lift" data-testid={`parcelle-card-${x.nom}`}>
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="text-lg font-medium">{x.nom}</h3>
                    <p className="text-sm text-muted-foreground">{x.cepage} · <span className="num">{x.millesime}</span></p>
                  </div>
                  <Sprout className="h-4 w-4 text-[hsl(150,30%,55%)]" />
                </div>
                {x.surface_ha != null && <p className="mt-3 num text-sm">{x.surface_ha} ha</p>}
                <div className="mt-4 flex gap-4">
                  <button data-testid={`edit-parcelle-${x.nom}`}
                    onClick={() => { setEditP(x); setP({ nom: x.nom, cepage: x.cepage, surface_ha: x.surface_ha ?? "" }); setDlg("p"); }}
                    className="text-xs text-muted-foreground hover:text-foreground transition-colors flex items-center gap-1">
                    <Pencil className="h-3 w-3" /> Modifier
                  </button>
                  <button data-testid={`delete-parcelle-${x.nom}`} onClick={() => del(`/parcelles/${x.id}`, "Parcelle")}
                    className="text-xs text-muted-foreground hover:text-red-400 transition-colors flex items-center gap-1">
                    <Trash2 className="h-3 w-3" /> Supprimer
                  </button>
                </div>
              </div>
            ))}
            {parcelles.length === 0 && <p className="text-sm text-muted-foreground">Aucune parcelle pour ce millésime.</p>}
          </div>
        </TabsContent>

        <TabsContent value="maturite" className="mt-6">
          <Button data-testid="add-maturite-button" className={`h-12 rounded-full px-5 ${btn}`}
            onClick={() => { setEditM(null); setM(EMPTY_M); setDlg("m"); }}>
            <FlaskConical className="h-4 w-4 mr-2" /> Résultat labo
          </Button>

          <div className="mt-6 overflow-x-auto border border-border rounded-lg" data-testid="maturites-table">
            <table className="w-full text-sm">
              <thead className="bg-muted/50">
                <tr className="label-xs">
                  {["Date", "Parcelle", "Sucres", "TAV pot.", "pH", "Ac. tot.", "Malique", "N assim.", ""].map((h, i) => (
                    <th key={i} className="text-left px-3 py-3 whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {maturites.map((x) => (
                  <tr key={x.id} className="border-t border-border num">
                    <td className="px-3 py-3 whitespace-nowrap">{x.date}</td>
                    <td className="px-3 py-3 whitespace-nowrap font-sans">{parcelleNom(x.parcelle_id)}</td>
                    <td className="px-3 py-3">{x.sucre_gl ?? "—"}</td>
                    <td className="px-3 py-3 text-accent">{x.tav_potentiel ?? "—"}</td>
                    <td className="px-3 py-3">{x.ph ?? "—"}</td>
                    <td className="px-3 py-3">{x.acidite_totale ?? "—"}</td>
                    <td className="px-3 py-3">{x.acide_malique ?? "—"}</td>
                    <td className="px-3 py-3">{x.azote_assimilable ?? "—"}</td>
                    <td className="px-3 py-3">
                      <div className="flex gap-2">
                        <button data-testid={`edit-maturite-${x.id}`}
                          onClick={() => {
                            setEditM(x);
                            setM({
                              parcelle_id: x.parcelle_id, date: x.date, sucre_gl: x.sucre_gl ?? "",
                              acidite_totale: x.acidite_totale ?? "", ph: x.ph ?? "",
                              acide_malique: x.acide_malique ?? "", azote_assimilable: x.azote_assimilable ?? "",
                              laboratoire: x.laboratoire ?? "", notes: x.notes ?? "",
                            });
                            setDlg("m");
                          }}
                          className="text-muted-foreground hover:text-foreground transition-colors"><Pencil className="h-3.5 w-3.5" /></button>
                        <button data-testid={`delete-maturite-${x.id}`} onClick={() => del(`/maturites/${x.id}`, "Résultat")}
                          className="text-muted-foreground hover:text-red-400 transition-colors"><Trash2 className="h-3.5 w-3.5" /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {maturites.length === 0 && <p className="p-6 text-sm text-muted-foreground">Aucun résultat de laboratoire.</p>}
          </div>
        </TabsContent>

        <TabsContent value="vendanges" className="mt-6">
          <Button data-testid="add-vendange-button" className={`h-12 rounded-full px-5 ${btn}`} onClick={() => setDlg("v")}>
            <Plus className="h-4 w-4 mr-2" /> Mise en cuve
          </Button>

          <div className="mt-6 space-y-3" data-testid="vendanges-list">
            {vendanges.map((x) => (
              <div key={x.id} className="p-4 rounded-lg border border-border bg-card flex flex-wrap gap-x-8 gap-y-2 items-center">
                <span className="num text-sm">{x.date}</span>
                <span className="text-sm">{parcelleNom(x.parcelle_id)}</span>
                <span className="text-sm text-muted-foreground">→ {cuves.find((c) => c.id === x.cuve_id)?.nom || "cuve"}</span>
                <span className="num text-sm">{x.poids_kg != null ? `${x.poids_kg} kg` : "poids n.r."}</span>
                <span className="num text-sm text-accent">{x.volume_hl} hL</span>
                <button data-testid={`delete-vendange-${x.id}`} onClick={() => del(`/vendanges/${x.id}`, "Vendange")}
                  className="ml-auto text-muted-foreground hover:text-red-400 transition-colors"><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
            ))}
            {vendanges.length === 0 && <p className="text-sm text-muted-foreground">Aucune vendange enregistrée.</p>}
          </div>
        </TabsContent>

        <TabsContent value="vinifications" className="mt-6">
          <div className="space-y-3" data-testid="vinifications-list">
            {vinifications.map((v) => (
              <Link key={v.id} to={`/vinifications/${v.id}`} data-testid={`vinif-${v.id}`}
                className="lift block p-4 rounded-lg border border-border bg-card">
                <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
                  <span className="text-sm font-medium">{v.nom}</span>
                  <span className={`text-xs ${v.cloturee ? "text-muted-foreground" : "text-blue-400"}`}>
                    {v.cloturee ? "Clôturée" : "En cours"}
                  </span>
                  <span className="num text-sm text-accent">{v.volume_hl} hL</span>
                  <span className="num text-xs text-muted-foreground">
                    {v.date_debut} → {v.date_fin || "en cours"}
                  </span>
                  <ChevronRight className="ml-auto h-4 w-4 text-muted-foreground" />
                </div>
                <p className="mt-2 text-xs text-muted-foreground">
                  Parcours : {v.parcours.map((p) => `${p.cuve_nom} (${p.motif})`).join(" → ")}
                </p>
              </Link>
            ))}
            {vinifications.length === 0 && (
              <p className="text-sm text-muted-foreground">Aucun cycle de vinification pour ce millésime.</p>
            )}
          </div>
        </TabsContent>
      </Tabs>

      {/* Dialog parcelle */}
      <Dialog open={dlg === "p"} onOpenChange={(o) => setDlg(o ? "p" : null)}>
        <DialogContent className="bg-popover">
          <DialogHeader>
            <DialogTitle>{editP ? `Modifier ${editP.nom}` : "Nouvelle parcelle"}</DialogTitle>
            <DialogDescription>Millésime <span className="num">{millesime}</span></DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div><Label>Nom</Label><Input data-testid="parcelle-nom-input" value={p.nom} onChange={(e) => setP({ ...p, nom: e.target.value })} /></div>
            <div><Label>Cépage</Label><Input data-testid="parcelle-cepage-input" value={p.cepage} placeholder="Merlot" onChange={(e) => setP({ ...p, cepage: e.target.value })} /></div>
            <F label="Surface (ha)" data-testid="parcelle-surface-input" type="number" value={p.surface_ha} onChange={(e) => setP({ ...p, surface_ha: e.target.value })} />
          </div>
          <DialogFooter><Button data-testid="parcelle-submit-button" onClick={saveParcelle} className={btn}>Enregistrer</Button></DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Dialog maturité */}
      <Dialog open={dlg === "m"} onOpenChange={(o) => setDlg(o ? "m" : null)}>
        <DialogContent className="bg-popover max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Contrôle de maturité</DialogTitle>
            <DialogDescription>Résultats du laboratoire pour une parcelle.</DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div>
              <Label>Parcelle</Label>
              <Select value={m.parcelle_id} onValueChange={(val) => setM({ ...m, parcelle_id: val })}>
                <SelectTrigger data-testid="maturite-parcelle-select"><SelectValue placeholder="Choisir" /></SelectTrigger>
                <SelectContent className="bg-popover">
                  {parcelles.map((x) => <SelectItem key={x.id} value={x.id}>{x.nom} — {x.cepage}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <F label="Date" data-testid="maturite-date-input" type="date" max={todayStr()} value={m.date} onChange={(e) => setM({ ...m, date: e.target.value })} />
            <div className="grid grid-cols-2 gap-3">
              <F label="Sucres (g/L)" data-testid="maturite-sucre-input" type="number" value={m.sucre_gl} onChange={(e) => setM({ ...m, sucre_gl: e.target.value })} />
              <F label="Acidité tot. (g/L H₂SO₄)" type="number" value={m.acidite_totale} onChange={(e) => setM({ ...m, acidite_totale: e.target.value })} />
              <F label="pH" type="number" value={m.ph} onChange={(e) => setM({ ...m, ph: e.target.value })} />
              <F label="Ac. malique (g/L)" type="number" value={m.acide_malique} onChange={(e) => setM({ ...m, acide_malique: e.target.value })} />
              <F label="Azote assim. (mg/L)" type="number" value={m.azote_assimilable} onChange={(e) => setM({ ...m, azote_assimilable: e.target.value })} />
              <div><Label className="text-xs text-muted-foreground">Laboratoire</Label><Input value={m.laboratoire} onChange={(e) => setM({ ...m, laboratoire: e.target.value })} /></div>
            </div>
            <div><Label className="text-xs text-muted-foreground">Notes</Label><Textarea value={m.notes} onChange={(e) => setM({ ...m, notes: e.target.value })} /></div>
          </div>
          <DialogFooter><Button data-testid="maturite-submit-button" onClick={saveMaturite} className={btn}>Enregistrer</Button></DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Dialog vendange */}
      <Dialog open={dlg === "v"} onOpenChange={(o) => setDlg(o ? "v" : null)}>
        <DialogContent className="bg-popover max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Vendange & mise en cuve</DialogTitle>
            <DialogDescription>Millésime <span className="num">{millesime}</span> · seules les cuves avec de la place sont proposées.</DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div>
              <Label>Parcelle</Label>
              <Select value={v.parcelle_id} onValueChange={(val) => setV({ ...v, parcelle_id: val })}>
                <SelectTrigger data-testid="vendange-parcelle-select"><SelectValue placeholder="Choisir" /></SelectTrigger>
                <SelectContent className="bg-popover">
                  {parcelles.map((x) => <SelectItem key={x.id} value={x.id}>{x.nom} — {x.cepage}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>Cuve</Label>
              <Select value={v.cuve_id} onValueChange={(val) => setV({ ...v, cuve_id: val })}>
                <SelectTrigger data-testid="vendange-cuve-select"><SelectValue placeholder="Choisir" /></SelectTrigger>
                <SelectContent className="bg-popover">
                  {cuvesDispo.map((x) => (
                    <SelectItem key={x.id} value={x.id}>{x.nom} — {dispo(x)} hL libres</SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {cuvesDispo.length === 0 && (
                <p className="mt-2 text-xs text-red-400" data-testid="no-cuve-dispo">
                  Toutes les cuves sont pleines. Videz-en une (mise en bouteille) ou créez une cuve.
                </p>
              )}
            </div>
            <F label="Date" data-testid="vendange-date-input" type="date" max={todayStr()} value={v.date} onChange={(e) => setV({ ...v, date: e.target.value })} />
            <div className="grid grid-cols-2 gap-3">
              <F label="Volume (hL)" data-testid="vendange-volume-input" type="number" value={v.volume_hl} onChange={(e) => setV({ ...v, volume_hl: e.target.value })} />
              <F label="Poids (kg) — optionnel" data-testid="vendange-poids-input" type="number" value={v.poids_kg} onChange={(e) => setV({ ...v, poids_kg: e.target.value })} />
              <F label="Densité initiale" data-testid="vendange-densite-input" type="number" value={v.densite_initiale} placeholder="1092" onChange={(e) => setV({ ...v, densite_initiale: e.target.value })} />
            </div>
            <div><Label className="text-xs text-muted-foreground">Notes</Label><Textarea value={v.notes} onChange={(e) => setV({ ...v, notes: e.target.value })} /></div>
          </div>
          <DialogFooter><Button data-testid="vendange-submit-button" onClick={saveVendange} className={btn}>Encuver</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
