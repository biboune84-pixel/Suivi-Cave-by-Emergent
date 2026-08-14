import { Grape } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function Login() {
  const signIn = () => {
    // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
    const redirectUrl = window.location.origin + "/cuves";
    window.location.href = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirectUrl)}`;
  };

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
        <Button
          data-testid="google-login-button"
          onClick={signIn}
          className="mt-10 w-full h-14 rounded-full bg-primary hover:bg-[hsl(344,64%,42%)] text-primary-foreground hover:text-white text-base font-medium transition-colors"
        >
          Se connecter avec Google
        </Button>
        <p className="mt-6 text-xs text-muted-foreground">
          Vos données de cave restent privées et rattachées à votre compte.
        </p>
      </div>
    </div>
  );
}
