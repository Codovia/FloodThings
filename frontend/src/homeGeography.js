import boundary from './data/karnatakaHomeBoundary.json'
import { KARNATAKA_CENTER, COVERAGE_MARGIN_M, classifyCoverageWithGeometry } from './homeGeographyCore.js'

export { KARNATAKA_CENTER, COVERAGE_MARGIN_M, boundary }

export function classifyCoverage(point, geometry = boundary.geometry) {
  return classifyCoverageWithGeometry(point, geometry)
}
