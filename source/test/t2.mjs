import {JSDOM} from 'jsdom'; import fs from 'fs'; import * as d3 from 'd3';
const html=fs.readFileSync('../page2/index.html','utf8'); const js=html.match(/<script>([\s\S]*)<\/script>/)[1];
const dom=new JSDOM('<div id="dash-root">'+html.replace(/<script>[\s\S]*<\/script>/,'')+'</div>',{pretendToBeVisual:true});
const {window}=dom; const document=window.document;
const L=(n)=>JSON.parse(fs.readFileSync('../data/'+n+'.json')).rows; const DS={}; for(const n of ['boxes','checklist','boxes_test','record','groups','groups_test','trend','gw','template','signals','habits','follow','mygw']) DS[n]=L(n);
let st='loading'; const draws={}; const used=new Set();
const dash={colors:['var(--a)','var(--b)','var(--c)','var(--d)','var(--e)'],data:(id)=>{used.add(id);if(!DS[id])throw new Error('unknown dataset '+id);return {status:st,data:st==='ok'?DS[id].map(r=>({...r})):[]};},draw:(n,fn)=>{if(fn)draws[n]=fn;else run(n);}};
const run=(n)=>{if(!draws[n])throw new Error('no drawing '+n);document.querySelectorAll(`[data-draw="${n}"]`).forEach(el=>draws[n](el));};
const all=()=>Object.keys(draws).forEach(run);
new Function('dash','d3','document','window',js)(dash,d3,document,window);
const missing=[...new Set([...document.querySelectorAll('[data-draw]')].map(e=>e.getAttribute('data-draw')))].filter(n=>!draws[n]); console.log('drawings without code:',missing,'| code without element:',Object.keys(draws).filter(n=>!document.querySelector(`[data-draw="${n}"]`)));
all(); console.log('loading skeletons',document.querySelectorAll('.dash-skeleton').length); st='ok'; all(); console.log('ok skeletons',document.querySelectorAll('.dash-skeleton').length,'| datasets used',[...used].sort().join(','));
const t=(s)=>{const e=document.querySelector(s);return e?e.textContent.replace(/\s+/g,' ').trim():'(none)';};
console.log(t('#summary')); console.log('rows',document.querySelectorAll('#gp tbody tr').length,'|',t('#gp tbody tr'),'| path class',document.querySelector('#gp tbody td:nth-child(5)').className);
console.log('trend paths',document.querySelectorAll('#trend path').length,'labels',[...document.querySelectorAll('#trend g:last-of-type text')].map(e=>e.textContent).join(',').slice(0,160));
console.log('player:',t('#player-games h2'),'bars',document.querySelectorAll('#games rect').length);
const sel=document.querySelector('#f-grp');
for(const v of ['Trending','Buy','Hold','Sell']){sel.value=v;sel.dispatchEvent(new window.Event('change',{bubbles:true}));console.log(v,document.querySelectorAll('#gp tbody tr').length,'paths',document.querySelectorAll('#trend path').length,'|',t('#gp tbody tr').slice(0,110),'|',t('#player-games h2'));}
document.querySelectorAll('#gp tbody tr')[2].dispatchEvent(new window.MouseEvent('click',{bubbles:true})); console.log('picked:',t('#player-games h2'),'sel rows',document.querySelectorAll('#gp tr.is-sel').length);
console.log(t('#best-managers .fpl-lede')); console.log(t('#my-scores .fpl-lede'),'| rects',document.querySelectorAll('#mygw rect').length);
console.log('tables',['gt','tp','sg','hb'].map(i=>i+':'+document.querySelectorAll('#'+i+' tbody tr').length).join(' '));
st='error'; all(); console.log('error:',t('#trend'),'|',t('#gp tbody'));
st='ok'; all();
console.log('SUMMARY:',t('#summary')); console.log('FOLLOW:',t('#best-managers .fpl-lede')); console.log('MY:',t('#my-scores .fpl-lede'),'| lines',document.querySelectorAll('#mygw line').length);
sel.value='Buy';sel.dispatchEvent(new window.Event('change',{bubbles:true})); console.log('BUY row:',[...document.querySelectorAll('#gp tbody tr')[6].children].map(c=>c.textContent).join(' | '));
console.log('GT:',[...document.querySelectorAll('#gt tbody tr')].map(r=>[...r.children].map(c=>c.textContent).join(' ')).join(' || ')); console.log('RC:',[...document.querySelectorAll('#rc tbody tr')].map(r=>[...r.children].map(c=>c.textContent).join(' ')).join(' || '));
console.log('BOXES rects',document.querySelectorAll('#boxes rect').length,'texts',[...document.querySelectorAll('#boxes text')].slice(0,12).map(e=>e.textContent).join(','));
console.log('CK:',t('#checklist'),[...document.querySelectorAll('#ck tbody tr')].map(r=>[...r.children].map(c=>c.textContent).join(' / ')).join(' || '));
console.log('BT:',[...document.querySelectorAll('#bt tbody tr')].map(r=>[...r.children].map(c=>c.textContent).join(' ')).join(' || ')); console.log('BR:',[...document.querySelectorAll('#br tbody tr')].map(r=>[...r.children].map(c=>c.textContent).join(' ')).join(' || '));
const ms=document.querySelector('#f-model'); ms.value='managers'; ms.dispatchEvent(new window.Event('change',{bubbles:true}));
console.log('BOXES MODEL:',t('#summary').slice(0,160)); for(const v of ['Trending','Buy','Hold','Warning','Sell','yours']){sel.value=v;sel.dispatchEvent(new window.Event('change',{bubbles:true}));console.log(' ',v,document.querySelectorAll('#gp tbody tr').length,'|',[...document.querySelector('#gp tbody tr').children].map(c=>c.textContent).join(' | ').slice(0,200));}
console.log('GT2:',[...document.querySelectorAll('#gt tbody tr')].map(r=>[...r.children].map(c=>c.textContent).join(' ')).join(' || ')); console.log('RC2 rows',document.querySelectorAll('#rc tbody tr').length);
const ps=document.querySelector('#f-pos'); sel.value='Trending';sel.dispatchEvent(new window.Event('change',{bubbles:true})); for(const v of ['DEF','FWD','all']){ps.value=v;ps.dispatchEvent(new window.Event('change',{bubbles:true}));console.log('POS',v,document.querySelectorAll('#gp tbody tr').length,[...new Set([...document.querySelectorAll('#gp tbody tr td:nth-child(3)')].map(e=>e.textContent))].join(','),'boxes rows',document.querySelectorAll('#boxes g:nth-of-type(2) text').length);}
const bv=document.querySelector('#f-bview'); bv.value='lines'; bv.dispatchEvent(new window.Event('change',{bubbles:true})); console.log('LINES paths',document.querySelectorAll('#boxes path').length,'circles',document.querySelectorAll('#boxes circle').length,'label',[...document.querySelectorAll('#boxes g:last-of-type text')].map(e=>e.textContent).join(','));
document.querySelectorAll('#gp tbody tr')[3].dispatchEvent(new window.MouseEvent('click',{bubbles:true})); console.log('after pick paths',document.querySelectorAll('#boxes path').length,'label',[...document.querySelectorAll('#boxes g:last-of-type text')].map(e=>e.textContent).join(','));
bv.value='grid'; bv.dispatchEvent(new window.Event('change',{bubbles:true})); console.log('GRID rects',document.querySelectorAll('#boxes rect').length);
console.log('ORDER',[...document.querySelectorAll('#boxes g:nth-of-type(2) text')].slice(0,10).map(e=>e.textContent).join(', '));
