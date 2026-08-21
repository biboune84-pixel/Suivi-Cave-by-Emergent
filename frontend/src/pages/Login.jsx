import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { Grape } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

export default function Login({ refus }) {
  const params = new URLSearchParams(window.location.search);
  const erreur = params.get("erreur") || refus;
  const buttonRef = useRef(null);
  const { setUser } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    const clientId = process.env.REACT_APP_GOOGLE_CLIENT_ID;
    if (!clientId) {
      console.error("REACT_APP_GOOGLE_CLIENT_ID manquant : la connexion Google est désactivée.");
      return;
    }
    if (!window.google?.accounts?.id) return;

    const handleCredential = async ({ credential }) => {
      try {
        const { data } = await api.post("/auth/google", { credential });
        setUser(data.user);
        navigate("/cuves", { replace: true });
      } catch (e) {
        navigate(`/?erreur=${encodeURIComponent(errMsg(e, "Connexion impossible. Réessayez."))}`, { replace: true });
      }
    };

    window.google.accounts.id.initialize({ client_id: clientId, callback: handleCredential });
    if (buttonRef.current) {
      window.google.accounts.id.renderButton(buttonRef.current, {
        theme: "filled_black", size: "large", shape: "pill", width: 320, text: "continue_with",
      });
    }
  }, [setUser, navigate]);

  return (
    <div className="min-h-screen relative flex items-end sm:items-center justify-center">
      <img
        src="https://images.unsplash.com/photo-1543418219-44e30b057fea"
        alt="Vignoble au coucher du soleil"
        className="absolute inset-0 h-full w-full object-cover"
      />
      <div className="absolute inset-0 bg-black/70" />
      <div className="relative w-full max-w-lg m-4 sm:m-0 p-8 sm:p-12 rounded-lg border border-white/10 glass rise">
        <div className="flex items-center gap-3 mb-10">
          <Grape className="h-7 w-7 text-[hsl(344,64%,55%)]" />
          <span className="label-xs">Millésime 2026</span>
        </div>
        <h1 className="text-4xl sm:text-5xl font-semibold tracking-tight leading-[1.05]">
          Carnet de<br />
          <span className="text-[hsl(344,64%,58%)]">vendanges</span>
        </h1>
        <p className="mt-6 text-base sm:text-sm text-muted-foreground leading-relaxed max-w-sm">
          De la prise de maturité à la mise en bouteille : cuves, densités,
          températures, analyses et opérations de cave — sur mobile et tablette.
        </p>
        <div ref={buttonRef} data-testid="google-login-button" className="mt-10 flex justify-center" />
        {erreur && (
          <p data-testid="login-error" className="mt-5 p-3 rounded-md border border-red-500/40 bg-red-500/10 text-sm text-red-300">
            {erreur}
          </p>
        )}
        <p className="mt-6 text-xs text-muted-foreground">
          Accès réservé aux adresses Google de votre domaine viticole. Toute l'équipe
          du domaine partage le même carnet de cave.
        </p>
      </div>
    </div>
  );
}
