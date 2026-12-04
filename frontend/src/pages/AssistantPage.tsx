import React, { useEffect, useState } from 'react';
import { Bot, Send, Sparkles, User as UserIcon } from 'lucide-react';
import { apiRequest } from '../api/client';
import { ChartCard, ErrorBanner, StatusBadge } from '../components/ui/Primitives';

interface Turn {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  engine?: string;
  toolsUsed?: string[];
  groundedData?: Record<string, unknown>;
}

interface StatusResp {
  ollama: { available: boolean; model: string };
  suggested_questions: string[];
}

export const AssistantPage: React.FC = () => {
  const [status, setStatus] = useState<StatusResp | null>(null);
  const [question, setQuestion] = useState('');
  const [useOllama, setUseOllama] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [messages, setMessages] = useState<Turn[]>([
    {
      id: 'init',
      role: 'assistant',
      content:
        'Welcome to PredictIQ AI Business Assistant. Ask any question about revenue, profit, forecasting, churn risk, anomalies, champion models, or data drift. All metrics are pulled directly from parameterized SQL & ML outputs.',
      engine: 'grounded_ready',
    },
  ]);

  useEffect(() => {
    apiRequest<StatusResp>('/assistant/status').then(setStatus).catch(() => {});
  }, []);

  const ask = async (text: string) => {
    const q = text.trim();
    if (!q) return;
    setError(null);
    setMessages((m) => [...m, { id: `u-${Date.now()}`, role: 'user', content: q }]);
    setQuestion('');
    setSending(true);
    try {
      const res = await apiRequest<{
        answer: string;
        engine: string;
        tools_used: string[];
        grounded_data: Record<string, unknown>;
      }>('/assistant/query', {
        method: 'POST',
        body: JSON.stringify({ question: q, use_ollama: useOllama }),
      });
      setMessages((m) => [
        ...m,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: res.answer,
          engine: res.engine,
          toolsUsed: res.tools_used,
          groundedData: res.grounded_data,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Assistant query failed.');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <Bot className="w-5 h-5 text-blue-500" />
          <div>
            <p className="text-xs font-semibold">Grounded Read-Only Business Analyst</p>
            <p className="text-[11px] text-slate-500">
              Optional local Ollama ({status?.ollama.model || 'llama3.2:1b'}) with deterministic fallback; displays supporting source metrics.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <StatusBadge
            label={status?.ollama.available ? `Ollama Online` : 'Rule-Based Fallback Active'}
            variant={status?.ollama.available ? 'success' : 'teal'}
          />
          <label className="inline-flex items-center gap-1.5 text-xs">
            <input type="checkbox" checked={useOllama} onChange={(e) => setUseOllama(e.target.checked)} />
            Prefer Ollama
          </label>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {(status?.suggested_questions || []).map((q) => (
          <button
            key={q}
            type="button"
            disabled={sending}
            onClick={() => ask(q)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-blue-400 text-xs transition-colors"
          >
            <Sparkles className="w-3 h-3 text-teal-500" /> {q}
          </button>
        ))}
      </div>

      <ChartCard title="Conversational Intelligence">
        <div className="space-y-4 max-h-[430px] overflow-y-auto pr-2 mb-4">
          {messages.map((m) => (
            <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div
                className={`max-w-3xl rounded-2xl px-4 py-3 text-xs leading-relaxed ${
                  m.role === 'user'
                    ? 'bg-blue-600 text-white'
                    : 'bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700'
                }`}
              >
                <div className="flex items-center gap-2 mb-1 opacity-75 text-[10px] font-semibold uppercase">
                  {m.role === 'user' ? <><UserIcon className="w-3 h-3" /> You</> : <><Bot className="w-3 h-3 text-teal-400" /> PredictIQ ({m.engine})</>}
                </div>
                <div className="whitespace-pre-wrap">{m.content}</div>
                {m.toolsUsed && (
                  <details className="mt-2 pt-2 border-t border-slate-200 dark:border-slate-700">
                    <summary className="cursor-pointer text-[11px] text-blue-600 dark:text-blue-400 font-medium">
                      Source Evidence ({m.toolsUsed.join(', ')})
                    </summary>
                    <pre className="mt-2 text-[10px] overflow-x-auto bg-slate-950 text-slate-200 p-2.5 rounded-lg">
                      {JSON.stringify(m.groundedData, null, 2)}
                    </pre>
                  </details>
                )}
              </div>
            </div>
          ))}
        </div>

        <form onSubmit={(e) => { e.preventDefault(); ask(question); }} className="flex gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question about revenue, profit, churn, forecasts, anomalies, or drift..."
            className="flex-1 px-3.5 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <button type="submit" disabled={sending || !question.trim()} className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold">
            <Send className="w-4 h-4" /> {sending ? 'Querying...' : 'Ask'}
          </button>
        </form>
      </ChartCard>
    </div>
  );
};
