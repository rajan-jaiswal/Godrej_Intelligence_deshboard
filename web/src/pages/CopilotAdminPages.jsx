import React, { useEffect, useRef, useState } from 'react';
import { BookOpen, Bot, Check, CheckCircle2, Copy, ExternalLink, Globe, Plus, RotateCcw, Send, Sparkles, Terminal, Trash2, User } from 'lucide-react';
import { Badge, Card, EmptyState, ExternalLinkPill } from '../components/UiKit.jsx';

function renderInlineMarkdown(text) {
  const parts = [];
  const regex = /(\[[^\]]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s)<>]+|\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[[BWM]\d+\])/g;
  let lastIdx = 0;
  let match;
  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      parts.push(text.slice(lastIdx, match.index));
    }
    const tok = match[0];
    const mdLink = tok.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
    if (mdLink) {
      parts.push(
        <a
          key={match.index}
          href={mdLink[2]}
          target="_blank"
          rel="noreferrer"
          className="text-blue-700 hover:text-blue-900 underline decoration-blue-300 font-medium break-all"
        >
          {mdLink[1]}
        </a>
      );
    } else if (/^https?:\/\//.test(tok)) {
      const cleanUrl = tok.replace(/[.,;:]+$/, '');
      parts.push(
        <a
          key={match.index}
          href={cleanUrl}
          target="_blank"
          rel="noreferrer"
          className="text-blue-700 hover:text-blue-900 underline decoration-blue-300 break-all"
        >
          {cleanUrl}
        </a>
      );
    } else if (tok.startsWith('**') && tok.endsWith('**')) {
      parts.push(<strong key={match.index} className="font-semibold text-slate-900">{tok.slice(2, -2)}</strong>);
    } else if (tok.startsWith('*') && tok.endsWith('*')) {
      parts.push(<em key={match.index} className="italic text-slate-600">{tok.slice(1, -1)}</em>);
    } else if (tok.startsWith('`') && tok.endsWith('`')) {
      parts.push(<code key={match.index} className="bg-slate-100 text-blue-700 px-1 py-0.5 rounded text-[11px] font-mono">{tok.slice(1, -1)}</code>);
    } else if (tok.startsWith('[B') || tok.startsWith('[W') || tok.startsWith('[M')) {
      const cls = tok.startsWith('[W')
        ? 'bg-emerald-100 text-emerald-800'
        : (tok.startsWith('[M') ? 'bg-violet-100 text-violet-800' : 'bg-blue-100 text-blue-800');
      parts.push(
        <span
          key={match.index}
          className={`inline-block px-1.5 py-0.2 rounded text-[10px] font-bold mx-0.5 ${cls}`}
        >
          {tok}
        </span>
      );
    }
    lastIdx = regex.lastIndex;
  }
  if (lastIdx < text.length) {
    parts.push(text.slice(lastIdx));
  }
  return parts;
}

function FormattedMarkdown({ text }) {
  const lines = String(text || '').split(/\r?\n/);
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const trimmed = raw.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }
    if (/^---+$/.test(trimmed)) {
      blocks.push(<hr key={`hr-${i}`} className="my-2.5 border-slate-200" />);
      i += 1;
      continue;
    }
    if (trimmed.startsWith('|') && trimmed.includes('|', 1)) {
      const tableLines = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        tableLines.push(lines[i].trim());
        i += 1;
      }
      const parseRow = (row) => row.replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
      const rows = tableLines.filter((r) => !/^\|[\s:|-]+\|$/.test(r.replace(/\s+/g, '')));
      if (rows.length >= 1) {
        const headers = parseRow(rows[0]);
        const bodyRows = rows.slice(1).map(parseRow);
        blocks.push(
          <div key={`tbl-${i}`} className="overflow-x-auto my-2.5 border border-slate-200 rounded-lg">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                <tr>
                  {headers.map((h, hi) => (
                    <th key={hi} className="py-2 px-3 font-semibold">{renderInlineMarkdown(h)}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {bodyRows.map((cells, ri) => (
                  <tr key={ri} className="hover:bg-slate-50/70">
                    {cells.map((cell, ci) => (
                      <td key={ci} className="py-2 px-3 text-slate-700 align-top">{renderInlineMarkdown(cell)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
        continue;
      }
    }
    const hMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
    if (hMatch) {
      const level = hMatch[1].length;
      blocks.push(
        <div
          key={`h-${i}`}
          className={`font-bold text-slate-900 mt-3 mb-1 ${
            level <= 2 ? 'text-sm border-b border-slate-100 pb-1' : 'text-[13px] text-blue-900'
          }`}
        >
          {renderInlineMarkdown(hMatch[2])}
        </div>
      );
      i += 1;
      continue;
    }
    if (/^(\s*)([-*]|\d+\.)\s+/.test(raw)) {
      const listItems = [];
      while (i < lines.length && /^(\s*)([-*]|\d+\.)\s+/.test(lines[i])) {
        const line = lines[i];
        const m = line.match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
        const indent = (m?.[1]?.length || 0) >= 2;
        listItems.push({ indent, content: m?.[3] || line.trim() });
        i += 1;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="space-y-1.5 my-1.5">
          {listItems.map((it, idx) => (
            <li key={idx} className={`flex items-start gap-2 text-[13px] leading-relaxed text-slate-700 ${it.indent ? 'pl-5' : 'pl-1'}`}>
              <span className={`mt-2 rounded-full shrink-0 ${it.indent ? 'w-1.5 h-1.5 bg-slate-400' : 'w-1.5 h-1.5 bg-blue-600'}`} />
              <span>{renderInlineMarkdown(it.content)}</span>
            </li>
          ))}
        </ul>
      );
      continue;
    }
    blocks.push(
      <p key={`p-${i}`} className="text-[13px] leading-relaxed text-slate-700 my-1.5">
        {renderInlineMarkdown(trimmed)}
      </p>
    );
    i += 1;
  }

  return <div className="space-y-0.5">{blocks}</div>;
}

const CHAT_STORAGE_KEY = 'godrej_copilot_chat_v2';
const MEMORY_STORAGE_KEY = 'godrej_copilot_memory_v2';

const WELCOME_MESSAGE = {
  role: 'assistant',
  content:
    '### Ready to Assist — Godrej MHE Intelligence Copilot\nAsk me anything about **competitor models**, **live GeM/CPPP tenders**, **India SERP rankings**, **PDF brochure specs**, or **real-time Google India market research**.\n\n* **Persistent Chat Memory:** I automatically learn from every conversation and recall earlier chats across tabs & reloads.\n* **Live Web Resources:** Keep **Live Web Search** checked to see cited Google India URLs & summaries below every answer.',
  citations: [],
  webSources: [],
};

export function CopilotPage({ data }) {
  const { competitors = [] } = data;
  const [messages, setMessages] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(CHAT_STORAGE_KEY) || 'null');
      return Array.isArray(saved) && saved.length > 0 ? saved : [WELCOME_MESSAGE];
    } catch {
      return [WELCOME_MESSAGE];
    }
  });
  const [learnedMemory, setLearnedMemory] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(MEMORY_STORAGE_KEY) || '[]');
      return Array.isArray(saved) ? saved : [];
    } catch {
      return [];
    }
  });
  const [input, setInput] = useState('');
  const [trainNote, setTrainNote] = useState('');
  const [showMemory, setShowMemory] = useState(false);
  const [selectedComp, setSelectedComp] = useState('');
  const [useWebSearch, setUseWebSearch] = useState(true);
  const [loading, setLoading] = useState(false);
  const [copiedIdx, setCopiedIdx] = useState(null);
  const feedEndRef = useRef(null);

  useEffect(() => {
    try {
      localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(messages.slice(-50)));
    } catch {
      // Ignore quota errors
    }
    feedEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, loading]);

  useEffect(() => {
    try {
      localStorage.setItem(MEMORY_STORAGE_KEY, JSON.stringify(learnedMemory.slice(0, 150)));
    } catch {
      // Ignore quota errors
    }
  }, [learnedMemory]);

  const suggestions = [
    'List all live India MHE & GeM forklift tenders with direct portal links',
    'Compare latest Jungheinrich and Godrej electric forklifts in India with prices',
    'Which Top-5 brands lead in Lithium-Ion warehouse equipment in India?',
    'Recall our previous chat highlights & key opportunities for Godrej',
  ];

  async function askQuestion(promptText) {
    const q = String(promptText || input).trim();
    if (!q || loading) return;
    setInput('');
    const nextUserMsg = { role: 'user', content: q, citations: [], webSources: [] };
    setMessages((prev) => [...prev, nextUserMsg]);
    setLoading(true);

    try {
      const qToks = q.toLowerCase().split(/[^a-z0-9]+/).filter((t) => t.length >= 3);
      const relevantMem = [...learnedMemory]
        .sort((a, b) => {
          const sa = qToks.reduce((acc, tok) => acc + (`${a.question} ${a.answer}`.toLowerCase().includes(tok) ? 1 : 0), a.type === 'trained_note' ? 2 : 0);
          const sb = qToks.reduce((acc, tok) => acc + (`${b.question} ${b.answer}`.toLowerCase().includes(tok) ? 1 : 0), b.type === 'trained_note' ? 2 : 0);
          return sb - sa;
        })
        .slice(0, 8);

      const resp = await fetch('/api/copilot', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: q,
          competitorId: selectedComp || null,
          useWebSearch,
          history: messages.slice(-10).map((m) => ({ role: m.role, content: m.content })),
          recalledMemory: relevantMem,
        }),
      });
      const json = await resp.json();
      if (!resp.ok) throw new Error(json.error || 'Copilot failed');
      const assistantMsg = {
        role: 'assistant',
        content: json.answer,
        citations: json.citations || [],
        webSources: json.webSources || [],
        latencyMs: json.latencyMs,
        recalledCount: json.recalledCount || 0,
      };
      setMessages((prev) => [...prev, assistantMsg]);
      setLearnedMemory((prev) => [
        {
          id: `m-${Date.now()}`,
          date: new Date().toISOString().slice(0, 16).replace('T', ' '),
          type: 'chat',
          question: q,
          answer: String(json.answer || '').slice(0, 650),
        },
        ...prev,
      ].slice(0, 150));
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: `Error: ${err.message}`, citations: [], webSources: [] },
      ]);
    } finally {
      setLoading(false);
    }
  }

  function addTrainedNote(e) {
    e.preventDefault();
    const note = trainNote.trim();
    if (!note) return;
    setTrainNote('');
    setLearnedMemory((prev) => [
      {
        id: `note-${Date.now()}`,
        date: new Date().toISOString().slice(0, 16).replace('T', ' '),
        type: 'trained_note',
        question: note,
        answer: 'Pinned team knowledge note',
      },
      ...prev,
    ]);
    fetch('/api/copilot/memory', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ note }),
    }).catch(() => {});
  }

  function clearAllMemory() {
    setLearnedMemory([]);
    fetch('/api/copilot/memory', { method: 'DELETE' }).catch(() => {});
  }

  function handleCopy(text, idx) {
    navigator.clipboard?.writeText(text).then(() => {
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 1500);
    }).catch(() => {});
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">AI Copilot</h1>
          <p className="text-xs text-slate-500">Executive competitive assistant grounded in Supabase, PDF brochures, and live Google India web search.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-1.5 text-xs font-semibold bg-white border border-slate-200 rounded-lg px-3 py-1.5 cursor-pointer text-slate-700 shadow-xs">
            <input
              type="checkbox"
              checked={useWebSearch}
              onChange={(e) => setUseWebSearch(e.target.checked)}
              className="accent-blue-600"
            />
            <Globe className="w-3.5 h-3.5 text-emerald-600" /> Live Web Search
          </label>
          <select
            value={selectedComp}
            onChange={(e) => setSelectedComp(e.target.value)}
            className="text-xs bg-white border border-slate-200 rounded-lg px-3 py-1.5 shadow-xs"
          >
            <option value="">All Indexed Competitors</option>
            {competitors.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
          <button
            onClick={() => setShowMemory((v) => !v)}
            className={`inline-flex items-center gap-1.5 text-xs font-semibold border px-2.5 py-1.5 rounded-lg cursor-pointer transition ${
              showMemory ? 'bg-violet-600 text-white border-violet-600' : 'bg-white hover:bg-violet-50 border-slate-200 text-violet-700'
            }`}
            title="View & train Copilot persistent chat memory"
          >
            <BookOpen className="w-3.5 h-3.5" /> Memory ({learnedMemory.length})
          </button>
          <button
            onClick={() => setMessages([WELCOME_MESSAGE])}
            className="inline-flex items-center gap-1 text-xs font-medium bg-white hover:bg-slate-50 border border-slate-200 text-slate-600 px-2.5 py-1.5 rounded-lg cursor-pointer"
            title="Start a new chat thread (keeps learned memory)"
          >
            <RotateCcw className="w-3.5 h-3.5" /> New Chat
          </button>
        </div>
      </div>

      {showMemory && (
        <Card className="p-4 bg-violet-50/50 border-violet-200 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-bold text-slate-900">Persistent Chat Memory &amp; Trained Knowledge ({learnedMemory.length} items)</div>
              <div className="text-[11px] text-slate-600">Every conversation is saved locally &amp; recalled in future chats. Pin public domain instructions or notes below (never enter confidential bids).</div>
            </div>
            {learnedMemory.length > 0 && (
              <button
                onClick={clearAllMemory}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-rose-600 hover:text-rose-800 cursor-pointer"
              >
                <Trash2 className="w-3 h-3" /> Clear Memory
              </button>
            )}
          </div>
          <form onSubmit={addTrainedNote} className="flex gap-2">
            <input
              value={trainNote}
              onChange={(e) => setTrainNote(e.target.value)}
              placeholder="Train Copilot with a public note (e.g., Always highlight Godrej service network coverage in battery comparisons)"
              className="flex-1 text-xs bg-white border border-violet-200 rounded-lg px-3 py-2"
            />
            <button type="submit" className="inline-flex items-center gap-1 bg-violet-600 hover:bg-violet-700 text-white text-xs font-semibold px-3 py-2 rounded-lg cursor-pointer">
              <Plus className="w-3.5 h-3.5" /> Save Note
            </button>
          </form>
          {learnedMemory.length > 0 && (
            <div className="max-h-40 overflow-y-auto space-y-1.5 pr-1">
              {learnedMemory.slice(0, 12).map((mem) => (
                <div key={mem.id} className="bg-white border border-slate-200 rounded-lg px-3 py-2 text-[11px] flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="font-semibold text-slate-900 truncate">
                      {mem.type === 'trained_note' ? '📌 ' : '💬 '}{mem.question}
                    </div>
                    <div className="text-slate-500 line-clamp-1">{mem.answer}</div>
                  </div>
                  <span className="text-[10px] text-slate-400 shrink-0">{mem.date}</span>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* Suggested Query Chips */}
      <div className="flex flex-wrap gap-2">
        {suggestions.map((s) => (
          <button
            key={s}
            onClick={() => askQuestion(s)}
            className="inline-flex items-center gap-1.5 text-xs bg-white hover:bg-blue-50 text-slate-700 hover:text-blue-700 border border-slate-200 hover:border-blue-300 px-3.5 py-1.5 rounded-full transition cursor-pointer shadow-xs"
          >
            <Sparkles className="w-3 h-3 text-violet-600" /> {s}
          </button>
        ))}
      </div>

      <Card className="overflow-hidden flex flex-col h-[620px] border-slate-200 shadow-sm">
        {/* Sleek Top Chat Header */}
        <div className="px-5 py-3 bg-gradient-to-r from-[#0F2342] to-[#1D3E73] text-white flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="w-8 h-8 rounded-xl bg-blue-500/20 border border-blue-400/30 flex items-center justify-center">
              <Bot className="w-4 h-4 text-blue-200" />
            </span>
            <div>
              <div className="text-xs font-bold tracking-wide">Godrej MHE Intelligence Copilot</div>
              <div className="text-[10px] text-blue-200">Supabase + pgvector Brochures + Live Google India Search</div>
            </div>
          </div>
          <Badge color="green">● Online</Badge>
        </div>

        {/* Chat Feed */}
        <div className="flex-1 overflow-y-auto p-5 space-y-5 bg-slate-50/70">
          {messages.map((m, idx) => (
            <div key={idx} className={`flex items-start gap-3 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              {m.role === 'assistant' && (
                <span className="w-8 h-8 rounded-xl bg-blue-600 text-white flex items-center justify-center shrink-0 mt-0.5 shadow-xs">
                  <Bot className="w-4 h-4" />
                </span>
              )}

              <div
                className={`rounded-2xl px-5 py-4 ${
                  m.role === 'user'
                    ? 'max-w-xl bg-gradient-to-r from-blue-600 to-indigo-600 text-white shadow-sm'
                    : 'max-w-4xl w-full bg-white border border-slate-200 text-slate-800 shadow-xs'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <div className="flex items-center gap-2 text-[11px] font-semibold opacity-80">
                    <span>{m.role === 'user' ? 'You' : 'Godrej MHE Copilot'}</span>
                    {m.latencyMs && (
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 font-normal">
                        {(m.latencyMs / 1000).toFixed(2)}s
                      </span>
                    )}
                  </div>
                  {m.role === 'assistant' && (
                    <button
                      onClick={() => handleCopy(m.content, idx)}
                      className="inline-flex items-center gap-1 text-[11px] text-slate-400 hover:text-slate-700 cursor-pointer"
                      title="Copy response"
                    >
                      {copiedIdx === idx ? <><Check className="w-3 h-3 text-emerald-600" /> Copied</> : <><Copy className="w-3 h-3" /> Copy</>}
                    </button>
                  )}
                </div>

                {m.role === 'user' ? (
                  <div className="text-[13px] leading-relaxed">{m.content}</div>
                ) : (
                  <FormattedMarkdown text={m.content} />
                )}

                {(m.citations?.length > 0 || m.webSources?.length > 0) && (
                  <div className="mt-3 pt-3 border-t border-slate-100 space-y-2">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                      Verified Web Search Resources &amp; Brochures ({(m.webSources?.length || 0) + (m.citations?.length || 0)})
                    </div>
                    {m.citations?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {m.citations.map((c, ci) => (
                          <a
                            key={`b-${ci}`}
                            href={c.sourceUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-[11px] bg-blue-50/70 border border-blue-200 px-2.5 py-1 rounded-lg text-blue-700 hover:bg-blue-100 transition"
                          >
                            <strong>[B{ci + 1}]</strong> {c.competitor} PDF ({c.similarity})
                          </a>
                        ))}
                      </div>
                    )}
                    {m.webSources?.length > 0 && (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        {m.webSources.map((w, wi) => (
                          <a
                            key={`w-${wi}`}
                            href={w.url}
                            target="_blank"
                            rel="noreferrer"
                            className="group block bg-emerald-50/50 hover:bg-emerald-50 border border-emerald-200 rounded-lg p-2.5 transition"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-[11px] font-bold text-emerald-900 group-hover:underline truncate">
                                [W{wi + 1}] {w.title}
                              </span>
                              <ExternalLink className="w-3 h-3 text-emerald-700 shrink-0" />
                            </div>
                            <div className="text-[10px] font-semibold text-emerald-700 mt-0.5">{w.source}</div>
                            {w.snippet && (
                              <div className="text-[11px] text-slate-600 mt-1 line-clamp-2">{w.snippet}</div>
                            )}
                          </a>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {m.role === 'user' && (
                <span className="w-8 h-8 rounded-xl bg-slate-800 text-white flex items-center justify-center shrink-0 mt-0.5 shadow-xs">
                  <User className="w-4 h-4" />
                </span>
              )}
            </div>
          ))}
          {loading && (
            <div className="flex items-center gap-2.5 text-xs text-slate-500 bg-white border border-slate-200 rounded-xl px-4 py-3 w-fit shadow-xs">
              <span className="w-2 h-2 rounded-full bg-blue-600 animate-ping" />
              Recalling previous context, searching Supabase &amp; Google India web resources...
            </div>
          )}
          <div ref={feedEndRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            askQuestion();
          }}
          className="p-3.5 bg-white border-t border-slate-200 flex gap-2.5"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask anything about competitor forklifts, specs, SERP rankings, or latest market news..."
            className="flex-1 text-xs bg-slate-50 border border-slate-200 rounded-xl px-4 py-3 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white transition"
          />
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-1.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold px-5 py-3 rounded-xl cursor-pointer shadow-xs transition"
          >
            <Send className="w-3.5 h-3.5" /> Ask
          </button>
        </form>
      </Card>
    </div>
  );
}

export function AlertsPage({ data, watchlist }) {
  const { alerts = [], connectors = {} } = data;
  const [sev, setSev] = useState('All');
  const [settings, setSettings] = useState({ web: true, news: true, tender: true, hiring: true });

  const filtered = alerts.filter((a) => {
    if (sev === 'Watchlist') return watchlist.has(a.competitorId);
    if (sev !== 'All') return a.severity === sev;
    return true;
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Alerts &amp; Watchlists</h1>
          <p className="text-xs text-slate-500">Live change alerts from crawled competitor pages, news, tenders, and hiring.</p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {['All', 'High', 'Medium', 'Low', 'Watchlist'].map((s) => (
            <button
              key={s}
              onClick={() => setSev(s)}
              className={`px-3 py-1 rounded-full text-xs font-semibold cursor-pointer ${
                sev === s ? 'bg-blue-600 text-white' : 'bg-white border border-slate-200 text-slate-600'
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 space-y-2.5">
          {filtered.length === 0 ? (
            <EmptyState title="No alerts match this filter" description="Select All or run pipelines to generate new signals." />
          ) : (
            filtered.slice(0, 25).map((a) => (
              <Card key={a.id} className="p-3.5 flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 mb-1">
                    <Badge color={a.severity === 'High' ? 'red' : (a.severity === 'Medium' ? 'amber' : 'slate')}>{a.severity}</Badge>
                    <Badge color="blue">{a.type}</Badge>
                    <span className="text-xs font-semibold text-slate-800">{a.competitor}</span>
                    <span className="text-[11px] text-slate-400">· {a.date}</span>
                  </div>
                  <div className="text-xs text-slate-700 truncate">{a.title}</div>
                </div>
                <ExternalLinkPill href={a.url} label="View" />
              </Card>
            ))
          )}
        </div>

        <Card className="lg:col-span-4 p-4 h-fit space-y-3">
          <div className="text-sm font-semibold text-slate-900">Alert Settings</div>
          {[
            ['web', 'Website & Brochure Changes'],
            ['news', 'News & Press Releases'],
            ['tender', 'Tender Announcements'],
            ['hiring', 'Hiring & Expansion Activity'],
          ].map(([key, label]) => (
            <label key={key} className="flex items-center justify-between text-xs text-slate-700 cursor-pointer">
              <span>{label}</span>
              <input
                type="checkbox"
                checked={settings[key]}
                onChange={(e) => setSettings({ ...settings, [key]: e.target.checked })}
                className="accent-blue-600"
              />
            </label>
          ))}
          <div className="pt-3 border-t border-slate-200 text-xs text-slate-500">
            <div>Digest Schedule: <strong>Monday Morning (GitHub Actions)</strong></div>
            <div className="mt-1 truncate">Recipient: <strong>{connectors.digestRecipients || 'Not set'}</strong></div>
          </div>
        </Card>
      </div>
    </div>
  );
}

export function AdminPage({ data, onRefresh }) {
  const { tableCounts = {}, connectors = {} } = data;
  const [tab, setTab] = useState('Data Sources');

  const apis = [
    { name: 'Supabase PostgreSQL + pgvector', ok: connectors.supabase, detail: 'Primary DB & 768d vector store' },
    { name: 'Google AI Studio (Gemini)', ok: connectors.gemini, detail: '3.5-flash-lite / 3.8-flash / embedding-2' },
    { name: 'Serper.dev (Baseline SERP)', ok: connectors.serper, detail: 'One-off India gl=in audit' },
    { name: 'SerpApi (Monthly SERP)', ok: connectors.serpapi, detail: '250/month priority=1 tracker' },
    { name: 'Gmail SMTP Digest', ok: connectors.gmail, detail: 'Monday morning HTML brief' },
    { name: 'Playwright + Google News RSS', ok: true, detail: 'Public web/PDF crawler & RSS (₹0)' },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Admin &amp; Data Sources</h1>
          <p className="text-xs text-slate-500">Live Supabase row counts, connector health, and ₹0 pipeline commands.</p>
        </div>
        <button
          onClick={onRefresh}
          className="text-xs font-semibold bg-blue-600 hover:bg-blue-700 text-white px-3.5 py-2 rounded-lg cursor-pointer"
        >
          Force Refresh Supabase
        </button>
      </div>

      <div className="flex gap-1.5">
        {['Data Sources', 'Database Counts', 'Pipeline CLI'].map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
              tab === t ? 'bg-blue-600 text-white' : 'bg-white border border-slate-200 text-slate-600'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === 'Data Sources' && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {apis.map((a) => (
            <Card key={a.name} className="p-4 flex items-start justify-between gap-3">
              <div>
                <div className="text-sm font-semibold text-slate-900">{a.name}</div>
                <div className="text-xs text-slate-500 mt-1">{a.detail}</div>
              </div>
              <Badge color={a.ok ? 'green' : 'amber'}>
                {a.ok ? <span className="inline-flex items-center gap-1"><CheckCircle2 className="w-3 h-3" /> Connected</span> : 'Missing'}
              </Badge>
            </Card>
          ))}
        </div>
      )}

      {tab === 'Database Counts' && (
        <Card className="overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2.5 px-4">Supabase Table</th>
                <th className="py-2.5 px-4">Live Row Count</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {Object.entries(tableCounts).map(([tbl, count]) => (
                <tr key={tbl}>
                  <td className="py-2.5 px-4 font-mono font-semibold text-slate-800">{tbl}</td>
                  <td className="py-2.5 px-4 font-bold text-blue-600">{count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      {tab === 'Pipeline CLI' && (
        <Card className="p-4 space-y-2">
          <div className="text-xs font-semibold text-slate-900 flex items-center gap-1.5">
            <Terminal className="w-4 h-4 text-blue-600" /> Python Ingestion Pipelines
          </div>
          <pre className="bg-slate-900 text-slate-100 p-4 rounded-xl text-xs overflow-x-auto leading-relaxed">
{`python -m src.db.seed_db
python -m src.pipelines.track_serp --mode=baseline
python -m src.pipelines.crawl_sites
python -m src.pipelines.enrich_product_images
python -m src.pipelines.fetch_news
python -m src.pipelines.fetch_traffic
python -m src.pipelines.audit_websites
python -m src.pipelines.generate_battlecards
python -m src.pipelines.send_digest`}
          </pre>
        </Card>
      )}
    </div>
  );
}

export function WebsiteImprovementsPage({ data }) {
  const { webAudit = null } = data;
  const sites = webAudit?.sites || [];
  const improvements = webAudit?.improvements || [];
  const [zoomImg, setZoomImg] = useState(null);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Website UX &amp; Competitive Improvements</h1>
          <p className="text-xs text-slate-500">
            Live Playwright comparative screenshots &amp; UX audit: Godrej MHE vs Jungheinrich India, Jungheinrich Shop (PROFISHOP), Hyundai MHE, and Linde MHE.
          </p>
        </div>
        {webAudit?.auditedAt && (
          <Badge color="blue">Audited {String(webAudit.auditedAt).slice(0, 10)}</Badge>
        )}
      </div>

      {sites.length === 0 ? (
        <EmptyState
          title="No website UX audit captured yet"
          description="Run python -m src.pipelines.audit_websites to capture comparative screenshots and UX scores."
        />
      ) : (
        <>
          {/* Comparative Screenshot Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {sites.map((s) => (
              <Card key={s.key} className={`overflow-hidden flex flex-col ${s.isOurs ? 'ring-2 ring-emerald-500' : ''}`}>
                <div className="px-4 py-2.5 border-b border-slate-200 flex items-center justify-between gap-2 bg-slate-50">
                  <div className="text-xs font-bold text-slate-900 truncate">{s.name}</div>
                  <Badge color={s.isOurs ? 'green' : 'slate'}>{s.isOurs ? 'Our Website' : 'Competitor'}</Badge>
                </div>
                <button
                  type="button"
                  onClick={() => setZoomImg(s)}
                  className="bg-slate-100 h-44 overflow-hidden cursor-zoom-in border-b border-slate-200"
                  title="Click to inspect full screenshot"
                >
                  <img src={s.screenshot} alt={`${s.name} screenshot`} className="w-full h-full object-cover object-top" />
                </button>
                <div className="p-3.5 text-xs space-y-2 flex-1 flex flex-col justify-between">
                  <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                    <div className="bg-slate-50 px-2 py-1 rounded">Load: <strong>{s.loadMs ? `${(s.loadMs / 1000).toFixed(1)}s` : '-'}</strong></div>
                    <div className="bg-slate-50 px-2 py-1 rounded">PDFs: <strong>{s.pdfBrochureLinks ?? 0}</strong></div>
                    <div className="bg-slate-50 px-2 py-1 rounded">Shop / Cart: <strong>{s.hasPriceOrShop ? 'Yes' : 'No'}</strong></div>
                    <div className="bg-slate-50 px-2 py-1 rounded">Filters: <strong>{s.hasConfigOrFilter ? 'Yes' : 'No'}</strong></div>
                    <div className="bg-slate-50 px-2 py-1 rounded">Live Chat: <strong>{s.hasLiveChat ? 'Yes' : 'No'}</strong></div>
                    <div className="bg-slate-50 px-2 py-1 rounded">Search Inputs: <strong>{s.searchInputs ?? 0}</strong></div>
                  </div>
                  <div className="flex items-center justify-between pt-1">
                    <ExternalLinkPill href={s.url} label="Visit Site" />
                    <button onClick={() => setZoomImg(s)} className="text-[11px] font-semibold text-blue-600 hover:underline cursor-pointer">
                      Zoom Screenshot
                    </button>
                  </div>
                </div>
              </Card>
            ))}
          </div>

          {/* UX Feature Comparison Table */}
          <Card className="overflow-x-auto">
            <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-slate-900">
              Website Feature &amp; UX Matrix (Observed Live DOM Metrics)
            </div>
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2.5 px-3">Website</th>
                  <th className="py-2.5 px-3">Load Time</th>
                  <th className="py-2.5 px-3">CTAs</th>
                  <th className="py-2.5 px-3">PDF Links</th>
                  <th className="py-2.5 px-3">Search</th>
                  <th className="py-2.5 px-3">Shop / Cart</th>
                  <th className="py-2.5 px-3">Spec Filters</th>
                  <th className="py-2.5 px-3">Live Chat</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sites.map((s) => (
                  <tr key={s.key} className={s.isOurs ? 'bg-emerald-50/50 font-semibold' : ''}>
                    <td className="py-2 px-3 text-slate-900">{s.name}</td>
                    <td className="py-2 px-3">{s.loadMs ? `${(s.loadMs / 1000).toFixed(1)}s` : '-'}</td>
                    <td className="py-2 px-3">{s.ctaCount ?? '-'}</td>
                    <td className="py-2 px-3">{s.pdfBrochureLinks ?? 0}</td>
                    <td className="py-2 px-3">{s.searchInputs ?? 0}</td>
                    <td className="py-2 px-3">{s.hasPriceOrShop ? <Badge color="green">Yes</Badge> : <Badge color="amber">No</Badge>}</td>
                    <td className="py-2 px-3">{s.hasConfigOrFilter ? <Badge color="green">Yes</Badge> : <Badge color="amber">No</Badge>}</td>
                    <td className="py-2 px-3">{s.hasLiveChat ? <Badge color="green">Yes</Badge> : <Badge color="amber">No</Badge>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          {/* Prioritized Improvement Action Plan */}
          <Card className="p-4 space-y-3">
            <div className="text-sm font-semibold text-slate-900">What Godrej MHE Needs to Work On (Prioritized Improvement Backlog)</div>
            <div className="space-y-3">
              {improvements.map((imp, idx) => (
                <div key={idx} className="border border-slate-200 rounded-xl p-3.5 bg-slate-50/70 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge color={imp.priority.startsWith('P0') ? 'red' : (imp.priority.startsWith('P1') ? 'amber' : 'blue')}>{imp.priority}</Badge>
                      <span className="text-xs font-bold text-slate-900">{imp.area}</span>
                    </div>
                    <span className="text-[11px] font-medium text-slate-500">Benchmark: {imp.benchmark}</span>
                  </div>
                  <p className="text-xs text-slate-600"><strong>Observation:</strong> {imp.finding}</p>
                  <p className="text-xs text-slate-900"><strong>Action Item:</strong> {imp.action}</p>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}

      {zoomImg && (
        <div
          onClick={() => setZoomImg(null)}
          className="fixed inset-0 z-50 bg-slate-900/80 flex items-center justify-center p-4 cursor-pointer"
        >
          <div className="bg-white rounded-2xl max-w-5xl w-full overflow-hidden shadow-2xl" onClick={(e) => e.stopPropagation()}>
            <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
              <span className="text-sm font-bold text-slate-900">{zoomImg.name} — {zoomImg.url}</span>
              <button onClick={() => setZoomImg(null)} className="text-xs font-semibold px-3 py-1 bg-slate-100 rounded-lg cursor-pointer">
                Close
              </button>
            </div>
            <img src={zoomImg.screenshot} alt={zoomImg.name} className="w-full max-h-[80vh] object-contain bg-slate-100" />
          </div>
        </div>
      )}
    </div>
  );
}
