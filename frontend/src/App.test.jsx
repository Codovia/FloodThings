import React from 'react'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import App from './App.jsx'
// Home's weather strip sits under the location bar on laptops (the test default); on phones it is the "Weather" tab.
const openTab = name => { const tab = screen.queryByRole('tab', { name }); if (tab && tab.getAttribute('aria-selected') !== 'true') fireEvent.click(tab) }
const forecastList = () => { openTab('Weather'); return screen.getByRole('list', { name: 'Daily weather forecasts' }) }
// Home shows weather only for a chosen place; the place control (stubbed here) is on Shelters.
async function choosePlaceThenHome(){fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('link',{name:'Shelters',exact:true}));fireEvent.click(await screen.findByRole('button',{name:'Select test point'},{timeout:5000}));fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('link',{name:'Home',exact:true}));await screen.findByRole('heading',{name:'Udupi test selection'},{timeout:5000})}
vi.mock('./WeatherLocationSelector.jsx',()=>({DEFAULT_POINT:{name:'Bengaluru, Karnataka',latitude:12.9767936,longitude:77.590082},WeatherPointMap:()=> <div>Context map fixture</div>,default:({point,onSelect})=><section><span>{point.name} location control</span><button onClick={()=>onSelect({name:'Udupi test selection',latitude:13.34,longitude:74.74})}>Select test point</button></section>}))
vi.mock('./HomeFloodMap.jsx',()=>({default:()=> <div>Home map fixture</div>}))
vi.mock('./FloodIntelligenceMap.jsx',()=>({default:()=> <div>Historical map fixture</div>}))
const reply=(body,status=200)=>Promise.resolve({ok:status===200,status,json:async()=>body})
const weather=point=>({status:'available',location:point,retrieved_at:new Date().toISOString(),current:{temperature_c:27,humidity_percent:80,precipitation_mm:0,valid_at:new Date().toISOString(),interval_seconds:900},grid_location:point,forecast:Array.from({length:7},(_,i)=>({date:`2026-10-${10+i}`,precipitation_mm:i,temperature_min_c:22,temperature_max_c:29,weather_code:61}))})
beforeEach(()=>{window.history.replaceState(null,'','/');vi.spyOn(window,'scrollTo').mockImplementation(()=>{});vi.stubGlobal('fetch',vi.fn(url=>{if(url==='/api/environment')return reply({mode:'live'});if(url.startsWith('/api/risk'))return reply({status:'unavailable'},503);if(url==='/api/models/performance')return reply({status:'unavailable'},503);if(url.startsWith('/api/official/'))return reply({detail:'TEST: official sources unavailable'},503);if(url.startsWith('/api/weather')){const query=new URL(url,'http://localhost').searchParams;return reply(weather({latitude:+(query.get('latitude')||12.9767936),longitude:+(query.get('longitude')||77.590082)}))}if(url.startsWith('/api/shelters'))return reply({status:'available',mode:'live',shelters:[],retrieved_at:new Date().toISOString()});if(url.startsWith('/api/flood-map/historical'))return reply({status:'available',total:0,geojson:{type:'FeatureCollection',features:[]}});if(url.startsWith('/api/flood-risk/'))return reply({status:'unavailable'},503);if(url==='/api/admin/session')return reply({},401);throw Error('Unexpected fixture request')}))})
afterEach(()=>{cleanup();localStorage.clear();document.cookie='floodpulse_district=; Path=/; Max-Age=0';vi.unstubAllGlobals();vi.restoreAllMocks()})
it('location, forecasts and retrieval clock persist across public routes without repeated weather requests',async()=>{render(<App/>);await choosePlaceThenHome();await screen.findByText('27 °C');const count=()=>fetch.mock.calls.filter(([u])=>u.startsWith('/api/weather')).length;await waitFor(()=>expect(count()).toBe(1));openTab('Weather');const receipt=screen.getByRole('status',{name:'Weather data freshness'}).textContent;fireEvent.click(screen.getByRole('link',{name:'Flood Map',exact:true}));expect(await screen.findByText('Historical map fixture',{},{timeout:5000})).toBeTruthy();fireEvent.click(within(screen.getByRole('navigation',{name:'Main navigation'})).getByRole('link',{name:'Shelters',exact:true}));await screen.findByText('No currently verified open shelters are available in this directory.');act(()=>{window.history.pushState(null,'','/weather');window.dispatchEvent(new PopStateEvent('popstate'))});expect(screen.getByRole('heading',{name:'Udupi test selection'})).toBeTruthy();expect(forecastList().children).toHaveLength(7);expect(screen.getByRole('status',{name:'Weather data freshness'}).textContent).toBe(receipt);expect(count()).toBe(1)},15000)
it('direct admin route checks authentication and returns to district-chooser Home without invented point weather',async()=>{window.history.replaceState(null,'','/admin');render(<App/>);await screen.findByRole('button',{name:'Sign in'});expect(fetch.mock.calls.filter(([u])=>u.startsWith('/api/admin/')).map(([u])=>u)).toEqual(['/api/admin/session']);fireEvent.click(screen.getByRole('link',{name:'Return to citizen dashboard'}));await screen.findByRole('heading',{name:'Choose your Karnataka district'});expect(fetch.mock.calls.filter(([u])=>u.startsWith('/api/weather'))).toHaveLength(0);expect(screen.getByRole('heading',{name:'FloodPulse',exact:true})).toBeTruthy()})
it('unknown route offers recovery instead of showing another page as valid',()=>{window.history.replaceState(null,'','/not-real');render(<App/>);expect(screen.getByRole('heading',{name:'This page is unavailable'})).toBeTruthy();expect(screen.getByRole('link',{name:'Return Home'}).getAttribute('href')).toBe('/')})
it('provider outage is explicit and no model request is made',async()=>{fetch.mockImplementation(url=>url.startsWith('/api/weather')?reply({message:'Controlled provider failure'},503):reply({},401));render(<App/>);await choosePlaceThenHome();expect((await screen.findByRole('alert')).textContent).toContain('Controlled provider failure');openTab('Weather');expect(screen.getByRole('status',{name:'Weather data freshness'}).textContent).toContain('No weather data available');expect(screen.queryByRole('button',{name:'Run experimental rainfall model'})).toBeNull();expect(fetch.mock.calls.filter(([u])=>u.startsWith('/api/ai/'))).toHaveLength(0)})

it('returning from admin uses a fresh cached point without hidden weather requests',async()=>{
 render(<App/>);await choosePlaceThenHome();await screen.findByText('27 °C')
 const count=()=>fetch.mock.calls.filter(([u])=>u.startsWith('/api/weather')).length
 fireEvent.click(screen.getByRole('link',{name:'Admin',exact:true}));await screen.findByRole('button',{name:'Sign in'})
 expect(count()).toBe(1)
 fireEvent.click(screen.getByRole('link',{name:'Return to citizen dashboard'}));await screen.findByText('27 °C');expect(count()).toBe(1)
})
it('Home distinguishes unconnected warnings from absence of emergencies and removes historical content',async()=>{
 window.history.replaceState(null,'','/');render(<App/>);await screen.findByRole('heading',{name:'Local Conditions & Flood Outlook'});await screen.findAllByText(/Official warnings could not be checked/)
 expect(screen.getAllByText(/official IMD and NDMA warnings|Official warnings could not be checked/).length).toBeGreaterThan(0)
 expect(screen.queryByText('No verified polygons')).toBeNull();expect(screen.queryByRole('button',{name:'Refresh shelters'})).toBeNull()
 expect(screen.queryByText(/Low flood risk/)).toBeNull()
 expect(screen.queryByLabelText('Weather latitude')).toBeNull()
})


it('unmounts shelter and location-selector markup on /privacy, /model-performance, /how-it-works and /flood-map with zero console errors',async()=>{
 const errSpy=vi.spyOn(console,'error').mockImplementation(()=>{})
 for(const [route,heading] of [['/privacy','Privacy and terms'],['/model-performance','Model performance'],['/how-it-works','How FloodPulse predicts'],['/flood-map','Flood Map']]){
  cleanup()
  window.history.replaceState(null,'',route)
  const {container}=render(<App/>)
  await screen.findByRole('heading',{name:heading})
  expect(container.querySelector('.shelters-panel, .shelter-sections, #public-shelters-title, #weather-location-title')).toBeNull()
  expect(screen.queryByText(/Open shelters near you/)).toBeNull()
 }
 cleanup()
 window.history.replaceState(null,'','/shelters')
 render(<App/>)
 await screen.findByText('No currently verified open shelters are available in this directory.')
 expect(errSpy).not.toHaveBeenCalled()
})

it('index.html meta description matches actual route-safety contract',async()=>{
 const {readFileSync}=await import('node:fs')
 const {resolve}=await import('node:path')
 const html=readFileSync(resolve(process.cwd(),'index.html'),'utf8')
 expect(html).not.toMatch(/safe routes?/i)
 expect(html).toContain('unverified route guidance')
})
