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

it('one tile failure removes only the background and never retries or changes providers', () => {
  let fail; const tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn((event, fn) => fail = fn) }, L = { tileLayer: vi.fn(() => tile) }, map = { removeLayer: vi.fn() }, notice = vi.fn()
  addBasemap(L, map, notice, 'osm'); fail(); fail()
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

it('demotes OSM then self-hosted one-way on tileerror without ever retrying either provider', () => {
  const handlers = [], tiles = [], L = { tileLayer: vi.fn(() => { const t = { addTo: vi.fn().mockReturnThis(), on: vi.fn((ev, fn) => { if (ev === 'tileerror') handlers.push(fn) }) }; tiles.push(t); return t }) }, map = { removeLayer: vi.fn() }, notice = vi.fn(), storage = memoryStorage()
  addBasemap(L, map, notice, 'osm', { selfHosted: SELF_HOSTED, storage })
  handlers[0](); handlers[0]()
  expect(map.removeLayer).toHaveBeenCalledExactlyOnceWith(tiles[0])
  expect(storage.getItem('floodpulse.basemap.demoted.osm')).toBe('1')
  expect(L.tileLayer).toHaveBeenCalledTimes(2)
  expect(L.tileLayer.mock.calls[1][0]).toBe(SELF_HOSTED.url)
  expect(L.tileLayer.mock.calls[1][1]).toMatchObject({ minZoom: 4, minNativeZoom: 6, maxZoom: 12, attribution: SELF_HOSTED.attribution })
  expect(L.tileLayer.mock.calls[1][1].bounds).toBeDefined()
  handlers[1](); handlers[1]()
  expect(map.removeLayer).toHaveBeenCalledTimes(2)
  expect(map.removeLayer).toHaveBeenLastCalledWith(tiles[1])
  expect(storage.getItem('floodpulse.basemap.demoted.self_hosted')).toBe('1')
  expect(notice).toHaveBeenCalledTimes(1)
  expect(L.tileLayer).toHaveBeenCalledTimes(2)
})

it('never requests OSM again in a session where OSM is already demoted', () => {
  const L = { tileLayer: vi.fn() }, map = { removeLayer: vi.fn() }, notice = vi.fn(), storage = memoryStorage()
  storage.setItem('floodpulse.basemap.demoted.osm', '1')
  expect(addBasemap(L, map, notice, 'osm', { selfHosted: null, storage })).toBeNull()
  expect(L.tileLayer).not.toHaveBeenCalled()
  expect(notice).toHaveBeenCalledTimes(1)
})

it('single OSM tileerror writes floodpulse.basemap.demoted.osm to session storage', () => {
  let fail; const tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn((ev, fn) => { if (ev === 'tileerror') fail = fn }) }, L = { tileLayer: vi.fn(() => tile) }, map = { removeLayer: vi.fn() }, notice = vi.fn(), storage = memoryStorage()
  addBasemap(L, map, notice, 'osm', { selfHosted: null, storage })
  fail()
  expect(storage.getItem('floodpulse.basemap.demoted.osm')).toBe('1')
  expect(notice).toHaveBeenCalledTimes(1)
})

it('default chain falls back to same-origin /api/tiles/karnataka/{z}/{x}/{y}.png when OSM is demoted', () => {
  const tile = { addTo: vi.fn().mockReturnThis(), on: vi.fn() }, L = { tileLayer: vi.fn(() => tile) }, map = { removeLayer: vi.fn() }, notice = vi.fn(), storage = memoryStorage()
  storage.setItem('floodpulse.basemap.demoted.osm', '1')
  addBasemap(L, map, notice, 'chain', { storage })
  expect(L.tileLayer).toHaveBeenCalledTimes(1)
  expect(L.tileLayer.mock.calls[0][0]).toBe('/api/tiles/karnataka/{z}/{x}/{y}.png')
  expect(L.tileLayer.mock.calls[0][1]).toMatchObject({ minZoom: 4, minNativeZoom: 6, maxZoom: 12 })
})
