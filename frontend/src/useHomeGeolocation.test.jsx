import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import { loadBoundary } from './homeGeographyCore.js'
import useHomeGeolocation, { GPS_TIMEOUT_MS, REFINE_MS } from './useHomeGeolocation.js'

let get, clear, success, failure, revision, selected, onFallback
beforeAll(async () => { await loadBoundary() })
beforeEach(() => {
  sessionStorage.clear(); vi.useFakeTimers(); vi.stubGlobal('isSecureContext', true)
  vi.stubGlobal('fetch', vi.fn(async url => ({ ok: true, json: async () => url === '/api/location/provider' ? { provider: 'MapTiler' } : { status: 'disabled' } })))
  revision = { current: 0 }; selected = vi.fn(); onFallback = vi.fn(); clear = vi.fn()
  get = vi.fn((yes, no) => { success = yes; failure = no; return 1 })
  Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { watchPosition: get, clearWatch: clear } })
})
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); delete navigator.geolocation })

const position = (latitude = 13.34, longitude = 74.74, accuracy = 15) => ({ coords: { latitude, longitude, accuracy }, timestamp: Date.now() })
const flushMicrotasks = async () => { for (let i = 0; i < 6; i++) await Promise.resolve() }
const fix = async p => act(async () => { success(p); await flushMicrotasks() })
const settle = async p => act(async () => { success(p); await vi.advanceTimersByTimeAsync(REFINE_MS); await flushMicrotasks() })
const mount = () => {
  const hook = renderHook(({ active = true, hasSelection = false } = {}) => useHomeGeolocation(active, revision, hasSelection, selected, onFallback), { initialProps: { active: true } })
  return hook
}
const mountAndRequest = () => {
  const hook = mount()
  act(() => hook.result.current.request())
  return hook
}

it('asks the device once as Home opens, without any network location estimate', () => {
  const h = mount()
  expect(get).toHaveBeenCalledTimes(1)
  expect(fetch).not.toHaveBeenCalled()
  expect(selected).not.toHaveBeenCalled()
  expect(h.result.current.status).toBe('requesting')
})

it('does not ask by itself when a point is already set, a place was chosen, or another page is open', () => {
  renderHook(() => useHomeGeolocation(true, revision, true, selected, onFallback)).unmount()
  renderHook(() => useHomeGeolocation(false, revision, false, selected, onFallback)).unmount()
  renderHook(() => useHomeGeolocation(true, { current: 1 }, false, selected, onFallback)).unmount()
  expect(get).not.toHaveBeenCalled()
})

it('asks again on returning to Home only if leaving cancelled the first request', async () => {
  const h = mount()
  h.rerender({ active: false }); h.rerender({ active: true }); expect(get).toHaveBeenCalledTimes(2)
  await act(async () => { failure({ code: 1 }); await flushMicrotasks() }); expect(h.result.current.status).toBe('denied')
  h.rerender({ active: false }); h.rerender({ active: true }); expect(get).toHaveBeenCalledTimes(2)
})

it('explicit request makes one bounded GPS lookup and retains the actual Karnataka point and accuracy', async () => {
  const h = mountAndRequest(); expect(get).toHaveBeenCalledTimes(1)
  expect(get.mock.calls[0][2]).toEqual({ enableHighAccuracy: true, timeout: 10000, maximumAge: 0 })
  await fix(position())
  expect(selected).toHaveBeenCalledWith(expect.objectContaining({ latitude: 13.34, longitude: 74.74, accuracy_m: 15, kind: 'gps' }))
  expect(h.result.current.status).toBe('inside'); expect(clear).toHaveBeenCalledWith(1)
  h.rerender({ active: false }); h.rerender({ active: true }); expect(get).toHaveBeenCalledTimes(1)
})

it('refines a coarse first fix, shows progress, and uses the most accurate one', async () => {
  const h = mountAndRequest()
  await fix(position(13.3, 74.7, 850))
  expect(h.result.current.status).toBe('requesting'); expect(h.result.current.progress).toBe(850)
  expect(h.result.current.message).toContain('±850 m so far'); expect(selected).not.toHaveBeenCalled()
  await fix(position(13.341, 74.741, 60)); expect(h.result.current.progress).toBe(60)
  await fix(position(13.2, 74.6, 400)); expect(h.result.current.progress).toBe(60)
  await act(async () => { await vi.advanceTimersByTimeAsync(REFINE_MS); await flushMicrotasks() })
  expect(selected).toHaveBeenCalledTimes(1); expect(selected.mock.calls[0][0]).toMatchObject({ latitude: 13.341, longitude: 74.741, accuracy_m: 60 })
  expect(clear).toHaveBeenCalledWith(1)
})

it('the first fix replaces the ten-second no-answer timeout with the improvement window', async () => {
  const h = mountAndRequest()
  await act(async () => vi.advanceTimersByTimeAsync(GPS_TIMEOUT_MS - 1000))
  await fix(position(13.3, 74.7, 300))
  await act(async () => vi.advanceTimersByTimeAsync(2000))
  expect(h.result.current.status).toBe('requesting'); expect(fetch).not.toHaveBeenCalled()
  await act(async () => { await vi.advanceTimersByTimeAsync(REFINE_MS); await flushMicrotasks() })
  expect(selected.mock.calls[0][0].accuracy_m).toBe(300)
})

it.each([[1, 'denied'], [2, 'unavailable'], [3, 'timeout']])('falls back to district scope without IP lookup on browser error %s', async (code, state) => {
  const h = mountAndRequest(); await act(async () => failure({ code }))
  expect(h.result.current.status).toBe(state)
  expect(selected).not.toHaveBeenCalled()
  expect(fetch).not.toHaveBeenCalled()
  expect(onFallback).toHaveBeenCalledTimes(1)
})

it('times out even when the browser never calls back and discards a late result', async () => {
  const h = mountAndRequest(); await act(async () => vi.advanceTimersByTimeAsync(GPS_TIMEOUT_MS))
  expect(h.result.current.status).toBe('timeout')
  expect(fetch).not.toHaveBeenCalled()
  await fix(position()); expect(selected).not.toHaveBeenCalled()
})

it('does not override manual choice or district filtering while GPS is pending', async () => {
  const h = mountAndRequest(); revision.current++; act(() => h.result.current.cancel()); expect(clear).toHaveBeenCalledWith(1)
  await fix(position()); expect(selected).not.toHaveBeenCalled(); expect(h.result.current.status).toBe('manual')
})

it('refuses an insecure context without invoking the browser', () => {
  vi.stubGlobal('isSecureContext', false); const h = mountAndRequest()
  expect(h.result.current.status).toBe('insecure'); expect(get).not.toHaveBeenCalled()
})

it('handles unsupported APIs and policy exceptions', async () => {
  delete navigator.geolocation; const h = mountAndRequest(); expect(h.result.current.status).toBe('unsupported')
  Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { getCurrentPosition: () => { throw Error('Policy') } } })
  await act(async () => h.result.current.request()); expect(h.result.current.status).toBe('unavailable')
})

it('rejects a stale browser position and impossible coordinates', async () => {
  const h = mountAndRequest(); await fix({ ...position(), timestamp: 0 })
  expect(h.result.current.status).toBe('invalid'); expect(selected).not.toHaveBeenCalled()
})

it('coarse GPS falls back to district scope without weather selection or IP lookup', async () => {
  const h = mountAndRequest(); await settle(position(13.34, 74.74, 279949))
  expect(h.result.current.status).toBe('coarse'); expect(h.result.current.gps).toBeNull()
  expect(selected).not.toHaveBeenCalled(); expect(fetch).not.toHaveBeenCalled()
  expect(onFallback).toHaveBeenCalledTimes(1)
})

it('accepts a verified provider label without changing actual coordinates or assigning a district ID', async () => {
  fetch.mockImplementation(async url => ({ ok: true, json: async () => url === '/api/location/provider' ? { provider: 'MapTiler' } : ({ status: 'available', name: 'Verified fixture town, Fixture context', accuracy_supported: true, geometry_verification: 'provider_locality_polygon_covers_accuracy', feature_id: 'municipality.test-only', source: { provider: 'MapTiler' }, administrative_identity_status: 'provider_context_not_canonical_directory_join' }) }))
  const h = mountAndRequest(); await fix(position())
  expect(h.result.current.gps.name).toBe('Verified fixture town, Fixture context')
  expect(selected).toHaveBeenLastCalledWith(expect.objectContaining({ latitude: 13.34, longitude: 74.74, accuracy_m: 15 }))
  expect(selected.mock.calls.at(-1)[0].district_id).toBeUndefined()
})
