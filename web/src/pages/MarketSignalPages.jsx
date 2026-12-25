import React, { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { RefreshCw } from 'lucide-react';
import { Badge, CHART_COLORS, Card, EmptyState, ExternalLinkPill, GuardrailBanner, KpiCard } from '../components/UiKit.jsx';

export function TrafficPage({ data, onRefresh }) {
  const { traffic = {}, trancoTraffic = null, siteTraffic = {} } = data;
  const [refreshingLive, setRefreshingLive] = useState(false);
  const [liveStatus, setLiveStatus] = useState('');
  const domains = traffic.domains || [];
  const bucketMix = traffic.bucketMix || [];
  const total = Math.max(1, traffic.totalProxyVisits || 0);
  const trancoDomains = (trancoTraffic?.domains || []).filter((d) => d.latestRank);
  const cruxSpeeds = trancoTraffic?.cruxSpeeds || [];
  const rankedCharts = useMemo(() => {
    const byDate = new Map();
    const top4 = trancoDomains.slice(0, 5);
    for (const d of top4) {
      for (const pt of d.series || []) {
        if (!byDate.has(pt.date)) byDate.set(pt.date, { date: pt.date });
        byDate.get(pt.date)[d.domain] = pt.rank;
      }
    }
    return { keys: top4.map((d) => d.domain), rows: [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date)) };
  }, [trancoDomains]);

  const pageViewRows = Object.entries(siteTraffic?.pageViews || {})
    .map(([page, views]) => ({
      page,
      views,
      clicks: siteTraffic?.pageClicks?.[page] || 0,
      ctr: views > 0 ? Number((((siteTraffic?.pageClicks?.[page] || 0) / views) * 100).toFixed(1)) : 0,
    }))
    .sort((a, b) => b.views - a.views);

  const topClickedLinks = Object.values(siteTraffic?.clickedLinks || {})
    .sort((a, b) => b.clicks - a.clicks)
    .slice(0, 8);

  async function handleRefreshTraffic() {
    setRefreshingLive(true);
    setLiveStatus('');
    try {
      const resp = await fetch('/api/traffic/refresh', { method: 'POST' });
      const json = await resp.json();
      if (!resp.ok) throw new Error(json.error || 'Refresh failed');
      setLiveStatus(`Synced live Tranco global ranks & Google Chrome UX (CrUX) speed across ${json.trancoTraffic?.domains?.length || 0} OEMs.`);
      if (onRefresh) await onRefresh();
    } catch (err) {
      setLiveStatus(`Error: ${err.message}`);
    } finally {
      setRefreshingLive(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Traffic &amp; Click-Rate Intelligence</h1>
          <p className="text-xs text-slate-500">Live Vercel Web Analytics + Portal Click-Through Rate (CTR) + Tranco Global Ranks + Google CrUX Speed + SERP CTR.</p>
        </div>
        <button
          onClick={handleRefreshTraffic}
          disabled={refreshingLive}
          className="inline-flex items-center gap-1.5 text-xs font-semibold bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-3.5 py-2 rounded-lg cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${refreshingLive ? 'animate-spin' : ''}`} />
          {refreshingLive ? 'Syncing Live Telemetry...' : 'Sync Live Tranco & Google CrUX'}
        </button>
      </div>

      {liveStatus && (
        <div className="text-xs bg-blue-50 border border-blue-200 text-blue-800 px-3.5 py-2 rounded-lg font-medium">
          {liveStatus}
        </div>
      )}

      <GuardrailBanner title="Verified Live Telemetry & Honest Attribution (₹0 Stack)">
        Real-time measurements include: (1) <strong>Vercel Web Analytics</strong> + live portal clicks (<strong>{siteTraffic?.totalClicks || 0}</strong> outbound clicks / <strong>{siteTraffic?.clickThroughRate || 0}% CTR</strong>),
        (2) <strong>Tranco API</strong> global domain popularity, (3) <strong>Google CrUX / PageSpeed</strong> real-user load speed, and (4) <strong>Google India SERP CTR Model</strong> across {data.kpis.serpRankingsCount} rankings. (Private competitor GA4 clickstream requires paid SimilarWeb/Semrush APIs outside the ₹0 stack.)
      </GuardrailBanner>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard title="Godrej SERP Click Rate" value={`${traffic.domains?.find((d) => d.tier === 0)?.weightedCtrPct ?? 0}%`} subtitle={`${traffic.godrejProxyVisits.toLocaleString()} est. monthly clicks`} />
        <KpiCard title="Godrej Share of Tracked" value={`${((traffic.godrejProxyVisits / total) * 100).toFixed(1)}%`} subtitle="Across India SERP rankings" />
        <KpiCard
          title="Godrej Tranco Global Rank"
          value={(() => {
            const g = trancoDomains.find((d) => d.domain === 'godrejenterprises.com');
            return g?.latestRank ? `#${g.latestRank.toLocaleString()}` : 'N/A';
          })()}
          subtitle="Lower rank = higher global traffic"
        />
        <KpiCard
          title="Live Portal CTR & Clicks"
          value={`${siteTraffic?.clickThroughRate ?? 0}% (${siteTraffic?.totalClicks ?? 0})`}
          subtitle={`${siteTraffic?.totalVisits || 0} live pageviews · Vercel Analytics ON`}
        />
      </div>

      {domains.length === 0 ? (
        <EmptyState title="No SERP rankings logged yet" description="Run track_serp --mode=baseline to compute organic traffic proxies." />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <Card className="lg:col-span-7 p-4">
            <div className="text-sm font-semibold text-slate-900 mb-3">Estimated Organic Traffic Proxy by Competitor (India)</div>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={domains.slice(0, 10)} layout="vertical" margin={{ left: 40 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="trafficProxy" name="Click Proxy" fill="#2563EB" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card className="lg:col-span-5 p-4">
            <div className="text-sm font-semibold text-slate-900 mb-3">Organic Intent Channels (By Keyword Bucket)</div>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={bucketMix.slice(0, 7)} dataKey="visits" nameKey="bucket" innerRadius={55} outerRadius={88} paddingAngle={2}>
                    {bucketMix.slice(0, 7).map((_entry, idx) => (
                      <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>
      )}

      {/* Tranco Global Rank Trend + Live Portal Traffic */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Card className="lg:col-span-7 p-4">
          <div className="text-sm font-semibold text-slate-900 mb-1">30-Day Global Domain Traffic Rank (Tranco API — Lower = More Traffic)</div>
          <p className="text-[11px] text-slate-500 mb-3">Verified public internet popularity index across OEM domains.</p>
          {rankedCharts.rows.length === 0 ? (
            <EmptyState title="No Tranco data cached yet" description="Run python -m src.pipelines.fetch_traffic to populate 30-day domain trends." />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={rankedCharts.rows}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis reversed tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  {rankedCharts.keys.map((k, idx) => (
                    <Line key={k} type="monotone" dataKey={k} stroke={CHART_COLORS[idx % CHART_COLORS.length]} strokeWidth={2} dot={false} />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card className="lg:col-span-5 p-4 space-y-3">
          <div>
            <div className="text-sm font-semibold text-slate-900">Live Portal Clicks &amp; CTR Telemetry</div>
            <p className="text-[11px] text-slate-500">Real-time pageviews, outbound link clicks &amp; click-through rates across sessions.</p>
          </div>
          {pageViewRows.length === 0 ? (
            <div className="text-xs text-slate-500 py-8 text-center">Navigate or click competitor links to record live telemetry.</div>
          ) : (
            <div className="overflow-y-auto max-h-48">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 px-2.5">Section</th>
                    <th className="py-2 px-2.5 text-right">Views</th>
                    <th className="py-2 px-2.5 text-right">Clicks</th>
                    <th className="py-2 px-2.5 text-right">CTR</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {pageViewRows.map((pv) => (
                    <tr key={pv.page}>
                      <td className="py-1.5 px-2.5 font-medium text-slate-800 capitalize">{pv.page}</td>
                      <td className="py-1.5 px-2.5 text-right font-semibold text-blue-600">{pv.views}</td>
                      <td className="py-1.5 px-2.5 text-right font-semibold text-emerald-700">{pv.clicks}</td>
                      <td className="py-1.5 px-2.5 text-right text-slate-600">{pv.ctr}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {topClickedLinks.length > 0 && (
            <div className="pt-2 border-t border-slate-100">
              <div className="text-[11px] font-semibold text-slate-700 mb-1.5">Most Clicked External Resources</div>
              <div className="space-y-1 max-h-24 overflow-y-auto text-[11px]">
                {topClickedLinks.map((lnk) => (
                  <div key={lnk.domain} className="flex items-center justify-between gap-2 text-slate-600">
                    <span className="truncate">{lnk.domain}</span>
                    <Badge color="blue">{lnk.clicks} clicks</Badge>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      </div>

      {/* Competitor SERP Click-Rate (CTR%) + Live Google CrUX Speed Benchmark */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Card className="lg:col-span-7 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <div>
              <div className="text-sm font-semibold text-slate-900">Competitor Google India Organic Click Rate (CTR %)</div>
              <div className="text-[11px] text-slate-500">Weighted SERP click-through potential from real Google India keyword positions.</div>
            </div>
            <Badge color="blue">Real SERP CTR Model</Badge>
          </div>
          <div className="overflow-x-auto max-h-72">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 sticky top-0">
                <tr>
                  <th className="py-2 px-3">OEM</th>
                  <th className="py-2 px-3">Top 3</th>
                  <th className="py-2 px-3">Top 10</th>
                  <th className="py-2 px-3">Avg SERP CTR</th>
                  <th className="py-2 px-3">Est. Clicks</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {domains.slice(0, 12).map((d) => (
                  <tr key={d.competitorId} className={d.tier === 0 ? 'bg-emerald-50/50 font-semibold' : 'hover:bg-slate-50'}>
                    <td className="py-2 px-3 text-slate-900">{d.name}</td>
                    <td className="py-2 px-3">{d.serpTop3}</td>
                    <td className="py-2 px-3">{d.serpTop10}</td>
                    <td className="py-2 px-3 font-bold text-emerald-700">{d.weightedCtrPct ?? 0}%</td>
                    <td className="py-2 px-3 font-semibold text-blue-700">{d.trafficProxy.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="lg:col-span-5 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <div>
              <div className="text-sm font-semibold text-slate-900">Google CrUX Real-User Speed</div>
              <div className="text-[11px] text-slate-500">Live Chrome UX mobile speed &amp; bounce-risk benchmark.</div>
            </div>
            <Badge color="green">Free CrUX API</Badge>
          </div>
          {cruxSpeeds.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500">
              Click <strong>&quot;Sync Live Tranco &amp; Google CrUX&quot;</strong> above to fetch live Google Chrome user speed scores for Godrej &amp; Top OEMs.
            </div>
          ) : (
            <div className="overflow-x-auto max-h-72">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 px-3">Domain</th>
                    <th className="py-2 px-3">Speed Score</th>
                    <th className="py-2 px-3">LCP / Load</th>
                    <th className="py-2 px-3">UX Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {cruxSpeeds.map((cs) => (
                    <tr key={cs.domain} className={cs.domain.includes('godrej') ? 'bg-emerald-50/50 font-semibold' : ''}>
                      <td className="py-2 px-3">{cs.domain}</td>
                      <td className="py-2 px-3 font-bold text-blue-700">{cs.perfScore != null ? `${cs.perfScore}/100` : '-'}</td>
                      <td className="py-2 px-3">{(cs.lcpMs || cs.ttfbMs) ? `${((cs.lcpMs || cs.ttfbMs) / 1000).toFixed(2)}s` : '-'}</td>
                      <td className="py-2 px-3"><Badge color={cs.status === 'FAST' || cs.status === 'GOOD' ? 'green' : 'amber'}>{cs.status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

export function SeoPage({ data }) {
  const { seo = {}, kpis } = data;
  const dist = seo.rankingDist || { top3: 0, band4_10: 0, band11_20: 0, unranked: 0 };
  const gaps = seo.keywordGaps || [];
  const matchups = seo.matchups || {};
  const sovList = seo.sovList || [];

  const [tab, setTab] = useState('Gap & Distribution');
  const [matchupKey, setMatchupKey] = useState('toyota');
  const [bucketFilter, setBucketFilter] = useState('All');

  const distChart = [
    { name: 'Top 3', value: dist.top3, color: '#2563EB' },
    { name: '4-10', value: dist.band4_10, color: '#0D9488' },
    { name: '11-20', value: dist.band11_20, color: '#D97706' },
    { name: 'Unranked (>20)', value: dist.unranked, color: '#94A3B8' },
  ];

  const buckets = useMemo(() => ['All', ...new Set((seo.latestRankings || []).map((r) => r.bucket).filter(Boolean))], [seo.latestRankings]);
  const filteredRankings = (seo.latestRankings || []).filter((r) => bucketFilter === 'All' || r.bucket === bucketFilter);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">SEO &amp; Keyword Intelligence</h1>
          <p className="text-xs text-slate-500">{kpis.serpKeywordsTracked} India MHE keywords tracked across 12 buyer-journey buckets.</p>
        </div>
        <div className="flex gap-1.5">
          {['Gap & Distribution', 'Head-to-Head Matchups', 'Full SERP Tracker', 'Share of Voice'].map((t) => (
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
      </div>

      {tab === 'Gap & Distribution' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <Card className="lg:col-span-5 p-4">
            <div className="text-sm font-semibold text-slate-900 mb-2">Godrej Ranking Distribution</div>
            <div className="h-64 relative">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={distChart} dataKey="value" nameKey="name" innerRadius={58} outerRadius={86} paddingAngle={2}>
                    {distChart.map((d, i) => <Cell key={i} fill={d.color} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs mt-2">
              {distChart.map((d) => (
                <div key={d.name} className="flex items-center justify-between bg-slate-50 px-2.5 py-1.5 rounded-lg">
                  <span className="flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: d.color }} />
                    {d.name}
                  </span>
                  <span className="font-bold text-slate-900">{d.value}</span>
                </div>
              ))}
            </div>
          </Card>

          <Card className="lg:col-span-7 p-4 overflow-hidden">
            <div className="text-sm font-semibold text-slate-900 mb-3">Keyword Gap Analysis (Competitor Top 10 vs Godrej)</div>
            {gaps.length === 0 ? (
              <EmptyState title="No keyword gaps detected yet" description="Run track_serp --mode=baseline across all 158 keywords." />
            ) : (
              <div className="overflow-x-auto max-h-80">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-500 border-b border-slate-200 sticky top-0">
                    <tr>
                      <th className="py-2 px-3">Keyword</th>
                      <th className="py-2 px-3">Godrej</th>
                      <th className="py-2 px-3">Leader</th>
                      <th className="py-2 px-3">Gap</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {gaps.slice(0, 30).map((g) => (
                      <tr key={g.keywordId} className="hover:bg-slate-50">
                        <td className="py-2 px-3 font-medium text-slate-900">{g.keyword}</td>
                        <td className="py-2 px-3 text-slate-500">{g.godrejPos ?? '>20'}</td>
                        <td className="py-2 px-3">{g.competitor} (#{g.competitorPos})</td>
                        <td className="py-2 px-3 font-bold text-rose-600">-{g.gap}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {tab === 'Head-to-Head Matchups' && (
        <Card className="p-4 space-y-3">
          <div className="flex flex-wrap gap-2">
            {Object.entries(matchups).map(([k, m]) => (
              <button
                key={k}
                onClick={() => setMatchupKey(k)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
                  matchupKey === k ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-700'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
          <div className="overflow-x-auto max-h-96">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 px-3">Keyword</th>
                  <th className="py-2 px-3">Bucket</th>
                  <th className="py-2 px-3">Godrej Pos</th>
                  <th className="py-2 px-3">Competitor Pos</th>
                  <th className="py-2 px-3">Leader</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(matchups[matchupKey]?.rows || []).map((r, i) => (
                  <tr key={i}>
                    <td className="py-2 px-3 font-medium text-slate-900">{r.keyword}</td>
                    <td className="py-2 px-3 text-slate-500">{r.bucket}</td>
                    <td className="py-2 px-3 font-semibold">{r.godrejPos ?? '-'}</td>
                    <td className="py-2 px-3 font-semibold">{r.competitorPos ?? '-'}</td>
                    <td className="py-2 px-3">
                      <Badge color={r.leader === 'Godrej' ? 'green' : 'amber'}>{r.leader}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === 'Full SERP Tracker' && (
        <Card className="p-4 space-y-3">
          <select
            value={bucketFilter}
            onChange={(e) => setBucketFilter(e.target.value)}
            className="text-xs bg-white border border-slate-200 rounded-lg px-3 py-1.5"
          >
            {buckets.map((b) => <option key={b}>{b}</option>)}
          </select>
          <div className="overflow-x-auto max-h-96">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 px-3">Keyword</th>
                  <th className="py-2 px-3">Bucket</th>
                  <th className="py-2 px-3">Pos</th>
                  <th className="py-2 px-3">Domain</th>
                  <th className="py-2 px-3">URL</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredRankings.map((r, i) => (
                  <tr key={i}>
                    <td className="py-2 px-3 font-medium text-slate-900">{r.keyword}</td>
                    <td className="py-2 px-3 text-slate-500">{r.bucket}</td>
                    <td className="py-2 px-3 font-bold">#{r.position}</td>
                    <td className="py-2 px-3">{r.domain}</td>
                    <td className="py-2 px-3"><ExternalLinkPill href={r.url} label="Page" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === 'Share of Voice' && (
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2.5 px-4">Competitor / Domain</th>
                <th className="py-2.5 px-4">Tier</th>
                <th className="py-2.5 px-4">Top 3</th>
                <th className="py-2.5 px-4">Top 10</th>
                <th className="py-2.5 px-4">Avg Pos</th>
                <th className="py-2.5 px-4">Visibility</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sovList.slice(0, 25).map((s) => (
                <tr key={s.domain}>
                  <td className="py-2.5 px-4 font-semibold text-slate-900">{s.competitor} <span className="text-slate-400 font-normal">({s.domain})</span></td>
                  <td className="py-2.5 px-4"><Badge color={s.tier === 'Godrej' ? 'green' : 'slate'}>{s.tier}</Badge></td>
                  <td className="py-2.5 px-4">{s.top3}</td>
                  <td className="py-2.5 px-4">{s.top10}</td>
                  <td className="py-2.5 px-4">{s.avgPos}</td>
                  <td className="py-2.5 px-4 font-bold text-blue-600">{s.visibilityScore}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

export function NewsPage({ data, onRefresh }) {
  const { news = [] } = data;
  const [bucket, setBucket] = useState('All');
  const [selectedDate, setSelectedDate] = useState('');
  const [selectedId, setSelectedId] = useState(news[0]?.id || null);
  const [fetchingLive, setFetchingLive] = useState(false);
  const [syncNotice, setSyncNotice] = useState('');

  const availableDates = useMemo(
    () => [...new Set(news.map((n) => n.date).filter(Boolean))].sort().reverse(),
    [news]
  );

  const filtered = useMemo(() => {
    return news.filter((n) => {
      if (bucket !== 'All' && n.signalBucket !== bucket) return false;
      if (selectedDate && n.date !== selectedDate) return false;
      return true;
    });
  }, [news, bucket, selectedDate]);

  const activeItem = filtered.find((n) => n.id === selectedId) || filtered[0] || null;

  async function handleFetchLiveNews() {
    setFetchingLive(true);
    setSyncNotice('');
    try {
      const resp = await fetch('/api/news/refresh', { method: 'POST' });
      const json = await resp.json();
      if (!resp.ok) throw new Error(json.error || 'Refresh failed');
      setSyncNotice(`Synced real-time Google News India (${json.added} new articles added; ${json.totalNews} total).`);
      if (onRefresh) await onRefresh();
    } catch (err) {
      setSyncNotice(`Error: ${err.message}`);
    } finally {
      setFetchingLive(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">News &amp; Market Signals</h1>
          <p className="text-xs text-slate-500">
            Real-time Google News India &amp; Serper live articles sorted newest-first
            {news[0]?.dateDisplay ? ` · Latest story: ${news[0].dateDisplay}` : ''}.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="text-xs bg-white border border-slate-200 rounded-lg px-2.5 py-1.5"
            title="Filter news by exact date"
          />
          {selectedDate && (
            <button
              onClick={() => setSelectedDate('')}
              className="text-xs px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 cursor-pointer"
            >
              All Dates
            </button>
          )}
          <button
            onClick={handleFetchLiveNews}
            disabled={fetchingLive}
            className="inline-flex items-center gap-1.5 text-xs font-semibold bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white px-3 py-1.5 rounded-lg cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${fetchingLive ? 'animate-spin' : ''}`} />
            {fetchingLive ? 'Fetching Live...' : 'Fetch Live News Now'}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5">
          {['All', 'Product', 'Business', 'Tender', 'Hiring'].map((b) => (
            <button
              key={b}
              onClick={() => setBucket(b)}
              className={`px-3 py-1 rounded-full text-xs font-semibold cursor-pointer ${
                bucket === b ? 'bg-blue-600 text-white' : 'bg-white border border-slate-200 text-slate-600'
              }`}
            >
              {b} ({b === 'All' ? news.length : news.filter((x) => x.signalBucket === b).length})
            </button>
          ))}
        </div>
        {availableDates.length > 0 && (
          <select
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="text-xs bg-white border border-slate-200 rounded-lg px-2.5 py-1"
          >
            <option value="">All Dates ({news.length} stories)</option>
            {availableDates.slice(0, 30).map((d) => (
              <option key={d} value={d}>{d} ({news.filter((n) => n.date === d).length})</option>
            ))}
          </select>
        )}
      </div>

      {syncNotice && (
        <div className="text-xs bg-blue-50 border border-blue-200 text-blue-800 px-3.5 py-2 rounded-lg font-medium">
          {syncNotice}
        </div>
      )}

      {filtered.length === 0 ? (
        <EmptyState title="No stories in this category" description="Select another filter pill or run fetch_news." />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 space-y-2.5 max-h-[600px] overflow-y-auto pr-1">
            {filtered.map((n) => {
              const isSelected = activeItem?.id === n.id;
              return (
                <button
                  key={n.id}
                  onClick={() => setSelectedId(n.id)}
                  className={`w-full text-left p-3.5 rounded-xl border transition cursor-pointer ${
                    isSelected ? 'bg-blue-50/70 border-blue-400 shadow-sm' : 'bg-white border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <Badge color={n.signalBucket === 'Tender' ? 'red' : (n.signalBucket === 'Product' ? 'green' : 'blue')}>
                        {n.category}
                      </Badge>
                      <Badge color={n.sentiment === 'Positive' ? 'teal' : 'slate'}>{n.sentiment}</Badge>
                    </div>
                    <span className="text-[11px] font-medium text-slate-500">{n.dateDisplay || n.date}</span>
                  </div>
                  <div className="text-sm font-semibold text-slate-900 mt-1.5">{n.title}</div>
                  <div className="text-[11px] text-slate-500 mt-1">{n.competitor} · {n.source}</div>
                </button>
              );
            })}
          </div>

          <div className="lg:col-span-5">
            {activeItem && (
              <Card className="p-5 sticky top-4 space-y-3">
                <div className="flex items-center justify-between">
                  <Badge color="violet">AI Summary</Badge>
                  <span className="text-xs font-semibold text-slate-500">Impact {activeItem.impactScore}/10</span>
                </div>
                <h2 className="text-base font-bold text-slate-900">{activeItem.title}</h2>
                <div className="text-xs text-slate-500">
                  {activeItem.competitor} · {activeItem.source} · {activeItem.dateDisplay || activeItem.date}
                </div>
                <p className="text-xs text-slate-700 leading-relaxed bg-slate-50 p-3.5 rounded-lg border border-slate-200">
                  {activeItem.summary || 'No AI summary stored.'}
                </p>
                <a
                  href={activeItem.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold px-4 py-2 rounded-lg"
                >
                  Read full article →
                </a>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export function HiringPage({ data }) {
  const { scoreboard = [], hiringSignals = [] } = data;
  const comps = scoreboard.filter((s) => s.tier > 0);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Hiring Intelligence</h1>
        <p className="text-xs text-slate-500">Public leadership appointments, plant capex, and expansion signals across India MHE.</p>
      </div>

      <GuardrailBanner title="Public Career & News Signals Only">
        LinkedIn automated scraping and paid talent APIs are excluded under AGENTS.md. Signals below are derived from public Google News India RSS and official company announcements.
      </GuardrailBanner>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Card className="lg:col-span-5 p-4">
          <div className="text-sm font-semibold text-slate-900 mb-3">Hiring &amp; Expansion Activity Score</div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comps.slice(0, 10)} layout="vertical" margin={{ left: 30 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="name" width={145} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="hiringSignal" name="Hiring/Expansion Signal" fill="#0D9488" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="lg:col-span-7 p-4 overflow-hidden">
          <div className="text-sm font-semibold text-slate-900 mb-3">Publicly Announced Roles &amp; Expansion ({hiringSignals.length})</div>
          {hiringSignals.length === 0 ? (
            <EmptyState title="No hiring or expansion signals detected yet" description="Signals automatically appear as fetch_news ingests plant, dealer, or leadership news." />
          ) : (
            <div className="overflow-x-auto max-h-80">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-3">Competitor</th>
                    <th className="py-2 px-3">Signal Type</th>
                    <th className="py-2 px-3">Headline</th>
                    <th className="py-2 px-3">Date</th>
                    <th className="py-2 px-3">Link</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {hiringSignals.map((h) => (
                    <tr key={h.id}>
                      <td className="py-2 px-3 font-semibold text-slate-900">{h.competitor}</td>
                      <td className="py-2 px-3"><Badge color="teal">{h.signalType}</Badge></td>
                      <td className="py-2 px-3 text-slate-700">{h.title}</td>
                      <td className="py-2 px-3 text-slate-400">{h.date}</td>
                      <td className="py-2 px-3"><ExternalLinkPill href={h.url} label="Read" /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
