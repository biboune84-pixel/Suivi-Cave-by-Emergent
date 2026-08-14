import { createContext, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

const MillesimeContext = createContext(null);
const KEY = "millesime";

export const MillesimeProvider = ({ children }) => {
  const stored = parseInt(localStorage.getItem(KEY)) || 2026;
  const [millesime, setMillesime] = useState(stored);
  const [options, setOptions] = useState([...new Set([stored, 2026])].sort((a, b) => b - a));

  useEffect(() => {
    api.get("/millesimes")
      .then((r) => setOptions([...new Set([...r.data, stored])].sort((a, b) => b - a)))
      .catch(() => {});
  }, [stored]);

  const change = (m) => {
    localStorage.setItem(KEY, String(m));
    setMillesime(m);
  };

  const addOption = async (m) => {
    setOptions((o) => (o.includes(m) ? o : [m, ...o].sort((a, b) => b - a)));
    try {
      const { data } = await api.post("/millesimes", { annee: m });
      setOptions([...new Set([...data, m])].sort((a, b) => b - a));
    } catch { /* option gardée localement */ }
  };

  return (
    <MillesimeContext.Provider value={{ millesime, setMillesime: change, options, addOption }}>
      {children}
    </MillesimeContext.Provider>
  );
};

export const useMillesime = () => useContext(MillesimeContext);
