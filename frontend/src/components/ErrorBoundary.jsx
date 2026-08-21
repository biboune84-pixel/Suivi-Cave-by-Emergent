import { Component } from "react";

export class ErrorBoundary extends Component {
  state = { erreur: null };

  static getDerivedStateFromError(erreur) {
    return { erreur };
  }

  render() {
    if (!this.state.erreur) return this.props.children;
    return (
      <div className="min-h-screen grid place-items-center p-6" data-testid="error-boundary">
        <div className="max-w-md p-8 rounded-lg border border-border bg-card">
          <h1 className="text-2xl font-semibold tracking-tight">Une erreur est survenue</h1>
          <p className="mt-3 text-sm text-muted-foreground leading-relaxed">
            Vos données sont intactes. Rechargez la page pour reprendre votre saisie.
          </p>
          <button
            data-testid="error-reload-button"
            onClick={() => window.location.reload()}
            className="mt-6 h-12 px-6 rounded-full bg-primary text-primary-foreground hover:bg-[hsl(344,64%,42%)] hover:text-white transition-colors"
          >
            Recharger
          </button>
        </div>
      </div>
    );
  }
}
