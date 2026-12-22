import { DISTRICT_BY_ID } from './karnatakaDistricts.js'

const STORAGE_KEY = 'floodpulse_district_id'
const COOKIE_NAME = 'floodpulse_district'
const COOKIE_MAX_AGE_S = 180 * 24 * 3600

export function findDistrict(id) {
  return typeof id === 'string' ? DISTRICT_BY_ID.get(id) || null : null
}

function readCookie() {
  try {
    const parts = (document.cookie || '').split(';')
    for (const part of parts) {
      const [rawKey, ...rest] = part.trim().split('=')
      if (rawKey === COOKIE_NAME) {
        return decodeURIComponent(rest.join('='))
      }
    }
  } catch { /* Cookie access may be restricted. */ }
  return null
}

export function readStoredDistrict() {
  try {
    const fromStorage = window.localStorage?.getItem(STORAGE_KEY)
    const found = findDistrict(fromStorage)
    if (found) return found
  } catch { /* localStorage may be blocked. */ }
  return findDistrict(readCookie())
}

export function writeStoredDistrict(id) {
  const valid = findDistrict(id)
  try {
    if (valid) window.localStorage?.setItem(STORAGE_KEY, valid.id)
    else window.localStorage?.removeItem(STORAGE_KEY)
  } catch { /* localStorage may be blocked. */ }
  try {
    if (valid) {
      document.cookie = `${COOKIE_NAME}=${encodeURIComponent(valid.id)}; Path=/; Max-Age=${COOKIE_MAX_AGE_S}; SameSite=Lax`
    } else {
      document.cookie = `${COOKIE_NAME}=; Path=/; Max-Age=0; SameSite=Lax`
    }
  } catch { /* Cookie write may be blocked. */ }
  return valid
}
