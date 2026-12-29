// A deterministic ink landscape. All geometry and grain are drawn locally.
function paint(canvas) {
  const ctx=canvas.getContext('2d');
  ctx.scale(2,2);
  let seed=414;
  const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
  const sky=ctx.createLinearGradient(0,0,0,180);
  sky.addColorStop(0,dark?'#0c193c':'#bad7ff');
  sky.addColorStop(.64,dark?'#5365a1':'#fff1d9');
  sky.addColorStop(1,dark?'#b57e83':'#ffce98');
  ctx.fillStyle=sky;ctx.fillRect(0,0,1125,220);
  const glow=ctx.createRadialGradient(823,102,24,823,102,169);
  glow.addColorStop(0,'#ffecb9aa');glow.addColorStop(1,'#ffdd9e00');
  ctx.fillStyle=glow;ctx.fillRect(640,0,365,220);
  const sun=ctx.createLinearGradient(0,54,0,130);
  sun.addColorStop(0,dark?'#fff5d5':'#ffad58');sun.addColorStop(1,dark?'#f0ebff':'#ff793d');
  ctx.beginPath();ctx.arc(823,96,43,0,2*Math.PI);ctx.fillStyle=sun;ctx.fill();
  for(let i=0;i<115;i++){
    ctx.fillStyle='rgba(255,251,235,'+random()*.43+')';
    const x=430+random()*700,y=18+random()*110;
    if(x>665 && x<875 && y<90)continue;
    ctx.fillRect(x,y,random()*112,random()*1.7);
  }
  function ridge(points,amp,base,mist,trees=0) {
    const heights=[];
    function split(x,y,x2,y2){
      if(x2-x<=1){heights[x]=y;return;}
      const mid=(x+x2)>>1, my=(y+y2)/2+(random()-.5)*Math.pow(x2-x,.68)*amp;
      split(x,y,mid,my);split(mid,my,x2,y2);
    }
    for(let i=1;i<points.length;i++)split(...points[i-1],...points[i]);
    const ink=ctx.createLinearGradient(0,Math.min(...heights.filter(Number.isFinite)),0,220);
    ink.addColorStop(0,base);ink.addColorStop(1,mist);
    ctx.fillStyle=ink;
    ctx.beginPath();ctx.moveTo(420,220);
    heights.forEach((y,x)=>ctx.lineTo(x,y));
    ctx.lineTo(1126,220);ctx.fill();
    if(trees)heights.forEach((y,x)=>{
      if(random()>.42)return;
      const h=trees*(.14+random()**3)*(.5+Math.abs(x-795)/260);
      ctx.fillStyle=base;
      for(let j=0;j<h;j+=.55){
        const w=j*(.03+.16*random());
        ctx.fillRect(x-w,y-h+j,w*2+.6,1.3);
      }
    });
  }
  const paints=dark?['#747db1','#555f97','#37467e','#24386b','#15284c','#071731']:
    ['#c5c6e4','#95b2e8','#6b94de','#436fc9','#214ead','#123277'];
  const [a,b,c,d,e,f]=paints;
  ridge([[420,165],[588,92],[613,109],[665,79],[710,118],[754,104],[826,133],[885,110],[932,63],[982,101],[1056,69],[1126,100]],1.5,a,'#f8eaea');
  ridge([[420,142],[561,110],[619,131],[678,112],[774,155],[886,123],[921,108],[977,74],[1006,90],[1076,50],[1126,67]],1.35,b,a);
  ridge([[420,172],[532,113],[597,133],[626,122],[690,144],[780,172],[874,150],[934,115],[978,129],[1087,89],[1126,67]],.94,c,b,2);
  ridge([[420,149],[548,156],[613,140],[740,181],[814,184],[936,149],[1006,132],[1126,88]],.65,d,c,4);
  ridge([[420,196],[532,161],[604,184],[717,194],[810,210],[920,179],[999,159],[1126,119]],.48,e,d,8);
  ridge([[420,213],[532,192],[630,203],[721,223],[835,228],[965,204],[1054,177],[1126,157]],.6,f,f,15);
  ctx.strokeStyle=dark?'#eef4ff':'#254779';ctx.lineWidth=1.25;
  for(const [x,y,w] of [[680,55,7],[700,43,5],[717,56,4],[649,69,4],[1010,35,5]]){
    ctx.beginPath();ctx.moveTo(x-w,y-2);ctx.quadraticCurveTo(x-3,y-2,x,y+2);
    ctx.quadraticCurveTo(x+2,y-2,x+w,y-4);ctx.stroke();
  }
  const fade=ctx.createLinearGradient(426,0,720,0);
  const color=dark?'#192944':'#f0f5ff';
  fade.addColorStop(0,color);fade.addColorStop(.29,color+'bb');fade.addColorStop(1,color+'00');
  ctx.fillStyle=fade;ctx.fillRect(0,0,1125,220);
  const pixels=ctx.getImageData(0,0,2250,440);
  for(let i=0;i<pixels.data.length;i+=4){
    const delta=(random()-.5)*17*Math.min(1,(i/4%2250)/1400);
    for(let c=0;c<3;c++)pixels.data[i+c]+=delta;
  }
  ctx.putImageData(pixels,0,0);
}
