import React, { useMemo, useState } from 'react';
import {
  Activity,
  ArrowRight,
  Download,
  FileSpreadsheet,
  FileText,
  Gavel,
  Globe,
  Lightbulb,
  Presentation,
  Search,
  Star,
  Users,
} from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Badge, Card, CompanyAvatar, EmptyState, ExternalLinkPill, KpiCard, Sparkline } from '../components/UiKit.jsx';

export function OverviewPage({ data, onNavigate }) {
  const { kpis, marketActivity = [], scoreboard = [], news = [], snapshots = [] } = data;
  const [region, setRegion] = useState('India');
  const [timeframe, setTimeframe] = useState('Last 30 days');

  const cutoffDays = timeframe === 'Last 7 days' ? 7 : 30;
  const cutoffIso = new Date(Date.now() - cutoffDays * 86400 * 1000).toISOString().slice(0, 10);

  const filteredActivity = useMemo(
    () => marketActivity.filter((m) => !m.date || m.date >= cutoffIso),
    [marketActivity, cutoffIso]
  );
  const topChanges = snapshots.filter((s) => s.detected_change).slice(0, 3);
  const topNews = useMemo(() => {
    const list = region === 'India'
      ? news.filter((n) => n.date >= cutoffIso || news.length <= 10)
      : news;
    return list.slice(0, 4);
  }, [news, region, cutoffIso]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            {new Date().getHours() < 12 ? 'Good morning' : new Date().getHours() < 17 ? 'Good afternoon' : 'Good evening'}, Rajan
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Here&apos;s what&apos;s happening across the India &amp; global MHE competitive landscape.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={region}
            onChange={(e) => setRegion(e.target.value)}
            className="text-xs font-medium bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-slate-700"
          >
            <option>India</option>
            <option>All Markets</option>
          </select>
          <select
            value={timeframe}
            onChange={(e) => setTimeframe(e.target.value)}
            className="text-xs font-medium bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-slate-700"
          >
            <option>Last 7 days</option>
            <option>Last 30 days</option>
          </select>
        </div>
      </div>

      {/* Top 4 KPI Cards matching Design Board 01 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Market signals"
          value={kpis.marketSignals}
          delta={`${kpis.weeklyActivities} this week`}
          icon={Activity}
          subtitle="News + site change events"
        />
        <KpiCard
          title="Competitors tracked"
          value={kpis.totalCompetitors}
          delta="Tiers 1–3"
          icon={Users}
          subtitle="Anchored vs Godrej MHE"
        />
        <KpiCard
          title="Opportunities"
          value={kpis.opportunitiesCount}
          delta={`Score ${kpis.opportunityScore}`}
          icon={Lightbulb}
          subtitle="India SERP gap targets"
        />
        <KpiCard
          title="Active tenders"
          value={kpis.activeTendersCount}
          delta={`Threat ${kpis.threatScore}`}
          positive={false}
          icon={Gavel}
          subtitle="Public GeM & PSU signals"
        />
      </div>

      {/* Market Activity Chart + AI Executive Brief */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Card className="lg:col-span-7 p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Market Activity</h2>
              <p className="text-xs text-slate-500">Live daily signals from Supabase tables</p>
            </div>
            <Badge color="blue">Live DB</Badge>
          </div>
          {filteredActivity.length === 0 ? (
            <EmptyState title="No market activity points in this window" description="Switch timeframe to Last 30 days or run crawl_sites / fetch_news." />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={filteredActivity}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line type="monotone" dataKey="news" name="News" stroke="#2563EB" strokeWidth={2} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="tenders" name="Tenders" stroke="#0D9488" strokeWidth={2} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="hiring" name="Hiring" stroke="#D97706" strokeWidth={2} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="websiteChanges" name="Website changes" stroke="#7C3AED" strokeWidth={2} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <div className="lg:col-span-5 flex flex-col gap-4">
          <div className="bg-gradient-to-br from-blue-50 via-indigo-50/70 to-white border border-blue-200 rounded-xl p-4 shadow-sm flex-1 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <span className="text-sm font-bold text-slate-900">AI Executive Brief</span>
                <Badge color="violet">Live Synthesis</Badge>
              </div>
              <p className="text-xs text-slate-700 mt-2 leading-relaxed">
                Monitoring <strong>{kpis.totalCompetitors}</strong> MHE competitors with{' '}
                <strong>{kpis.productsTracked}</strong> extracted product models,{' '}
                <strong>{kpis.serpRankingsCount}</strong> India SERP rankings, and{' '}
                <strong>{news.length}</strong> news signals. Godrej SEO visibility is currently{' '}
                <strong>{kpis.godrejSeoVisibility}/100</strong> with{' '}
                <strong>{kpis.opportunitiesCount}</strong> immediate keyword gaps to target.
              </p>
              {topNews.length > 0 && (
                <div className="mt-3 space-y-1.5 border-t border-blue-100 pt-2.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Top Recent Headlines</div>
                  {topNews.slice(0, 2).map((n) => (
                    <a
                      key={n.id}
                      href={n.url}
                      target="_blank"
                      rel="noreferrer"
                      className="block text-xs text-slate-800 hover:text-blue-700 truncate"
                    >
                      • <span className="font-semibold">{n.competitor}:</span> {n.title}
                    </a>
                  ))}
                </div>
              )}
            </div>
            <div className="mt-4 flex gap-2">
              <button
                onClick={() => onNavigate('copilot')}
                className="inline-flex items-center gap-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold px-3.5 py-2 rounded-lg transition cursor-pointer"
              >
                Ask AI Copilot <ArrowRight className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => onNavigate('reports')}
                className="inline-flex items-center gap-1.5 bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 text-xs font-semibold px-3 py-2 rounded-lg transition cursor-pointer"
              >
                Export Brief
              </button>
            </div>
          </div>

          <Card className="p-4">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-slate-800">Top Visibility Leaders</span>
              <button onClick={() => onNavigate('landscape')} className="text-[11px] text-blue-600 font-medium cursor-pointer">
                View all →
              </button>
            </div>
            <div className="space-y-2">
              {scoreboard.slice(0, 4).map((c) => (
                <div key={c.competitorId} className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="text-slate-400 w-4 font-semibold">{c.overallRank}</span>
                    <CompanyAvatar domain={c.domain} name={c.name} size={20} />
                    <span className="font-medium text-slate-800 truncate">{c.name}</span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="font-semibold text-slate-900">{c.visibilityScore}</span>
                    <Badge color={c.tier === 0 ? 'green' : 'slate'}>{c.tierLabel}</Badge>
                  </div>
                </div>
              ))}
              {topChanges.length > 0 && (
                <div className="pt-2 border-t border-slate-100 text-[11px] text-slate-500">
                  Latest site change: <span className="font-medium text-slate-700">{topChanges[0].url}</span>
                </div>
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

export function LandscapePage({ data, watchlist, toggleWatchlist, onSelectCompetitor }) {
  const { scoreboard = [] } = data;
  const [tierFilter, setTierFilter] = useState('All');
  const [search, setSearch] = useState('');
  const [watchOnly, setWatchOnly] = useState(false);

  const filtered = useMemo(() => {
    return scoreboard.filter((row) => {
      if (tierFilter !== 'All' && row.tierLabel !== tierFilter) return false;
      if (watchOnly && !watchlist.has(row.competitorId)) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        if (!row.name.toLowerCase().includes(q) && !row.domain.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [scoreboard, tierFilter, watchOnly, search, watchlist]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Competitor Landscape</h1>
          <p className="text-xs text-slate-500">Composite ranking across India SERP visibility, product depth, and market activity.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search companies..."
              className="pl-8 pr-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <select
            value={tierFilter}
            onChange={(e) => setTierFilter(e.target.value)}
            className="text-xs bg-white border border-slate-200 rounded-lg px-2.5 py-1.5"
          >
            <option>All</option>
            <option>Godrej (You)</option>
            <option>Tier 1</option>
            <option>Tier 2</option>
            <option>Tier 3</option>
          </select>
          <button
            onClick={() => setWatchOnly((v) => !v)}
            className={`text-xs font-medium px-3 py-1.5 rounded-lg border cursor-pointer ${
              watchOnly ? 'bg-amber-50 border-amber-300 text-amber-800' : 'bg-white border-slate-200 text-slate-700'
            }`}
          >
            ★ Watchlist ({watchlist.size})
          </button>
        </div>
      </div>

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-4">#</th>
                <th className="py-3 px-4">Company</th>
                <th className="py-3 px-4">Visibility Score</th>
                <th className="py-3 px-4">Growth / Trend</th>
                <th className="py-3 px-4">Threat</th>
                <th className="py-3 px-4">SERP Top 10</th>
                <th className="py-3 px-4">Products</th>
                <th className="py-3 px-4 text-center">Watchlist</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filtered.map((row) => {
                const watched = watchlist.has(row.competitorId);
                const sparkPts = [
                  Math.max(4, row.visibilityScore * 0.7),
                  Math.max(5, row.visibilityScore * 0.8),
                  Math.max(6, row.visibilityScore * 0.75 + row.growthScore * 0.1),
                  Math.max(6, row.visibilityScore + 2),
                ];
                return (
                  <tr key={row.competitorId} className="hover:bg-slate-50/80 transition">
                    <td className="py-3 px-4 font-semibold text-slate-500">{row.overallRank}</td>
                    <td className="py-3 px-4">
                      <button
                        onClick={() => onSelectCompetitor(row.competitorId)}
                        className="flex items-center gap-2.5 text-left group cursor-pointer"
                      >
                        <CompanyAvatar domain={row.domain} name={row.name} size={24} />
                        <div>
                          <div className="font-semibold text-slate-900 group-hover:text-blue-600">{row.name}</div>
                          <div className="text-[11px] text-slate-400">{row.tierLabel} · {row.domain}</div>
                        </div>
                      </button>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-900 w-9">{row.visibilityScore}</span>
                        <div className="w-24 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                          <div className="h-full bg-blue-600 rounded-full" style={{ width: `${Math.min(100, row.visibilityScore)}%` }} />
                        </div>
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2">
                        <Sparkline points={sparkPts} positive={row.rankDelta >= 0} />
                        <span className={`font-semibold ${row.rankDelta >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                          {row.rankMovement}
                        </span>
                      </div>
                    </td>
                    <td className="py-3 px-4 font-semibold text-slate-700">{row.threatScore}</td>
                    <td className="py-3 px-4 text-slate-700">{row.serpTop10}</td>
                    <td className="py-3 px-4 text-slate-700">{row.productsTracked}</td>
                    <td className="py-3 px-4 text-center">
                      <button
                        onClick={() => toggleWatchlist(row.competitorId)}
                        className="p-1 rounded hover:bg-amber-50 cursor-pointer"
                        title="Toggle Watchlist"
                      >
                        <Star className={`w-4 h-4 ${watched ? 'fill-amber-400 text-amber-500' : 'text-slate-300'}`} />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

export function MonitoringPage({ data, selectedCompId, setSelectedCompId, watchlist, toggleWatchlist }) {
  const { competitors = [], snapshots = [], products = [], news = [], hiringSignals = [] } = data;
  const [subTab, setSubTab] = useState('Website Changes');

  const comp = competitors.find((c) => c.id === selectedCompId) || competitors[0];
  if (!comp) return <EmptyState title="No competitors seeded" description="Run python -m src.db.seed_db to populate competitors." />;

  const compSnaps = snapshots.filter((s) => s.competitor_id === comp.id);
  const compProds = products.filter((p) => p.competitor_id === comp.id);
  const compNews = news.filter((n) => n.competitorId === comp.id);
  const compHiring = hiringSignals.filter((h) => h.competitorId === comp.id);
  const tracked = watchlist.has(comp.id);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <select
          value={comp.id}
          onChange={(e) => setSelectedCompId(e.target.value)}
          className="text-xs font-semibold bg-white border border-slate-200 rounded-lg px-3 py-2 text-slate-800"
        >
          {competitors.map((c) => (
            <option key={c.id} value={c.id}>
              [{c.tier === 0 ? 'Baseline' : `Tier ${c.tier}`}] {c.name}
            </option>
          ))}
        </select>
      </div>

      {/* Competitor Profile Banner matching Design Board 03 */}
      <Card className="p-5 bg-gradient-to-r from-[#0F2342] to-[#1D3E73] text-white border-0">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="bg-white p-1.5 rounded-xl">
              <CompanyAvatar domain={comp.domain} name={comp.name} size={40} />
            </div>
            <div>
              <h1 className="text-lg font-bold">{comp.name}</h1>
              <div className="text-xs text-blue-100 flex flex-wrap items-center gap-3 mt-0.5">
                <span>Tier: {comp.tier === 0 ? 'Godrej Baseline' : `Tier ${comp.tier}`}</span>
                <span>•</span>
                <a href={`https://${comp.domain}`} target="_blank" rel="noreferrer" className="underline inline-flex items-center gap-1">
                  <Globe className="w-3 h-3" /> {comp.domain}
                </a>
              </div>
            </div>
          </div>
          <button
            onClick={() => toggleWatchlist(comp.id)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
              tracked ? 'bg-amber-400 text-slate-900' : 'bg-white/10 text-white hover:bg-white/20'
            }`}
          >
            <Star className={`w-3.5 h-3.5 ${tracked ? 'fill-slate-900' : ''}`} />
            {tracked ? 'Tracked' : 'Track'}
          </button>
        </div>
      </Card>

      {/* Sub-tabs */}
      <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2">
        {['Overview', 'Website Changes', 'Products', 'News', 'Hiring', 'Public URLs'].map((t) => (
          <button
            key={t}
            onClick={() => setSubTab(t)}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer transition ${
              subTab === t ? 'bg-blue-600 text-white' : 'bg-white text-slate-600 hover:bg-slate-100 border border-slate-200'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {subTab === 'Overview' && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <KpiCard title="Crawled Snapshots" value={compSnaps.length} />
          <KpiCard title="Detected Changes" value={compSnaps.filter((s) => s.detected_change).length} />
          <KpiCard title="Extracted Products" value={compProds.length} />
          <KpiCard title="India News (30d)" value={compNews.length} />
        </div>
      )}

      {subTab === 'Website Changes' && (
        <div className="space-y-3">
          {compSnaps.length === 0 ? (
            <EmptyState title={`No snapshots yet for ${comp.name}`} description="Run python -m src.pipelines.crawl_sites to capture webpage and PDF brochure snapshots." />
          ) : (
            compSnaps.map((snap) => (
              <Card key={snap.id} className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <div className="flex items-center gap-2">
                    <Badge color={snap.detected_change ? 'amber' : 'green'}>
                      {snap.detected_change ? 'Changed' : 'Baseline'}
                    </Badge>
                    <ExternalLinkPill href={snap.url} label={snap.url} />
                  </div>
                  <span className="text-[11px] text-slate-400">{String(snap.crawled_at || '').slice(0, 10)}</span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-slate-600 max-h-36 overflow-y-auto whitespace-pre-wrap">
                    {String(snap.raw_markdown || '').slice(0, 500) || 'No markdown preview'}
                  </div>
                  <div className="bg-blue-50/50 border border-blue-100 rounded-lg p-3">
                    <div className="font-semibold text-slate-900 mb-1">AI Change Summary</div>
                    <p className="text-slate-700">{snap.summary_json?.what_changed || 'Initial baseline snapshot captured.'}</p>
                    <div className="text-[11px] text-slate-400 mt-2">SHA-256: {String(snap.content_hash || '').slice(0, 20)}...</div>
                  </div>
                </div>
              </Card>
            ))
          )}
        </div>
      )}

      {subTab === 'Products' && (
        compProds.length === 0 ? (
          <EmptyState title="No extracted models yet" description="Run crawl_sites to extract structured product specifications." />
        ) : (
          <Card className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2.5 px-4">Model</th>
                  <th className="py-2.5 px-4">Category</th>
                  <th className="py-2.5 px-4">Capacity (kg)</th>
                  <th className="py-2.5 px-4">Lift Height (mm)</th>
                  <th className="py-2.5 px-4">Battery</th>
                  <th className="py-2.5 px-4">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {compProds.map((p) => (
                  <tr key={p.id}>
                    <td className="py-2.5 px-4 font-semibold text-slate-900">{p.model_name}</td>
                    <td className="py-2.5 px-4">{p.category}</td>
                    <td className="py-2.5 px-4">{p.capacity_kg ?? '-'}</td>
                    <td className="py-2.5 px-4">{p.lift_height_mm ?? '-'}</td>
                    <td className="py-2.5 px-4">{p.battery_type || '-'}</td>
                    <td className="py-2.5 px-4"><ExternalLinkPill href={p.source_url} label="Source" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )
      )}

      {subTab === 'News' && (
        compNews.length === 0 ? (
          <EmptyState title="No India news found" description="Run fetch_news to ingest recent Google News RSS coverage." />
        ) : (
          <div className="space-y-2.5">
            {compNews.map((n) => (
              <Card key={n.id} className="p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge color="blue">{n.category}</Badge>
                    <Badge color={n.sentiment === 'Positive' ? 'green' : 'slate'}>{n.sentiment}</Badge>
                  </div>
                  <span className="text-[11px] text-slate-400">{n.date}</span>
                </div>
                <a href={n.url} target="_blank" rel="noreferrer" className="block text-sm font-semibold text-slate-900 hover:text-blue-600 mt-1.5">
                  {n.title}
                </a>
                <p className="text-xs text-slate-600 mt-1">{n.summary}</p>
              </Card>
            ))}
          </div>
        )
      )}

      {subTab === 'Hiring' && (
        compHiring.length === 0 ? (
          <EmptyState title="No hiring or expansion news yet" description="Public hiring & plant expansion signals appear here when detected." />
        ) : (
          <div className="space-y-2">
            {compHiring.map((h) => (
              <Card key={h.id} className="p-3.5 flex items-center justify-between gap-3">
                <div>
                  <Badge color="amber">{h.signalType}</Badge>
                  <div className="text-xs font-semibold text-slate-900 mt-1">{h.title}</div>
                </div>
                <ExternalLinkPill href={h.url} label="Read" />
              </Card>
            ))}
          </div>
        )
      )}

      {subTab === 'Public URLs' && (
        <Card className="p-4 text-xs space-y-2">
          <div className="font-semibold text-slate-800">Monitored URLs & News Keywords</div>
          <pre className="bg-slate-50 p-3 rounded-lg border border-slate-200 overflow-x-auto text-[11px]">
            {JSON.stringify(comp.urls_json, null, 2)}
          </pre>
        </Card>
      )}
    </div>
  );
}

export function ReportsExportsPage({ data }) {
  const [tab, setTab] = useState('Standard Reports');

  const templates = [
    { title: 'Executive Summary & Rankings', desc: 'Live KPIs, Top Competitors & SERP Gaps', badge: 'PDF', color: 'red', icon: FileText, href: '/api/export/pdf' },
    { title: 'Competitor Scoreboard Export', desc: 'Complete CSV/Excel compatible rankings', badge: 'CSV / Excel', color: 'green', icon: FileSpreadsheet, href: '/api/export/csv' },
    { title: 'Market Trends Brief', desc: 'Board summary PDF from Supabase tables', badge: 'PDF', color: 'amber', icon: Presentation, href: '/api/export/pdf' },
    { title: 'SERP & Opportunity Snapshot', desc: 'Downloadable live keyword visibility data', badge: 'CSV / Excel', color: 'violet', icon: Download, href: '/api/export/csv' },
  ];

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Reports & Exports</h1>
        <p className="text-xs text-slate-500">Download live competitive intelligence exports directly from Supabase.</p>
      </div>

      <div className="flex gap-1.5">
        {['Standard Reports', 'Scheduled Digest'].map((t) => (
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

      {tab === 'Standard Reports' ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {templates.map((tpl) => {
            const Icon = tpl.icon;
            return (
              <Card key={tpl.title} className="p-4 flex flex-col justify-between gap-4">
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="w-8 h-8 rounded-lg bg-slate-100 text-slate-700 flex items-center justify-center">
                      <Icon className="w-4 h-4" />
                    </span>
                    <Badge color={tpl.color}>{tpl.badge}</Badge>
                  </div>
                  <div className="text-sm font-semibold text-slate-900">{tpl.title}</div>
                  <div className="text-xs text-slate-500 mt-1">{tpl.desc}</div>
                </div>
                <a
                  href={tpl.href}
                  className="inline-flex items-center justify-center gap-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold py-2 px-3 rounded-lg transition"
                >
                  <Download className="w-3.5 h-3.5" /> Download
                </a>
              </Card>
            );
          })}
        </div>
      ) : (
        <Card className="p-4 text-xs space-y-2">
          <div className="font-semibold text-slate-900">Monday Morning HTML Email Digest</div>
          <p className="text-slate-600">
            Automated every Monday via <code className="bg-slate-100 px-1 rounded">.github/workflows/weekly_intel.yml</code> to{' '}
            <strong>{data.connectors?.digestRecipients || 'configured recipients'}</strong>.
          </p>
        </Card>
      )}
    </div>
  );
}
