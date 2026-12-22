import React,{useEffect,useRef,useState} from 'react'
import OfficialHelp from './OfficialHelp.jsx'
import ScreenTabs from './ScreenTabs.jsx'
// A district's link is only accepted when it points at the configured bot with a floodpulse_<district> start code.
const districtEntry=(base,d)=>d&&typeof d.name==='string'&&typeof d.command==='string'&&typeof d.url==='string'&&d.url.startsWith(base+'_')&&/^https:\/\/t\.me\/[A-Za-z][A-Za-z0-9_]{4,31}\?start=floodpulse_[a-z0-9_]{1,50}$/.test(d.url)&&/^\/start floodpulse [a-z0-9 ]{1,50}$/.test(d.command)&&(d.also===undefined||Array.isArray(d.also)&&d.also.every(a=>typeof a==='string'&&a.length<=40))
export default function AlertSubscription(){
 const [data,setData]=useState(null),[retry,setRetry]=useState(0),[district,setDistrict]=useState('')
 useEffect(()=>{setData(null);const controller=new AbortController();let active=true;const timer=setTimeout(()=>controller.abort(),10000)
 ;(async()=>{try{const response=await fetch('/api/alerts/subscription',{signal:controller.signal});const body=await response.json();if(!response.ok||!['available','unavailable'].includes(body.status))throw Error();if(body.status==='available'&&(!/^https:\/\/t\.me\/[A-Za-z][A-Za-z0-9_]{4,31}\?start=floodpulse$/.test(body.url)))throw Error();if(body.status==='available')body.districts=(Array.isArray(body.districts)?body.districts:[]).filter(d=>districtEntry(body.url,d));if(active)setData(body)}catch{if(active)setData({status:'unavailable',message:'Telegram subscription setup could not be checked.'})}finally{clearTimeout(timer)}})();return()=>{active=false;controller.abort();clearTimeout(timer)}},[retry])
 // One-screen rule: two sections side by side on laptops, two tabs on phones.
 return <ScreenTabs className="alerts-tabs" label="Alert sections" tabs={[{id:'telegram',label:'Telegram alerts',content:<section className="panel"><h2>Get flood alerts on Telegram</h2>
  {!data?<p role="status">Checking subscription setup…</p>:data.status==='available'?<>{data.districts.length?<DistrictLink districts={data.districts} district={district} setDistrict={setDistrict}/>:<p role="status">The district list is unavailable right now; open the bot below and it will list the districts.</p>}{!district&&<p>Or <a href={data.url} target="_blank" rel="noopener noreferrer">open the Telegram bot</a> and send <strong>/start floodpulse</strong>.</p>}</>:<><p role="status">{data.message}</p><button onClick={()=>setRetry(n=>n+1)}>Check subscription setup again</button></>}
  <h3>How it works</h3>
  <ol className="alert-steps" aria-label="How project alerts work"><li><strong>You subscribe</strong> to your district.</li><li><strong>An administrator checks</strong> the official warnings and our risk result.</li><li><strong>Only an approved alert is sent.</strong> The AI never sends one by itself.</li></ol>
  <p className="muted">Send <strong>/stop</strong> to the bot at any time: alerts stop and your chat ID, stored only to deliver them, is deleted. These are student-project notices, not government warnings, and delivery is not guaranteed.</p>
 </section>},
 {id:'official',label:'Official warnings & help',content:<section className="panel alert-official" aria-labelledby="alert-official-title"><h2 id="alert-official-title">Official warnings you can use now</h2>
  <ul><li><a href="https://sachet.ndma.gov.in/" target="_blank" rel="noopener noreferrer">NDMA SACHET</a>: official disaster alerts for India.</li>
   <li><a href="https://mausam.imd.gov.in/responsive/districtWiseWarningGIS.php" target="_blank" rel="noopener noreferrer">IMD district-wise warnings</a>: 5-day warnings for each district.</li></ul>
  <OfficialHelp/>
 </section>}]}/>
}
function DistrictLink({districts,district,setDistrict}){
 const [copied,setCopied]=useState(null),command=useRef(null)
 const chosen=districts.find(d=>d.name===district)
 function choose(name){setDistrict(name);setCopied(null)}
 function copy(){
  const done=()=>setCopied('Copied — paste it into the FloodPulse bot chat.')
  const select=()=>{const range=document.createRange();range.selectNodeContents(command.current);const sel=window.getSelection();sel.removeAllRanges();sel.addRange(range);setCopied('Selected — copy it with your phone or keyboard.')}
  if(navigator.clipboard?.writeText)navigator.clipboard.writeText(chosen.command).then(done,select);else select()
 }
 return <div className="district-subscribe">
  <label htmlFor="alert-district">Choose your district</label>
  <select id="alert-district" value={district} onChange={e=>choose(e.target.value)}><option value="">Select a district</option>{districts.map(d=><option key={d.name} value={d.name}>{d.name}{d.also?.length?` (${d.also.slice(0,2).join(', ')})`:''}</option>)}</select>
  {chosen&&<div className="district-command" aria-label={`How to get ${chosen.name} alerts`}>
   <p><a className="button-link" href={chosen.url} target="_blank" rel="noopener noreferrer">Get {chosen.name} alerts in Telegram</a></p>
   <p className="muted">Opens the bot; press <strong>Start</strong> and you are subscribed. Or send this exact command to the bot:</p>
   <p className="command-row"><code ref={command}>{chosen.command}</code><button type="button" className="secondary" onClick={copy}>Copy command</button></p>
   {copied&&<p role="status">{copied}</p>}
  </div>}
 </div>
}
