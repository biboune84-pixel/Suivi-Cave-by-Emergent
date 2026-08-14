import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft, Gauge, Thermometer, FlaskConical, Wrench, Wine, Grape, History,
} from "lucide-react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from "recharts";
import { api, OP_LABELS, STATUTS } from "@/lib/api";

const Stat = ({ label, value, unit }) => (
  <div className="p-4 sm:p-5 border border-border rounded-lg bg-card">
    <div className="label-xs">{label}</div>
    <div className="mt-2 num text-2xl">
      {value}
      {unit && <span className="text-xs text-muted-foreground ml-1">{unit}</span>}
    </div>
  </div>
);

const Section = ({ icon: Icon, titre, children, testid }) => (
  <section className="mt-10" data-testid={testid}>
    <h2 className="flex items-center gap-2 text-2xl font-medium tracking-tight">
      <Icon className="h-4 w-4 text-[hsl(344,64%,58%)]" /> {titre}
    </h2>
    <div className="mt-4">{children}</div>
  </section>
);

export default function VinificationDetail() {
  const { id } = useParams();
  const [d, setD] = useState(null);

  const load = useCallback(async () => {
    const { data } = await api.get(`/vinifications/${id}`);
    setD(data);
  }, [id]);
  useEffect(() => { load(); }, [load]);

  if (!d) return <div className="h-64 rounded-lg bg-muted animate-pulse" />;
  const v = d.vinification;
  const st = STATUTS[v.statut] || STATUTS.vide;
  const chart = d.releves.map((r) => ({ date: r.date.slice(5), densite: r.densite, temperature: r.temperature }));
  const pertes = d.operations.reduce((s, o) => s + (o.perte_lies_hl || 0), 0);
  const bouteilles = d.embouteillages.reduce((s, e) => s + e.nb_bouteilles, 0);

  return (
    <div data-testid="vinification-detail-page">
      <Link to="/vignoble" data-testid="back-vignoble-link"
        className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground transition-colors">
        <ArrowLeft className="h-4 w-4" /> Retour au vignoble
      </Link>

      <div className="mt-4">
        <div className="label-xs">
          Cycle de vinification · millésime <span className="num">{v.millesime}</span>
        </div>
        <h1 className="mt-2 text-4xl sm:text-5xl font-semibold tracking-tight">{v.nom}</h1>
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
          <span className="flex items-center gap-2 text-sm">
            <span className={`h-2 w-2 rounded-full ${v.cloturee ? "bg-zinc-500" : st.dot}`} />
            <span className={v.cloturee ? "text-muted-foreground" : st.color}>
              {v.cloturee ? "Clôturé" : st.label}
            </span>
          </span>
          <span className="num text-sm text-muted-foreground">
            {v.date_debut} → {v.date_fin || "en cours"}
          </span>
        </div>
      </div>

      <div className="mt-6 grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Stat label="Volume" value={v.volume_hl} unit="hL" />
        <Stat label="Densité initiale" value={v.densite_initiale ?? "—"} />
        <Stat label="Pertes de lies" value={Math.round(pertes * 100) / 100} unit="hL" />
        <Stat label="Bouteilles" value={bouteilles} />
      </div>

      <Section icon={History} titre="Parcours en cave" testid="vinif-parcours">
        <ol className="border-l border-border pl-5 space-y-4">
          {v.parcours.map((p, i) => (
            <li key={i} className="relative">
              <span className="absolute -left-[26px] top-1.5 h-2 w-2 rounded-full bg-[hsl(344,64%,55%)]" />
              <div className="text-sm font-medium">{p.cuve_nom}</div>
              <div className="num text-xs text-muted-foreground">{p.date} · {p.motif}</div>
            </li>
          ))}
        </ol>
      </Section>

      <Section icon={Grape} titre="Vendanges" testid="vinif-vendanges">
        {d.vendanges.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucune vendange rattachée à ce cycle.</p>
        ) : (
          <div className="space-y-3">
            {d.vendanges.map((x) => (
              <div key={x.id} className="p-4 rounded-lg border border-border bg-card flex flex-wrap gap-x-8 gap-y-2">
                <span className="num text-sm">{x.date}</span>
                <span className="num text-sm text-accent">{x.volume_hl} hL</span>
                <span className="num text-sm">{x.poids_kg != null ? `${x.poids_kg} kg` : "poids n.r."}</span>
                {x.densite_initiale && <span className="num text-sm">D. {x.densite_initiale}</span>}
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section icon={Gauge} titre="Courbe de fermentation" testid="vinif-courbe">
        <div className="p-4 rounded-lg border border-border bg-card">
          {chart.length < 2 ? (
            <p className="py-12 text-center text-sm text-muted-foreground">
              Au moins deux relevés sont nécessaires pour tracer la courbe.
            </p>
          ) : (
            <ResponsiveContainer width="100%" height={280}>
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
      </Section>

      <Section icon={Thermometer} titre="Relevés" testid="vinif-releves">
        <div className="border border-border rounded-lg overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-muted/50"><tr className="label-xs">
              <th className="text-left px-3 py-3">Date</th>
              <th className="text-left px-3 py-3">Densité</th>
              <th className="text-left px-3 py-3">Temp.</th>
              <th className="text-left px-3 py-3">Notes</th>
            </tr></thead>
            <tbody>
              {[...d.releves].reverse().map((r) => (
                <tr key={r.id} className="border-t border-border num">
                  <td className="px-3 py-3 whitespace-nowrap">{r.date}</td>
                  <td className="px-3 py-3">{r.densite}</td>
                  <td className="px-3 py-3">{r.temperature} °C</td>
                  <td className="px-3 py-3 font-sans text-muted-foreground">{r.notes || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {d.releves.length === 0 && <p className="p-6 text-sm text-muted-foreground">Aucun relevé.</p>}
        </div>
      </Section>

      <Section icon={Wrench} titre="Opérations de cave" testid="vinif-operations">
        {d.operations.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucune opération.</p>
        ) : (
          <div className="space-y-3">
            {d.operations.map((o) => (
              <div key={o.id} className="p-4 rounded-lg border border-border bg-card">
                <div className="text-sm font-medium">{OP_LABELS[o.type] || o.type}</div>
                <div className="num text-xs text-muted-foreground mt-1">
                  {o.date}{o.operateur ? ` · ${o.operateur}` : ""}
                </div>
                <div className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-xs text-muted-foreground">
                  {o.produit && <span>Produit : <span className="text-foreground">{o.produit}</span></span>}
                  {o.dose && <span>Dose : <span className="num text-foreground">{o.dose}</span></span>}
                  {o.duree_min != null && <span>Durée : <span className="num text-foreground">{o.duree_min} min</span></span>}
                  {o.perte_lies_hl != null && <span>Lies : <span className="num text-accent">{o.perte_lies_hl} hL</span></span>}
                  {o.volume_transfere_hl != null && <span>Transfert : <span className="num text-foreground">{o.volume_transfere_hl} hL</span></span>}
                </div>
                {o.notes && <p className="mt-2 text-sm text-muted-foreground">{o.notes}</p>}
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section icon={FlaskConical} titre="Analyses de laboratoire" testid="vinif-analyses">
        <div className="border border-border rounded-lg overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-muted/50"><tr className="label-xs">
              {["Date", "TAV", "Sucres rés.", "Ac. tot.", "Ac. vol.", "pH", "Malique", "SO₂ libre", "SO₂ tot."].map((h) => (
                <th key={h} className="text-left px-3 py-3 whitespace-nowrap">{h}</th>
              ))}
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
                </tr>
              ))}
            </tbody>
          </table>
          {d.analyses.length === 0 && <p className="p-6 text-sm text-muted-foreground">Aucune analyse.</p>}
        </div>
      </Section>

      <Section icon={Wine} titre="Mise en bouteille" testid="vinif-embouteillages">
        {d.embouteillages.length === 0 ? (
          <p className="text-sm text-muted-foreground">Pas encore de mise en bouteille.</p>
        ) : (
          <div className="space-y-3">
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
        )}
      </Section>
    </div>
  );
}
