import React from 'react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import ModelPerformance from './ModelPerformance.jsx'

const mockPerf = {
  river_flood: {
    train_years: [1997, 2015],
    test_years: [2016, 2021],
    target: 'GloFAS > 2-yr within 3d',
    summary: { beat_rain_rule: 5, rivers: 6, documented_floods_flagged: 5, documented_floods: 5 },
    limitations: ['Modelled GloFAS flow only.'],
    rivers: [{
      id: 'krishna', river: 'Krishna', place: 'Kudachi', served: true, rain_rule_3d_mm: 50,
      test: { positives: 34, days: 2192 },
      model: { tp: 24, fp: 10, fn: 10, tn: 2148, precision: 0.71, recall: 0.71, f1: 0.71 },
      rain_rule: { tp: 21, fp: 13, fn: 13, tn: 2145, precision: 0.62, recall: 0.62, f1: 0.62 },
      documented_floods: [],
    }],
  },
  rainfall: {
    version: 'rainfall_logistic_v1',
    locations: ['Kundapur', 'Mangaluru'],
    target: { threshold_mm: 64.5, definition: '>= 64.5 mm in 24 h' },
    training: { samples: 5842, first_cutoff: '2023-01-01', last_cutoff: '2024-12-31' },
    testing: { samples: 2888, first_cutoff: '2025-01-01', last_cutoff: '2025-12-31' },
    model: { tp: 88, fp: 519, fn: 8, tn: 2273, precision: 0.14, recall: 0.92, f1: 0.25 },
    baseline: { tp: 0, fp: 0, fn: 96, tn: 2792, precision: 0, recall: 0, f1: 0 },
    limitations: ['Low precision.'],
  },
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, json: async () => mockPerf })))
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it('shows statewide flood_grid_v2 backtest tab and links FLOOD_METHOD.md while preserving river model tabs', async () => {
  render(<ModelPerformance navigate={vi.fn()} />)
  await screen.findByRole('heading', { name: /AI river flood model/i })
  fireEvent.click(screen.getByRole('tab', { name: 'Statewide grid' }))
  expect(screen.getByRole('heading', { name: /flood_grid_v2/i })).toBeTruthy()
  const text = document.body.textContent || ''
  expect(text).toContain('5/15 (33.3%)')
  expect(text).toContain('15/58 (25.9%)')
  expect(text).toContain('2/3 (66.7%)')
  expect(text).toContain('not verified as true negatives')
  expect(screen.getByRole('link', { name: /FLOOD_METHOD\.md/i }).getAttribute('href')).toBe('/FLOOD_METHOD.md')
})
