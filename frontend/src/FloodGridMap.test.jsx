import React from 'react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { readFileSync } from 'node:fs'
import FloodIntelligenceMap from './FloodIntelligenceMap.jsx'

const directory = JSON.parse(readFileSync('../data/reference/karnataka_location_directory_v2/directory.json', 'utf8'))
const staticCells = JSON.parse(readFileSync('../data/reference/karnataka_flood_grid_static_v1/cells.json', 'utf8')).cells

const mock = vi.hoisted(() => ({
  map: vi.fn(),
  tileLayer: vi.fn(),
  geoJSON: vi.fn(),
  circleMarker: vi.fn(),
  rectangle: vi.fn(),
  circle: vi.fn(),
  svg: vi.fn(() => ({})),
  rectClicks: [],
}))
vi.mock('leaflet', () => ({ default: mock }))

const reply = (data, ok = true) => Promise.resolve({ ok, json: async () => data })

function makeStatewide(day) {
  return {
    status: 'available',
    day,
    method_version: 'flood_grid_v2',
    cell_size_degrees: 0.25,
    max_score: 15,
    resolution_label: '~28 km areas — not your street.',
    coverage: { total_cells: 256, available_cells: 256, unavailable_cells: 0, unavailable_reasons: {} },
    cells: staticCells.map((c, idx) => ({
      status: 'available',
      cell_id: c.cell_id,
      lat: c.lat,
      lon: c.lon,
      district: c.district,
      zone: c.zone,
      day,
      score: idx === 0 ? 4 : 1,
      max_score: 15,
      level: idx === 0 ? 'Moderate' : 'Low',
      terms: { R24: idx === 0 ? 2 : 0, R72: 0, A: 0, T: 1, V: 1, H: 0 },
      thresholds_used: { p90: 23.6, p95: 33.9, p99: 61.0 },
      r24_percentile: idx === 0 ? 'p95' : 'below_p90',
      river_confidence: 'low',
      imd_category: { category: 'moderate', threshold_mm: 15.6, source: 'India Meteorological Department (IMD)', role: 'display_only' },
      method_version: 'flood_grid_v2',
    })),
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  mock.rectClicks.length = 0
  mock.map.mockReturnValue({ setView: vi.fn().mockReturnThis(), on: vi.fn(), fitBounds: vi.fn(), removeLayer: vi.fn(), remove: vi.fn(), closePopup: vi.fn() })
  mock.tileLayer.mockReturnValue({ addTo: vi.fn().mockReturnThis(), on: vi.fn() })
  mock.circleMarker.mockReturnValue({ addTo: vi.fn().mockReturnThis(), bindPopup: vi.fn(), bindTooltip: vi.fn() })
  mock.circle.mockReturnValue({ addTo: vi.fn().mockReturnThis(), bindTooltip: vi.fn(), on: vi.fn() })
  mock.rectangle.mockImplementation(() => {
    const handlers = {}
    return {
      addTo: vi.fn().mockReturnThis(),
      bindTooltip: vi.fn(),
      on: vi.fn((event, fn) => {
        handlers[event] = fn
        if (event === 'click') mock.rectClicks.push(fn)
      }),
    }
  })
  mock.geoJSON.mockImplementation((data, options) => {
    for (const f of data.features || []) options?.onEachFeature?.(f, { bindTooltip: vi.fn(), on: vi.fn() })
    return { addTo: vi.fn().mockReturnThis(), getBounds: () => ({}) }
  })
  vi.stubGlobal('fetch', vi.fn(url => {
    const u = new URL(url, 'http://localhost')
    if (u.pathname === '/api/flood-risk/v1/statewide') return reply(makeStatewide(+(u.searchParams.get('day') || 1)))
    if (u.pathname === '/api/flood-map/districts') return reply({ status: 'available', items: directory.districts, total: 31 })
    if (u.pathname === '/api/flood-map/historical') return reply({ status: 'available', geojson: { type: 'FeatureCollection', features: [] }, events: [], total: 0, coverage: { historical_events: 0 }, boundary: null })
    if (u.pathname === '/api/official/districts') return reply({ status: 'available', official: true, districts: [] })
    if (u.pathname === '/api/risk/grid') return reply({ status: 'available', cell_size_degrees: 0.25, retrieved_at: '2026-12-21T00:00:00Z', cells: [] })
    if (u.pathname === '/api/river-forecast') return reply({ status: 'available', points: [] })
    if (u.pathname === '/api/location/address') return reply({ status: 'not_found' })
    return reply({ status: 'unavailable' }, false)
  }))
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it('renders all 256 flood-risk cells, switches days, opens breakdown for low-confidence cell, and toggles 4 zone boundaries with zero console errors', async () => {
  const errSpy = vi.spyOn(console, 'error').mockImplementation(() => {})
  const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {})

  render(<FloodIntelligenceMap />)
  await waitFor(() => expect(mock.rectangle).toHaveBeenCalledTimes(256))
  expect(document.body.textContent).toContain('~28 km areas — not your street.')

  // Click cell 0 (river_confidence: 'low') -> breakdown opens in Place tab
  act(() => mock.rectClicks[0]())
  expect(await screen.findByRole('heading', { name: /Why this risk level\?/ })).toBeTruthy()
  const breakdown = document.body.textContent || ''
  expect(breakdown).toContain('P90 23.6 mm')
  expect(breakdown).toContain('P95 33.9 mm')
  expect(breakdown).toContain('P99 61 mm')
  expect(breakdown).toContain('River confidence: low — OSM river proximity fallback')
  for (const term of ['R24', 'R72', 'A', 'T', 'V', 'H']) {
    expect(breakdown).toContain(term)
  }

  // Day selector requests day=2 and day=3
  fireEvent.click(screen.getByRole('button', { name: 'Day 2' }))
  await waitFor(() => expect(fetch.mock.calls.some(([u]) => String(u).includes('/api/flood-risk/v1/statewide?day=2'))).toBe(true))
  fireEvent.click(screen.getByRole('button', { name: 'Day 3' }))
  await waitFor(() => expect(fetch.mock.calls.some(([u]) => String(u).includes('/api/flood-risk/v1/statewide?day=3'))).toBe(true))

  // Toggle Rainfall zones overlay ON -> renders 4 zone boundaries
  const beforeGeo = mock.geoJSON.mock.calls.length
  fireEvent.click(screen.getByLabelText('Rainfall zones'))
  await waitFor(() => expect(mock.geoJSON.mock.calls.length - beforeGeo).toBeGreaterThanOrEqual(4))
  fireEvent.click(screen.getByLabelText('Rainfall zones'))

  expect(errSpy).not.toHaveBeenCalled()
  expect(warnSpy).not.toHaveBeenCalled()
})
