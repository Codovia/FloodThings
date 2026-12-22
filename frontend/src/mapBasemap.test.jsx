import { beforeEach, expect, it, vi } from 'vitest'
import { addBasemap, OSM_URL, OSM_ATTRIBUTION } from './mapBasemap.js'

beforeEach(() => {
  try { sessionStorage.clear() } catch { /* ignore */ }
})

it('uses real origin only, visible attribution and ordinary cached viewport tiles', () => {
  const tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn() }, L = { tileLayer: vi.fn(() => tile) }, map = { removeLayer: vi.fn() }
  addBasemap(L, map, vi.fn(), 'osm')
  expect(L.tileLayer).toHaveBeenCalledWith(OSM_URL, { maxZoom: 19, attribution: OSM_ATTRIBUTION, referrerPolicy: 'origin', updateWhenIdle: true, keepBuffer: 1 })
  expect(tile.addTo).toHaveBeenCalledWith(map)
})

it('a load that brings no tile removes only the background and never retries or changes providers', async () => {
  let fail; const tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn((event, fn) => fail = fn) }, L = { tileLayer: vi.fn(() => tile) }, map = { removeLayer: vi.fn() }, notice = vi.fn()
  addBasemap(L, map, notice, 'osm'); fail(); fail()
  // Leaflet reads the layer's map straight after its load event, so the layer must still be there.
  expect(map.removeLayer).not.toHaveBeenCalled()
  await Promise.resolve()
  expect(map.removeLayer).toHaveBeenCalledExactlyOnceWith(tile); expect(notice).toHaveBeenCalledTimes(1); expect(L.tileLayer).toHaveBeenCalledTimes(1)
})

it.each(['none', 'unreviewed-provider'])('disabled or unknown configuration requests no tiles (%s)', setting => {
  const L = { tileLayer: vi.fn() }, notice = vi.fn()
  expect(addBasemap(L, {}, notice, setting)).toBeNull()
  expect(L.tileLayer).not.toHaveBeenCalled()
  expect(notice).toHaveBeenCalledTimes(1)
})

const memoryStorage = () => {
  const data = new Map()
  return { getItem: k => data.has(k) ? data.get(k) : null, setItem: (k, v) => data.set(k, String(v)), snapshot: () => Object.fromEntries(data) }
}
const SELF_HOSTED = { url: '/tiles/karnataka/{z}/{x}/{y}.png', attribution: 'Self-hosted Karnataka raster' }

it('mounts the OpenStreetMap geographic map first, without requesting the fallback raster', () => {
  const tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn() }, L = { tileLayer: vi.fn(() => tile) }, map = { removeLayer: vi.fn() }, notice = vi.fn(), storage = memoryStorage()
  addBasemap(L, map, notice, 'osm', { selfHosted: SELF_HOSTED, storage })
  expect(L.tileLayer).toHaveBeenCalledTimes(1)
  expect(L.tileLayer.mock.calls[0][0]).toBe(OSM_URL)
  expect(notice).not.toHaveBeenCalled()
})

it('demotes OSM then self-hosted one-way when no tile arrives, without ever retrying either provider', async () => {
  const handlers = [], tiles = [], L = { tileLayer: vi.fn(() => { const t = { addTo: vi.fn().mockReturnThis(), on: vi.fn((ev, fn) => { if (ev === 'load') handlers.push(fn) }) }; tiles.push(t); return t }) }, map = { removeLayer: vi.fn() }, notice = vi.fn(), storage = memoryStorage()
  addBasemap(L, map, notice, 'osm', { selfHosted: SELF_HOSTED, storage })
  handlers[0](); handlers[0](); await Promise.resolve()
  expect(map.removeLayer).toHaveBeenCalledExactlyOnceWith(tiles[0])
  expect(Number(storage.getItem('floodpulse.basemap.demoted.osm'))).toBeGreaterThan(0)
  expect(L.tileLayer).toHaveBeenCalledTimes(2)
  expect(L.tileLayer.mock.calls[1][0]).toBe(SELF_HOSTED.url)
  expect(L.tileLayer.mock.calls[1][1]).toMatchObject({ minZoom: 4, minNativeZoom: 6, maxZoom: 12, attribution: SELF_HOSTED.attribution })
  expect(L.tileLayer.mock.calls[1][1].bounds).toBeDefined()
  handlers[1](); handlers[1](); await Promise.resolve()
  expect(map.removeLayer).toHaveBeenCalledTimes(2)
  expect(map.removeLayer).toHaveBeenLastCalledWith(tiles[1])
  expect(Number(storage.getItem('floodpulse.basemap.demoted.self_hosted'))).toBeGreaterThan(0)
  expect(notice).toHaveBeenCalledTimes(1)
  expect(L.tileLayer).toHaveBeenCalledTimes(2)
})

it('does not request OSM within a minute of its failure', () => {
  const L = { tileLayer: vi.fn() }, map = { removeLayer: vi.fn() }, notice = vi.fn(), storage = memoryStorage()
  storage.setItem('floodpulse.basemap.demoted.osm', String(Date.now()))
  expect(addBasemap(L, map, notice, 'osm', { selfHosted: null, storage })).toBeNull()
  expect(L.tileLayer).not.toHaveBeenCalled()
  expect(notice).toHaveBeenCalledTimes(1)
})

it('an OSM failure writes its time to session storage', async () => {
  let fail; const tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn((ev, fn) => { if (ev === 'load') fail = fn }) }, L = { tileLayer: vi.fn(() => tile) }, map = { removeLayer: vi.fn() }, notice = vi.fn(), storage = memoryStorage()
  addBasemap(L, map, notice, 'osm', { selfHosted: null, storage })
  fail(); await Promise.resolve()
  expect(Number(storage.getItem('floodpulse.basemap.demoted.osm'))).toBeGreaterThan(0)
  expect(notice).toHaveBeenCalledTimes(1)
})

it('default chain falls back to same-origin /api/tiles/karnataka/{z}/{x}/{y}.png when OSM is demoted', () => {
  const tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn() }, L = { tileLayer: vi.fn(() => tile) }, map = { removeLayer: vi.fn() }, notice = vi.fn(), storage = memoryStorage()
  storage.setItem('floodpulse.basemap.demoted.osm', String(Date.now()))
  addBasemap(L, map, notice, 'chain', { storage })
  expect(L.tileLayer).toHaveBeenCalledTimes(1)
  expect(L.tileLayer.mock.calls[0][0]).toBe('/api/tiles/karnataka/{z}/{x}/{y}.png')
  expect(L.tileLayer.mock.calls[0][1]).toMatchObject({ minZoom: 4, minNativeZoom: 6, maxZoom: 12 })
})

it('tries OSM again once a minute has passed since it failed, and ignores the old permanent marker', () => {
  for (const marker of [String(Date.now() - 60_001), '1']) {
    const tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn() }, L = { tileLayer: vi.fn(() => tile) }, storage = memoryStorage()
    storage.setItem('floodpulse.basemap.demoted.osm', marker)
    addBasemap(L, { removeLayer: vi.fn() }, vi.fn(), 'chain', { storage })
    expect(L.tileLayer.mock.calls[0][0]).toBe(OSM_URL)
  }
})

it('keeps the map through a few lost tiles, and replaces it after four in a row', () => {
  const on = {}, tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn((ev, fn) => { on[ev] ??= fn }) }, L = { tileLayer: vi.fn(() => tile) }, map = { removeLayer: vi.fn() }
  addBasemap(L, map, vi.fn(), 'chain', { storage: memoryStorage() })
  on.tileerror(); on.tileload(); on.load(); on.tileerror(); on.tileerror(); on.tileerror(); on.load()
  expect(map.removeLayer).not.toHaveBeenCalled()
  on.tileerror()
  expect(map.removeLayer).toHaveBeenCalledTimes(1)
  expect(L.tileLayer.mock.calls[1][0]).toBe('/api/tiles/karnataka/{z}/{x}/{y}.png')
})
