import { useCallback, useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import {
  ArrowLeft, Plus, AlertTriangle, FlaskConical, Wrench, Wine, Trash2, Pencil, Info,
  ArrowRightLeft, History, ChevronDown,
} from "lucide-react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from "recharts";
import { toast } from "sonner";
import { api, STATUTS, OP_LABELS, today, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogTrigger, DialogFooter,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const num = (x) => (x === "" || x == null ? null : parseFloat(x));
const btn = "bg-primary hover:bg-[hsl(344,64%,42%)] text-primary-foreground hover:text-white transition-colors";
const TRANSFERT = ["soutirage", "decuvage", "pressurage", "assemblage", "filtration"];

const EMPTY_ANA = { date: today(), tav: "", sucres_residuels: "", acidite_totale: "", acidite_volatile: "", ph: "", acide_malique: "", so2_libre: "", so2_total: "", laboratoire: "", notes: "" };
const EMPTY_OPE = { date: today(), type: "remontage", duree_min: "", produit: "", dose: "", volume_hl: "", perte_lies_hl: "", cuve_destination_id: "", operateur: "", notes: "" };

const F = ({ label, ...p }) => (
  <div>
    <Label className="text-xs text-muted-foreground">{label}</Label>
    <Input className="num" {...p} />
  </div>
);

const HistoRow = ({ v }) => {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState(null);
  const toggle = async () => {
    setOpen(!open);
    if (!detail) {
      const { data } = await api.get(`/vinifications/${v.id}`);
      setDetail(data);
    }
  };
  return (
    <div className="border border-border rounded-lg bg-card" data-testid={`histo-vinif-${v.id}`}>
      <button onClick={toggle} data-testid={`histo-toggle-${v.id}`}
        className="w-full p-4 flex items-center justify-between gap-3 text-left hover:bg-muted/40 transition-colors rounded-lg">
        <div>
          <div className="text-sm font-medium">{v.nom}</div>
          <div className="num text-xs text-muted-foreground mt-1">
            {v.date_debut} → {v.date_fin || "en cours"} · {v.cloturee ? "clôturée" : "en cours"}
          </div>
        </div>
        <ChevronDown className={`h-4 w-4 shrink-0 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && detail && (
        <div className="px-4 pb-4 space-y-3 text-xs">
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-muted-foreground">
            <span>Relevés : <span className="num text-foreground">{detail.releves.length}</span></span>
            <span>Analyses : <span className="num text-foreground">{detail.analyses.length}</span></span>
            <span>Opérations : <span className="num text-foreground">{detail.operations.length}</span></span>
            <span>Bouteilles : <span className="num text-accent">
              {detail.embouteillages.reduce((s, e) => s + e.nb_bouteilles, 0)}</span></span>
          </div>
          <div className="text-muted-foreground">
            Parcours : {v.parcours.map((p) => `${p.cuve_nom} (${p.motif})`).join(" → ")}
          </div>
        </div>
      )}
    </div>
  );
};

export default function CuveDetail() {
  const { id } = useParams();
  const [d, setD] = useState(null);
  const [cuves, setCuves] = useState([]);
  const [dlg, setDlg] = useState(null);
  const [rel, setRel] = useState({ date: today(), densite: "", temperature: "", notes: "" });
  const [ana, setAna] = useState(EMPTY_ANA);
  const [editAna, setEditAna] = useState(null);
  const [ope, setOpe] = useState(EMPTY_OPE);
  const [emb, setEmb] = useState({ date: today(), nb_bouteilles: "", format_l: "0.75", lot: "" });

  const load = useCallback(async () => {
    const [a, b] = await Promise.all([api.get(`/cuves/${id}`), api.get("/cuves")]);
    setD(a.data);
    setCuves(b.data);
  }, [id]);
  useEffect(() => { load(); }, [load]);

  if (!d) return <div className="h-64 rounded-lg bg-muted animate-pulse" />;
  const c = d.cuve;
  const st = STATUTS[c.statut] || STATUTS.vide;
  const vide = !c.vinification_id && !(c.volume_hl > 0);
  const chart = d.releves.map((r) => ({ date: r.date.slice(5), densite: r.densite, temperature: r.temperature }));

  const autres = cuves.filter((x) => x.id !== id && (x.capacite_hl - (x.volume_hl || 0)) > 0);
  const transfert = TRANSFERT.includes(ope.type);
  const volTransfere = Math.round(((c.volume_hl || 0) - (num(ope.perte_lies_hl) || 0)) * 100) / 100;

  const saveReleve = async () => {
    if (!rel.densite || !rel.temperature) return toast.error("Densité et température requises");
    try {
      await api.post("/releves", { cuve_id: id, ...rel, densite: num(rel.densite), temperature: num(rel.temperature) });
      setDlg(null); setRel({ date: today(), densite: "", temperature: "", notes: "" });
      toast.success("Relevé enregistré"); load();
    } catch (e) { toast.error(errMsg(e)); }
  };

  const saveAnalyse = async () => {
    const body = {
      cuve_id: id, date: ana.date, laboratoire: ana.laboratoire || null, notes: ana.notes || null,
      tav: num(ana.tav), sucres_residuels: num(ana.sucres_residuels), acidite_totale: num(ana.acidite_totale),
      acidite_volatile: num(ana.acidite_volatile), ph: num(ana.ph), acide_malique: num(ana.acide_malique),
      so2_libre: num(ana.so2_libre), so2_total: num(ana.so2_total),
    };
    try {
      if (editAna) await api.put(`/analyses/${editAna.id}`, body);
      else await api.post("/analyses", body);
      setDlg(null); setEditAna(null); setAna(EMPTY_ANA);
      toast.success("Analyse enregistrée"); load();
    } catch (e) { toast.error(errMsg(e)); }
  };

  const openAnalyse = (a) => {
    setEditAna(a || null);
    setAna(a ? {
      date: a.date, tav: a.tav ?? "", sucres_residuels: a.sucres_residuels ?? "",
      acidite_totale: a.acidite_totale ?? "", acidite_volatile: a.acidite_volatile ?? "",
      ph: a.ph ?? "", acide_malique: a.acide_malique ?? "", so2_libre: a.so2_libre ?? "",
      so2_total: a.so2_total ?? "", laboratoire: a.laboratoire ?? "", notes: a.notes ?? "",
    } : EMPTY_ANA);
    setDlg("ana");
  };

  const saveOperation = async () => {
    try {
      await api.post("/operations", {
        cuve_id: id, date: ope.date, type: ope.type, produit: ope.produit || null, dose: ope.dose || null,
        operateur: ope.operateur || null, notes: ope.notes || null, duree_min: num(ope.duree_min),
        volume_hl: num(ope.volume_hl), perte_lies_hl: num(ope.perte_lies_hl),
        cuve_destination_id: transfert && ope.cuve_destination_id ? ope.cuve_destination_id : null,
      });
      setDlg(null); setOpe(EMPTY_OPE);
      toast.success(transfert && ope.cuve_destination_id ? "Transfert enregistré" : "Opération enregistrée");
      load();
    } catch (e) { toast.error(errMsg(e)); }
  };

  const saveEmb = async () => {
    if (!emb.nb_bouteilles) return toast.error("Nombre de bouteilles requis");
    try {
      await api.post("/embouteillages", {
        cuve_id: id, date: emb.date, nb_bouteilles: parseInt(emb.nb_bouteilles),
        format_l: parseFloat(emb.format_l), lot: emb.lot || null,
      });
      setDlg(null);
      toast.success("Mise en bouteille déclarée — cycle clôturé, cuve disponible");
      load();
    } catch (e) { toast.error(errMsg(e)); }
  };

  const setStatut = async (statut) => {
    try {
      await api.put(`/cuves/${id}`, { statut });
      toast.success("Statut mis à jour"); load();
    } catch (e) { toast.error(errMsg(e)); }
  };

  return (
    <div data-testid="cuve-detail-page">
      <Link to="/cuves" data-testid="back-link" className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground transition-colors">
        <ArrowLeft className="h-4 w-4" /> Toutes les cuves
      </Link>

      <div className="mt-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="label-xs">{c.materiau} · <span className="num">{c.capacite_hl}</span> hL {c.cepage ? `· ${c.cepage}` : ""} {c.millesime ? `· ${c.millesime}` : ""}</div>
          <h1 className="mt-2 text-4xl sm:text-5xl font-semibold tracking-tight">{c.nom}</h1>
          <div className="mt-3 flex items-center gap-2">
            <span className={`h-2 w-2 rounded-full ${st.dot}`} />
            <span className={`text-sm ${st.color}`} data-testid="cuve-statut">{st.label}</span>
          </div>
          {d.vinification && (
            <p className="mt-2 text-sm text-muted-foreground" data-testid="cycle-courant">
              Cycle en cours : <span className="text-foreground">{d.vinification.nom}</span>
              {d.vinification.parcours.length > 1 && (
                <span className="text-xs"> · {d.vinification.parcours.map((p) => p.cuve_nom).join(" → ")}</span>
              )}
            </p>
          )}
        </div>
        {!vide && (
          <div className="w-full sm:w-56">
            <Label className="text-xs text-muted-foreground">Changer le statut</Label>
            <Select value={c.statut} onValueChange={setStatut}>
              <SelectTrigger data-testid="statut-select"><SelectValue /></SelectTrigger>
              <SelectContent className="bg-popover">
                {Object.entries(STATUTS).filter(([k]) => k !== "embouteille").map(([k, v]) => (
                  <SelectItem key={k} value={k}>{v.label}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}
      </div>

      {vide ? (
        <div className="mt-6 p-6 rounded-lg border border-border bg-card" data-testid="cuve-vide-banner">
          <h3 className="text-xl font-medium">Cuve vide et disponible</h3>
          <p className="mt-2 text-sm text-muted-foreground leading-relaxed">
            Enregistrez une vendange depuis l'onglet Vignoble (ou un soutirage entrant depuis une autre cuve)
            pour ouvrir un nouveau cycle de vinification. Les cycles précédents restent consultables ci-dessous.
          </p>
          <Link to="/vignoble" data-testid="go-vignoble-link"
            className="mt-4 inline-flex items-center gap-2 text-sm text-[hsl(344,64%,62%)] hover:underline">
            Aller au vignoble <ArrowRightLeft className="h-3.5 w-3.5" />
          </Link>
          <div className="mt-6 border-t border-border pt-5">
            <p className="text-sm text-muted-foreground">
              Vous pouvez aussi démarrer directement le suivi (un cycle sera ouvert automatiquement) :
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button data-testid="quick-releve-button" onClick={() => setDlg("rel")} className={`h-12 rounded-full px-5 ${btn}`}>
                <Plus className="h-4 w-4 mr-2" />Relevé
              </Button>
              <Button data-testid="quick-operation-button" variant="outline" onClick={() => setDlg("ope")} className="h-12 rounded-full px-5 hover:bg-muted transition-colors">
                <Wrench className="h-4 w-4 mr-2" />Opération
              </Button>
              <Button data-testid="quick-analyse-button" variant="outline" onClick={() => openAnalyse(null)} className="h-12 rounded-full px-5 hover:bg-muted transition-colors">
                <FlaskConical className="h-4 w-4 mr-2" />Analyse
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <>
          <div className="mt-6 grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              ["Volume", `${c.volume_hl || 0}`, "hL"],
              ["Densité", d.releves.length ? d.releves[d.releves.length - 1].densite.toFixed(0) : "—", ""],
              ["TAV estimé", d.tav_estime != null ? d.tav_estime : "—", "%"],
              ["Pertes de lies", d.pertes_lies_hl, "hL"],
            ].map(([l, v, u]) => (
              <div key={l} className="p-4 sm:p-5 border border-border rounded-lg bg-card">
                <div className="label-xs">{l}</div>
                <div className="mt-2 num text-2xl">{v}<span className="text-xs text-muted-foreground ml-1">{u}</span></div>
              </div>
            ))}
          </div>

          {d.alertes.length > 0 && (
            <div className="mt-6 space-y-3" data-testid="cuve-alertes">
              {d.alertes.map((a, i) => (
                <div key={i} className={`p-4 rounded-lg border flex gap-3 ${
                  a.niveau === "danger" ? "border-red-500/40 bg-red-500/10"
                    : a.niveau === "warning" ? "border-amber-500/40 bg-amber-500/10"
                    : "border-blue-500/40 bg-blue-500/10"}`}>
                  {a.niveau === "info" ? <Info className="h-4 w-4 mt-0.5 shrink-0" /> : <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />}
                  <div>
                    <div className="text-sm font-medium">{a.titre}</div>
                    <p className="text-sm text-muted-foreground mt-1 leading-relaxed">{a.message}</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      <div className="mt-6 flex flex-wrap gap-2">
            <Dialog open={dlg === "rel"} onOpenChange={(o) => setDlg(o ? "rel" : null)}>
              <DialogTrigger asChild>
                <Button data-testid="add-releve-button" className={`h-12 rounded-full px-5 ${btn}`}><Plus className="h-4 w-4 mr-2" />Relevé</Button>
              </DialogTrigger>
              <DialogContent className="bg-popover">
                <DialogHeader>
                  <DialogTitle>Relevé quotidien</DialogTitle>
                  <DialogDescription>Densité et température du jour pour {c.nom}.</DialogDescription>
                </DialogHeader>
                <div className="space-y-4">
                  <F label="Date" data-testid="releve-date-input" type="date" max={today()} value={rel.date} onChange={(e) => setRel({ ...rel, date: e.target.value })} />
                  <F label="Densité" data-testid="releve-densite-input" type="number" placeholder="1045" value={rel.densite} onChange={(e) => setRel({ ...rel, densite: e.target.value })} />
                  <F label="Température (°C)" data-testid="releve-temperature-input" type="number" placeholder="26.5" value={rel.temperature} onChange={(e) => setRel({ ...rel, temperature: e.target.value })} />
                  <div><Label className="text-xs text-muted-foreground">Notes</Label><Textarea value={rel.notes} onChange={(e) => setRel({ ...rel, notes: e.target.value })} /></div>
                </div>
                <DialogFooter><Button data-testid="releve-submit-button" onClick={saveReleve} className={btn}>Enregistrer</Button></DialogFooter>
              </DialogContent>
            </Dialog>

            <Dialog open={dlg === "ope"} onOpenChange={(o) => { setDlg(o ? "ope" : null); if (!o) setOpe(EMPTY_OPE); }}>
              <DialogTrigger asChild>
                <Button data-testid="add-operation-button" variant="outline" className="h-12 rounded-full px-5 hover:bg-muted transition-colors"><Wrench className="h-4 w-4 mr-2" />Opération</Button>
              </DialogTrigger>
              <DialogContent className="bg-popover max-h-[85vh] overflow-y-auto">
                <DialogHeader>
                  <DialogTitle>Opération de cave</DialogTitle>
                  <DialogDescription>Remontage, ajout de produit, soutirage avec transfert de cuve…</DialogDescription>
                </DialogHeader>
                <div className="space-y-4">
                  <div>
                    <Label className="text-xs text-muted-foreground">Type</Label>
                    <Select value={ope.type} onValueChange={(v) => setOpe({ ...ope, type: v })}>
                      <SelectTrigger data-testid="operation-type-select"><SelectValue /></SelectTrigger>
                      <SelectContent className="bg-popover max-h-72">
                        {Object.entries(OP_LABELS).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </div>
                  <F label="Date" data-testid="operation-date-input" type="date" max={today()} value={ope.date} onChange={(e) => setOpe({ ...ope, date: e.target.value })} />
                  <div className="grid grid-cols-2 gap-3">
                    <F label="Durée (min)" type="number" value={ope.duree_min} onChange={(e) => setOpe({ ...ope, duree_min: e.target.value })} />
                    <F label="Volume (hL)" type="number" value={ope.volume_hl} onChange={(e) => setOpe({ ...ope, volume_hl: e.target.value })} />
                    <div><Label className="text-xs text-muted-foreground">Produit</Label><Input data-testid="operation-produit-input" value={ope.produit} onChange={(e) => setOpe({ ...ope, produit: e.target.value })} /></div>
                    <div><Label className="text-xs text-muted-foreground">Dose</Label><Input value={ope.dose} placeholder="20 g/hL" onChange={(e) => setOpe({ ...ope, dose: e.target.value })} /></div>
                    <F label="Perte de lies (hL)" data-testid="operation-perte-input" type="number" value={ope.perte_lies_hl} onChange={(e) => setOpe({ ...ope, perte_lies_hl: e.target.value })} />
                    <div><Label className="text-xs text-muted-foreground">Opérateur</Label><Input value={ope.operateur} onChange={(e) => setOpe({ ...ope, operateur: e.target.value })} /></div>
                  </div>

                  {transfert && (
                    <div className="p-4 rounded-lg border border-border bg-muted/30 space-y-3" data-testid="transfert-block">
                      <div className="flex items-center gap-2 text-sm">
                        <ArrowRightLeft className="h-4 w-4 text-accent" /> Transfert vers une autre cuve (optionnel)
                      </div>
                      <Select value={ope.cuve_destination_id} onValueChange={(v) => setOpe({ ...ope, cuve_destination_id: v })}>
                        <SelectTrigger data-testid="operation-destination-select"><SelectValue placeholder="Cuve de destination" /></SelectTrigger>
                        <SelectContent className="bg-popover">
                          {autres.map((x) => (
                            <SelectItem key={x.id} value={x.id}>
                              {x.nom} — {Math.round((x.capacite_hl - (x.volume_hl || 0)) * 100) / 100} hL libres
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      {ope.cuve_destination_id && (
                        <p className="text-xs text-muted-foreground" data-testid="transfert-preview">
                          <span className="num">{c.volume_hl}</span> hL − <span className="num">{num(ope.perte_lies_hl) || 0}</span> hL de lies
                          = <span className="num text-accent">{volTransfere}</span> hL transférés.{" "}
                          {c.nom} sera vidée et le cycle se poursuivra dans la cuve de destination.
                        </p>
                      )}
                    </div>
                  )}

                  <div><Label className="text-xs text-muted-foreground">Notes</Label><Textarea value={ope.notes} onChange={(e) => setOpe({ ...ope, notes: e.target.value })} /></div>
                </div>
                <DialogFooter><Button data-testid="operation-submit-button" onClick={saveOperation} className={btn}>Enregistrer</Button></DialogFooter>
              </DialogContent>
            </Dialog>

            <Dialog open={dlg === "ana"} onOpenChange={(o) => { setDlg(o ? "ana" : null); if (!o) setEditAna(null); }}>
              <DialogTrigger asChild>
                <Button data-testid="add-analyse-button" variant="outline" onClick={() => openAnalyse(null)} className="h-12 rounded-full px-5 hover:bg-muted transition-colors"><FlaskConical className="h-4 w-4 mr-2" />Analyse</Button>
              </DialogTrigger>
              <DialogContent className="bg-popover max-h-[85vh] overflow-y-auto">
                <DialogHeader>
                  <DialogTitle>{editAna ? "Modifier l'analyse" : "Résultat de laboratoire"}</DialogTitle>
                  <DialogDescription>Analyse ponctuelle sur la cuve {c.nom}.</DialogDescription>
                </DialogHeader>
                <div className="space-y-4">
                  <F label="Date" data-testid="analyse-date-input" type="date" max={today()} value={ana.date} onChange={(e) => setAna({ ...ana, date: e.target.value })} />
                  <div className="grid grid-cols-2 gap-3">
                    <F label="TAV (%vol)" data-testid="analyse-tav-input" type="number" value={ana.tav} onChange={(e) => setAna({ ...ana, tav: e.target.value })} />
                    <F label="Sucres rés. (g/L)" data-testid="analyse-sucres-input" type="number" value={ana.sucres_residuels} onChange={(e) => setAna({ ...ana, sucres_residuels: e.target.value })} />
                    <F label="Acidité tot. (g/L)" type="number" value={ana.acidite_totale} onChange={(e) => setAna({ ...ana, acidite_totale: e.target.value })} />
                    <F label="Acidité vol. (g/L)" type="number" value={ana.acidite_volatile} onChange={(e) => setAna({ ...ana, acidite_volatile: e.target.value })} />
                    <F label="pH" type="number" value={ana.ph} onChange={(e) => setAna({ ...ana, ph: e.target.value })} />
                    <F label="Ac. malique (g/L)" data-testid="analyse-malique-input" type="number" value={ana.acide_malique} onChange={(e) => setAna({ ...ana, acide_malique: e.target.value })} />
                    <F label="SO₂ libre (mg/L)" type="number" value={ana.so2_libre} onChange={(e) => setAna({ ...ana, so2_libre: e.target.value })} />
                    <F label="SO₂ total (mg/L)" type="number" value={ana.so2_total} onChange={(e) => setAna({ ...ana, so2_total: e.target.value })} />
                  </div>
                  <div><Label className="text-xs text-muted-foreground">Laboratoire</Label><Input value={ana.laboratoire} onChange={(e) => setAna({ ...ana, laboratoire: e.target.value })} /></div>
                </div>
                <DialogFooter><Button data-testid="analyse-submit-button" onClick={saveAnalyse} className={btn}>Enregistrer</Button></DialogFooter>
              </DialogContent>
            </Dialog>

            {!vide && <Dialog open={dlg === "emb"} onOpenChange={(o) => setDlg(o ? "emb" : null)}>
              <DialogTrigger asChild>
                <Button data-testid="add-embouteillage-button" variant="outline" className="h-12 rounded-full px-5 hover:bg-muted transition-colors"><Wine className="h-4 w-4 mr-2" />Mise en bouteille</Button>
              </DialogTrigger>
              <DialogContent className="bg-popover">
                <DialogHeader>
                  <DialogTitle>Déclaration de mise en bouteille</DialogTitle>
                  <DialogDescription>Clôture le cycle de vinification ; la cuve sera vidée et disponible.</DialogDescription>
                </DialogHeader>
                <div className="space-y-4">
                  <F label="Date" data-testid="embouteillage-date-input" type="date" max={today()} value={emb.date} onChange={(e) => setEmb({ ...emb, date: e.target.value })} />
                  <F label="Nombre de bouteilles" data-testid="emb-nb-input" type="number" value={emb.nb_bouteilles} onChange={(e) => setEmb({ ...emb, nb_bouteilles: e.target.value })} />
                  <F label="Format (L)" type="number" value={emb.format_l} onChange={(e) => setEmb({ ...emb, format_l: e.target.value })} />
                  <div><Label className="text-xs text-muted-foreground">N° de lot</Label><Input value={emb.lot} onChange={(e) => setEmb({ ...emb, lot: e.target.value })} /></div>
                </div>
                <DialogFooter><Button data-testid="emb-submit-button" onClick={saveEmb} className={btn}>Déclarer</Button></DialogFooter>
              </DialogContent>
            </Dialog>}
      </div>

      <Tabs defaultValue={vide ? "historique" : "courbe"} className="mt-8">
        <TabsList data-testid="cuve-tabs" className="w-full sm:w-auto overflow-x-auto justify-start">
          <TabsTrigger value="courbe" data-testid="tab-courbe">Courbe</TabsTrigger>
          <TabsTrigger value="releves" data-testid="tab-releves">Relevés</TabsTrigger>
          <TabsTrigger value="operations" data-testid="tab-operations">Opérations</TabsTrigger>
          <TabsTrigger value="analyses" data-testid="tab-analyses">Analyses</TabsTrigger>
          <TabsTrigger value="historique" data-testid="tab-historique">Historique</TabsTrigger>
        </TabsList>

        <TabsContent value="courbe" className="mt-6">
          <div className="p-4 rounded-lg border border-border bg-card" data-testid="fermentation-chart">
            {chart.length < 2 ? (
              <p className="py-16 text-center text-sm text-muted-foreground">
                Au moins deux relevés du cycle en cours sont nécessaires pour tracer la courbe.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height={300}>
                <LineChart data={chart} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                  <CartesianGrid stroke="hsl(240 4% 16%)" vertical={false} />
                  <XAxis dataKey="date" stroke="hsl(240 5% 55%)" fontSize={11} />
                  <YAxis yAxisId="d" domain={["dataMin - 5", "dataMax + 5"]} stroke="hsl(344 64% 55%)" fontSize={11} />
                  <YAxis yAxisId="t" orientation="right" stroke="hsl(217 91% 60%)" fontSize={11} />
                  <Tooltip contentStyle={{ background: "hsl(240 5% 9%)", border: "1px solid hsl(240 4% 16%)", borderRadius: 8, fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line yAxisId="d" type="monotone" dataKey="densite" name="Densité" stroke="hsl(344 64% 55%)" strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
                  <Line yAxisId="t" type="monotone" dataKey="temperature" name="Température °C" stroke="hsl(217 91% 60%)" strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </TabsContent>

        <TabsContent value="releves" className="mt-6">
          <div className="border border-border rounded-lg overflow-x-auto" data-testid="releves-table">
            <table className="w-full text-sm">
              <thead className="bg-muted/50"><tr className="label-xs">
                <th className="text-left px-3 py-3">Date</th><th className="text-left px-3 py-3">Densité</th>
                <th className="text-left px-3 py-3">Temp.</th><th className="text-left px-3 py-3">Notes</th><th /></tr></thead>
              <tbody>
                {[...d.releves].reverse().map((r) => (
                  <tr key={r.id} className="border-t border-border num">
                    <td className="px-3 py-3 whitespace-nowrap">{r.date}</td>
                    <td className="px-3 py-3">{r.densite}</td>
                    <td className="px-3 py-3">{r.temperature} °C</td>
                    <td className="px-3 py-3 font-sans text-muted-foreground">{r.notes || "—"}</td>
                    <td className="px-3 py-3">
                      <button data-testid={`delete-releve-${r.id}`} onClick={async () => { await api.delete(`/releves/${r.id}`); load(); }}
                        className="text-muted-foreground hover:text-red-400 transition-colors"><Trash2 className="h-3.5 w-3.5" /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {d.releves.length === 0 && <p className="p-6 text-sm text-muted-foreground">Aucun relevé pour le cycle en cours.</p>}
          </div>
        </TabsContent>

        <TabsContent value="operations" className="mt-6">
          <div className="space-y-3" data-testid="operations-list">
            {d.operations.map((o) => (
              <div key={o.id} className="p-4 rounded-lg border border-border bg-card">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="text-sm font-medium">{OP_LABELS[o.type] || o.type}</div>
                    <div className="num text-xs text-muted-foreground mt-1">{o.date}{o.operateur ? ` · ${o.operateur}` : ""}</div>
                  </div>
                  <button data-testid={`delete-operation-${o.id}`} onClick={async () => { await api.delete(`/operations/${o.id}`); load(); }}
                    className="text-muted-foreground hover:text-red-400 transition-colors"><Trash2 className="h-3.5 w-3.5" /></button>
                </div>
                <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-muted-foreground">
                  {o.produit && <span>Produit : <span className="text-foreground">{o.produit}</span></span>}
                  {o.dose && <span>Dose : <span className="num text-foreground">{o.dose}</span></span>}
                  {o.duree_min != null && <span>Durée : <span className="num text-foreground">{o.duree_min} min</span></span>}
                  {o.volume_hl != null && <span>Volume : <span className="num text-foreground">{o.volume_hl} hL</span></span>}
                  {o.perte_lies_hl != null && <span>Lies : <span className="num text-accent">{o.perte_lies_hl} hL</span></span>}
                  {o.volume_transfere_hl != null && (
                    <span>Transféré : <span className="num text-accent">{o.volume_transfere_hl} hL</span>
                      {" vers "}{cuves.find((x) => x.id === o.cuve_destination_id)?.nom || "autre cuve"}</span>
                  )}
                </div>
                {o.notes && <p className="mt-2 text-sm text-muted-foreground leading-relaxed">{o.notes}</p>}
              </div>
            ))}
            {d.operations.length === 0 && <p className="text-sm text-muted-foreground">Aucune opération pour le cycle en cours.</p>}
          </div>
        </TabsContent>

        <TabsContent value="analyses" className="mt-6">
          <div className="border border-border rounded-lg overflow-x-auto" data-testid="analyses-table">
            <table className="w-full text-sm">
              <thead className="bg-muted/50"><tr className="label-xs">
                {["Date", "TAV", "Sucres rés.", "Ac. tot.", "Ac. vol.", "pH", "Malique", "SO₂ libre", "SO₂ tot.", ""].map((h, i) => (
                  <th key={i} className="text-left px-3 py-3 whitespace-nowrap">{h}</th>))}
              </tr></thead>
              <tbody>
                {d.analyses.map((a) => (
                  <tr key={a.id} className="border-t border-border num">
                    <td className="px-3 py-3 whitespace-nowrap">{a.date}</td>
                    <td className="px-3 py-3 text-accent">{a.tav ?? "—"}</td>
                    <td className="px-3 py-3">{a.sucres_residuels ?? "—"}</td>
                    <td className="px-3 py-3">{a.acidite_totale ?? "—"}</td>
                    <td className="px-3 py-3">{a.acidite_volatile ?? "—"}</td>
                    <td className="px-3 py-3">{a.ph ?? "—"}</td>
                    <td className="px-3 py-3">{a.acide_malique ?? "—"}</td>
                    <td className="px-3 py-3">{a.so2_libre ?? "—"}</td>
                    <td className="px-3 py-3">{a.so2_total ?? "—"}</td>
                    <td className="px-3 py-3">
                      <div className="flex gap-2">
                        <button data-testid={`edit-analyse-${a.id}`} onClick={() => openAnalyse(a)}
                          className="text-muted-foreground hover:text-foreground transition-colors"><Pencil className="h-3.5 w-3.5" /></button>
                        <button data-testid={`delete-analyse-${a.id}`}
                          onClick={async () => { await api.delete(`/analyses/${a.id}`); toast.success("Analyse supprimée"); load(); }}
                          className="text-muted-foreground hover:text-red-400 transition-colors"><Trash2 className="h-3.5 w-3.5" /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {d.analyses.length === 0 && (
              <div className="p-6 flex flex-col sm:flex-row gap-6 items-center">
                <img src="https://images.unsplash.com/photo-1662738221889-2344690f7dc1" alt="Analyse en laboratoire"
                  className="w-full sm:w-40 h-32 object-cover rounded-md opacity-70" />
                <p className="text-sm text-muted-foreground">Aucun résultat de laboratoire pour le cycle en cours.</p>
              </div>
            )}
          </div>
        </TabsContent>

        <TabsContent value="historique" className="mt-6">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <History className="h-4 w-4" /> Cycles de vinification passés dans cette cuve
          </div>
          <div className="mt-4 space-y-3" data-testid="historique-list">
            {d.historique_vinifications.map((v) => <HistoRow key={v.id} v={v} />)}
            {d.historique_vinifications.length === 0 && (
              <p className="text-sm text-muted-foreground">Aucun cycle antérieur pour cette cuve.</p>
            )}
          </div>

          {d.embouteillages.length > 0 && (
            <div className="mt-8" data-testid="embouteillages-list">
              <h2 className="text-2xl font-medium tracking-tight">Mises en bouteille</h2>
              <div className="mt-4 space-y-3">
                {d.embouteillages.map((e) => (
                  <div key={e.id} className="p-4 rounded-lg border border-border bg-card flex flex-wrap gap-x-8 gap-y-2">
                    <span className="num text-sm">{e.date}</span>
                    <span className="num text-sm text-accent">{e.nb_bouteilles} bt</span>
                    <span className="num text-sm">{e.format_l} L</span>
                    <span className="num text-sm">{e.volume_hl} hL</span>
                    {e.lot && <span className="text-sm text-muted-foreground">Lot {e.lot}</span>}
                  </div>
                ))}
              </div>
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
