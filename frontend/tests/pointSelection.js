// Controlled GPS replaces retired public coordinate-form steps. No provider call.
// Home asks the browser for a position by itself as it opens; its locate button is on screen once it has.
export async function homeAsksForLocation(page) { await page.locator('.locate-button').waitFor() }
// Asks again, for example after the visitor allows location in the browser.
export async function pressUseMyLocation(page) { await page.getByRole('button',{name:'Use my location'}).click() }
export async function selectPoint(page,latitude,longitude) {
 await page.context().grantPermissions(['geolocation'])
 await page.context().setGeolocation({latitude,longitude,accuracy:40})
 // "Change location" is a popup; it closes by itself once GPS sets the point.
 const change=page.getByRole('button',{name:'Change location'})
 // Pages load on demand: wait until this one has its location control.
 await change.or(page.getByRole('button',{name:'Use my GPS location'})).first().waitFor()
 if(await change.count() && !await page.getByRole('button',{name:'Use my GPS location'}).isVisible())await change.click()
 await page.getByRole('button',{name:'Use my GPS location'}).click()
}

// Home shows the weather of the chosen place (the Weather page was merged into it). Choose the place with the
// location control on Shelters, then return to Home — in-app navigation, so state and the page clock are kept.
export async function goInApp(page, path) {
 await page.evaluate(next => { window.history.pushState(null, '', next); window.dispatchEvent(new PopStateEvent('popstate')) }, path)
}
// For tests that pause the page clock: React spaces out loading states with timers, so a page that has just
// been downloaded stays on "Loading…" until the clock moves.
export const letPageAppear = page => page.clock.fastForward(1000)
export async function choosePlaceForHome(page, latitude, longitude) {
 // Set the position first: Shelters may locate on its own as soon as it opens, and must find the same point.
 await page.context().grantPermissions(['geolocation']); await page.context().setGeolocation({ latitude, longitude, accuracy: 40 })
 await goInApp(page, '/shelters'); await selectPoint(page, latitude, longitude)
 // The place is set before Home opens. The bar rounds to 4 decimals; phones hide the coordinates, so read the text, not visibility.
 await page.waitForFunction(expected => document.querySelector('.selected-point-name')?.textContent.includes(expected), `${Number(latitude.toFixed(4))}°`)
 await goInApp(page, '/')
}
// Shelters may also locate on its own once permission is granted, naming the same GPS point "Your GPS location".
export const GPS_POINT_NAME = /^(GPS-selected point|Your GPS location)$/
