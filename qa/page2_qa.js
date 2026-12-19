const { chromium } = require('./node_modules/playwright-core');
const fs=require('fs');
const SITE=require('path').join(__dirname,'..','site');
const data=JSON.parse(fs.readFileSync(SITE+'/data.json'));
const futj=JSON.parse(fs.readFileSync(SITE+'/future.json'));
const U=require('./lib').URL;
const PH={viewport:{width:390,height:844},hasTouch:true,isMobile:true,deviceScaleFactor:2};
const DK={viewport:{width:1280,height:720}};
let fails=0;
const ck=(n,ok,d)=>{console.log((ok?'PASS ':'FAIL ')+n+(ok&&!process.env.V?'':' '+(d===undefined?'':JSON.stringify(d))));if(!ok)fails++;};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function open(b,vp,q,o={}){
  const ctx=await b.newContext(vp);const page=await ctx.newPage();
  const log={con:[],failed:[],bad:[]};
  page.on('console',m=>{if(m.type()==='error'||m.type()==='warning')log.con.push(m.text())});
  page.on('pageerror',e=>log.con.push('PE '+e.message));
  page.on('requestfailed',r=>log.failed.push(r.url()));
  page.on('response',r=>{if(r.status()>=400)log.bad.push(r.status()+' '+r.url())});
  const cdp=await ctx.newCDPSession(page);await cdp.send('Network.enable');
  if(o.nocache)await cdp.send('Network.setCacheDisabled',{cacheDisabled:true});
  if(o.throttle)await cdp.send('Network.emulateNetworkConditions',{offline:false,latency:100,downloadThroughput:500*1024,uploadThroughput:100000});
  if(o.pre)await o.pre(page,ctx);
  await page.goto(U+(q||''));
  return {ctx,page,log,cdp};
}
const val=(p)=>p.evaluate(()=>document.querySelector('#n-land .value').textContent);
(async()=>{
 const b=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true});
 for(const [nm,vp] of [['desktop',DK],['phone',PH]]){
  const {ctx,page,log}=await open(b,vp,'');
  await sleep(3000);
  ck(nm+' no console errors / failed reqs / 4xx',log.con.length===0&&log.failed.length===0&&log.bad.length===0,log);
  const st=await page.evaluate(()=>({kind:document.getElementById('stage').dataset.kind,view:[...document.querySelectorAll('#view-seg button')].find(b=>b.getAttribute('aria-pressed')==='true').dataset.view,tab:[...document.querySelectorAll('.tab')].find(b=>b.getAttribute('aria-pressed')==='true').dataset.id,isl:document.getElementById('newisl').checked,fav:!!document.querySelector('link[rel=icon]'),title:document.title,lab:document.getElementById('year').textContent}));
  ck(nm+' default Satellite photo/Kura, islands off',st.kind==='photo'&&st.view==='photo'&&st.tab==='kura'&&!st.isl,st);
  ck(nm+' title 1990–2026, label 2026',/1990–2026/.test(st.title)&&st.lab==='2026',st);
  // headline per region
  const y=data.series[data.series.length-1];
  for(const id of ['coast','absheron','kura','gizil']){
    await page.click(`.tab[data-id=${id}]`);await sleep(1500);
    const v=await val(page);const exp=Math.round(id==='coast'?y.by_region[id]/10:y.by_region[id])*(id==='coast'?10:1);
    const num=parseInt(v.replace(/[^0-9]/g,''),10);
    ck(nm+' headline '+id+' = '+exp,num===exp,v);
  }
  for(const vw of ['photo','map','rings']){
    await page.click(`#view-seg [data-view=${vw}]`);await sleep(2000);
    const k=await page.evaluate(()=>[document.getElementById('stage').dataset.kind,document.getElementById('stage').dataset.drawnYear,document.getElementById('year').textContent,document.getElementById('legend').textContent.slice(0,60)]);
    ck(nm+' view '+vw,k[0]===vw,k);
  }
  // rings reveal
  await page.click('.tab[data-id=kura]');await sleep(1500);
  const px=async()=>page.evaluate(()=>{const c=document.getElementById('rcv');const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i])n++;return n;});
  const full=await px();
  await page.evaluate(()=>{const s=document.getElementById('slider');s.value=2003-1990;s.dispatchEvent(new Event('input',{bubbles:true}))});await sleep(300);
  const part=await px();const lab=await page.evaluate(()=>[document.getElementById('year').textContent,document.getElementById('slider').getAttribute('aria-valuetext')]);
  ck(nm+' rings scrub to 2003 reveals fewer',part>0&&part<full&&lab[0]==='1995–2003'&&lab[1]==='2003',{full,part,lab});
  await page.click('#play');await sleep(1500);
  const l2=await page.evaluate(()=>document.getElementById('year').textContent);
  ck(nm+' Play reveals year by year',l2!=='1995–2026'&&l2!=='1995–2003',l2);
  await page.click('#play');
  // islands
  await page.click('.tab[data-id=coast]');await sleep(1200);
  await page.evaluate(()=>{const s=document.getElementById('slider');s.value=2010-1990;s.dispatchEvent(new Event('input',{bubbles:true}))});
  await page.check('#newisl');await page.evaluate(()=>window.scrollTo(0,0));await sleep(500);   // the checkbox sits in the legend, below the map on a phone
  const nb=await page.locator('.box').count();
  ck(nm+' island boxes drawn after enabling',nb>0,nb);
  const cl=await page.textContent('#isl-line');ck(nm+' count line',/\d/.test(cl),cl);
  const bx=await page.locator('.box').first();
  const bb=await bx.boundingBox();
  if(vp.hasTouch)await page.touchscreen.tap(bb.x+bb.width/2,bb.y+bb.height/2);else await page.mouse.click(bb.x+bb.width/2,bb.y+bb.height/2);
  await sleep(600);
  const tip=await page.evaluate(()=>[document.getElementById('box-tip').style.display,document.getElementById('box-tip').textContent]);
  ck(nm+' tooltip stays 500ms after tap/click',tip[0]!=='none'&&/First seen/.test(tip[1]),tip);
  await page.keyboard.press('Escape');await sleep(100);
  ck(nm+' Escape closes tooltip',await page.evaluate(()=>document.getElementById('box-tip').style.display==='none'));
  await bx.evaluate(e=>e.blur());await bx.focus();await sleep(100);
  ck(nm+' focus opens tooltip',await page.evaluate(()=>document.getElementById('box-tip').style.display!=='none'));
  await page.mouse.click(5,5);await sleep(100);
  ck(nm+' outside click closes',await page.evaluate(()=>document.getElementById('box-tip').style.display==='none'));
  // AZ
  const before=await page.evaluate(()=>[document.title,document.getElementById('n-land-label').textContent]);
  await page.click('#lang-seg [data-lang=az]');await sleep(500);
  const after=await page.evaluate(()=>[document.title,document.getElementById('n-land-label').textContent,location.search,localStorage.getItem('lang'),document.documentElement.lang]);
  ck(nm+' AZ switch',after[0]!==before[0]&&after[1]!==before[1]&&/lang=az/.test(after[2])&&after[3]==='az',{before,after});
  await ctx.close();
 }
 // persistence via localStorage on reload
 {const {ctx,page}=await open(b,DK,'');await sleep(800);await page.click('#lang-seg [data-lang=az]');await page.goto(U);await sleep(800);
  ck('lang remembered in localStorage',await page.evaluate(()=>document.documentElement.lang)==='az');await ctx.close();}
 // tap targets & fonts at 390
 for(const lg of ['en','az']){
  const {ctx,page}=await open(b,PH,'?lang='+lg+'&islands=1');await sleep(2500);
  const small=await page.evaluate(()=>[...document.querySelectorAll('button,input,label,a,[tabindex="0"]:not(.box)')].filter(e=>!(e.tagName==='INPUT'&&e.type==='checkbox'&&e.closest('label'))).filter(e=>e.offsetParent!==null||e.getBoundingClientRect().height>0).map(e=>({t:(e.textContent||e.id||e.type).trim().slice(0,20),h:Math.round(e.getBoundingClientRect().height),tag:e.tagName})).filter(o=>o.h<44));
  ck('390 tap targets >=44px ('+lg+')',small.length===0,small);
  const fs=await page.evaluate(()=>{const o=[];document.querySelectorAll('body *').forEach(e=>{if(![...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim()))return;const f=parseFloat(getComputedStyle(e).fontSize);if(f<12&&e.getBoundingClientRect().width>0)o.push(e.tagName+':'+f)});return o});
  ck('no text under 12px ('+lg+')',fs.length===0,fs);
  const thumb=await page.evaluate(()=>document.getElementById('slider').getBoundingClientRect().height);
  ck('slider height >=44 ('+lg+')',thumb>=44,thumb);
  const cov=await page.evaluate(()=>{const r=document.getElementById('canvas').getBoundingClientRect();return [r.bottom,innerHeight,Math.abs((r.left+r.right)/2-innerWidth/2)]});
  console.log('  coast? kura map bottom/innerH/centre-offset',cov);
  await ctx.close();}
 {const {ctx,page}=await open(b,PH,'?region=coast');await sleep(2500);
  const r=await page.evaluate(()=>{const c=document.getElementById('canvas').getBoundingClientRect(),s=document.getElementById('slider').getBoundingClientRect();return {mapBottom:c.bottom,sliderBottom:s.bottom,vh:innerHeight,off:Math.abs((c.left+c.right)/2-innerWidth/2),h:c.height}});
  ck('coast phone: map + slider above fold, centred',r.mapBottom<=r.vh&&r.sliderBottom<=r.vh&&r.off<2,r);await ctx.close();}
 // overflow
 for(const lg of ['en','az'])for(const [w,h,t] of [[320,640,1],[390,844,1],[844,390,0]]){
  for(const rg of ['coast','kura']){
  const {ctx,page}=await open(b,{viewport:{width:w,height:h},hasTouch:!!t},'?lang='+lg+'&region='+rg);await sleep(1500);
  const o=await page.evaluate(()=>[document.documentElement.scrollWidth,innerWidth,Math.round(document.getElementById('canvas').getBoundingClientRect().height)]);
  ck(`no h-overflow ${w}x${h} ${lg} ${rg}`,o[0]<=o[1],o);
  if(w===844)ck(`landscape map >=280 tall ${rg}`,o[2]>=280||rg==='kura'&&o[2]>=280,o);
  await ctx.close();}}
 // slow scrub
 for(const vw of ['photo','map']){
  const {ctx,page,cdp}=await open(b,DK,'?region=kura&view='+vw+'&year=2026',{nocache:true,throttle:true});
  await page.waitForFunction(()=>document.getElementById('stage').dataset.drawnYear==='2026',null,{timeout:60000});
  const rec=await page.evaluate(async()=>{const s=document.getElementById('slider'),st=document.getElementById('stage'),out=[];
   for(let i=36;i>=0;i--){s.value=i;s.dispatchEvent(new Event('input',{bubbles:true}));await new Promise(r=>setTimeout(r,80));
    out.push({lab:document.getElementById('year').textContent,drawn:st.dataset.drawnYear,loading:st.classList.contains('loading'),note:document.getElementById('note').textContent});}
   return out;});
  const bad=rec.filter(r=>r.lab!==r.drawn);
  ck(`slow scrub ${vw}: label==drawn year in all ${rec.length} samples`,bad.length===0,bad.slice(0,3));
  ck(`slow scrub ${vw}: loading state seen`,rec.some(r=>r.loading&&/loading \d+\/\d+/.test(r.note)),rec.slice(0,3));
  await sleep(25000);
  const fin=await page.evaluate(()=>[document.getElementById('year').textContent,document.getElementById('stage').dataset.drawnYear,document.getElementById('slider').value]);
  ck(`slow scrub ${vw}: settles on requested`,fin[0]==='1990'&&fin[1]==='1990',fin);
  await ctx.close();}
 // garbage urls
 {const {ctx,page,log}=await open(b,DK,'?region=zzz&year=abc&view=%3Cx%3E&mode=future&step=-9&islands=maybe&lang=xx&shore=7');await sleep(2500);
  const s=await page.evaluate(()=>[document.getElementById('stage').dataset.kind,document.getElementById('year').textContent,document.documentElement.lang,document.getElementById('mode-seg').hidden]);
  ck('garbage URL harmless (mode=future is honoured, bad step falls back to Today)',log.con.length===0&&s[0]==='future'&&s[1]==='Today'&&s[2]==='en'&&s[3]===false,[s,log.con]);await ctx.close();}
 // old-style URL
 {const {ctx,page}=await open(b,DK,'?region=absheron&year=2003');await sleep(2500);
  ck('old URL year=2003 -> map view',await page.evaluate(()=>[document.getElementById('stage').dataset.kind,document.getElementById('stage').dataset.drawnYear].join())==='map,2003');await ctx.close();}
 // future mocked
 {const mock=async(page)=>{await page.route('**/future.json',r=>{const j=JSON.parse(JSON.stringify(futj));delete j.hidden;j.method='Depths from a coarse model.';j.rmse_m=1.5;delete j.steps[1].year_early;delete j.steps[1].year_late;j.steps=j.steps.filter(s=>s.drop_m<=2.5);r.fulfill({contentType:'application/json',body:JSON.stringify(j)})})};
  const {ctx,page,log}=await open(b,DK,'?region=kura&view=photo&islands=1&shore=0&mode=future&step=2',{pre:mock});await sleep(3000);
  const s=await page.evaluate(()=>({seg:!document.getElementById('mode-seg').hidden,lab:document.getElementById('year').textContent,when:document.getElementById('when').hidden,cav:document.getElementById('caveat').textContent,rmse:document.getElementById('rmse').textContent,max:document.getElementById('slider').max,vt:document.getElementById('slider').getAttribute('aria-valuetext'),url:location.search,foot:document.getElementById('foot').textContent.includes('ETOPO'),col:getComputedStyle(document.querySelector('#n-land .value')).color,sw:getComputedStyle(document.getElementById('n-land-sw')).backgroundColor,kind:document.getElementById('stage').dataset.kind,drawn:document.getElementById('stage').dataset.drawnYear}));
  console.log(JSON.stringify(s));
  ck('future mocked: switch shown, caveat=method, rmse, no ETOPO credit for the model, steps, no year sentence on step w/o years',s.seg&&s.cav==='Depths from a coarse model.'&&/1\.5/.test(s.rmse)&&!s.foot&&s.max==='4'&&log.con.length===0,[s,log.con]);
  ck('future mocked: URL keeps view/islands/shore',/view=photo/.test(s.url)&&/islands=1/.test(s.url)&&/shore=0/.test(s.url)&&/mode=future/.test(s.url),s.url);
  await page.evaluate(()=>{const e=document.getElementById('slider');e.value=2;e.dispatchEvent(new Event('input',{bubbles:true}))});await sleep(1200);
  ck('future: step without years hides sentence',await page.evaluate(()=>document.getElementById('when').hidden));
  await ctx.close();}
 await b.close();
 console.log(fails?fails+' FAILED':'ALL PASS');
 process.exitCode=fails?1:0;
})();
