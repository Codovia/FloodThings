export const KARNATAKA_BBOX = Object.freeze({
  minLat: 11.31,
  maxLat: 18.45,
  minLon: 74.05,
  maxLon: 78.59,
})

export function inKarnatakaBbox(latitude, longitude) {
  return (
    typeof latitude === 'number' &&
    typeof longitude === 'number' &&
    Number.isFinite(latitude) &&
    Number.isFinite(longitude) &&
    latitude >= KARNATAKA_BBOX.minLat &&
    latitude <= KARNATAKA_BBOX.maxLat &&
    longitude >= KARNATAKA_BBOX.minLon &&
    longitude <= KARNATAKA_BBOX.maxLon
  )
}
