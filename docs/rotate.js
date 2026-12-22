// Software z-buffer for browsers with and without hardware acceleration.
(() => {
  const canvas = document.getElementById('surface');
  const play = document.getElementById('rotate');
  const ctx = canvas.getContext('2d');
  const decode = (value, type) => new type(Uint8Array.from(atob(value), x => x.charCodeAt(0)).buffer);
  const [v, n, ao, triangles] = toothMesh.map((s, i) =>
    decode(s, [Int16Array, Int8Array, Uint8Array, Uint16Array][i]));
  const w = canvas.width, h = canvas.height, count = ao.length;
  const frame = ctx.createImageData(w, h);
  const depth = new Float32Array(w * h);
  const [x,y,z,red,green,blue] = Array.from({length:6}, () => new Float32Array(count));
  const rad = Math.PI / 180;
  const sp = Math.sin(-10.507 * rad), cp = Math.cos(-10.507 * rad);
  const sr = Math.sin(171.396 * rad), cr = Math.cos(171.396 * rad);
  let angle = 28;
  function paint() {
    // At 0 degrees this is the orientation of the saved 015 fit.
    const a = (angle - 191.555) * rad, ca = Math.cos(a), sa = Math.sin(a);
    const bytes = frame.data;
    depth.fill(Infinity);
    bytes.fill(0);
    for(let i=0, j=0; i<count; i++,j+=3) {
      const u = ca*v[j]+sa*v[j+2], d = ca*v[j+2]-sa*v[j];
      const b = cp*v[j+1]-sp*d;
      z[i] = sp*v[j+1]+cp*d;
      const scale = h / (332 * 128 + z[i] * 0.056);
      x[i] = w/2 + scale*(cr*u-sr*b);
      y[i] = h/2 + scale*(sr*u+cr*b);
      const un = ca*n[j]+sa*n[j+2], dn = ca*n[j+2]-sa*n[j];
      const bn = cp*n[j+1]-sp*dn;
      const nx = (cr*un-sr*bn)/127, ny = (sr*un+cr*bn)/127, nz = -(sp*n[j+1]+cp*dn)/127;
      const key = Math.max(0, -.54*nx-.64*ny+.55*nz);
      const rim = (1-Math.max(0,nz)) ** 3;
      const gloss = 37*Math.max(0,-.31*nx-.37*ny+.876*nz)**22;
      const fill = Math.max(0, nx*.9-ny*.35);
      const light = (.40+(ao[i] || 175)/350)*(.38+.57*key);
      if (ao[i]) {
        red[i] = 224*light+gloss+rim*44+fill*5;
        green[i] = 234*light+gloss+rim*110+fill*39+12;
        blue[i] = 218*light+gloss+rim*140+fill*76+43;
      } else {
        red[i]=217+40*key; green[i]=45+65*key; blue[i]=94+61*key;
      }
    }
    for(let f=0; f<triangles.length; f+=3) {
      const i=triangles[f], j=triangles[f+1], k=triangles[f+2];
      const ax=x[i], ay=y[i], bx=x[j]-ax, by=y[j]-ay, cx=x[k]-ax, cy=y[k]-ay;
      const det=bx*cy-cx*by;
      if(Math.abs(det)<.001) continue;
      const minX=Math.max(0,Math.ceil(Math.min(ax,x[j],x[k])));
      const maxX=Math.min(w-1,Math.floor(Math.max(ax,x[j],x[k])));
      const minY=Math.max(0,Math.ceil(Math.min(ay,y[j],y[k])));
      const maxY=Math.min(h-1,Math.floor(Math.max(ay,y[j],y[k])));
      for(let py=minY;py<=maxY;py++) {
        for(let px=minX;px<=maxX;px++) {
          const s=((px-ax)*cy-(py-ay)*cx)/det;
          if(s<0 || s>1) continue;
          const t=((py-ay)*bx-(px-ax)*by)/det;
          if(t<0 || s+t>1) continue;
          const r=1-s-t, idx=px+py*w, dist=r*z[i]+s*z[j]+t*z[k];
          if(dist>=depth[idx]) continue;
          depth[idx]=dist;
          const off=idx*4;
          bytes[off]=r*red[i]+s*red[j]+t*red[k];
          bytes[off+1]=r*green[i]+s*green[j]+t*green[k];
          bytes[off+2]=r*blue[i]+s*blue[j]+t*blue[k];
          bytes[off+3]=255;
        }
      }
    }
    ctx.putImageData(frame,0,0);
    canvas.setAttribute('aria-valuenow',Math.round(angle));
  }
  let moving=false, visible=true, drag=null, last=0, raf;
  function tick(t) {
    if(!moving || !visible) return;
    if(t-last>48) {
      angle=(angle+Math.min(110,t-last)*.016)%360;
      last=t;
      paint();
    }
    raf=requestAnimationFrame(tick);
  }
  function toggle(value) {
    moving=value;
    play.setAttribute('aria-pressed',String(moving));
    cancelAnimationFrame(raf);
    if(moving&&visible) raf=requestAnimationFrame(tick);
  }
  function turn(value) {
    toggle(false);
    angle=(value%360+360)%360;
    paint();
  }
  play.onclick=()=>toggle(!moving);
  document.getElementById('align').onclick=()=>turn(0);
  canvas.onpointerdown=e=>{
    toggle(false);
    canvas.setPointerCapture(e.pointerId);
    drag={x:e.clientX,a:angle};
  };
  canvas.onpointermove=e=>{if(drag) turn(drag.a+(e.clientX-drag.x)*260/canvas.clientWidth)};
  canvas.onlostpointercapture=()=>{drag=null};
  canvas.onkeydown=e=>{
    const action={Home:0,End:359,ArrowRight:angle+5,ArrowUp:angle+5,ArrowDown:angle-5,ArrowLeft:angle-5};
    if(e.key in action) {e.preventDefault();turn(action[e.key])}
  };
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;toggle(moving)}).observe(canvas);
  paint();
  toggle(!matchMedia('(prefers-reduced-motion: reduce)').matches);
})();
