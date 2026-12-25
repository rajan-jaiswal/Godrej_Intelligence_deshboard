import React, { useMemo, useState } from 'react';
import { Calendar as CalendarIcon, ChevronLeft, ChevronRight, Download, ExternalLink, FileText, RefreshCw } from 'lucide-react';
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';
import { Badge, Card, CompanyAvatar, EmptyState, ExternalLinkPill, GuardrailBanner } from '../components/UiKit.jsx';

function toProxiedImageUrl(src) {
  if (!src) return '';
  if (src.startsWith('/')) return src;
  return `/api/image-proxy?url=${encodeURIComponent(src)}`;
}

function ProductImage({ src, alt, className = 'max-h-32 w-auto object-contain rounded', compact = false }) {
  const [failed, setFailed] = useState(false);
  const proxied = toProxiedImageUrl(src);
  if (!proxied || failed) {
    return null;
  }
  return (
    <img
      src={proxied}
      alt={alt}
      loading="lazy"
      className={className}
      onError={() => setFailed(true)}
    />
  );
}

function formatTelematics(val) {
  if (!val) return '';
  if (typeof val === 'string') return val;
  if (Array.isArray(val)) return val.map(String).filter(Boolean).join(', ');
  if (typeof val === 'object') {
    const entries = Object.entries(val).filter(([, v]) => v !== null && v !== undefined && v !== false && v !== '');
    if (!entries.length) return '';
    return entries.map(([k, v]) => (typeof v === 'boolean' ? k.replace(/_/g, ' ') : `${k.replace(/_/g, ' ')}: ${v}`)).join(', ');
  }
  return String(val);
}

export function ProductComparisonPage({ data }) {
  const { competitors = [], products = [], brandProductSummary = [], brochures = [] } = data;
  // Restrict Product Comparison cleanly to Godrej MHE + Top 5 Tier-1 Competitors
  const top5Competitors = competitors.filter((c) => Number(c.tier) === 1).slice(0, 5);
  const godrej = competitors.find((c) => Number(c.tier) === 0);
  const topBrandIds = useMemo(
    () => new Set([godrej?.id, ...top5Competitors.map((c) => c.id)].filter(Boolean)),
    [godrej, top5Competitors]
  );

  const [compA, setCompA] = useState(top5Competitors[0]?.id || '');
  const [compB, setCompB] = useState(top5Competitors[1]?.id || top5Competitors[0]?.id || '');
  const [modelOverrides, setModelOverrides] = useState({});
  const [catFilter, setCatFilter] = useState('All');
  const [liOnly, setLiOnly] = useState(false);
  const [brandFilter, setBrandFilter] = useState('All');
  const [expandedBrands, setExpandedBrands] = useState({});

  const compMap = new Map(competitors.map((c) => [c.id, c]));
  const categories = useMemo(() => ['All', ...new Set(products.map((p) => p.category || 'General MHE'))], [products]);

  const slotDefs = [
    { key: 'godrej', label: 'Godrej MHE', cid: godrej?.id },
    { key: 'compA', label: compMap.get(compA)?.name || 'Competitor A', cid: compA, setter: setCompA, options: top5Competitors },
    { key: 'compB', label: compMap.get(compB)?.name || 'Competitor B', cid: compB, setter: setCompB, options: top5Competitors },
  ];

  const filteredProducts = useMemo(() => {
    return products.filter((p) => {
      if (catFilter !== 'All' && (p.category || 'General MHE') !== catFilter) return false;
      if (liOnly && !String(p.battery_type || '').toLowerCase().includes('lithium')) return false;
      return true;
    });
  }, [products, catFilter, liOnly]);

  const tableProducts = useMemo(() => {
    if (brandFilter === 'All') return filteredProducts;
    return filteredProducts.filter((p) => p.competitor_id === brandFilter);
  }, [filteredProducts, brandFilter]);

  const slotSelections = slotDefs.map((slot) => {
    const compObj = compMap.get(slot.cid);
    const totalBrandModels = products.filter((p) => p.competitor_id === slot.cid).length;
    const rawProds = filteredProducts.filter((p) => p.competitor_id === slot.cid);
    // Keep native Godrej-branded models first in Godrej column
    const compProds = slot.key === 'godrej'
      ? [...rawProds].sort((a, b) => {
          const ag = /^godrej/i.test(a.model_name) ? 0 : 1;
          const bg = /^godrej/i.test(b.model_name) ? 0 : 1;
          return ag - bg;
        })
      : rawProds;
    const overrideId = modelOverrides[slot.key];
    const featured = compProds.find((p) => p.id === overrideId) || compProds[0] || null;
    return { ...slot, compObj, compProds, totalBrandModels, featured };
  });

  const maxCap = Math.max(0, ...slotSelections.map((s) => Number(s.featured?.capacity_kg || 0)));
  const maxLift = Math.max(0, ...slotSelections.map((s) => Number(s.featured?.lift_height_mm || 0)));

  const compareRows = [
    {
      label: 'Machine Type',
      hint: 'Equipment category',
      render: (p) => p?.category || 'Not specified',
    },
    {
      label: 'Weight It Can Lift (Capacity)',
      hint: 'Maximum safe load',
      render: (p) => (p?.capacity_kg ? `${Number(p.capacity_kg).toLocaleString()} kg (${(p.capacity_kg / 1000).toFixed(1)} T)` : 'Not listed'),
      isBest: (p) => maxCap > 0 && Number(p?.capacity_kg || 0) === maxCap,
    },
    {
      label: 'How High It Lifts (Max Height)',
      hint: 'Maximum fork elevation',
      render: (p) => (p?.lift_height_mm ? `${Number(p.lift_height_mm).toLocaleString()} mm (${(p.lift_height_mm / 1000).toFixed(1)} m)` : 'Not listed'),
      isBest: (p) => maxLift > 0 && Number(p?.lift_height_mm || 0) === maxLift,
    },
    {
      label: 'Power / Fuel Source',
      hint: 'How the truck runs',
      render: (p) => p?.battery_type || 'Not specified',
    },
    {
      label: 'Fast-Charge Lithium-Ion Ready?',
      hint: 'Low maintenance, zero water top-up',
      render: (p) => {
        const b = String(p?.battery_type || '').toLowerCase();
        if (b.includes('lithium')) return 'Yes — Fast charging & low upkeep';
        if (b.includes('diesel')) return 'No — Diesel engine (outdoor heavy duty)';
        if (b.includes('lead') || b.includes('electric')) return 'Standard Electric / Lead-Acid';
        return 'Not confirmed on page';
      },
      isBest: (p) => String(p?.battery_type || '').toLowerCase().includes('lithium'),
    },
    {
      label: 'Safety Features',
      hint: 'Operator & load protection',
      render: (p) => (p?.safety_features?.length ? p.safety_features.join(', ') : 'Standard OEM safety'),
      isBest: (p) => (p?.safety_features?.length || 0) > 0,
    },
    {
      label: 'Smart Automation Features',
      hint: 'Semi-auto / driver assist tech',
      render: (p) => (p?.automation_features?.length ? p.automation_features.join(', ') : 'Manual operation'),
      isBest: (p) => (p?.automation_features?.length || 0) > 0,
    },
    {
      label: 'Fleet Tracking (Telematics)',
      hint: 'Remote battery & utilization alerts',
      render: (p) => formatTelematics(p?.telematics) || 'Optional / Standard',
      isBest: (p) => {
        const txt = formatTelematics(p?.telematics);
        return Boolean(txt && !/^(none|no|false)$/i.test(txt.trim()));
      },
    },
    {
      label: 'Official PDF Brochure',
      hint: 'Full datasheet download',
      render: (p) => (p?.brochure_url ? 'Available (PDF Ready)' : 'Model Spec Page Only'),
      isBest: (p) => Boolean(p?.brochure_url),
    },
    {
      label: 'Simple Summary (Best For)',
      hint: 'Plain-English buyer takeaway',
      render: (p, brandName) => {
        if (!p) return 'Select or crawl a model for this brand.';
        const capTxt = p.capacity_kg ? `${(p.capacity_kg / 1000).toFixed(1)}T load` : 'warehouse handling';
        const powTxt = String(p.battery_type || '').toLowerCase().includes('diesel')
          ? 'outdoor/yard rough-duty shifts'
          : (String(p.battery_type || '').toLowerCase().includes('lithium') ? 'multi-shift clean indoor operations' : 'indoor pallet & racking shifts');
        return `${brandName} ${p.model_name} suits ${capTxt} across ${powTxt}.`;
      },
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Product Comparison</h1>
          <p className="text-xs text-slate-500">Side-by-side MHE equipment specifications, brochures &amp; plain-English feature comparison.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="text-xs bg-white border border-slate-200 rounded-lg px-2.5 py-1.5">
            {categories.map((c) => <option key={c}>{c}</option>)}
          </select>
          <label className="inline-flex items-center gap-1.5 text-xs font-medium bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 cursor-pointer">
            <input type="checkbox" checked={liOnly} onChange={(e) => setLiOnly(e.target.checked)} />
            Lithium-Ion Only
          </label>
        </div>
      </div>

      {/* 3-Column Visual Comparison matching Design Board 08 */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {slotSelections.map((slot, idx) => {
          const { compObj, compProds, totalBrandModels, featured } = slot;
          const imgUrl = featured?.specs_json?.image_url;

          return (
            <Card key={idx} className="p-4 flex flex-col justify-between gap-3">
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  {slot.setter ? (
                    <select
                      value={slot.cid}
                      onChange={(e) => {
                        slot.setter(e.target.value);
                        setModelOverrides((prev) => ({ ...prev, [slot.key]: '' }));
                      }}
                      className="w-full text-xs font-semibold bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5"
                    >
                      {slot.options.map((c) => (
                        <option key={c.id} value={c.id}>{c.name}</option>
                      ))}
                    </select>
                  ) : (
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-900 py-1">
                      <CompanyAvatar domain={compObj?.domain} name={slot.label} size={22} />
                      <span>{slot.label}</span>
                      <Badge color="green">Baseline</Badge>
                    </div>
                  )}
                </div>

                {compProds.length > 1 && (
                  <select
                    value={featured?.id || ''}
                    onChange={(e) => setModelOverrides((prev) => ({ ...prev, [slot.key]: e.target.value }))}
                    className="w-full mb-2.5 text-[11px] font-medium bg-white border border-slate-200 rounded-lg px-2 py-1 text-slate-700"
                  >
                    {compProds.map((p) => (
                      <option key={p.id} value={p.id}>{p.model_name}</option>
                    ))}
                  </select>
                )}

                {/* Product Image */}
                <div className="h-36 bg-slate-50 border border-slate-100 rounded-xl flex items-center justify-center overflow-hidden p-2">
                  <ProductImage key={`${featured?.id || 'none'}-${imgUrl || ''}`} src={imgUrl} alt={featured?.model_name || 'MHE Equipment'} />
                </div>

                <div className="mt-3 text-center">
                  <div className="text-sm font-bold text-slate-900">
                    {featured ? featured.model_name : 'No model extracted yet'}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {featured
                      ? `${featured.category} (${compProds.length === totalBrandModels ? `${totalBrandModels} models` : `${compProds.length} matching of ${totalBrandModels} total`})`
                      : 'No models match filter'}
                  </div>
                </div>

                <div className="mt-3 divide-y divide-slate-100 text-xs">
                  <div className="py-1.5 flex justify-between">
                    <span className="text-slate-500">Capacity</span>
                    <span className="font-semibold text-slate-900">{featured?.capacity_kg ? `${featured.capacity_kg} kg` : 'Not specified'}</span>
                  </div>
                  <div className="py-1.5 flex justify-between">
                    <span className="text-slate-500">Lift Height</span>
                    <span className="font-semibold text-slate-900">{featured?.lift_height_mm ? `${featured.lift_height_mm} mm` : 'Not specified'}</span>
                  </div>
                  <div className="py-1.5 flex justify-between">
                    <span className="text-slate-500">Battery / Power</span>
                    <span className="font-semibold text-slate-900">{featured?.battery_type || 'Not specified'}</span>
                  </div>
                  <div className="py-1.5 flex justify-between">
                    <span className="text-slate-500">Safety</span>
                    <span className="font-semibold text-slate-900 truncate max-w-[140px]">
                      {(featured?.safety_features || []).join(', ') || 'Standard'}
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex flex-col gap-1.5">
                {featured?.brochure_url && (
                  <a
                    href={featured.brochure_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center justify-center gap-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold py-2 rounded-lg transition"
                  >
                    <Download className="w-3.5 h-3.5" /> Download PDF Brochure
                  </a>
                )}
                {featured?.source_url ? (
                  <a
                    href={featured.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center justify-center gap-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold py-2 rounded-lg transition"
                  >
                    <FileText className="w-3.5 h-3.5" /> View Model Spec Page
                  </a>
                ) : (
                  <div className="text-center text-[11px] text-slate-400 py-2 bg-slate-50 rounded-lg">No spec URL yet</div>
                )}
              </div>
            </Card>
          );
        })}
      </div>

      {/* Dynamic Simple-Language Head-to-Head Comparative Table */}
      <Card className="overflow-hidden border-blue-200">
        <div className="px-4 py-3 bg-gradient-to-r from-blue-50 to-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="text-sm font-bold text-slate-900">Side-by-Side Comparison Highlight (Simple Language)</span>
            <p className="text-[11px] text-slate-600">Automatically updates as you change any brand or model dropdown above. Green highlight marks the strongest spec.</p>
          </div>
          <Badge color="green">Live Auto-Sync</Badge>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="py-3 px-4 w-56">What We Compare</th>
                {slotSelections.map((s) => (
                  <th key={s.key} className="py-3 px-4 min-w-[210px]">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">{s.compObj?.name || s.label}</div>
                    <div className="text-xs font-bold text-slate-900 mt-0.5">{s.featured?.model_name || 'No model selected'}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {compareRows.map((row) => (
                <tr key={row.label} className="hover:bg-slate-50/70">
                  <td className="py-2.5 px-4 align-top">
                    <div className="font-semibold text-slate-900">{row.label}</div>
                    <div className="text-[10px] text-slate-400">{row.hint}</div>
                  </td>
                  {slotSelections.map((s) => {
                    const best = row.isBest ? row.isBest(s.featured) : false;
                    return (
                      <td
                        key={`${row.label}-${s.key}`}
                        className={`py-2.5 px-4 align-top ${best ? 'bg-emerald-50/70 text-emerald-900 font-semibold' : 'text-slate-700'}`}
                      >
                        <div className="flex items-start gap-1.5">
                          {best && <span className="mt-0.5 inline-block w-2 h-2 rounded-full bg-emerald-500 shrink-0" />}
                          <span>{row.render(s.featured, s.compObj?.name || s.label)}</span>
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* All-Brand Competitive Analysis Summary */}
      <Card className="overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="text-sm font-semibold text-slate-900">All-Brand Product Competitive Matrix ({brandProductSummary.length} OEMs)</span>
            <p className="text-[11px] text-slate-500">Top 5 Tier-1 brands featured in comparison dropdowns above; all tracked OEMs listed below with portfolio &amp; verified PDF specs.</p>
          </div>
          <Badge color="blue">{brochures.length} Verified Product Brochures</Badge>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
              <tr>
                <th className="py-2.5 px-3">OEM / Brand</th>
                <th className="py-2.5 px-3">Models</th>
                <th className="py-2.5 px-3">Product Names Listed</th>
                <th className="py-2.5 px-3">Li-Ion</th>
                <th className="py-2.5 px-3">Safety</th>
                <th className="py-2.5 px-3">Automation</th>
                <th className="py-2.5 px-3">Telematics</th>
                <th className="py-2.5 px-3">Max Cap (kg)</th>
                <th className="py-2.5 px-3">Max Lift (mm)</th>
                <th className="py-2.5 px-3">Brochures</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {brandProductSummary.map((b) => {
                const names = b.modelNames || [];
                const isExpanded = Boolean(expandedBrands[b.competitorId]);
                const shownNames = isExpanded ? names : names.slice(0, 4);
                return (
                  <tr key={b.competitorId} className={b.tier === 0 ? 'bg-emerald-50/50 font-semibold' : 'hover:bg-slate-50'}>
                    <td className="py-2 px-3 text-slate-900 align-top">
                      <button
                        type="button"
                        onClick={() => setBrandFilter(b.competitorId)}
                        className="text-left hover:text-blue-700 hover:underline cursor-pointer"
                        title="Filter specification table below to this brand"
                      >
                        {b.name}
                      </button>{' '}
                      {b.tier === 0 && <Badge color="green">You</Badge>}
                      {b.tier === 1 && <Badge color="blue">Top 5</Badge>}
                    </td>
                    <td className="py-2 px-3 font-bold text-blue-700 align-top">{b.totalModels}</td>
                    <td className="py-2 px-3 max-w-xs align-top font-normal text-slate-700">
                      {names.length === 0 ? (
                        <span className="text-slate-400">No models crawled yet</span>
                      ) : (
                        <div className="space-y-1">
                          <div className="text-[11px] leading-relaxed">{shownNames.join(', ')}</div>
                          {names.length > 4 && (
                            <button
                              type="button"
                              onClick={() => setExpandedBrands((prev) => ({ ...prev, [b.competitorId]: !isExpanded }))}
                              className="text-[10px] font-semibold text-blue-600 hover:underline cursor-pointer"
                            >
                              {isExpanded ? 'Show fewer' : `Show all ${names.length} products`}
                            </button>
                          )}
                        </div>
                      )}
                    </td>
                    <td className="py-2 px-3 align-top">{b.liIonModels}</td>
                    <td className="py-2 px-3 align-top">{b.safetyModels}</td>
                    <td className="py-2 px-3 align-top">{b.automationModels}</td>
                    <td className="py-2 px-3 align-top">{b.telematicsModels}</td>
                    <td className="py-2 px-3 align-top">{b.maxCapacityKg ? `${b.maxCapacityKg.toLocaleString()} kg` : '-'}</td>
                    <td className="py-2 px-3 align-top">{b.maxLiftMm ? `${b.maxLiftMm.toLocaleString()} mm` : '-'}</td>
                    <td className="py-2 px-3 align-top">
                      {b.brochures.length > 0 ? (
                        <a href={b.brochures[0].sourceUrl} target="_blank" rel="noreferrer" className="text-emerald-700 font-semibold hover:underline">
                          {b.brochures.length} PDF(s) ↗
                        </a>
                      ) : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Indexed Official PDF Brochures Gallery */}
      {brochures.length > 0 && (
        <Card className="p-4 space-y-2.5">
          <div className="text-sm font-semibold text-slate-900">Verified Official Product Brochures &amp; Spec Sheets ({brochures.length})</div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {brochures.map((br, bi) => (
              <div key={bi} className="border border-slate-200 rounded-xl p-3 bg-slate-50/60 flex flex-col justify-between gap-2">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <Badge color="blue">{br.competitorName}</Badge>
                    <ExternalLinkPill href={br.sourceUrl} label="PDF" />
                  </div>
                  <div className="text-xs font-bold text-slate-900 mt-1.5 truncate" title={br.title}>{br.title}</div>
                  <p className="text-[11px] text-slate-600 mt-1 line-clamp-3">{br.excerpt}</p>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Full Specification Matrix */}
      <Card className="overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-semibold text-slate-900">All Extracted Public Product Specifications ({tableProducts.length})</span>
          <select
            value={brandFilter}
            onChange={(e) => setBrandFilter(e.target.value)}
            className="text-xs bg-white border border-slate-200 rounded-lg px-2.5 py-1.5"
          >
            <option value="All">All Companies ({filteredProducts.length} models)</option>
            {competitors.map((c) => {
              const cnt = filteredProducts.filter((p) => p.competitor_id === c.id).length;
              return (
                <option key={c.id} value={c.id}>{c.name} ({cnt})</option>
              );
            })}
          </select>
        </div>
        {tableProducts.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-500">No products match current filters.</div>
        ) : (
          <div className="overflow-x-auto max-h-96">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200 sticky top-0">
                <tr>
                  <th className="py-2.5 px-3">Image</th>
                  <th className="py-2.5 px-3">Brand</th>
                  <th className="py-2.5 px-3">Model</th>
                  <th className="py-2.5 px-3">Category</th>
                  <th className="py-2.5 px-3">Capacity (kg)</th>
                  <th className="py-2.5 px-3">Lift (mm)</th>
                  <th className="py-2.5 px-3">Battery</th>
                  <th className="py-2.5 px-3">Brochure</th>
                  <th className="py-2.5 px-3">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {tableProducts.map((p) => {
                  const brand = compMap.get(p.competitor_id);
                  const img = topBrandIds.has(p.competitor_id) ? p.specs_json?.image_url : '';
                  return (
                    <tr key={p.id} className="hover:bg-slate-50">
                      <td className="py-2 px-3">
                        <ProductImage
                          src={img}
                          alt={p.model_name}
                          compact
                          className="w-9 h-7 object-contain rounded border border-slate-200 bg-white"
                        />
                      </td>
                      <td className="py-2 px-3 font-medium text-slate-800">{brand?.name || 'Unknown'}</td>
                      <td className="py-2 px-3 font-semibold text-slate-900">{p.model_name}</td>
                      <td className="py-2 px-3">{p.category}</td>
                      <td className="py-2 px-3">{p.capacity_kg ?? '-'}</td>
                      <td className="py-2 px-3">{p.lift_height_mm ?? '-'}</td>
                      <td className="py-2 px-3">{p.battery_type || '-'}</td>
                      <td className="py-2 px-3">
                        {p.brochure_url ? <ExternalLinkPill href={p.brochure_url} label="PDF" /> : null}
                      </td>
                      <td className="py-2 px-3"><ExternalLinkPill href={p.source_url} label="Spec" /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

export function MarketSwotPage({ data }) {
  const { scoreboard = [], battleCards = [], evidenceCards = {}, competitors = [] } = data;
  const [sub, setSub] = useState('SWOT Analysis');
  const nonGodrej = competitors.filter((c) => Number(c.tier) !== 0);
  const compMap = new Map(competitors.map((c) => [c.id, c.name]));
  const [bcCompId, setBcCompId] = useState(battleCards[0]?.competitor_id || nonGodrej[0]?.id || '');
  const activeCard =
    battleCards.find((b) => b.competitor_id === bcCompId) ||
    evidenceCards[bcCompId] ||
    battleCards[0] ||
    Object.values(evidenceCards)[0] ||
    null;
  const swot = activeCard?.swot_json || {};
  const isAiCard = Boolean(battleCards.find((b) => b.competitor_id === activeCard?.competitor_id));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Market &amp; SWOT Analysis</h1>
          <p className="text-xs text-slate-500">Public-data SWOT grids and India competitive positioning map.</p>
        </div>
        <div className="flex gap-1.5">
          {['SWOT Analysis', 'Market Positioning'].map((t) => (
            <button
              key={t}
              onClick={() => setSub(t)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
                sub === t ? 'bg-blue-600 text-white' : 'bg-white border border-slate-200 text-slate-600'
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      {sub === 'SWOT Analysis' ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 space-y-3">
            {!activeCard ? (
              <EmptyState title="No competitor intelligence loaded yet" description="Run crawl_sites and track_serp to populate SWOT grids." />
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <select
                    value={activeCard?.competitor_id || ''}
                    onChange={(e) => setBcCompId(e.target.value)}
                    className="text-xs font-semibold bg-white border border-slate-200 rounded-lg px-3 py-2"
                  >
                    {nonGodrej.map((c) => (
                      <option key={c.id} value={c.id}>[Tier {c.tier}] {compMap.get(c.id) || c.name}</option>
                    ))}
                  </select>
                  <Badge color={isAiCard ? 'violet' : 'blue'}>
                    {isAiCard ? 'Gemini 3.8 Flash AI SWOT' : 'Live Supabase Evidence SWOT'}
                  </Badge>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <Card className="p-4 border-emerald-200 bg-emerald-50/40">
                    <Badge color="green">Strengths</Badge>
                    <ul className="mt-2 space-y-1 text-xs text-slate-700 list-disc pl-4">
                      {(swot.strengths || [activeCard.strengths]).map((x, i) => <li key={i}>{x}</li>)}
                    </ul>
                  </Card>
                  <Card className="p-4 border-amber-200 bg-amber-50/40">
                    <Badge color="amber">Weaknesses</Badge>
                    <ul className="mt-2 space-y-1 text-xs text-slate-700 list-disc pl-4">
                      {(swot.weaknesses || [activeCard.weaknesses]).map((x, i) => <li key={i}>{x}</li>)}
                    </ul>
                  </Card>
                  <Card className="p-4 border-blue-200 bg-blue-50/40">
                    <Badge color="blue">Opportunities (Godrej)</Badge>
                    <ul className="mt-2 space-y-1 text-xs text-slate-700 list-disc pl-4">
                      {(swot.opportunities || ['Capture local service gaps']).map((x, i) => <li key={i}>{x}</li>)}
                    </ul>
                  </Card>
                  <Card className="p-4 border-rose-200 bg-rose-50/40">
                    <Badge color="red">Threats</Badge>
                    <ul className="mt-2 space-y-1 text-xs text-slate-700 list-disc pl-4">
                      {(swot.threats || ['OEM fleet bundling']).map((x, i) => <li key={i}>{x}</li>)}
                    </ul>
                  </Card>
                </div>
              </>
            )}
          </div>

          <Card className="lg:col-span-5 p-4">
            <div className="text-sm font-semibold text-slate-900 mb-2">Competitive Positioning (Visibility vs Influence)</div>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis type="number" dataKey="visibilityScore" name="Visibility" tick={{ fontSize: 11 }} />
                  <YAxis type="number" dataKey="marketInfluence" name="Influence" tick={{ fontSize: 11 }} />
                  <ZAxis type="number" dataKey="productsTracked" range={[60, 260]} />
                  <Tooltip cursor={{ strokeDasharray: '3 3' }} content={({ payload }) => {
                    const pt = payload?.[0]?.payload;
                    if (!pt) return null;
                    return (
                      <div className="bg-white border border-slate-200 p-2 rounded-lg text-xs shadow">
                        <div className="font-bold">{pt.name}</div>
                        <div>Visibility: {pt.visibilityScore} | Influence: {pt.marketInfluence}</div>
                      </div>
                    );
                  }} />
                  <Scatter data={scoreboard} fill="#2563EB" />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2.5 px-4">Brand</th>
                <th className="py-2.5 px-4">Tier</th>
                <th className="py-2.5 px-4">Market Influence</th>
                <th className="py-2.5 px-4">Visibility</th>
                <th className="py-2.5 px-4">Growth</th>
                <th className="py-2.5 px-4">Threat</th>
                <th className="py-2.5 px-4">Opportunity</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {scoreboard.map((r) => (
                <tr key={r.competitorId}>
                  <td className="py-2.5 px-4 font-semibold text-slate-900">{r.name}</td>
                  <td className="py-2.5 px-4">{r.tierLabel}</td>
                  <td className="py-2.5 px-4">{r.marketInfluence}</td>
                  <td className="py-2.5 px-4">{r.visibilityScore}</td>
                  <td className="py-2.5 px-4">{r.growthScore}</td>
                  <td className="py-2.5 px-4">{r.threatScore}</td>
                  <td className="py-2.5 px-4">{r.opportunityScore}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

export function BattleCardsPage({ data }) {
  const { competitors = [], battleCards = [], evidenceCards = {} } = data;
  const nonGodrej = competitors.filter((c) => Number(c.tier) !== 0);
  const [compId, setCompId] = useState(battleCards[0]?.competitor_id || nonGodrej[0]?.id || '');
  const [section, setSection] = useState('Key Strengths');
  const [offlineNotes, setOfflineNotes] = useState('');

  const comp = nonGodrej.find((c) => c.id === compId) || nonGodrej[0];
  const aiCard = battleCards.find((b) => b.competitor_id === comp?.id);
  const card = aiCard || evidenceCards[comp?.id] || null;

  async function downloadPdf() {
    if (!comp || !card) return;
    const swot = card.swot_json || {};
    const resp = await fetch('/api/export/battlecard-pdf', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        competitorName: comp.name,
        tier: comp.tier,
        strengths: swot.strengths || [card.strengths],
        weaknesses: swot.weaknesses || [card.weaknesses],
        objections: card.objection_handling,
        strategy: card.winning_strategy,
        offlineNotes,
      }),
    });
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `battlecard_${comp.domain}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Sales Battle Cards</h1>
          <p className="text-xs text-slate-500">Competitive playbooks &amp; objection handling scripts for field sales teams.</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={comp?.id || ''}
            onChange={(e) => setCompId(e.target.value)}
            className="text-xs font-semibold bg-white border border-slate-200 rounded-lg px-3 py-2"
          >
            {nonGodrej.map((c) => (
              <option key={c.id} value={c.id}>[Tier {c.tier}] {c.name}</option>
            ))}
          </select>
          {card && (
            <button
              onClick={downloadPdf}
              className="inline-flex items-center gap-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold px-3.5 py-2 rounded-lg cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" /> Export PDF
            </button>
          )}
        </div>
      </div>

      <GuardrailBanner type="warn" title="Public-Data Draft — Add Internal Pricing Offline">
        Generated strictly from public competitor websites, brochures, news, and SERP data. Never paste confidential Godrej bids into AI prompts.
      </GuardrailBanner>

      {!card ? (
        <EmptyState title={`No battle card generated yet for ${comp?.name || 'this competitor'}`} description="Run python -m src.pipelines.generate_battlecards to generate Tier 1 AI battle cards." />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <Card className="lg:col-span-4 p-2 space-y-1 h-fit">
            {['Key Strengths', 'Weaknesses & Differentiators', 'Common Objections', 'Recommended Approach', 'Offline Pricing Notes'].map((sec) => (
              <button
                key={sec}
                onClick={() => setSection(sec)}
                className={`w-full text-left px-3.5 py-2.5 rounded-lg text-xs font-semibold cursor-pointer transition ${
                  section === sec ? 'bg-blue-50 text-blue-700 border-l-4 border-blue-600' : 'text-slate-600 hover:bg-slate-50'
                }`}
              >
                {sec}
              </button>
            ))}
          </Card>

          <Card className="lg:col-span-8 p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-slate-900">{section} — {comp.name}</h2>
              <div className="flex items-center gap-2">
                <Badge color={aiCard ? 'violet' : 'blue'}>
                  {aiCard ? 'Gemini 3.8 Flash Card' : 'Live Supabase Evidence Draft'}
                </Badge>
                <span className="text-[11px] text-slate-400">Updated {String(card.updated_at || '').slice(0, 10)}</span>
              </div>
            </div>
            {section === 'Key Strengths' && (
              <ul className="space-y-1.5 text-xs text-slate-700 list-disc pl-5">
                {(card.swot_json?.strengths || [card.strengths]).map((x, i) => <li key={i}>{x}</li>)}
              </ul>
            )}
            {section === 'Weaknesses & Differentiators' && (
              <ul className="space-y-1.5 text-xs text-slate-700 list-disc pl-5">
                {(card.swot_json?.weaknesses || [card.weaknesses]).map((x, i) => <li key={i}>{x}</li>)}
              </ul>
            )}
            {section === 'Common Objections' && <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-line">{card.objection_handling}</p>}
            {section === 'Recommended Approach' && <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-line">{card.winning_strategy}</p>}
            {section === 'Offline Pricing Notes' && (
              <textarea
                rows={5}
                value={offlineNotes}
                onChange={(e) => setOfflineNotes(e.target.value)}
                placeholder="Type regional dealer price benchmarks or bid margin notes here (stays in browser memory for your PDF export only)..."
                className="w-full text-xs border border-slate-200 rounded-lg p-3 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            )}
          </Card>
        </div>
      )}
    </div>
  );
}

export function OpportunityPage({ data }) {
  const { opportunities = [] } = data;
  const [seg, setSeg] = useState('All');
  const [status, setStatus] = useState('All');

  const segments = ['All', ...new Set(opportunities.map((o) => o.segment))];
  const filtered = opportunities.filter((o) => (seg === 'All' || o.segment === seg) && (status === 'All' || o.status === status));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Opportunity Center</h1>
          <p className="text-xs text-slate-500">Prioritized India SERP white-space and industry keyword opportunities.</p>
        </div>
        <div className="flex gap-2">
          <select value={seg} onChange={(e) => setSeg(e.target.value)} className="text-xs bg-white border border-slate-200 rounded-lg px-2.5 py-1.5">
            {segments.map((s) => <option key={s}>{s}</option>)}
          </select>
          <select value={status} onChange={(e) => setStatus(e.target.value)} className="text-xs bg-white border border-slate-200 rounded-lg px-2.5 py-1.5">
            {['All', 'High', 'Qualified', 'New'].map((s) => <option key={s}>{s}</option>)}
          </select>
        </div>
      </div>

      {filtered.length === 0 ? (
        <EmptyState title="No opportunities matched yet" description="Run track_serp --mode=baseline to detect competitor Top-10 gaps." />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-3 px-4">Opportunity</th>
                <th className="py-3 px-4">Segment</th>
                <th className="py-3 px-4">Score</th>
                <th className="py-3 px-4">Competing Leader</th>
                <th className="py-3 px-4">Godrej Rank</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Ref</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((o, idx) => (
                <tr key={idx} className="hover:bg-slate-50">
                  <td className="py-3 px-4 font-semibold text-slate-900">{o.name}</td>
                  <td className="py-3 px-4 text-slate-600">{o.segment}</td>
                  <td className="py-3 px-4 font-bold text-emerald-700">{o.score}</td>
                  <td className="py-3 px-4">{o.competingLeader}</td>
                  <td className="py-3 px-4 text-slate-500">{o.godrejRank}</td>
                  <td className="py-3 px-4">
                    <Badge color={o.status === 'High' ? 'green' : (o.status === 'Qualified' ? 'amber' : 'blue')}>{o.status}</Badge>
                  </td>
                  <td className="py-3 px-4"><ExternalLinkPill href={o.url} label="View" /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

export function TenderPage({ data }) {
  const { tenders = {} } = data;
  const rankings = tenders.rankings || [];
  const news = tenders.news || [];
  const keywords = tenders.keywords || [];
  const portals = tenders.portals || [];

  const [liveItems, setLiveItems] = useState([]);
  const [fetching, setFetching] = useState(false);
  const [fetchMsg, setFetchMsg] = useState('');
  const [viewDate, setViewDate] = useState(() => new Date());
  const [selectedDate, setSelectedDate] = useState('');

  const combinedLive = liveItems.length > 0 ? liveItems : (tenders.live || []);

  const allEntries = useMemo(() => {
    const rows = [
      ...combinedLive.map((l, idx) => ({
        id: `live-${idx}`,
        title: l.title,
        source: l.source || 'Live Portal',
        type: l.type || 'Live Tender',
        badgeColor: 'violet',
        date: l.date || '',
        url: l.url,
        snippet: l.snippet || '',
      })),
      ...news.map((n) => ({
        id: `tn-${n.id}`,
        title: n.title,
        source: n.competitor || n.sourceName || 'Tender News',
        type: 'Tender News',
        badgeColor: 'green',
        date: n.date || '',
        url: n.url,
        snippet: '',
      })),
      ...rankings.map((r, idx) => ({
        id: `tr-${idx}`,
        title: r.title || r.keyword,
        source: r.domain || 'Public Listing',
        type: `#${r.position} India SERP`,
        badgeColor: 'blue',
        date: r.date || '',
        url: r.url,
        snippet: r.keyword ? `Query: ${r.keyword}` : '',
      })),
    ];
    rows.sort((a, b) => String(b.date || '').localeCompare(String(a.date || '')));
    return rows;
  }, [combinedLive, news, rankings]);

  const filteredEntries = useMemo(() => {
    if (!selectedDate) return allEntries;
    return allEntries.filter((e) => e.date === selectedDate);
  }, [allEntries, selectedDate]);

  const eventDates = useMemo(() => new Set(allEntries.map((e) => e.date).filter(Boolean)), [allEntries]);

  const year = viewDate.getFullYear();
  const month = viewDate.getMonth();
  const monthLabel = viewDate.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' });
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const startWeekday = new Date(year, month, 1).getDay();
  const todayIso = new Date().toISOString().slice(0, 10);

  async function refreshLiveTenders() {
    setFetching(true);
    setFetchMsg('');
    try {
      const resp = await fetch('/api/tenders/refresh', { method: 'POST' });
      const json = await resp.json();
      if (!resp.ok) throw new Error(json.error || 'Refresh failed');
      setLiveItems(json.live || []);
      setFetchMsg(`Fetched ${json.count ?? (json.live || []).length} live India MHE tender links`);
    } catch (err) {
      setFetchMsg(err.message || 'Unable to fetch live tenders');
    } finally {
      setFetching(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Tender Intelligence</h1>
          <p className="text-xs text-slate-500">Live Indian GeM, CPPP, Railways IREPS portals, active tender searches &amp; date-filtered alerts.</p>
        </div>
        <button
          onClick={refreshLiveTenders}
          disabled={fetching}
          className="inline-flex items-center gap-1.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-semibold px-3.5 py-2 rounded-lg cursor-pointer transition"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${fetching ? 'animate-spin' : ''}`} />
          {fetching ? 'Fetching Live Tenders...' : 'Fetch Live Tenders Now'}
        </button>
      </div>

      {fetchMsg && (
        <div className="text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-2 rounded-lg">
          {fetchMsg}
        </div>
      )}

      <GuardrailBanner type="warn" title="Public Signals Only">
        Never enter confidential Godrej tender bids, commercial quotes, or internal SFDC/ERP numbers.
      </GuardrailBanner>

      {/* Live Official Tender Portals */}
      {portals.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {portals.map((pt) => (
            <a
              key={pt.url}
              href={pt.url}
              target="_blank"
              rel="noreferrer"
              className="group bg-white border border-slate-200 hover:border-blue-400 rounded-xl p-3 flex flex-col justify-between gap-1.5 transition"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-slate-900 group-hover:text-blue-700">{pt.name}</span>
                <ExternalLink className="w-3.5 h-3.5 text-blue-600 shrink-0" />
              </div>
              <span className="text-[11px] text-slate-500">{pt.desc}</span>
            </a>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Card className="lg:col-span-8 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-sm font-semibold text-slate-900">
                Live Tenders, Procurement News &amp; GeM Listings ({filteredEntries.length})
              </div>
              {selectedDate && (
                <div className="text-[11px] text-blue-700 font-medium">
                  Filtered for date: {selectedDate}
                </div>
              )}
            </div>
            {selectedDate && (
              <button
                onClick={() => setSelectedDate('')}
                className="text-xs font-semibold text-blue-600 hover:underline cursor-pointer"
              >
                Show All Dates
              </button>
            )}
          </div>

          {filteredEntries.length === 0 ? (
            <EmptyState
              title={selectedDate ? `No tenders logged on ${selectedDate}` : 'No live tender links fetched yet'}
              description={
                selectedDate
                  ? 'Click "Show All Dates" or click "Fetch Live Tenders Now" above to pull today\'s GeM & CPPP tender listings.'
                  : 'Click "Fetch Live Tenders Now" above to pull live GeM, CPPP, and Railways MHE procurement listings.'
              }
            />
          ) : (
            <div className="overflow-x-auto max-h-96">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 sticky top-0">
                  <tr>
                    <th className="py-2 px-3">Tender / Procurement Listing</th>
                    <th className="py-2 px-3">Portal / Source</th>
                    <th className="py-2 px-3">Date</th>
                    <th className="py-2 px-3">Type</th>
                    <th className="py-2 px-3">Link</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredEntries.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50">
                      <td className="py-2 px-3 font-medium text-slate-900">
                        <div>{item.title}</div>
                        {item.snippet && <div className="text-[11px] text-slate-500 line-clamp-1">{item.snippet}</div>}
                      </td>
                      <td className="py-2 px-3 text-slate-700">{item.source}</td>
                      <td className="py-2 px-3 whitespace-nowrap text-slate-500">{item.date || '-'}</td>
                      <td className="py-2 px-3"><Badge color={item.badgeColor}>{item.type}</Badge></td>
                      <td className="py-2 px-3"><ExternalLinkPill href={item.url} label="Open" /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="lg:col-span-4 p-4 space-y-3 h-fit">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
              <CalendarIcon className="w-4 h-4 text-blue-600" /> {monthLabel}
            </span>
            <div className="flex items-center gap-1">
              <button
                onClick={() => setViewDate(new Date(year, month - 1, 1))}
                className="p-1 rounded border border-slate-200 hover:bg-slate-100 cursor-pointer"
                title="Previous month"
              >
                <ChevronLeft className="w-3.5 h-3.5 text-slate-600" />
              </button>
              <button
                onClick={() => setViewDate(new Date(year, month + 1, 1))}
                className="p-1 rounded border border-slate-200 hover:bg-slate-100 cursor-pointer"
                title="Next month"
              >
                <ChevronRight className="w-3.5 h-3.5 text-slate-600" />
              </button>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => {
                const v = e.target.value;
                setSelectedDate(v);
                if (v) {
                  const [y, m] = v.split('-').map(Number);
                  if (y && m) setViewDate(new Date(y, m - 1, 1));
                }
              }}
              className="flex-1 text-xs border border-slate-200 rounded-lg px-2.5 py-1.5 bg-white"
            />
            {selectedDate && (
              <button
                onClick={() => setSelectedDate('')}
                className="text-[11px] font-semibold bg-slate-100 hover:bg-slate-200 text-slate-700 px-2.5 py-1.5 rounded-lg cursor-pointer"
              >
                All
              </button>
            )}
          </div>

          <div className="grid grid-cols-7 gap-1 text-center text-[11px]">
            {['S', 'M', 'T', 'W', 'T', 'F', 'S'].map((d, i) => (
              <div key={i} className="font-semibold text-slate-400 py-1">{d}</div>
            ))}
            {Array.from({ length: startWeekday }, (_, i) => (
              <div key={`pad-${i}`} />
            ))}
            {Array.from({ length: daysInMonth }, (_, i) => i + 1).map((day) => {
              const iso = `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
              const isSelected = selectedDate === iso;
              const isToday = iso === todayIso;
              const hasEvent = eventDates.has(iso);
              return (
                <button
                  key={iso}
                  type="button"
                  onClick={() => setSelectedDate(isSelected ? '' : iso)}
                  className={`relative py-1.5 rounded-md font-medium cursor-pointer transition ${
                    isSelected
                      ? 'bg-blue-600 text-white font-bold'
                      : isToday
                        ? 'bg-blue-50 text-blue-700 border border-blue-300 font-bold'
                        : 'bg-slate-50 hover:bg-slate-100 text-slate-700'
                  }`}
                >
                  {day}
                  {hasEvent && (
                    <span
                      className={`absolute bottom-0.5 left-1/2 -translate-x-1/2 w-1 h-1 rounded-full ${
                        isSelected ? 'bg-white' : 'bg-emerald-500'
                      }`}
                    />
                  )}
                </button>
              );
            })}
          </div>
          <div className="text-[11px] text-slate-500 flex items-center justify-between">
            <span>Green dot = tenders logged on date</span>
            <Badge color="slate">{keywords.length} queries</Badge>
          </div>
          <div className="text-xs bg-slate-50 p-3 rounded-lg border border-slate-200 text-slate-600">
            <strong>Monitored Tender Keywords:</strong>{' '}
            {keywords.slice(0, 4).map((k) => k.keyword).join(', ')}
          </div>
        </Card>
      </div>
    </div>
  );
}
