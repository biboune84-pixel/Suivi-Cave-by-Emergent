import axios from "axios";

if (!process.env.REACT_APP_BACKEND_URL) {
  throw new Error("REACT_APP_BACKEND_URL manquant : définissez-le au moment du build (voir frontend/.env.example).");
}

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export const api = axios.create({ baseURL: API, withCredentials: true });

export const STATUTS = {
  vide: { label: "Vide", color: "text-muted-foreground", dot: "bg-zinc-600" },
  remplissage: { label: "Remplissage", color: "text-accent", dot: "bg-amber-400" },
  fa: { label: "Ferm. alcoolique", color: "text-blue-400", dot: "bg-blue-500" },
  fa_terminee: { label: "FA terminée", color: "text-emerald-400", dot: "bg-emerald-500" },
  fml: { label: "Ferm. malolactique", color: "text-violet-300", dot: "bg-violet-400" },
  fml_terminee: { label: "FML terminée", color: "text-emerald-400", dot: "bg-emerald-500" },
  elevage: { label: "Élevage", color: "text-accent", dot: "bg-amber-400" },
  embouteille: { label: "Embouteillé", color: "text-zinc-400", dot: "bg-zinc-400" },
};

export const OP_LABELS = {
  remontage: "Remontage",
  delestage: "Délestage",
  pigeage: "Pigeage",
  ajout_levures: "Ajout de levures",
  ajout_nutriment: "Ajout de nutriment",
  ajout_so2: "Ajout de SO₂",
  ajout_bacteries: "Ensemencement bactéries",
  chaptalisation: "Chaptalisation",
  refroidissement: "Refroidissement",
  rechauffage: "Réchauffage",
  decuvage: "Décuvage",
  pressurage: "Pressurage",
  soutirage: "Soutirage",
  collage: "Collage",
  filtration: "Filtration",
  assemblage: "Assemblage",
  autre: "Autre",
};

export const today = () => new Date().toISOString().slice(0, 10);

// Date par défaut cohérente avec le millésime sélectionné (vendanges d'un autre millésime)
export const dateMillesime = (m) => {
  const t = today();
  return parseInt(t.slice(0, 4)) === m ? t : `${m}-09-15`;
};

export const errMsg = (e, fallback = "Une erreur est survenue") => {
  const d = e?.response?.data?.detail;
  if (!d) return fallback;
  if (typeof d === "string") return d;
  // 422 FastAPI : detail est un tableau d'objets de validation
  if (Array.isArray(d)) {
    const msgs = d.map((x) => x?.msg || x?.type).filter(Boolean);
    return msgs.length ? msgs.join(" · ") : fallback;
  }
  return d?.msg || fallback;
};
