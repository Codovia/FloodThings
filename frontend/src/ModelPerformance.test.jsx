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

it('shows the totals of the recorded test counts, the method and the limits', async () => {
  const second = { ...mockPerf.river_flood.rivers[0], id: 'kali', river: 'Kali', place: 'Dandeli', served: false,
    model: { tp: 6, fp: 5, fn: 10, tn: 2171, precision: 0.55, recall: 0.38, f1: 0.44 }, rain_rule: { tp: 9, fp: 7, fn: 7, tn: 2169, precision: 0.56, recall: 0.56, f1: 0.56 } }
  fetch.mockResolvedValue({ ok: true, json: async () => ({ ...mockPerf, river_flood: { ...mockPerf.river_flood, rivers: [mockPerf.river_flood.rivers[0], second] } }) })
  render(<ModelPerformance navigate={vi.fn()} />)
  await screen.findByRole('heading', { name: /river flood 3 days ahead/i })
  expect(screen.getAllByRole('tab').map(t => t.textContent)).toEqual(['Result', 'How we got it', 'Limits'])
  // AI: 24 + 6 caught, 10 + 10 missed, 10 + 5 false alarms. Rule: 21 + 9 caught, 13 + 7 false alarms.
  expect(screen.getByText('30 of 50')).toBeTruthy()
  expect(screen.getByText('flood days caught (60%)')).toBeTruthy()
  expect(screen.getByText('Rain rule: 30 (60%)')).toBeTruthy()
  expect(screen.getByText('15')).toBeTruthy()
  expect(screen.getByText('Rain rule: 20')).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: 'How we got it' }))
  expect(document.body.textContent).toContain('logistic regression')
  fireEvent.click(screen.getByRole('tab', { name: 'Limits' }))
  const text = document.body.textContent
  expect(text).toContain('missed 20 of 50 flood days')
  expect(text).toContain('the rain rule flagged them too')
  expect(text).toContain('15 of 58')
  expect(text).toContain('not an independent test')
  expect(screen.getByRole('link', { name: 'Full method' }).getAttribute('href')).toBe('/FLOOD_METHOD.md')
})

it('shows no numbers when the recorded results cannot be loaded', async () => {
  fetch.mockResolvedValue({ ok: false, json: async () => ({}) })
  render(<ModelPerformance navigate={vi.fn()} />)
  expect((await screen.findByRole('alert')).textContent).toContain('unavailable')
  expect(screen.queryByRole('tab')).toBeNull()
})
