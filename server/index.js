/**
 * Express API Server for Godrej MHE Competitor Intelligence Platform (₹0 Stack).
 * Connects directly to Supabase (PostgreSQL + pgvector) and Google AI Studio.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import cors from 'cors';
import dotenv from 'dotenv';
import express from 'express';
import { createClient } from '@supabase/supabase-js';
import { GoogleGenAI } from '@google/genai';
import { computeAnalyticsBundle } from './analytics.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
dotenv.config({ path: path.resolve(__dirname, '../.env') });

const PORT = Number(process.env.PORT || process.env.API_PORT || 4000);
const SUPABASE_URL = (process.env.SUPABASE_URL || '').trim();
const SUPABASE_KEY = (
  process.env.SUPABASE_SECRET_KEY ||
  process.env.SUPABASE_SERVICE_KEY ||
  process.env.SUPABASE_PUBLISHABLE_KEY ||
  process.env.SUPABASE_ANON_KEY ||
  ''
).trim();
const GEMINI_API_KEY = (process.env.GEMINI_API_KEY || '').trim();
const DASHBOARD_PASSWORD = (process.env.DASHBOARD_PASSWORD || '').trim();

const supabase = SUPABASE_URL && SUPABASE_KEY ? createClient(SUPABASE_URL, SUPABASE_KEY) : null;
const genai = GEMINI_API_KEY ? new GoogleGenAI({ apiKey: GEMINI_API_KEY }) : null;

const app = express();
app.use(cors());
app.use(express.json({ limit: '1mb' }));

let cacheEntry = { ts: 0, data: null, refreshing: null };
const CACHE_TTL_MS = 300_000;
const DATA_DIR = path.resolve(__dirname, '../data');
const WEB_BENCHMARK_PATH = path.join(DATA_DIR, 'web_benchmark.json');
const TRANCO_TRAFFIC_PATH = path.join(DATA_DIR, 'tranco_traffic.json');
const SITE_TRAFFIC_PATH = path.join(DATA_DIR, 'site_traffic.json');
const LIVE_TENDERS_PATH = path.join(DATA_DIR, 'live_tenders.json');
const COPILOT_MEMORY_PATH = path.join(DATA_DIR, 'copilot_memory.json');

function readJsonSafe(filePath, fallback = null) {
  try {
    if (fs.existsSync(filePath)) {
      return JSON.parse(fs.readFileSync(filePath, 'utf-8'));
    }
  } catch {
    // Ignore malformed cache file
  }
  return fallback;
}

let memSiteTraffic = null;
let memLiveTenders = null;
let memCopilotMemory = null;

function loadCopilotMemory() {
  if (Array.isArray(memCopilotMemory)) return memCopilotMemory;
  const loaded = readJsonSafe(COPILOT_MEMORY_PATH, []);
  memCopilotMemory = Array.isArray(loaded) ? loaded : [];
  return memCopilotMemory;
}

function saveCopilotMemoryEntry(entry) {
  const list = [...loadCopilotMemory()];
  list.unshift({
    id: `mem-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    date: new Date().toISOString(),
    ...entry,
  });
  const trimmed = list.slice(0, 120);
  memCopilotMemory = trimmed;
  try {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    fs.writeFileSync(COPILOT_MEMORY_PATH, JSON.stringify(trimmed, null, 2), 'utf-8');
  } catch {
    // Read-only serverless filesystem fallback uses memCopilotMemory
  }
  return trimmed;
}

function searchCopilotMemory(question, clientRecalled = [], limit = 6) {
  const merged = [...(Array.isArray(clientRecalled) ? clientRecalled : []), ...loadCopilotMemory()];
  const seen = new Set();
  const deduped = [];
  for (const item of merged) {
    const q = String(item?.question || item?.note || '').trim();
    const a = String(item?.answer || '').trim();
    const key = `${q.toLowerCase()}::${a.slice(0, 80).toLowerCase()}`;
    if (!q || seen.has(key)) continue;
    seen.add(key);
    deduped.push({ question: q, answer: a, date: String(item?.date || '').slice(0, 16), type: item?.type || 'chat' });
  }
  const tokens = String(question || '').toLowerCase().split(/[^a-z0-9]+/).filter((t) => t.length >= 3);
  const scored = deduped.map((item, idx) => {
    const text = `${item.question} ${item.answer}`.toLowerCase();
    const overlap = tokens.reduce((acc, tok) => acc + (text.includes(tok) ? 1 : 0), 0);
    const recencyBoost = idx < 4 ? 0.5 : 0;
    const pinnedBoost = item.type === 'trained_note' ? 2 : 0;
    return { item, score: overlap + recencyBoost + pinnedBoost };
  });
  scored.sort((a, b) => b.score - a.score);
  return scored.slice(0, limit).map((s) => s.item);
}

function recordSitePageView(pageId = 'overview', referrer = '') {
  const base = memSiteTraffic || readJsonSafe(SITE_TRAFFIC_PATH, {
    totalVisits: 0,
    pageViews: {},
    dailyVisits: {},
    recentReferrers: {},
    lastUpdated: null,
  });
  const today = new Date().toISOString().slice(0, 10);
  base.totalVisits = (base.totalVisits || 0) + 1;
  base.pageViews[pageId] = (base.pageViews[pageId] || 0) + 1;
  base.dailyVisits[today] = (base.dailyVisits[today] || 0) + 1;
  const cleanRef = String(referrer || 'direct').slice(0, 80);
  base.recentReferrers[cleanRef] = (base.recentReferrers[cleanRef] || 0) + 1;
  base.lastUpdated = new Date().toISOString();
  memSiteTraffic = base;

  try {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    fs.writeFileSync(SITE_TRAFFIC_PATH, JSON.stringify(base, null, 2), 'utf-8');
  } catch {
    // Read-only serverless filesystems (e.g., Vercel) use in-memory state cleanly
  }
  return base;
}

async function fetchLiveSupabaseData() {
  if (!supabase) {
    throw new Error('SUPABASE_URL and SUPABASE_SECRET_KEY (or publishable key) must be configured in .env');
  }

  const tables = [
    'competitors',
    'crawl_snapshots',
    'products',
    'brochure_chunks',
    'news_events',
    'serp_keywords',
    'serp_rankings',
    'battle_cards',
  ];

  const [
    compsRes,
    snapsRes,
    prodsRes,
    chunksRes,
    newsRes,
    kwsRes,
    ranksPage1,
    ranksPage2,
    cardsRes,
    ...countResults
  ] = await Promise.all([
    supabase.from('competitors').select('*').eq('active', true).order('tier').order('name'),
    supabase.from('crawl_snapshots').select('id,competitor_id,url,content_hash,raw_markdown,summary_json,detected_change,crawled_at').order('crawled_at', { ascending: false }).limit(250),
    supabase.from('products').select('*').order('updated_at', { ascending: false }).limit(500),
    supabase.from('brochure_chunks').select('competitor_id,source_url,chunk_text').limit(300),
    supabase.from('news_events').select('*').order('published_at', { ascending: false }).limit(400),
    supabase.from('serp_keywords').select('*').eq('active', true).order('priority').order('keyword'),
    supabase.from('serp_rankings').select('*').order('checked_at', { ascending: false }).range(0, 999),
    supabase.from('serp_rankings').select('*').order('checked_at', { ascending: false }).range(1000, 1999),
    supabase.from('battle_cards').select('*').order('updated_at', { ascending: false }),
    ...tables.map((t) => supabase.from(t).select('id', { count: 'exact', head: true })),
  ]);

  const allRankings = [...(ranksPage1.data || []), ...(ranksPage2.data || [])];

  const tableCounts = {};
  tables.forEach((t, idx) => {
    tableCounts[t] = countResults[idx]?.count ?? 0;
  });

  return computeAnalyticsBundle({
    competitors: compsRes.data || [],
    snapshots: snapsRes.data || [],
    products: prodsRes.data || [],
    brochureChunks: chunksRes.data || [],
    news: newsRes.data || [],
    serpKeywords: kwsRes.data || [],
    serpRankings: allRankings,
    battleCards: cardsRes.data || [],
    webAudit: readJsonSafe(WEB_BENCHMARK_PATH, null),
    trancoTraffic: readJsonSafe(TRANCO_TRAFFIC_PATH, null),
    siteTraffic: readJsonSafe(SITE_TRAFFIC_PATH, { totalVisits: 0, pageViews: {}, dailyVisits: {} }),
    liveTenders: memLiveTenders || readJsonSafe(LIVE_TENDERS_PATH, []),
    tableCounts,
  });
}

async function getDashboardData(forceRefresh = false) {
  const now = Date.now();
  if (!forceRefresh && cacheEntry.data) {
    if (now - cacheEntry.ts >= CACHE_TTL_MS && !cacheEntry.refreshing) {
      cacheEntry.refreshing = fetchLiveSupabaseData()
        .then((fresh) => {
          cacheEntry = { ts: Date.now(), data: fresh, refreshing: null };
        })
        .catch(() => {
          cacheEntry.refreshing = null;
        });
    }
    return cacheEntry.data;
  }
  const data = await fetchLiveSupabaseData();
  cacheEntry = { ts: Date.now(), data, refreshing: null };
  return data;
}

function buildSimplePdfBuffer(title, subtitle, sections) {
  const clean = (s) =>
    String(s || '')
      .replace(/[^\x20-\x7E]/g, '-')
      .replace(/\\/g, '\\\\')
      .replace(/\(/g, '\\(')
      .replace(/\)/g, '\\)');

  const lines = [{ size: 15, bold: true, text: title }, { size: 10, bold: false, text: subtitle }, { size: 10, bold: false, text: '-'.repeat(82) }];
  for (const [heading, bullets] of sections) {
    lines.push({ size: 12, bold: true, text: '' });
    lines.push({ size: 12, bold: true, text: heading });
    for (const b of bullets || ['No items yet.']) {
      const text = String(b || '');
      for (let i = 0; i < text.length; i += 88) {
        lines.push({ size: 10, bold: false, text: `${i === 0 ? '* ' : '  '}${text.slice(i, i + 88)}` });
      }
    }
  }

  const streamCmds = ['BT'];
  let y = 755;
  for (const ln of lines) {
    if (y < 48) break;
    if (ln.text) {
      streamCmds.push(`${ln.bold ? '/F2' : '/F1'} ${ln.size} Tf 1 0 0 1 45 ${y} Tm (${clean(ln.text)}) Tj`);
    }
    y -= ln.size >= 14 ? 20 : (ln.bold ? 15 : 13);
  }
  streamCmds.push('ET');
  const streamStr = streamCmds.join('\n');

  const objects = [
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>',
    '<< /Type /Pages /Kids [4 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 3 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 1 0 R /F2 2 0 R >> >> /Contents 5 0 R >>',
    `<< /Length ${Buffer.byteLength(streamStr, 'latin1')} >>\nstream\n${streamStr}\nendstream`,
    '<< /Type /Catalog /Pages 3 0 R >>',
  ];

  let out = '%PDF-1.4\n';
  const offsets = [0];
  objects.forEach((body, idx) => {
    offsets.push(Buffer.byteLength(out, 'latin1'));
    out += `${idx + 1} 0 obj\n${body}\nendobj\n`;
  });
  const xrefPos = Buffer.byteLength(out, 'latin1');
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (let i = 1; i < offsets.length; i++) {
    out += `${String(offsets[i]).padStart(10, '0')} 00000 n \n`;
  }
  out += `trailer\n<< /Size ${objects.length + 1} /Root 6 0 R >>\nstartxref\n${xrefPos}\n%%EOF\n`;
  return Buffer.from(out, 'latin1');
}

app.get('/api/health', async (_req, res) => {
  res.json({
    ok: true,
    supabaseConfigured: Boolean(supabase),
    geminiConfigured: Boolean(genai),
    serperConfigured: Boolean(process.env.SERPER_API_KEY),
    serpapiConfigured: Boolean(process.env.SERPAPI_KEY),
    gmailConfigured: Boolean(process.env.GMAIL_USER && process.env.GMAIL_APP_PASSWORD),
    authRequired: Boolean(DASHBOARD_PASSWORD),
  });
});

app.post('/api/auth/verify', (req, res) => {
  if (!DASHBOARD_PASSWORD) {
    return res.json({ authenticated: true, authRequired: false });
  }
  const entered = String(req.body?.password || '');
  const a = Buffer.from(entered);
  const b = Buffer.from(DASHBOARD_PASSWORD);
  const valid = a.length === b.length && crypto.timingSafeEqual(a, b);
  if (!valid) {
    return res.status(401).json({ authenticated: false, error: 'Invalid passcode' });
  }
  return res.json({ authenticated: true });
});

app.get('/api/dashboard', async (req, res) => {
  try {
    const force = req.query.refresh === '1';
    const data = await getDashboardData(force);
    res.json({
      ...data,
      connectors: {
        supabase: Boolean(supabase),
        gemini: Boolean(genai),
        serper: Boolean(process.env.SERPER_API_KEY),
        serpapi: Boolean(process.env.SERPAPI_KEY),
        gmail: Boolean(process.env.GMAIL_USER && process.env.GMAIL_APP_PASSWORD),
        digestRecipients: process.env.DIGEST_RECIPIENTS || '',
      },
    });
  } catch (err) {
    res.status(500).json({ error: err.message || 'Failed to load dashboard data' });
  }
});

async function runLiveWebSearch(question, competitorName = '') {
  const qLow = String(question || '').toLowerCase();
  const hasMheContext = /godrej|forklift|stacker|reach truck|pallet|mhe|material handling|warehouse|intralogistics|toyota|linde|jungheinrich|yale|crown|hyundai|kion|maini|nilkamal|voltas|hangcha|heli|gem\.gov|eprocure|ireps/i.test(qLow);
  const asksTenders = /tender|gem\b|bid|rfp|procurement|eprocure|ireps|railway|psu/i.test(qLow);
  const serperKey = (process.env.SERPER_API_KEY || '').trim();
  const NOISE_DOMAINS = ['facebook.com', 'instagram.com', 'twitter.com', 'x.com'];
  const isCleanUrl = (u) => u && u.startsWith('http') && !NOISE_DOMAINS.some((d) => u.toLowerCase().includes(d));

  const queries = [];
  if (asksTenders) {
    queries.push('site:gem.gov.in OR site:eprocure.gov.in OR site:ireps.gov.in forklift OR "reach truck" OR stacker OR "material handling" tender');
    queries.push(`"forklift" OR "material handling" tender India GeM PSU ${competitorName || ''}`.trim());
  } else if (competitorName) {
    queries.push(`${competitorName} ${question} India MHE`);
  } else if (hasMheContext) {
    queries.push(`${question} India`);
  } else {
    queries.push(`${question} Godrej Material Handling forklift India`);
  }

  if (serperKey) {
    try {
      const allOrganic = [];
      const seenLinks = new Set();
      await Promise.all(queries.map(async (qt) => {
        const resp = await fetch('https://google.serper.dev/search', {
          method: 'POST',
          headers: {
            'X-API-KEY': serperKey,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({ q: qt, gl: 'in', hl: 'en', num: 8 }),
          signal: AbortSignal.timeout(6500),
        });
        if (!resp.ok) return;
        const json = await resp.json();
        for (const item of json.organic || []) {
          if (!isCleanUrl(item.link) || seenLinks.has(item.link)) continue;
          seenLinks.add(item.link);
          let host = 'Google India Search';
          try { host = new URL(item.link).hostname.replace(/^www\./, ''); } catch {}
          allOrganic.push({
            title: String(item.title || '').trim(),
            url: String(item.link || '').trim(),
            snippet: String(item.snippet || '').trim(),
            source: host,
          });
        }
      }));
      if (allOrganic.length > 0) {
        return allOrganic.slice(0, 8);
      }
    } catch {
      // Fall through to unlimited Google News India RSS fallback
    }
  }

  const rssQuery = queries[queries.length - 1];
  try {
    const rssUrl = `https://news.google.com/rss/search?q=${encodeURIComponent(rssQuery)}&hl=en-IN&gl=IN&ceid=IN:en`;
    const rssResp = await fetch(rssUrl, { signal: AbortSignal.timeout(6000) });
    if (rssResp.ok) {
      const xml = await rssResp.text();
      const items = [...xml.matchAll(/<item>([\s\S]*?)<\/item>/g)].slice(0, 6);
      return items.map((m) => {
        const block = m[1];
        const title = (block.match(/<title><!\[CDATA\[(.*?)\]\]><\/title>|<title>(.*?)<\/title>/) || [])[1]
          || (block.match(/<title>(.*?)<\/title>/) || [])[1]
          || '';
        const link = (block.match(/<link>(.*?)<\/link>/) || [])[1] || '';
        const pub = (block.match(/<pubDate>(.*?)<\/pubDate>/) || [])[1] || '';
        return {
          title: title.replace(/<[^>]+>/g, '').trim(),
          url: link.trim(),
          snippet: pub ? `Published ${pub}` : 'Google News India RSS',
          source: 'Google News RSS',
        };
      }).filter((x) => x.title && x.url);
    }
  } catch {
    // Ignore fallback failure
  }
  return [];
}

async function generateContentWithRetry(params, maxAttempts = 3) {
  let lastErr;
  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    try {
      return await genai.models.generateContent(params);
    } catch (err) {
      lastErr = err;
      const msg = String(err?.message || '');
      const retryable = msg.includes('503') || msg.includes('UNAVAILABLE') || msg.includes('429');
      if (!retryable || attempt >= maxAttempts) throw err;
      await new Promise((r) => setTimeout(r, 1200 * attempt));
    }
  }
  throw lastErr;
}

app.get('/api/copilot/memory', (_req, res) => {
  res.json({ ok: true, items: loadCopilotMemory() });
});

app.post('/api/copilot/memory', (req, res) => {
  const note = String(req.body?.note || '').trim();
  if (!note) return res.status(400).json({ error: 'Memory note is required.' });
  const items = saveCopilotMemoryEntry({ question: note, answer: 'User-trained preference/fact', type: 'trained_note' });
  res.json({ ok: true, items });
});

app.delete('/api/copilot/memory', (_req, res) => {
  memCopilotMemory = [];
  try {
    if (fs.existsSync(COPILOT_MEMORY_PATH)) fs.unlinkSync(COPILOT_MEMORY_PATH);
  } catch {
    // Ignore
  }
  res.json({ ok: true, items: [] });
});

app.post('/api/copilot', async (req, res) => {
  const started = Date.now();
  try {
    const question = String(req.body?.question || '').trim();
    const competitorId = req.body?.competitorId || null;
    const useWebSearch = req.body?.useWebSearch !== false;
    const history = Array.isArray(req.body?.history) ? req.body.history.slice(-10) : [];
    const clientRecalled = Array.isArray(req.body?.recalledMemory) ? req.body.recalledMemory : [];
    if (!question) {
      return res.status(400).json({ error: 'Question is required.' });
    }
    if (!genai || !supabase) {
      return res.status(503).json({ error: 'GEMINI_API_KEY or Supabase is not configured.' });
    }

    const qLower = question.toLowerCase();
    const asksProductOrBrochure = Boolean(competitorId)
      || /product|forklift|reach truck|stacker|pallet|lithium|capacity|lift|battery|model|spec|brochure|pdf|compare|godrej|toyota|jungheinrich|linde|crown|yale|kion|hyundai|price|pricing/i.test(qLower);

    const cachedBundle = cacheEntry.data;
    const compNameHint = cachedBundle?.competitors?.find((c) => c.id === competitorId)?.name || '';

    const [bundle, embRes, webResults] = await Promise.all([
      getDashboardData(false),
      asksProductOrBrochure
        ? (async () => {
            try {
              return await genai.models.embedContent({
                model: 'gemini-embedding-2',
                contents: question,
                config: { taskType: 'RETRIEVAL_QUERY', outputDimensionality: 768 },
              });
            } catch {
              return null;
            }
          })()
        : Promise.resolve(null),
      useWebSearch ? runLiveWebSearch(question, compNameHint) : Promise.resolve([]),
    ]);
    let chunks = [];

    if (asksProductOrBrochure && (bundle.tableCounts?.brochure_chunks || 0) > 0 && embRes?.embeddings?.[0]?.values) {
      const vector = embRes.embeddings[0].values;
      const rpcParams = { query_embedding: vector, match_count: 5 };
      if (competitorId) rpcParams.filter_competitor_id = competitorId;
      const { data: matched } = await supabase.rpc('match_brochure_chunks', rpcParams);
      chunks = (matched || []).filter((c) => Number(c.similarity || 0) >= 0.54);
    }

    const qTokens = qLower.split(/[^a-z0-9]+/).filter((t) => t.length >= 3);
    const compNameMap = new Map((bundle.competitors || []).map((c) => [c.id, c.name]));

    const relevantProducts = asksProductOrBrochure
      ? (bundle.products || [])
          .filter((p) => {
            if (competitorId && p.competitor_id !== competitorId) return false;
            const text = `${compNameMap.get(p.competitor_id) || ''} ${p.model_name} ${p.category} ${p.battery_type || ''}`.toLowerCase();
            return competitorId || qTokens.some((tok) => text.includes(tok));
          })
          .slice(0, 14)
          .map((p) => `${compNameMap.get(p.competitor_id) || 'OEM'} | ${p.model_name} | ${p.category} | Cap:${p.capacity_kg ?? '-'}kg | Lift:${p.lift_height_mm ?? '-'}mm | Batt:${p.battery_type || '-'}${p.brochure_url ? ` | BrochurePDF:${p.brochure_url}` : ''}${p.source_url ? ` | SpecPage:${p.source_url}` : ''}`)
      : [];

    const asksRankings = /rank|ranking|leader|landscape|stand|score|compare all|overview|summary/i.test(qLower);
    const asksSeo = /seo|serp|keyword|gap|search|google rank|visibility/i.test(qLower);
    const asksNews = /news|recent|activity|headline|announce|launch|deal|hire|hiring|week|month/i.test(qLower);
    const asksTenders = /tender|gem\b|bid|rfp|procurement|eprocure|ireps|railway|psu|defence/i.test(qLower);
    const asksOpportunities = /opportunit|strategy|winning|battle|swot|weakness|strength|recommend|better|action/i.test(qLower);
    const asksHiring = /hire|hiring|job|role|department|talent|recruit|linkedin/i.test(qLower);
    const asksTraffic = /traffic|tranco|visit|bounce|session|domain/i.test(qLower);
    const asksWebAudit = /website|ux|audit|design|shop|navigation|screenshot|improve/i.test(qLower);

    const relevantSerps = asksSeo
      ? (bundle.seo?.latestRankings || [])
          .filter((r) => qTokens.some((tok) => `${r.keyword} ${r.domain} ${r.bucket}`.toLowerCase().includes(tok)))
          .slice(0, 15)
          .map((r) => `"${r.keyword}" -> #${r.position} ${r.domain} (${r.url})`)
      : [];

    const topCompetitors = bundle.scoreboard
      .slice(0, 8)
      .map((c) => `#${c.overallRank} ${c.name} (Vis:${c.visibilityScore}, Prods:${c.productsTracked}, Top10:${c.serpTop10})`)
      .join('; ');
    const recentHeadlines = bundle.news
      .filter((n) => !competitorId || n.competitorId === competitorId)
      .slice(0, 8)
      .map((n) => `[${n.competitor} | ${n.date}] ${n.title} (${n.url})`)
      .join('\n');
    const topGaps = bundle.seo.keywordGaps.slice(0, 8).map((g) => `"${g.keyword}" (${g.competitor} #${g.competitorPos})`).join(', ');

    const tenderCtx = asksTenders
      ? [
          'OFFICIAL INDIAN PROCUREMENT PORTALS:',
          ...(bundle.tenders?.portals || []).map((pt) => `- ${pt.name}: ${pt.url} (${pt.desc})`),
          'LIVE & INDEXED MHE TENDERS / LISTINGS:',
          ...(bundle.tenders?.live || []).slice(0, 10).map((t) => `- [${t.date || 'Live'} | ${t.source}] ${t.title} — URL: ${t.url} (${t.snippet || ''})`),
          ...(bundle.tenders?.news || []).slice(0, 6).map((n) => `- [Tender News | ${n.date} | ${n.competitor}] ${n.title} — URL: ${n.url}`),
          ...(bundle.tenders?.rankings || []).slice(0, 8).map((r) => `- [SERP #${r.position} | ${r.domain}] ${r.title || r.keyword} — URL: ${r.url}`),
        ].join('\n')
      : '';

    const oppCtx = asksOpportunities
      ? [
          `TOP OPPORTUNITIES: ${(bundle.opportunities || []).slice(0, 6).map((o) => `${o.name} (Score:${o.score}, Segment:${o.segment}, Action:${o.recommendedAction})`).join(' | ')}`,
          `BATTLE CARD INSIGHTS: ${(bundle.battleCards || []).slice(0, 4).map((b) => `${compNameMap.get(b.competitor_id) || 'Competitor'}: Win=${b.winning_strategy}`).join(' | ')}`,
        ].join('\n')
      : '';

    const hiringCtx = asksHiring
      ? `HIRING SIGNALS: ${(bundle.hiringSignals || []).slice(0, 8).map((h) => `[${h.competitor} | ${h.date}] ${h.title} (${h.url})`).join(' | ')}`
      : '';

    const brochureCtx = chunks
      .map((c, idx) => `[B${idx + 1}] ${c.competitor_name} (${c.source_url}): ${String(c.chunk_text || '').slice(0, 520)}`)
      .join('\n\n');
    const webCtx = (webResults || [])
      .map((w, idx) => `[W${idx + 1}] ${w.title} | URL: ${w.url} | Source: ${w.source} | Snippet: ${w.snippet}`)
      .join('\n');
    const historyCtx = history
      .map((m) => `${m.role === 'user' ? 'User' : 'Assistant'}: ${String(m.content || '').slice(0, 500)}`)
      .join('\n');
    const recalledItems = searchCopilotMemory(question, clientRecalled, 6);
    const memoryCtx = recalledItems
      .map((m, idx) => `[M${idx + 1} | ${m.date}] Q: ${m.question} -> A: ${String(m.answer || '').slice(0, 360)}`)
      .join('\n');
    const auditCtx = asksWebAudit && bundle.webAudit?.improvements
      ? `WEBSITE UX IMPROVEMENTS BENCHMARK: ${bundle.webAudit.improvements.map((i) => `${i.priority} ${i.area} (${i.benchmark})`).join(' | ')}`
      : '';
    const trancoCtx = asksTraffic && bundle.trancoTraffic?.domains
      ? `TRANCO GLOBAL TRAFFIC RANKS: ${bundle.trancoTraffic.domains.filter((d) => d.latestRank).map((d) => `${d.domain}:#${d.latestRank}`).join(', ')}`
      : '';

    const prompt = [
      'You are the Godrej MHE Competitive Intelligence Copilot — an expert research and strategy advisor for Godrej Material Handling teams in India.',
      'RESPONSE QUALITY & MEMORY RULES:',
      '1) Answer ONLY what the user asked — NEVER pad with unrelated KPIs, rankings, or brochure citations.',
      '2) Give a PROPER, DETAILED, WELL-STRUCTURED, CHAT-FRIENDLY answer: start with a clear summary, then present complete specifics (models, exact figures, tender titles/dates/portals, comparisons, or action steps) using clean markdown headings, bullets, or tables.',
      '3) Always recall and build upon PREVIOUS CHAT CONTEXT and RECALLED MEMORY below when the user follows up, refers to earlier chats, or states preferences/facts to remember.',
      '4) Ground every fact strictly in the verified Supabase context, Live Tenders context, PDF Brochure excerpts [B#], Recalled Memory [M#], and Live Google India Web Search results [W#] below. Never invent prices, fake tenders, or confidential Godrej bids.',
      '5) Include direct clickable markdown links `[Source Name](https://...)` inline AND when Live Web Search [W#] results were used, finish with a clean `### Web Search Resources` bullet list summarizing the relevant URLs and findings.',
      asksRankings ? `TOP COMPETITOR RANKINGS:\n${topCompetitors}` : '',
      relevantProducts.length ? `RELEVANT PRODUCT SPECS:\n${relevantProducts.join('\n')}` : '',
      (asksSeo && relevantSerps.length) ? `RELEVANT SERP RANKINGS:\n${relevantSerps.join('\n')}` : '',
      asksSeo ? `TOP INDIA SERP GAPS: ${topGaps || 'None yet'}` : '',
      asksNews ? `RECENT NEWS:\n${recentHeadlines || 'None yet'}` : '',
      tenderCtx,
      oppCtx,
      hiringCtx,
      trancoCtx,
      auditCtx,
      brochureCtx ? `PDF BROCHURE EXCERPTS:\n${brochureCtx}` : '',
      webCtx ? `LIVE WEB SEARCH RESULTS (GOOGLE INDIA):\n${webCtx}` : '',
      memoryCtx ? `RECALLED MEMORY FROM PREVIOUS CHATS & TRAINED NOTES:\n${memoryCtx}` : '',
      historyCtx ? `CURRENT CONVERSATION HISTORY:\n${historyCtx}` : '',
      `USER QUESTION: ${question}`,
      'Deliver a complete, detailed, chat-friendly answer with clickable resource links.',
    ].filter(Boolean).join('\n\n');

    const genRes = await generateContentWithRetry({
      model: 'gemini-3.5-flash-lite',
      contents: prompt,
      config: { temperature: 0.15, maxOutputTokens: 1800 },
    });

    const answerText = (genRes.text || '').trim();
    saveCopilotMemoryEntry({
      question,
      answer: answerText.slice(0, 700),
      type: 'chat',
      sourcesCount: (webResults || []).length + chunks.length,
    });

    res.json({
      answer: answerText,
      citations: chunks.map((c) => ({
        competitor: c.competitor_name,
        sourceUrl: c.source_url,
        similarity: Number((c.similarity || 0).toFixed(3)),
        excerpt: String(c.chunk_text || '').slice(0, 220),
      })),
      webSources: webResults || [],
      recalledCount: recalledItems.length,
      model: 'gemini-3.5-flash-lite',
      latencyMs: Date.now() - started,
    });
  } catch (err) {
    res.status(500).json({ error: err.message || 'Copilot request failed' });
  }
});

app.get('/api/export/pdf', async (_req, res) => {
  try {
    const data = await getDashboardData(false);
    const pdf = buildSimplePdfBuffer(
      'Godrej MHE Competitor Intelligence — Executive Summary',
      `Generated ${new Date().toISOString().slice(0, 10)} | Public-Data Report`,
      [
        [
          'Live KPIs',
          [
            `Competitors Tracked: ${data.kpis.totalCompetitors}`,
            `Products Extracted: ${data.kpis.productsTracked}`,
            `Godrej SEO Visibility: ${data.kpis.godrejSeoVisibility}/100`,
            `SERP Rankings Logged: ${data.kpis.serpRankingsCount}`,
          ],
        ],
        [
          'Top Ranked Competitors',
          data.scoreboard.slice(0, 8).map((r) => `#${r.overallRank} ${r.name} — Composite ${r.compositeScore} (Vis ${r.visibilityScore})`),
        ],
        [
          'Top India SERP Gaps',
          data.seo.keywordGaps.slice(0, 8).map((g) => `"${g.keyword}" (${g.competitor} #${g.competitorPos})`),
        ],
      ]
    );
    res.setHeader('Content-Type', 'application/pdf');
    res.setHeader('Content-Disposition', 'attachment; filename="godrej_mhe_executive_summary.pdf"');
    res.send(pdf);
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.post('/api/export/battlecard-pdf', (req, res) => {
  const { competitorName = 'Competitor', tier = 1, strengths = [], weaknesses = [], objections = '', strategy = '', offlineNotes = '' } = req.body || {};
  const pdf = buildSimplePdfBuffer(
    `Godrej MHE Battle Card: ${competitorName}`,
    `Tier ${tier} | Public-Data Draft (Add Internal Pricing Offline)`,
    [
      ['Key Strengths', strengths.length ? strengths : ['No strengths data']],
      ['Competitor Weaknesses', weaknesses.length ? weaknesses : ['No weaknesses data']],
      ['Common Objections', [objections || 'No objection scripts yet']],
      ['Recommended Approach', [strategy || 'No winning strategy yet']],
      ['Offline Commercial Notes', [offlineNotes || 'Add internal pricing offline before bid']],
    ]
  );
  res.setHeader('Content-Type', 'application/pdf');
  res.setHeader('Content-Disposition', `attachment; filename="battlecard_${competitorName.replace(/[^a-z0-9]+/gi, '_')}.pdf"`);
  res.send(pdf);
});

app.get('/api/export/csv', async (_req, res) => {
  try {
    const data = await getDashboardData(false);
    const headers = ['Rank', 'Competitor', 'Tier', 'Domain', 'Composite Score', 'Visibility Score', 'Growth Score', 'Threat Score', 'SERP Top 10', 'Products', 'News 30d'];
    const lines = [headers.join(',')];
    for (const r of data.scoreboard) {
      lines.push([
        r.overallRank,
        `"${String(r.name).replace(/"/g, '""')}"`,
        `"${r.tierLabel}"`,
        r.domain,
        r.compositeScore,
        r.visibilityScore,
        r.growthScore,
        r.threatScore,
        r.serpTop10,
        r.productsTracked,
        r.news30d,
      ].join(','));
    }
    res.setHeader('Content-Type', 'text/csv; charset=utf-8');
    res.setHeader('Content-Disposition', 'attachment; filename="godrej_mhe_scoreboard.csv"');
    res.send(lines.join('\n'));
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Safe same-origin proxy with in-memory cache for public competitor product images
const imageCache = new Map();

app.get('/api/image-proxy', async (req, res) => {
  try {
    const rawUrl = String(req.query.url || '').trim();
    const parsed = new URL(rawUrl);
    if (!['http:', 'https:'].includes(parsed.protocol)) {
      return res.status(400).send('Invalid protocol');
    }
    const host = parsed.hostname.toLowerCase();
    if (host === 'localhost' || host === '127.0.0.1' || host.startsWith('10.') || host.startsWith('192.168.') || host.startsWith('169.254.')) {
      return res.status(403).send('Blocked host');
    }
    const cacheKey = parsed.toString();
    if (imageCache.has(cacheKey)) {
      const cached = imageCache.get(cacheKey);
      res.setHeader('Content-Type', cached.ctype);
      res.setHeader('Cache-Control', 'public, max-age=86400');
      return res.send(cached.buf);
    }
    const upstream = await fetch(cacheKey, {
      headers: {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36',
        Accept: 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8',
      },
      signal: AbortSignal.timeout(10_000),
    });
    if (!upstream.ok) {
      return res.status(upstream.status).send('Image unavailable');
    }
    const ctype = upstream.headers.get('content-type') || '';
    if (!ctype.toLowerCase().startsWith('image/')) {
      return res.status(415).send('Not an image');
    }
    const buf = Buffer.from(await upstream.arrayBuffer());
    if (buf.length > 5 * 1024 * 1024) {
      return res.status(413).send('Image too large');
    }
    if (imageCache.size >= 120) {
      imageCache.clear();
    }
    imageCache.set(cacheKey, { ctype, buf });
    res.setHeader('Content-Type', ctype);
    res.setHeader('Cache-Control', 'public, max-age=86400');
    return res.send(buf);
  } catch {
    return res.status(502).send('Image proxy failed');
  }
});

app.post('/api/traffic/track', (req, res) => {
  const pageId = String(req.body?.pageId || 'overview').slice(0, 40);
  const referrer = String(req.body?.referrer || req.headers.referer || 'direct');
  const updated = recordSitePageView(pageId, referrer);
  if (cacheEntry.data && updated) {
    cacheEntry.data.siteTraffic = updated;
  }
  res.json({ ok: true, siteTraffic: updated });
});

app.post('/api/news/refresh', async (_req, res) => {
  try {
    if (!supabase) return res.status(503).json({ error: 'Supabase not configured' });
    const { data: comps } = await supabase.from('competitors').select('id,name,urls_json').eq('active', true);
    const { data: existingRows } = await supabase.from('news_events').select('url').limit(1000);
    const seenUrls = new Set((existingRows || []).map((r) => r.url));

    const queries = [
      { compName: 'Godrej Material Handling', q: 'Godrej Material Handling forklift intralogistics India' },
      { compName: 'Toyota Material Handling India', q: 'Toyota Material Handling India forklift warehouse' },
      { compName: 'Jungheinrich India', q: 'Jungheinrich India forklift warehouse automation' },
      { compName: 'Hyundai Material Handling', q: 'Hyundai forklift material handling India' },
      { compName: 'KION Group (Linde / Dematic / STILL / Baoli)', q: 'Linde KION forklift warehouse India' },
      { compName: null, q: 'India electric forklift warehouse intralogistics GeM tender' },
    ];

    const compByName = new Map((comps || []).map((c) => [c.name, c.id]));
    const toInsert = [];

    await Promise.all(queries.map(async ({ compName, q }) => {
      try {
        const rssUrl = `https://news.google.com/rss/search?q=${encodeURIComponent(q)}&hl=en-IN&gl=IN&ceid=IN:en`;
        const resp = await fetch(rssUrl, { signal: AbortSignal.timeout(7000) });
        if (!resp.ok) return;
        const xml = await resp.text();
        const items = [...xml.matchAll(/<item>([\s\S]*?)<\/item>/g)].slice(0, 6);
        for (const m of items) {
          const block = m[1];
          const title = ((block.match(/<title><!\[CDATA\[(.*?)\]\]><\/title>/) || block.match(/<title>(.*?)<\/title>/))?.[1] || '').replace(/<[^>]+>/g, '').trim();
          const url = (block.match(/<link>(.*?)<\/link>/)?.[1] || '').trim();
          const pubRaw = (block.match(/<pubDate>(.*?)<\/pubDate>/)?.[1] || '').trim();
          const source = ((block.match(/<source[^>]*>(.*?)<\/source>/)?.[1] || 'Google News India')).replace(/<[^>]+>/g, '').trim();
          if (!title || !url || seenUrls.has(url)) continue;
          seenUrls.add(url);
          const pubDate = pubRaw ? new Date(pubRaw) : new Date();
          const publishedAt = Number.isNaN(pubDate.getTime()) ? new Date().toISOString() : pubDate.toISOString();
          const low = title.toLowerCase();
          const category = /launch|unveil|new model|electric|lithium/i.test(low)
            ? 'Product Launch'
            : (/plant|factory|facility|expand|capex|center/i.test(low)
              ? 'Facility/Capex'
              : (/partner|deal|order|acquire|tender/i.test(low) ? 'Partnership/Deal' : 'General'));
          toInsert.push({
            competitor_id: compName ? (compByName.get(compName) || null) : null,
            title,
            source_name: source,
            url,
            published_at: publishedAt,
            category,
            ai_summary: `${title} (${source}) — Real-time Google News India feed.`,
          });
        }
      } catch {
        // Continue other queries cleanly
      }
    }));

    if (toInsert.length > 0) {
      await supabase.from('news_events').insert(toInsert);
    }
    const fresh = await getDashboardData(true);
    res.json({ ok: true, added: toInsert.length, totalNews: fresh.news.length });
  } catch (err) {
    res.status(500).json({ error: err.message || 'Live news refresh failed' });
  }
});

app.post('/api/tenders/refresh', async (_req, res) => {
  try {
    const NOISE = ['facebook.com', 'instagram.com', 'youtube.com', 'linkedin.com', 'twitter.com', 'x.com'];
    const isClean = (u) => {
      const low = String(u || '').toLowerCase();
      return low.startsWith('http') && !NOISE.some((d) => low.includes(d));
    };
    const results = [];
    const seenUrls = new Set();
    const todayIso = new Date().toISOString().slice(0, 10);

    // 1) Live Serper.dev Google India search for GeM / CPPP / IREPS MHE tenders
    if (process.env.SERPER_API_KEY) {
      const queries = [
        'site:gem.gov.in OR site:eprocure.gov.in OR site:ireps.gov.in forklift OR "reach truck" OR stacker tender',
        '"forklift" OR "pallet truck" OR "material handling" GeM PSU Railways tender India',
      ];
      await Promise.all(queries.map(async (q) => {
        try {
          const resp = await fetch('https://google.serper.dev/search', {
            method: 'POST',
            headers: {
              'X-API-KEY': process.env.SERPER_API_KEY,
              'Content-Type': 'application/json',
            },
            body: JSON.stringify({ q, gl: 'in', hl: 'en', num: 8 }),
            signal: AbortSignal.timeout(7000),
          });
          if (!resp.ok) return;
          const json = await resp.json();
          for (const item of json.organic || []) {
            if (!isClean(item.link) || seenUrls.has(item.link)) continue;
            seenUrls.add(item.link);
            let host = '';
            try { host = new URL(item.link).hostname.replace(/^www\./, ''); } catch { }
            results.push({
              title: String(item.title || '').trim(),
              url: item.link,
              source: host || 'Public Tender Portal',
              snippet: String(item.snippet || '').slice(0, 180),
              date: todayIso,
              type: /gem\.gov|eprocure|etenders|ireps/i.test(item.link) ? 'Govt Portal' : 'Public Listing',
            });
          }
        } catch {
          // Non-fatal
        }
      }));
    }

    // 2) Live Google News India RSS for GeM / PSU / Defence forklift tenders
    try {
      const rssUrl = 'https://news.google.com/rss/search?q=GeM+forklift+tender+India+OR+CPPP+material+handling+tender&hl=en-IN&gl=IN&ceid=IN:en';
      const resp = await fetch(rssUrl, { signal: AbortSignal.timeout(6000) });
      if (resp.ok) {
        const xml = await resp.text();
        const items = [...xml.matchAll(/<item>([\s\S]*?)<\/item>/g)].slice(0, 8);
        for (const m of items) {
          const block = m[1];
          const title = ((block.match(/<title><!\[CDATA\[(.*?)\]\]><\/title>/) || block.match(/<title>(.*?)<\/title>/))?.[1] || '').replace(/<[^>]+>/g, '').trim();
          const url = (block.match(/<link>(.*?)<\/link>/)?.[1] || '').trim();
          const pubRaw = (block.match(/<pubDate>(.*?)<\/pubDate>/)?.[1] || '').trim();
          const source = ((block.match(/<source[^>]*>(.*?)<\/source>/)?.[1] || 'Google News India')).replace(/<[^>]+>/g, '').trim();
          if (!title || !isClean(url) || seenUrls.has(url)) continue;
          seenUrls.add(url);
          const d = pubRaw ? new Date(pubRaw) : new Date();
          results.push({
            title,
            url,
            source,
            snippet: 'Live procurement news / tender coverage',
            date: Number.isNaN(d.getTime()) ? todayIso : d.toISOString().slice(0, 10),
            type: 'Tender News',
          });
        }
      }
    } catch {
      // Non-fatal
    }

    memLiveTenders = results;
    try {
      fs.mkdirSync(DATA_DIR, { recursive: true });
      fs.writeFileSync(LIVE_TENDERS_PATH, JSON.stringify(results, null, 2), 'utf-8');
    } catch {
      // Serverless read-only fallback
    }
    const fresh = await getDashboardData(true);
    res.json({ ok: true, count: results.length, live: fresh.tenders?.live || results });
  } catch (err) {
    res.status(500).json({ error: err.message || 'Live tender refresh failed' });
  }
});

// Serve screenshots and built React frontend if present
const screenshotsDir = path.resolve(__dirname, '../web/public/screenshots');
if (fs.existsSync(screenshotsDir)) {
  app.use('/screenshots', express.static(screenshotsDir));
}
const distDir = path.resolve(__dirname, '../web/dist');
if (fs.existsSync(distDir)) {
  app.use(express.static(distDir));
  app.get('*', (_req, res) => {
    res.sendFile(path.join(distDir, 'index.html'));
  });
}

if (!process.env.VERCEL) {
  app.listen(PORT, () => {
    console.log(`Godrej MHE API Server listening on http://localhost:${PORT}`);
    getDashboardData(false).catch(() => { });
  });
}

export default app;
