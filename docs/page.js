'use strict';
const byId = id => document.getElementById(id);
const query = new URLSearchParams(location.search);
const lab = new Map([['main','index.html'],['preview','ACTA-AI-Lab.html']]).get(query.get('lab'));
const viewerFiles = {}; // Filled when building a single-file copy.
const cases = {
  '015': [238,300,.9829535,6218,
    'The scan contains annotations on both sides of the crown.',
    'De scan bevat annotaties aan beide zijden van de kroon.'],
  '131': [193,260,.9797353,29884,
    'The full projection combines marked voxels across multiple slices.',
    'De volledige projectie combineert gemarkeerde voxels uit meerdere doorsneden.'],
  '047': [180,236,.9679816,0,
    'There are no labelled lesion voxels in this scan. The projected mask is empty.',
    'De scan bevat geen gemarkeerde laesievoxels. Het geprojecteerde masker is leeg.'],
  '108': [241,300,.9667310,1048,
    'Two fits gave similar images but different lesion positions. This case needs review.',
    'Twee registraties gaven vergelijkbare beelden maar verschillende laesieposities. Dit element vereist controle.']
};
let nl = query.get('lang')==='nl';
let id = '015';
const overlay = byId('overlay'), cut = byId('cut');
function split() {
  byId('compare').style.setProperty('--cut',cut.value+'%');
  cut.setAttribute('aria-valuetext',cut.value+(nl?'% röntgenfoto':'% radiograph'));
}
function update() {
  const [s,total,ncc,px,enText,nlText] = cases[id];
  const format = (n,d) => n.toLocaleString(nl?'nl-NL':'en-GB',{minimumFractionDigits:d,maximumFractionDigits:d});
  byId('tooth').textContent=(nl?'Element ':'Tooth ')+id;
  byId('ncc').textContent='NCC '+format(ncc,3);
  byId('slice-info').textContent=(nl?'Doorsnede ':'Slice ')+s+' / '+total;
  byId('context').textContent=nl?nlText:enText;
  overlay.disabled = !px;
  document.querySelectorAll('.mask').forEach(el=>el.hidden=!px||!overlay.checked);
  for (const btn of byId('cases').children) btn.setAttribute('aria-pressed',String(btn.textContent===id));
  for (const part of ['rx','drr','mask','slice','section']) {
    const file = id+'-'+part+(['section','mask'].includes(part)?'.png':'.webp');
    const el = byId(part);
    const src = viewerFiles[file] || 'media/'+file;
    if(el.getAttribute('src')!==src) el.src=src;
  }
  byId('slice').alt=(nl?'Micro-CT-doorsnede ':'Micro-CT slice ')+s+' · '+id;
  byId('mask').alt=format(px,0)+(nl?' geprojecteerde pixels':' projected pixels');
  split();
}
function choose(next){
  id=next; cut.value=50;
  if(overlay.disabled) overlay.checked=true;
  if(!cases[id][3]) overlay.checked=false;
  update();
}
byId('cases').onclick=e=>{if(e.target.matches('button'))choose(e.target.textContent)};
byId('see108').onclick=()=>{overlay.checked=true;choose('108')};
byId('reset').onclick=()=>{overlay.checked=true;choose(id)};
overlay.onchange=update;
cut.oninput=split;
const nav = byId('menu'), hamburger=byId('hamburger');
function menu(open){
  hamburger.setAttribute('aria-expanded',String(open));
  nav.classList.toggle('open',open);
  if(open) nav.querySelector('a').focus({preventScroll:true});
}
hamburger.onclick=()=>menu(!nav.classList.contains('open'));
document.addEventListener('click',e=>{if(!hamburger.contains(e.target))menu(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&nav.classList.contains('open')){menu(false);hamburger.focus()}});
document.addEventListener('focusin',e=>{if(!nav.contains(e.target)&&e.target!==hamburger)menu(false)});
if(lab) {
  nav.querySelector('[data-home=projects]').setAttribute('aria-current','page');
  for(const a of document.querySelectorAll('[data-home=projects]')){
    const name=a.querySelector('span')||a;
    name.textContent='Projects';name.dataset.nl='Projecten';
  }
  const pub=nav.querySelector('[data-home=publications]');
  pub.textContent='Publications';pub.dataset.nl='Publicaties';
}
const texts = [];
for(const [attr,prop] of [['data-nl','textContent'],['data-label','ariaLabel'],['data-alt','alt']]){
  for(const el of document.querySelectorAll('['+attr+']')) texts.push([el,prop,el[prop],el.getAttribute(attr)]);
}
const languages=document.querySelectorAll('[data-locale]');
function setLanguage(dutch) {
  nl=dutch;
  document.documentElement.lang=nl?'nl':'en-GB';
  for(const [el,key,english,dutch] of texts) el[key]=nl?dutch:english;
  for(const [index,link] of [...bar.children].entries()) jumpMenu.options[index].textContent=link.textContent;
  for(const button of languages) button.setAttribute('aria-pressed',String(button.dataset.locale===(nl?'nl':'en')));
  document.title=document.querySelector('h1').textContent+' | ACTA AI-Lab';
  byId('acta').href='https://acta.nl/'+(nl?'nl':'en');
  if(lab) for(const link of document.querySelectorAll('[data-home]')){
    link.href=lab+(nl?'?lang=nl':'')+'#'+link.dataset.home;
  }
  update();
}
for(const button of languages)button.onclick=()=>{
  setLanguage(button.dataset.locale==='nl');
  const url = new URL(location.href);
  if(nl)url.searchParams.set('lang','nl');else url.searchParams.delete('lang');
  if(location.protocol!=='file:')history.replaceState(null,'',url);
};
const bar=byId('jump');
const jumpMenu=byId('jump-menu');
for (const link of bar.children) jumpMenu.add(new Option(link.textContent,link.hash));
jumpMenu.onchange=()=>{location.hash=jumpMenu.value};
function active(){
  const links=[...bar.children];
  const last=window.innerHeight+scrollY>=document.documentElement.scrollHeight-3;
  const top=document.querySelector('header').offsetHeight+bar.parentElement.offsetHeight+40;
  const next=last?links.at(-1):links.reverse().find(link=>byId(link.hash.slice(1)).getBoundingClientRect().top<=top);
  if(!next||next.hasAttribute('aria-current'))return;
  for(const a of links)a.removeAttribute('aria-current');
  next.setAttribute('aria-current','location');
  jumpMenu.value=next.hash;
  if(bar.scrollWidth>bar.clientWidth)bar.scrollLeft+=next.getBoundingClientRect().left-bar.getBoundingClientRect().left-22;
}
let timer;
for(const btn of document.querySelectorAll('[data-copy]'))btn.onclick=async()=>{
  let copied=false;
  const el=byId(btn.dataset.copy);
  try{await navigator.clipboard.writeText(el.textContent);copied=true}
  catch{
    const selection=getSelection(),range=document.createRange();
    range.selectNodeContents(el);selection.removeAllRanges();selection.addRange(range);
    try{copied=document.execCommand('copy');if(copied)selection.removeAllRanges()}catch{}
  }
  byId('notice').textContent=copied?(nl?'Gekopieerd':'Copied'):(nl?'Kopieer de selectie':'Copy the selected text');
  clearTimeout(timer);timer=setTimeout(()=>byId('notice').textContent='',2500);
};
setLanguage(nl);
window.addEventListener('scroll',active,{passive:true});
window.addEventListener('resize',active);
active();
