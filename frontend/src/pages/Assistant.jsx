import { useEffect, useRef, useState } from "react";
import { Sparkles, Send } from "lucide-react";
import { API, api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";

const SUGGESTIONS = [
  "Ma fermentation semble ralentie, que faire ?",
  "Quand déclencher la fermentation malolactique ?",
  "Quel protocole de soutirage après FA ?",
];

export default function Assistant() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [cuveId, setCuveId] = useState("none");
  const [cuves, setCuves] = useState([]);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const endRef = useRef(null);

  useEffect(() => {
    api.get("/cuves").then((r) => setCuves(r.data));
    api.get("/assistant/history").then((r) => {
      if (busyRef.current) return; // ne pas écraser un échange en cours
      setMessages(r.data.map((m) => ({ role: m.role, content: m.content })));
    });
  }, []);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  const send = async (text) => {
    const msg = (text ?? input).trim();
    if (!msg || busy) return;
    setInput("");
    busyRef.current = true;
    setBusy(true);
    setMessages((m) => [...m, { role: "user", content: msg }, { role: "assistant", content: "" }]);
    try {
      const res = await fetch(`${API}/assistant`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg, cuve_id: cuveId === "none" ? null : cuveId }),
      });
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop();
        for (const p of parts) {
          const line = p.replace(/^data: /, "");
          if (line === "[DONE]") continue;
          try {
            const j = JSON.parse(line);
            if (j.delta) {
              setMessages((m) => {
                const c = [...m];
                c[c.length - 1] = { role: "assistant", content: c[c.length - 1].content + j.delta };
                return c;
              });
            }
            if (j.error) {
              setMessages((m) => {
                const c = [...m];
                c[c.length - 1] = { role: "assistant", content: `Erreur : ${j.error}` };
                return c;
              });
            }
          } catch {}
        }
      }
    } catch (e) {
      setMessages((m) => {
        const c = [...m];
        c[c.length - 1] = { role: "assistant", content: "Erreur de connexion à l'assistant." };
        return c;
      });
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  return (
    <div data-testid="assistant-page" className="flex flex-col" style={{ minHeight: "70vh" }}>
      <div className="label-xs">Œnologue conseil</div>
      <h1 className="mt-2 text-4xl sm:text-5xl font-semibold tracking-tight">Assistant</h1>

      <div className="mt-6 max-w-xs">
        <Select value={cuveId} onValueChange={setCuveId}>
          <SelectTrigger data-testid="assistant-cuve-select"><SelectValue placeholder="Contexte cuve" /></SelectTrigger>
          <SelectContent className="bg-popover">
            <SelectItem value="none">Sans contexte de cuve</SelectItem>
            {cuves.map((c) => <SelectItem key={c.id} value={c.id}>{c.nom}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>

      <div className="mt-6 flex-1 space-y-4" data-testid="assistant-messages">
        {messages.length === 0 && (
          <div className="p-6 rounded-lg border border-border bg-card">
            <Sparkles className="h-5 w-5 text-accent" />
            <p className="mt-3 text-sm text-muted-foreground leading-relaxed">
              Posez une question sur vos fermentations. Sélectionnez une cuve pour que
              l'assistant analyse ses densités, températures, analyses et opérations.
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} onClick={() => send(s)} data-testid={`suggestion-${s.slice(0, 10)}`}
                  className="px-3 py-2 rounded-full border border-border text-xs hover:bg-muted transition-colors">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            <div className={`max-w-[85%] px-4 py-3 rounded-lg text-sm leading-relaxed whitespace-pre-wrap ${
              m.role === "user" ? "bg-primary text-primary-foreground" : "bg-card border border-border"
            }`} data-testid={`message-${m.role}-${i}`}>
              {m.content || "…"}
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <div className="sticky bottom-20 sm:bottom-4 mt-6 flex gap-2 glass p-2 rounded-lg border border-border">
        <Textarea
          data-testid="assistant-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
          placeholder="Votre question…"
          className="min-h-[48px] max-h-32 resize-none border-0 bg-transparent focus-visible:ring-0"
        />
        <Button data-testid="assistant-send-button" onClick={() => send()} disabled={busy}
          className="h-12 w-12 shrink-0 rounded-full bg-primary hover:bg-[hsl(344,64%,42%)] text-primary-foreground hover:text-white transition-colors">
          <Send className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}
