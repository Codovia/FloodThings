import React from 'react'
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import App from './App.jsx'
import { loadBoundary } from './homeGeographyCore.js'
import { inKarnatakaBbox } from './karnatakaBbox.js'
import useHomeGeolocation, { preselectDistrictFromIp } from './useHomeGeolocation.js'
import useWeatherSession from './useWeatherSession.js'
import { useRiskPoint } from './useRisk.js'

vi.mock('./HomeFloodMap.jsx', () => ({ default: () => <div>Home map fixture</div> }))
vi.mock('./FloodIntelligenceMap.jsx', () => ({ default: () => <div>Historical map fixture</div> }))

const reply = (body, status = 200) => Promise.resolve({ ok: status === 200, status, json: async () => body })

beforeAll(async () => { await loadBoundary() })
beforeEach(() => {
  window.history.replaceState(null, '', '/')
  localStorage.clear()
  sessionStorage.clear()
  document.cookie = 'floodpulse_district=; Path=/; Max-Age=0'
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  vi.stubGlobal('isSecureContext', true)
})
afterEach(() => {
  cleanup()
  localStorage.clear()
  sessionStorage.clear()
  document.cookie = 'floodpulse_district=; Path=/; Max-Age=0'
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  delete navigator.geolocation
})

it('fresh storage with geolocation denied shows district chooser and never renders outside weather', async () => {
  const fetchSpy = vi.fn(url => {
    if (url === '/api/environment') return reply({ mode: 'live' })
    if (url.startsWith('/api/official/')) return reply({ status: 'unavailable' }, 503)
    if (url.startsWith('/api/weather')) throw new Error('Must not fetch weather without Karnataka point')
    return reply({}, 404)
  })
  vi.stubGlobal('fetch', fetchSpy)
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: { watchPosition: (_ok, err) => { setTimeout(() => err({ code: 1 }), 0); return 1 }, clearWatch: vi.fn() },
  })
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Choose your Karnataka district' })).toBeTruthy()
  expect(fetchSpy.mock.calls.some(([u]) => u.startsWith('/api/weather'))).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'Use my location' }))
  expect(await screen.findByText(/Location permission was denied\. Choose your district/)).toBeTruthy()
  expect(fetchSpy.mock.calls.some(([u]) => u.startsWith('/api/weather'))).toBe(false)
})

it('fresh storage with geolocation granted inside Karnataka loads local weather and IMD warning', async () => {
  const fetchSpy = vi.fn(url => {
    if (url === '/api/environment') return reply({ mode: 'live' })
    if (url.startsWith('/api/official/districts')) return reply({ official: true, districts: [] })
    if (url.startsWith('/api/official/warnings')) return reply({ official: true, imd: { status: 'available', district: 'Udupi', days: [{ date: '2026-12-20', level: 'yellow', warnings: ['Heavy rain'] }] }, sachet: { status: 'available', alerts: [], checked_messages: 0, retrieved_at: new Date().toISOString() } })
    if (url.startsWith('/api/weather')) return reply({ status: 'available', retrieved_at: new Date().toISOString(), location: { latitude: 13.34, longitude: 74.74 }, grid_location: { latitude: 13.34, longitude: 74.74 }, current: { temperature_c: 29, valid_at: new Date().toISOString(), interval_seconds: 900 }, forecast: [] })
    if (url.startsWith('/api/risk')) return reply({ status: 'unavailable' }, 503)
    if (url === '/api/location/provider') return reply({ provider: 'MapTiler' })
    if (url === '/api/location/reverse') return reply({ status: 'disabled' })
    if (url === '/api/location/address') return reply({ status: 'disabled' })
    return reply({}, 404)
  })
  vi.stubGlobal('fetch', fetchSpy)
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: { watchPosition: ok => { setTimeout(() => ok({ coords: { latitude: 13.34, longitude: 74.74, accuracy: 20 }, timestamp: Date.now() }), 0); return 1 }, clearWatch: vi.fn() },
  })
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Use my location' }))
  expect(await screen.findByRole('heading', { name: '29 °C' }, { timeout: 3000 })).toBeTruthy()
  expect(await screen.findByRole('heading', { name: 'Official IMD warning · Udupi' })).toBeTruthy()
})

it('demoted IP helper discards non-Indian IP coordinates (San Jose) and never populates weather', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({
    ok: true,
    json: async () => ({ lookupSource: 'ipGeolocation', latitude: 37.33, longitude: -121.89, city: 'San Jose', countryCode: 'US' }),
  })))
  const suggested = await preselectDistrictFromIp()
  expect(suggested).toBeNull()
})

it('rejects non-Karnataka coordinates and network estimates across all client location/fetch paths', async () => {
  expect(inKarnatakaBbox(37.3, -121.9)).toBe(false)
  expect(inKarnatakaBbox(28.61, 77.21)).toBe(false)
  expect(inKarnatakaBbox(13.34, 74.74)).toBe(true)

  const fetchSpy = vi.fn(async () => reply({ status: 'unavailable' }, 503))
  vi.stubGlobal('fetch', fetchSpy)

  const outsidePoint = { name: 'San Jose', latitude: 37.3, longitude: -121.9, kind: 'gps', accuracy_m: 10 }
  const networkPoint = { name: 'Bengaluru', latitude: 12.97, longitude: 77.59, kind: 'network', accuracy_m: null }

  renderHook(() => useWeatherSession(outsidePoint, true))
  renderHook(() => useWeatherSession(networkPoint, true))
  renderHook(() => useRiskPoint(outsidePoint))
  renderHook(() => useRiskPoint(networkPoint))
  expect(fetchSpy).not.toHaveBeenCalled()

  const selected = vi.fn(), onFallback = vi.fn()
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: { watchPosition: ok => { ok({ coords: { latitude: 37.3, longitude: -121.9, accuracy: 15 }, timestamp: Date.now() }); return 1 }, clearWatch: vi.fn() },
  })
  const { result } = renderHook(() => useHomeGeolocation(true, { current: 0 }, false, selected, onFallback))
  await act(async () => { result.current.request(); for (let i = 0; i < 6; i++) await Promise.resolve() })
  expect(selected).not.toHaveBeenCalled()
  expect(onFallback).toHaveBeenCalledTimes(1)
  expect(result.current.status).toBe('outside')
})
