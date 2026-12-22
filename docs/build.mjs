// Build a standalone copy from the files in docs. Uses only Node.js built-ins.
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

const read = file => readFileSync(new URL(file,import.meta.url));
const source = file => read(file).toString('utf8');
const inline = (file,mime) => 'data:'+mime+';base64,'+read('media/'+file).toString('base64');
const image = file => inline(file,'image/'+file.split('.').at(-1));

export function buildPage(extraStyles=''){
  const files={};
  for(const name of readdirSync(new URL('media/',import.meta.url))){
    if(/^\d{3}-(rx|drr|mask|slice|section)\.(webp|png)$/.test(name))files[name]=image(name);
  }
  const chooser=source('index.html').split('id="cases"')[1].split('</div>')[0];
  const ids=[...chooser.matchAll(/>(\d{3})<\/button>/g)].map(match=>match[1]);
  if(!ids.length || new Set(ids).size!==ids.length)throw Error('Invalid tooth list');
  for(const id of ids){
    if(!source('page.js').includes("'"+id+"':"))throw Error('Missing case metadata for '+id);
    for (const suffix of ['rx.webp','drr.webp','mask.png','slice.webp','section.png']){
      if(!files[id+'-'+suffix])throw Error('Missing '+suffix+' for '+id);
    }
  }
  const css = extraStyles + '\n' + source('page.css');
  const viewer = source('page.js').replace('const viewerFiles = {};',()=> 'const viewerFiles = '+JSON.stringify(files)+';');
  const code=[source('mesh.js'),source('rotate.js'),viewer].join('\n');
  return source('index.html')
    .replace(/media\/([\w-]+\.(?:png|webp))/g,(_,name)=>image(name))
    .replace('<link rel="stylesheet" href="page.css">',()=>'<style>\n'+css+'</style>')
    .replace(/\s*<script defer src="[\w.-]+"><\/script>/g,'')
    .replace('</body>',()=>'<script>\n'+code+'\n</script>\n</body>');
}

if(process.argv[1] && pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
  writeFileSync(process.argv[2]||'From-Micro-CT-to-Radiograph.html',buildPage());
}
