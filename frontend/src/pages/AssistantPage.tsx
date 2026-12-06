import React, { useEffect, useState } from 'react';
import { BookOpen, Bot, Database, FilePlus2, Send, ShieldCheck, Sparkles, User as UserIcon } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { ChartCard, ErrorBanner, StatusBadge, SuccessBanner } from '../components/ui/Primitives';

interface Citation {
  citation_id: string;
  document_title: string;
  source_type: string;
  similarity_score: number;
  retrieval_backend: string;
  excerpt: string;
}

interface Turn {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  engine?: string;
  isRealLlm?: boolean;
  deploymentScope?: string;
  toolsUsed?: string[];
  citations?: Citation[];
  sqlExecuted?: string | null;
  hallucinationEval?: { grounded_score?: number; hallucination_risk?: string } | null;
  groundedData?: Record<string, unknown>;
}

interface StatusResp {
  ollama: { available: boolean; model: string };
  cloud_llm?: { available: boolean; active_model?: string | null };
  active_deployment_scope?: string;
  is_real_llm_available?: boolean;
  vector_store?: string;
  indexed_documents?: number;
  suggested_questions: string[];
}

export const AssistantPage: React.FC = () => {
  const { user } = useAuth();
  const canIngest = user?.role === 'admin' || user?.role === 'analyst';

  const [status, setStatus] = useState<StatusResp | null>(null);
  const [question, setQuestion] = useState('');
  const [useOllama, setUseOllama] = useState(true);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [showIngest, setShowIngest] = useState(false);
  const [docTitle, setDocTitle] = useState('');
  const [docContent, setDocContent] = useState('');

  const [messages, setMessages] = useState<Turn[]>([
    {
      id: 'init',
      role: 'assistant',
      content:
        'Welcome to PredictIQ GenAI & RAG Business Intelligence Assistant. Ask questions about revenue, profit, forecasting, churn risk, anomalies, champion models, drift, or indexed workspace documents. Responses combine vector retrieval, read-only SQL, and numerical grounding verification.',
      engine: 'rag_grounded_ready',
    },
  ]);

  const refreshStatus = () => {
    apiRequest<StatusResp>('/assistant/status').then(setStatus).catch(() => {});
  };

  useEffect(() => {
    refreshStatus();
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
        is_real_llm: boolean;
        deployment_scope: string;
        conversation_id?: string | null;
        tools_used: string[];
        citations: Citation[];
        sql_executed?: string | null;
        hallucination_eval?: { grounded_score?: number; hallucination_risk?: string } | null;
        grounded_data: Record<string, unknown>;
      }>('/assistant/query', {
        method: 'POST',
        body: JSON.stringify({
          question: q,
          use_ollama: useOllama,
          conversation_id: conversationId,
          include_sql: true,
        }),
      });
      if (res.conversation_id) setConversationId(res.conversation_id);
      setMessages((m) => [
        ...m,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: res.answer,
          engine: res.engine,
          isRealLlm: res.is_real_llm,
          deploymentScope: res.deployment_scope,
          toolsUsed: res.tools_used,
          citations: res.citations,
          sqlExecuted: res.sql_executed,
          hallucinationEval: res.hallucination_eval,
          groundedData: res.grounded_data,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Assistant query failed.');
    } finally {
      setSending(false);
    }
  };

  const handleIngestDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<{ id: number; chunk_count: number }>('/assistant/documents', {
        method: 'POST',
        body: JSON.stringify({ title: docTitle, content: docContent, source_type: 'upload' }),
      });
      setNotice(`Indexed document #${res.id} (${res.chunk_count} vector chunks) into tenant RAG store.`);
      setDocTitle('');
      setDocContent('');
      setShowIngest(false);
      refreshStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed indexing RAG document.');
    }
  };

  const scopeBadge = status?.ollama.available
    ? `Local LLM Online (${status.ollama.model})`
    : status?.cloud_llm?.available
      ? `Cloud LLM Online (${status.cloud_llm.active_model})`
      : 'Safe Deterministic Fallback (No Local LLM)';

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}
      {notice && <SuccessBanner message={notice} />}

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <Bot className="w-5 h-5 text-blue-500" />
          <div>
            <p className="text-xs font-semibold">GenAI RAG &amp; Read-Only NL-to-SQL Business Analyst</p>
            <p className="text-[11px] text-slate-500">
              Vector Store: <strong>{status?.vector_store || 'pgvector / cosine'}</strong> · Indexed Docs:{' '}
              <strong>{status?.indexed_documents ?? 0}</strong> · Grounding &amp; prompt-injection firewall active.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <StatusBadge
            label={scopeBadge}
            variant={status?.is_real_llm_available ? 'success' : 'teal'}
          />
          <label className="inline-flex items-center gap-1.5 text-xs">
            <input type="checkbox" checked={useOllama} onChange={(e) => setUseOllama(e.target.checked)} />
            Prefer Live LLM
          </label>
          {canIngest && (
            <button
              type="button"
              onClick={() => setShowIngest((v) => !v)}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs hover:bg-slate-50 dark:hover:bg-slate-800"
            >
              <FilePlus2 className="w-3.5 h-3.5 text-teal-500" /> Index RAG Doc
            </button>
          )}
        </div>
      </div>

      {showIngest && canIngest && (
        <ChartCard title="Ingest Tenant Knowledge Document" subtitle="Chunked, embedded, and tenant-isolated in vector storage">
          <form onSubmit={handleIngestDoc} className="space-y-3">
            <input
              type="text"
              required
              minLength={2}
              value={docTitle}
              onChange={(e) => setDocTitle(e.target.value)}
              placeholder="Document title (e.g., Q4 Board Retention Policy)"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            />
            <textarea
              required
              minLength={10}
              rows={4}
              value={docContent}
              onChange={(e) => setDocContent(e.target.value)}
              placeholder="Paste business policy, KPI commentary, or analytical brief to index..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            />
            <button type="submit" className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold">
              Chunk, Embed &amp; Store
            </button>
          </form>
        </ChartCard>
      )}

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
        <div className="space-y-4 max-h-[460px] overflow-y-auto pr-2 mb-4">
          {messages.map((m) => (
            <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div
                className={`max-w-3xl rounded-2xl px-4 py-3 text-xs leading-relaxed ${
                  m.role === 'user'
                    ? 'bg-blue-600 text-white'
                    : 'bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700'
                }`}
              >
                <div className="flex flex-wrap items-center gap-2 mb-1 opacity-80 text-[10px] font-semibold uppercase">
                  {m.role === 'user' ? (
                    <><UserIcon className="w-3 h-3" /> You</>
                  ) : (
                    <>
                      <Bot className="w-3 h-3 text-teal-400" /> PredictIQ ({m.engine})
                      {m.hallucinationEval?.hallucination_risk && (
                        <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">
                          <ShieldCheck className="w-3 h-3" /> Grounding: {Math.round((m.hallucinationEval.grounded_score ?? 1) * 100)}% ({m.hallucinationEval.hallucination_risk} risk)
                        </span>
                      )}
                    </>
                  )}
                </div>
                <div className="whitespace-pre-wrap">{m.content}</div>
                {m.citations && m.citations.length > 0 && (
                  <div className="mt-2 pt-2 border-t border-slate-200 dark:border-slate-700 flex flex-wrap gap-1.5">
                    {m.citations.map((c) => (
                      <span
                        key={c.citation_id}
                        title={c.excerpt}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-700 dark:text-blue-300 text-[10px] font-mono"
                      >
                        <BookOpen className="w-2.5 h-2.5" /> {c.citation_id} · {c.document_title} ({c.similarity_score})
                      </span>
                    ))}
                  </div>
                )}
                {m.sqlExecuted && (
                  <details className="mt-2 pt-2 border-t border-slate-200 dark:border-slate-700">
                    <summary className="cursor-pointer text-[11px] text-teal-600 dark:text-teal-400 font-medium inline-flex items-center gap-1">
                      <Database className="w-3 h-3" /> Read-Only NL2SQL Executed
                    </summary>
                    <pre className="mt-1.5 text-[10px] overflow-x-auto bg-slate-950 text-emerald-300 p-2 rounded-lg">
                      {m.sqlExecuted}
                    </pre>
                  </details>
                )}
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
