import assert from 'node:assert/strict';
import test from 'node:test';
import { computeAnalyticsBundle } from './analytics.js';

test('computeAnalyticsBundle computes scoreboard, evidenceCards, seo, and kpis without fabricated data', () => {
  const bundle = computeAnalyticsBundle({
    competitors: [
      { id: 'c0', name: 'Godrej MHE', tier: 0, domain: 'godrejenterprises.com', urls_json: {} },
      { id: 'c1', name: 'Toyota MH', tier: 1, domain: 'toyotamaterialhandlingindia.com', urls_json: {} },
    ],
    snapshots: [
      { id: 's1', competitor_id: 'c1', url: 'https://toyotamaterialhandlingindia.com/', detected_change: true, crawled_at: new Date().toISOString(), summary_json: { what_changed: 'Added Li-Ion spec' } },
    ],
    products: [
      { id: 'p1', competitor_id: 'c0', model_name: 'Godrej UNO 1.5T', category: 'Electric Forklift', battery_type: 'Lithium-Ion', capacity_kg: 1500, specs_json: { image_url: 'https://example.com/uno.png' } },
      { id: 'p2', competitor_id: 'c1', model_name: 'Toyota 8FBE20', category: 'Electric Forklift', battery_type: 'Lead-Acid', capacity_kg: 2000, specs_json: { image_url: 'https://example.com/8fbe.png' } },
    ],
    brochureChunks: [
      { competitor_id: 'c0', source_url: 'https://example.com/godrej-uno.pdf', chunk_text: 'Godrej UNO 1.5T electric forklift brochure' },
    ],
    news: [
      { id: 'n1', competitor_id: 'c1', title: 'Toyota expands Pune plant hiring engineers', category: 'Facility/Capex', published_at: new Date().toISOString(), url: 'https://news.example/1' },
    ],
    serpKeywords: [
      { id: 'k1', keyword: 'electric forklift india', bucket: 'Product', priority: 1 },
      { id: 'k2', keyword: 'forklift gem tender', bucket: 'Tenders', priority: 1 },
    ],
    serpRankings: [
      { keyword_id: 'k1', domain: 'toyotamaterialhandlingindia.com', position: 2, url: 'https://toyotamaterialhandlingindia.com/electric', checked_at: '2026-12-08T00:00:00Z' },
      { keyword_id: 'k2', domain: 'godrejenterprises.com', position: 1, url: 'https://godrejenterprises.com/mhe', checked_at: '2026-12-08T00:00:00Z' },
    ],
    battleCards: [],
    webAudit: { sites: [{ key: 'godrej' }], improvements: [{ area: 'Filters' }] },
    trancoTraffic: { domains: [{ domain: 'godrejenterprises.com', latestRank: 145360 }] },
    siteTraffic: { totalVisits: 5, pageViews: { overview: 5 } },
    tableCounts: { competitors: 2, products: 2 },
  });

  assert.equal(bundle.kpis.totalCompetitors, 1);
  assert.equal(bundle.kpis.productsTracked, 2);
  assert.equal(bundle.scoreboard.length, 2);
  assert.equal(bundle.seo.keywordGaps.length, 1);
  assert.equal(bundle.seo.keywordGaps[0].competitor, 'Toyota MH');
  assert.ok(bundle.evidenceCards.c1);
  assert.equal(bundle.evidenceCards.c1.source, 'live-supabase-evidence');
  assert.ok(bundle.evidenceCards.c1.swot_json.strengths.length >= 2);
  assert.equal(bundle.brochures.length, 1);
  assert.equal(bundle.brandProductSummary.length, 2);
  assert.equal(bundle.webAudit.sites.length, 1);
  assert.equal(bundle.siteTraffic.totalVisits, 5);
});
