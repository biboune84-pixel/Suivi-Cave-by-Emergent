import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { MillesimeProvider } from "@/context/MillesimeContext";
import AuthCallback from "@/components/AuthCallback";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { Layout } from "@/components/Layout";
import Login from "@/pages/Login";
import Cuves from "@/pages/Cuves";
import CuveDetail from "@/pages/CuveDetail";
import Vignoble from "@/pages/Vignoble";
import VinificationDetail from "@/pages/VinificationDetail";
import Assistant from "@/pages/Assistant";
import "@/App.css";

const Protected = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return <div className="min-h-screen bg-background" data-testid="auth-loading" />;
  if (!user) return <Navigate to="/" replace />;
  return (
    <MillesimeProvider>
      <Layout>{children}</Layout>
    </MillesimeProvider>
  );
};

const Landing = () => {
  const { user, loading, refus } = useAuth();
  if (loading) return <div className="min-h-screen bg-background" />;
  return user ? <Navigate to="/cuves" replace /> : <Login refus={refus} />;
};

function AppRouter() {
  const location = useLocation();
  if (location.hash?.includes("session_id=")) return <AuthCallback />;
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/cuves" element={<Protected><Cuves /></Protected>} />
      <Route path="/cuves/:id" element={<Protected><CuveDetail /></Protected>} />
      <Route path="/vignoble" element={<Protected><Vignoble /></Protected>} />
      <Route path="/vinifications/:id" element={<Protected><VinificationDetail /></Protected>} />
      <Route path="/assistant" element={<Protected><Assistant /></Protected>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <AuthProvider>
          <AppRouter />
          <Toaster position="bottom-center" offset="88px" />
        </AuthProvider>
      </BrowserRouter>
    </ErrorBoundary>
  );
}
