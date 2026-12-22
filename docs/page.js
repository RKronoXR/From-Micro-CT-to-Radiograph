'use strict';
const byId = id => document.getElementById(id);
const query = new URLSearchParams(location.search);
const lab = new Map([['main','index.html'],['preview','ACTA-AI-Lab.html']]).get(query.get('lab'));
const viewerFiles = {}; // Filled when building a single-file copy.
const cases = {
  '015': [238,300,.9829535,6218,
    'The scan contains annotations on both sides of the crown.',
    'De scan bevat annotaties aan beide zijden van de kroon.'],
  '019': [193,256,.9601898,19416,
    'The 2D mask combines annotations from 53 slices. Most of it lies on the left of the image.',
    'Het 2D-masker combineert annotaties uit 53 doorsneden. Het grootste deel ligt links in beeld.'],
  '032': [220,287,.9681659,16589,
    'This slice contains the largest annotated area of the 59 labelled slices.',
    'Van de 59 gemarkeerde doorsneden heeft deze het grootste geannoteerde oppervlak.'],
  '047': [180,236,.9679816,0,
    'There are no labelled lesion voxels in this scan. The projected mask is empty.',
    'De scan bevat geen gemarkeerde laesievoxels. Het geprojecteerde masker is leeg.'],
  '060': [201,269,.9814036,9205,
    'This slice has markings only on the left. The projection combines 45 slices and shows both sides.',
    'Op deze doorsnede staan alleen links markeringen. De projectie van 45 doorsneden toont beide zijden.'],
  '086': [182,239,.9868675,6547,
    'Both sides of the crown are marked in this slice. Compare their outlines with the 2D mask.',
    'Beide zijden van de kroon zijn op deze doorsnede gemarkeerd. Vergelijk de contouren met het 2D-masker.'],
  '108': [241,300,.9667310,1048,
    'Two fits gave similar images but different lesion positions. This case needs review.',
    'Twee registraties gaven vergelijkbare beelden maar verschillende laesieposities. Dit element vereist controle.'],
  '131': [193,260,.9797353,29884,
    'The full projection combines marked voxels across multiple slices.',
    'De volledige projectie combineert gemarkeerde voxels uit meerdere doorsneden.'],
  '162': [160,209,.9553707,8666,
    'The annotations span 32 slices. In the projection, most of the mask lies on the right.',
    'De annotaties beslaan 32 doorsneden. In de projectie ligt het grootste deel van het masker rechts.'],
  '179': [229,315,.9732072,6976,
    'The smaller mark on the left of the projection comes from other slices of the scan.',
    'De kleinere markering links in de projectie komt uit andere doorsneden van de scan.']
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
