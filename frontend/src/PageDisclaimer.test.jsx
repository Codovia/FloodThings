import React from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import App from './App.jsx'

const reply = (body, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }))

const weather = () => ({
  status: 'available',
  mode: 'live',
  retrieved_at: new Date().toISOString(),
  location: { name: 'Udupi', latitude: 13.3409, longitude: 74.7421, district: 'Udupi' },
  current: { temperature_c: 27, rain_mm: 0.4, weather_label: 'Rain', wind_kmh: 12 },
  daily: [{ date: '2026-10-16', rain_sum_mm: 24 }],
  hourly: [{ time: '2026-10-16T12:00', rain_mm: 4 }],
})

const risk = () => ({
  status: 'available',
  retrieved_at: new Date().toISOString(),
  flood: { level: 'moderate', score: 3, max_score: 10, reasons: ['Forecast rain'], factors: [] },
  drainage: { level: 'low', score: 1, max_score: 10, reasons: [], factors: [] },
})

beforeEach(() => {
  window.localStorage.setItem('floodpulse.district.v1', JSON.stringify({ id: 'nic:udupi.nic.in', name: 'Udupi' }))
  vi.stubGlobal('fetch', vi.fn(url => {
    if (url === '/api/environment') return reply({ mode: 'live' })
    if (url.startsWith('/api/risk/area')) return reply({ status: 'available', cell_size_degrees: 0.05, cells: [] })
    if (url.startsWith('/api/risk')) return reply(risk())
    if (url === '/api/models/performance') return reply({ status: 'unavailable' }, 503)
    if (url.startsWith('/api/official/')) return reply({ status: 'available', districts: [] })
    if (url.startsWith('/api/weather')) return reply(weather())
    if (url.startsWith('/api/shelters')) return reply({ status: 'available', mode: 'live', shelters: [], retrieved_at: new Date().toISOString() })
    if (url.startsWith('/api/flood-map/')) return reply({ status: 'available', total: 0, points: [], events: [], geojson: { type: 'FeatureCollection', features: [] } })
    if (url === '/api/admin/session') return reply({}, 401)
    return reply({})
  }))
})

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.unstubAllGlobals()
  window.history.replaceState(null, '', '/')
})

describe('Task 1f: single page-level disclaimer with inline provenance preserved', () => {
  it.each(['/', '/how-it-works', '/model-performance', '/flood-map', '/alerts', '/report', '/shelters'])(
    'renders exactly one page-disclaimer and one "not an official warning" notice on %s',
    async route => {
      window.history.replaceState(null, '', route)
      render(<App />)
      await screen.findByTestId('page-disclaimer')
      expect(screen.getAllByTestId('page-disclaimer')).toHaveLength(1)
      const matches = (document.body.textContent || '').match(/not an official warning/gi) || []
      expect(matches).toHaveLength(1)
    },
  )

  it('keeps inline experimental provenance labels on home risk panels', async () => {
    window.history.replaceState(null, '', '/')
    render(<App />)
    await screen.findByTestId('page-disclaimer')
    expect(document.body.textContent).toMatch(/Experimental/i)
  })
})
