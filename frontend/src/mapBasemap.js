// One-way provider chain within a map: OSM -> self-hosted Karnataka raster (z6-z12) -> inline SVG outline.
// A failed provider is left alone for a minute, then the next map opened may try it again.
import './leafletHiddenMaps.js'

export const OSM_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
export const OSM_ATTRIBUTION = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
export const BASEMAP_NOTICE = 'Background tiles are unavailable. Geographic overlays and coordinate selection remain usable; a missing background does not establish flood absence.'
export const KARNATAKA_BOUNDS = [[11.31, 74.05], [18.45, 78.59]]

const DEMOTE_PREFIX = 'floodpulse.basemap.demoted.'
const DEMOTE_MS = 60_000
const MAX_FAILED_IN_A_ROW = 4

function safeSessionStorage() {
  try {
    return typeof window !== 'undefined' ? window.sessionStorage : null
  } catch {
    return null
  }
}

function isDemoted(storage, id) {
  try {
    return Date.now() - Number(storage?.getItem?.(`${DEMOTE_PREFIX}${id}`) ?? 0) < DEMOTE_MS
  } catch {
    return false
  }
}

function markDemoted(storage, id) {
  try {
    storage?.setItem?.(`${DEMOTE_PREFIX}${id}`, String(Date.now()))
  } catch { /* Storage may be restricted; in-layer guard still prevents retries. */ }
}

function resolveSelfHosted(setting, options) {
  if (options && 'selfHosted' in options) return options.selfHosted
  const envUrl = import.meta.env.VITE_BASEMAP_SELF_HOSTED_URL
  const envAttr = import.meta.env.VITE_BASEMAP_SELF_HOSTED_ATTRIBUTION
  if (setting === 'chain') {
    return {
      url: envUrl || '/api/tiles/karnataka/{z}/{x}/{y}.png',
      attribution: envAttr || 'Karnataka basemap: geoBoundaries (ODbL 1.0 / CC BY 2.5 IN)',
    }
  }
  return envUrl ? { url: envUrl, attribution: envAttr || 'Karnataka basemap' } : null
}

export function addBasemap(leaflet, map, onUnavailable, setting = import.meta.env.VITE_MAP_BASEMAP || 'chain', options = {}) {
  if (!['chain', 'osm'].includes(setting)) {
    onUnavailable()
    return null
  }
  const storage = options?.storage ?? safeSessionStorage()
  const selfHosted = resolveSelfHosted(setting, options)
  const providers = []
  // OpenStreetMap first: a real geographic map. Own flat tiles are the fallback.
  if (!isDemoted(storage, 'osm')) {
    providers.push({
      id: 'osm',
      url: OSM_URL,
      tileOptions: {
        maxZoom: 19,
        attribution: OSM_ATTRIBUTION,
        // The app's same-origin header remains intact. Send only its real origin
        // for these public images, never the admin path, query or credentials.
        referrerPolicy: 'origin',
        updateWhenIdle: true,
        keepBuffer: 1,
      },
    })
  }
  if (selfHosted?.url && !isDemoted(storage, 'self_hosted')) {
    providers.push({
      id: 'self_hosted',
      url: selfHosted.url,
      tileOptions: {
        // Small maps must zoom below 6 to fit the whole state, so z6 tiles are scaled down there.
        minZoom: 4,
        minNativeZoom: 6,
        maxZoom: 12,
        bounds: KARNATAKA_BOUNDS,
        attribution: selfHosted.attribution || 'Karnataka basemap',
        updateWhenIdle: true,
        keepBuffer: 1,
      },
    })
  }
  let unavailableNotified = false
  function notifyUnavailable() {
    if (unavailableNotified) return
    unavailableNotified = true
    onUnavailable()
  }

  function mountAt(index) {
    if (index >= providers.length) {
      notifyUnavailable()
      return null
    }
    const provider = providers[index]
    const tiles = leaflet.tileLayer(provider.url, provider.tileOptions).addTo(map)
    let stopped = false, loaded = false, failed = 0
    function fail() {
      if (stopped) return
      stopped = true
      map.removeLayer(tiles)
      markDemoted(storage, provider.id)
      mountAt(index + 1)
    }
    // One lost tile leaves a small gap; it must not replace the whole map.
    tiles.on('tileload', () => { loaded = true; failed = 0 })
    tiles.on('tileerror', () => { if (++failed >= MAX_FAILED_IN_A_ROW) fail() })
    // Every visible tile finished and none arrived. Leaflet still uses the layer right after this event, so remove it next.
    tiles.on('load', () => { if (!loaded) queueMicrotask(fail) })
    return tiles
  }

  return mountAt(0)
}
