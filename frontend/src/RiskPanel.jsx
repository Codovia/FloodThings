import React from 'react'
import { LEVEL_COLORS, LEVEL_NAMES } from './useRisk.js'
import './RiskPanel.css'
import ScreenTabs from './ScreenTabs.jsx'

const clock = value => value ? new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) + ' IST' : 'unavailable'

export function RiskBadge({ level }) {
  const name = LEVEL_NAMES[level] || 'Unavailable'
  return <span className="risk-badge" data-level={level || 'unavailable'} style={{ background: LEVEL_COLORS[level] || LEVEL_COLORS.unavailable }}>{name}</span>
}

export function RiskSummary({ risk, point }) {
  const { data, loading, error } = risk
  if (!point) return <><p className="eyebrow">RISK AT YOUR LOCATION</p><h2>Choose a location</h2><p>Gaps do not mean no flood risk.</p></>
  if (loading && !data) return <><p className="eyebrow">RISK AT YOUR LOCATION</p><h2>Assessing risk…</h2></>
  if (error || !data) return <><p className="eyebrow">RISK AT YOUR LOCATION</p><h2>Risk unavailable</h2><p title={error || undefined}>Gaps do not mean no flood risk.</p></>
  return <><p className="eyebrow">RISK AT YOUR LOCATION</p>
    <h2 className="risk-summary-levels">Flood <RiskBadge level={data.flood.level} /> Drainage <RiskBadge level={data.drainage.level} /></h2>
    <p>Experimental index · not an official warning.</p></>
}

function FactorTable({ title, result }) {
  return <div className="risk-factors">
    <h4>{title}: <RiskBadge level={result.level} />{result.score !== null && <span className="muted"> score {result.score} of {result.max_score}</span>}</h4>
    <table aria-label={`${title} factors`}><thead><tr><th scope="col">Factor</th><th scope="col">Value</th><th scope="col">Points</th></tr></thead>
      <tbody>{result.factors.map(f => <tr key={f.id} data-status={f.status}>
        <th scope="row">{f.name}<small>{f.detail}{f.source?.url && <> · <a href={f.source.url}>{f.source.name}</a></>}</small></th>
        <td>{f.status === 'available' ? `${f.value}${f.unit ? ' ' + f.unit : ''}` : f.status === 'no_data' ? 'No data' : 'Unavailable'}</td>
        <td>{f.status === 'available' ? `${f.points}/${f.max_points}` : '—'}</td></tr>)}</tbody></table>
    {result.partial && <p className="notice">Some inputs are unavailable, so this level may be too low.</p>}
  </div>
}

function Factors({ data }) {
  return <>
    <FactorTable title="Flood risk" result={data.flood} />
    <FactorTable title="Drainage / waterlogging risk" result={data.drainage} />
    <p className="muted">Levels: {data.level_scale}. Thresholds: local IMD 1995–2024 rainfall climatology per area (IMD categories shown), GloFAS return levels, terrain shape from Copernicus GLO-90.</p>
  </>
}

// "Why?" popup body: one tab per risk type so each factor table fits the screen without scrolling.
export function RiskWhy({ risk, point }) {
  const { data, loading, error } = risk
  if (!point) return <p>Select a location to assess flood and drainage risk.</p>
  if (loading && !data) return <p role="status">Checking rainfall, river, terrain and reports…</p>
  if (error || !data) return <p role="status">Risk unavailable{error ? `: ${error}` : ''}. No substitute level is shown. <button type="button" className="link-button" onClick={risk.refresh}>Try again</button></p>
  return <div className="risk-why-body">
    <ScreenTabs mode="always" label="Risk type" tabs={[
      { id: 'flood', label: 'Flood', content: <FactorTable title="Flood risk" result={data.flood} /> },
      { id: 'drainage', label: 'Drainage', content: <FactorTable title="Drainage / waterlogging risk" result={data.drainage} /> },
      { id: 'about', label: 'About', content: <>
        <p className="notice">{data.label}</p>
        {data.rain_window && <p className="muted">Rain window {clock(data.rain_window.start)} – {clock(data.rain_window.end)} · checked {clock(data.retrieved_at)}.{point.kind === 'network' && ' Location is an approximate network estimate.'}</p>}
        {data.thresholds?.regime && <p className="muted">Rainfall regime: {data.thresholds.regime}{data.thresholds.mean_annual_mm != null ? ` (${data.thresholds.mean_annual_mm} mm/year mean)` : ''}.</p>}
        <p className="muted">Levels: {data.level_scale}. Thresholds: local IMD 1995–2024 rainfall climatology per area (IMD categories shown), GloFAS return levels, terrain shape from Copernicus GLO-90.</p></> }]} />
  </div>
}

export default function RiskPanel({ risk, point, embedded = false }) {
  const { data, loading, error, refresh } = risk
  return <article className={'risk-panel' + (embedded ? ' embedded' : '')} aria-labelledby="risk-panel-title">
    <h3 id="risk-panel-title" className={embedded ? 'visually-hidden' : undefined}>Why this risk level?</h3>
    {!point && <p>Select a location to assess flood and drainage risk.</p>}
    {point && loading && !data && <p role="status">Checking rainfall, river, terrain and reports…</p>}
    {point && error && <p role="status">Risk unavailable: {error} No substitute level is shown.</p>}
    {point && data && <>
      <p className="notice">{data.label}</p>
      {data.rain_window && <p className="muted">Rain window {clock(data.rain_window.start)} – {clock(data.rain_window.end)} · checked {clock(data.retrieved_at)}.{point.kind === 'network' && ' Location is an approximate network estimate.'}</p>}
      {embedded ? <Factors data={data} /> : <details className="risk-factor-details"><summary>Show each factor and its source</summary><Factors data={data} /></details>}
      {!embedded && <button type="button" onClick={refresh} disabled={loading}>Refresh risk</button>}
    </>}
  </article>
}
