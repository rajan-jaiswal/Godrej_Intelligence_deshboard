import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  Briefcase,
  Building2,
  Download,
  FileSearch,
  Gavel,
  Globe,
  Layers,
  LayoutDashboard,
  Lightbulb,
  Lock,
  Menu,
  Newspaper,
  RefreshCw,
  Search,
  Settings,
  Shield,
  TrendingUp,
  X,
} from 'lucide-react';
import { OverviewPage, LandscapePage, MonitoringPage, ReportsExportsPage } from './pages/OverviewPages.jsx';
import { TrafficPage, SeoPage, NewsPage, HiringPage } from './pages/MarketSignalPages.jsx';
import { ProductComparisonPage, MarketSwotPage, BattleCardsPage, OpportunityPage, TenderPage } from './pages/StrategyPages.jsx';
import { CopilotPage, AlertsPage, AdminPage, WebsiteImprovementsPage } from './pages/CopilotAdminPages.jsx';

class PageErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }
  static getDerivedStateFromError(error) {
    return { error };
  }
  render() {
    if (this.state.error) {
      return (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 p-4 rounded-xl text-xs space-y-2">
          <div className="font-bold">Unable to render this view cleanly</div>
          <div>{String(this.state.error?.message || this.state.error)}</div>
        </div>
      );
    }
    return this.props.children;
  }
}

const NAV_ITEMS = [
  { id: 'overview', num: '01', label: 'Executive Overview', icon: LayoutDashboard },
  { id: 'landscape', num: '02', label: 'Competitor Landscape', icon: BarChart3 },
  { id: 'monitoring', num: '03', label: 'Competitor Monitoring', icon: Activity },
  { id: 'traffic', num: '04', label: 'Traffic Intelligence', icon: TrendingUp },
  { id: 'seo', num: '05', label: 'SEO & Keywords', icon: Search },
  { id: 'news', num: '06', label: 'News & Signals', icon: Newspaper },
  { id: 'hiring', num: '07', label: 'Hiring Intelligence', icon: Briefcase },
  { id: 'products', num: '08', label: 'Product Comparison', icon: Layers },
  { id: 'swot', num: '09', label: 'Market & SWOT', icon: Globe },
  { id: 'battlecards', num: '10', label: 'Sales Battle Cards', icon: Shield },
  { id: 'opportunities', num: '11', label: 'Opportunity Center', icon: Lightbulb },
  { id: 'tenders', num: '12', label: 'Tender Intelligence', icon: Gavel },
  { id: 'copilot', num: '13', label: 'AI Copilot', icon: Bot },
  { id: 'alerts', num: '14', label: 'Alerts & Watchlists', icon: Bell },
  { id: 'reports', num: '15', label: 'Reports & Exports', icon: Download },
  { id: 'admin', num: '16', label: 'Admin & Data Sources', icon: Settings },
  { id: 'webaudit', num: '17', label: 'Website UX & Audit', icon: FileSearch },
];

export default function App() {
  const [activePage, setActivePage] = useState('overview');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [authRequired, setAuthRequired] = useState(false);
  const [authenticated, setAuthenticated] = useState(() => sessionStorage.getItem('mhe_auth') === '1');
  const [passcode, setPasscode] = useState('');
  const [authError, setAuthError] = useState('');
  const [selectedCompId, setSelectedCompId] = useState(null);
  const [watchlist, setWatchlist] = useState(new Set());

  async function loadDashboard(force = false) {
    setLoading(true);
    setError('');
    try {
      const healthRes = await fetch('/api/health');
      const health = await healthRes.json();
      if (health.authRequired && !authenticated) {
        setAuthRequired(true);
        setLoading(false);
        return;
      }
      const res = await fetch(`/api/dashboard${force ? '?refresh=1' : ''}`);
      const json = await res.json();
      if (!res.ok) throw new Error(json.error || 'Failed to load dashboard');
      setData(json);
      if (!selectedCompId && json.competitors?.length) {
        const firstTier1 = json.competitors.find((c) => Number(c.tier) === 1) || json.competitors[0];
        setSelectedCompId(firstTier1.id);
      }
      setWatchlist((prev) => {
        if (prev.size > 0) return prev;
        return new Set((json.competitors || []).filter((c) => Number(c.tier) === 1).map((c) => c.id));
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (typeof window === 'undefined') return;
    if (['localhost', '127.0.0.1'].includes(window.location.hostname)) return;
    if (document.querySelector('script[data-vercel-insights]')) return;
    const s = document.createElement('script');
    s.src = '/_vercel/insights/script.js';
    s.defer = true;
    s.dataset.vercelInsights = '1';
    document.body.appendChild(s);
  }, []);

  useEffect(() => {
    loadDashboard(false);
  }, [authenticated]);

  useEffect(() => {
    if (authRequired && !authenticated) return;
    fetch('/api/traffic/track', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'pageview', pageId: activePage, referrer: document.referrer || 'direct' }),
    }).catch(() => {});
  }, [activePage, authenticated, authRequired]);

  useEffect(() => {
    if (authRequired && !authenticated) return;
    const onDocClick = (e) => {
      const anchor = e.target?.closest?.('a[href^="http"]');
      if (!anchor) return;
      try {
        const parsed = new URL(anchor.href);
        fetch('/api/traffic/track', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          keepalive: true,
          body: JSON.stringify({
            type: 'click',
            pageId: activePage,
            targetUrl: anchor.href,
            targetDomain: parsed.hostname.replace(/^www\./, ''),
            label: (anchor.textContent || parsed.hostname).trim(),
          }),
        }).catch(() => {});
      } catch {
        // Ignore invalid URL
      }
    };
    document.addEventListener('click', onDocClick);
    return () => document.removeEventListener('click', onDocClick);
  }, [activePage, authenticated, authRequired]);

  async function handleUnlock(e) {
    e.preventDefault();
    setAuthError('');
    const res = await fetch('/api/auth/verify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: passcode }),
    });
    if (res.ok) {
      sessionStorage.setItem('mhe_auth', '1');
      setAuthenticated(true);
      setAuthRequired(false);
    } else {
      setAuthError('Invalid passcode.');
    }
  }

  function toggleWatchlist(cid) {
    setWatchlist((prev) => {
      const next = new Set(prev);
      if (next.has(cid)) next.delete(cid);
      else next.add(cid);
      return next;
    });
  }

  if (authRequired && !authenticated) {
    return (
      <div className="min-h-screen bg-[#0F2342] flex items-center justify-center p-4">
        <form onSubmit={handleUnlock} className="bg-white rounded-2xl shadow-xl p-6 w-full max-w-sm space-y-4">
          <div className="flex items-center gap-2.5">
            <span className="w-9 h-9 rounded-xl bg-blue-600 text-white flex items-center justify-center font-bold">
              <Lock className="w-4 h-4" />
            </span>
            <div>
              <h1 className="text-base font-bold text-slate-900">Godrej MHE Intelligence</h1>
              <p className="text-xs text-slate-500">Enter workspace passcode to unlock</p>
            </div>
          </div>
          <input
            type="password"
            value={passcode}
            onChange={(e) => setPasscode(e.target.value)}
            placeholder="Access passcode"
            className="w-full text-sm border border-slate-200 rounded-xl px-3.5 py-2.5 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          {authError && <div className="text-xs text-rose-600 font-medium">{authError}</div>}
          <button type="submit" className="w-full bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold py-2.5 rounded-xl cursor-pointer">
            Unlock Workspace
          </button>
        </form>
      </div>
    );
  }

  function renderPage() {
    if (loading && !data) {
      return (
        <div className="p-12 text-center text-sm text-slate-500">
          Loading live Supabase intelligence...
        </div>
      );
    }
    if (error && !data) {
      return (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 p-4 rounded-xl text-xs">
          <strong>API Error:</strong> {error}
        </div>
      );
    }
    if (!data) return null;

    switch (activePage) {
      case 'overview':
        return <OverviewPage data={data} onNavigate={setActivePage} />;
      case 'landscape':
        return (
          <LandscapePage
            data={data}
            watchlist={watchlist}
            toggleWatchlist={toggleWatchlist}
            onSelectCompetitor={(cid) => {
              setSelectedCompId(cid);
              setActivePage('monitoring');
            }}
          />
        );
      case 'monitoring':
        return (
          <MonitoringPage
            data={data}
            selectedCompId={selectedCompId}
            setSelectedCompId={setSelectedCompId}
            watchlist={watchlist}
            toggleWatchlist={toggleWatchlist}
          />
        );
      case 'traffic':
        return <TrafficPage data={data} onRefresh={() => loadDashboard(true)} />;
      case 'seo':
        return <SeoPage data={data} />;
      case 'news':
        return <NewsPage data={data} onRefresh={() => loadDashboard(true)} />;
      case 'hiring':
        return <HiringPage data={data} />;
      case 'products':
        return <ProductComparisonPage data={data} />;
      case 'swot':
        return <MarketSwotPage data={data} />;
      case 'battlecards':
        return <BattleCardsPage data={data} />;
      case 'opportunities':
        return <OpportunityPage data={data} />;
      case 'tenders':
        return <TenderPage data={data} />;
      case 'copilot':
        return <CopilotPage data={data} />;
      case 'alerts':
        return <AlertsPage data={data} watchlist={watchlist} />;
      case 'reports':
        return <ReportsExportsPage data={data} />;
      case 'admin':
        return <AdminPage data={data} onRefresh={() => loadDashboard(true)} />;
      case 'webaudit':
        return <WebsiteImprovementsPage data={data} />;
      default:
        return <OverviewPage data={data} onNavigate={setActivePage} />;
    }
  }

  return (
    <div className="min-h-screen flex bg-[#F8FAFC]">
      {/* Dark Navy Sidebar matching Design Board */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-[#0F2342] text-slate-100 flex flex-col transition-transform lg:static lg:translate-x-0 ${
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="px-4 py-4 border-b border-[#1E3A66] flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="w-8 h-8 rounded-lg bg-blue-600 text-white font-bold text-xs flex items-center justify-center">
              MHE
            </span>
            <div>
              <div className="text-sm font-bold text-white leading-tight">Godrej MHE</div>
              <div className="text-[10px] text-blue-200">Competitive Intelligence</div>
            </div>
          </div>
          <button onClick={() => setMobileMenuOpen(false)} className="lg:hidden text-slate-300">
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-2.5 space-y-0.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  setActivePage(item.id);
                  setMobileMenuOpen(false);
                }}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition cursor-pointer ${
                  active
                    ? 'bg-blue-600 text-white shadow-sm'
                    : 'text-slate-300 hover:bg-[#16325C] hover:text-white'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.num} {item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-[#1E3A66] text-[10px] text-blue-200/80">
          ₹0 Stack · Supabase Free Tier · Public Data Only
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-slate-200 px-4 lg:px-6 py-3 flex items-center justify-between gap-3 sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-1.5 rounded-lg border border-slate-200 text-slate-600"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="text-xs font-medium text-slate-500 hidden sm:block">
              MHE Intelligence · <span className="text-slate-900 font-semibold">{NAV_ITEMS.find((n) => n.id === activePage)?.label}</span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={() => loadDashboard(true)}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900 bg-slate-50 hover:bg-slate-100 border border-slate-200 px-2.5 py-1.5 rounded-lg cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
            <span className="w-8 h-8 rounded-full bg-blue-600 text-white text-xs font-bold flex items-center justify-center">
              RJ
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">
          <PageErrorBoundary key={activePage}>
            {renderPage()}
          </PageErrorBoundary>
        </main>
      </div>
    </div>
  );
}
