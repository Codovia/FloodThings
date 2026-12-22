// One-way provider chain: OSM (never retried) -> self-hosted Karnataka raster (z6-z12) -> inline SVG outline.
import './leafletHiddenMaps.js'

export const OSM_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
export const OSM_ATTRIBUTION = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
export const BASEMAP_NOTICE = 'Background tiles are unavailable. Geographic overlays and coordinate selection remain usable; a missing background does not establish flood absence.'
export const KARNATAKA_BOUNDS = [[11.31, 74.05], [18.45, 78.59]]

const DEMOTE_PREFIX = 'floodpulse.basemap.demoted.'

function safeSessionStorage() {
  try {
    return typeof window !== 'undefined' ? window.sessionStorage : null
  } catch {
    return null
  }
}

function isDemoted(storage, id) {
  try {
    return storage?.getItem?.(`${DEMOTE_PREFIX}${id}`) === '1'
  } catch {
    return false
  }
}

function markDemoted(storage, id) {
  try {
    storage?.setItem?.(`${DEMOTE_PREFIX}${id}`, '1')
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
    let stopped = false
    tiles.on('tileerror', () => {
      if (stopped) return
      stopped = true
      map.removeLayer(tiles)
      markDemoted(storage, provider.id)
      mountAt(index + 1)
    })
    return tiles
  }

  return mountAt(0)
}
