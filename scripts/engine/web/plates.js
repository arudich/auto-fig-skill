// Compose small cached Matplotlib panels into one portable, self-contained SVG.
const NS='http://www.w3.org/2000/svg';
const XLINK='http://www.w3.org/1999/xlink';
const ink='#172e3d', muted='#4f6472';
function node(tag,attrs={},content){
  const el=document.createElementNS(NS,tag);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
  if(content!==undefined)el.textContent=content;
  return el;
}
const measure=document.createElement('canvas').getContext('2d');
function lines(value,width,size,weight){
  measure.font=weight+' '+size+'px Arial';
  const result=[''];
  for(const word of value.split(/\s+/)){
    const i=result.length-1,candidate=result[i]+' '+word;
    if(result[i]&&measure.measureText(candidate).width>width)result.push(word);
    else result[i]=candidate.trim();
  }return result;
}
function label(group,text,x,y,width,size,weight,color){
  const rows=lines(text,width,size,weight);
  for(const line of rows){
    group.append(node('text',{x,y,'font-size':size,'font-weight':weight,fill:color},line));
    y+=size*1.26;
  }return y;
}
function headlineLabel(group,text){
  const width=924, fullSize=34;
  // A modest reduction keeps a near-fit on one line, above the 27px subtitle.
  for(let size=fullSize;size>=30;size--){
    measure.font='700 '+size+'px Arial';
    if(measure.measureText(text).width<=width)
      return label(group,text,38,53,width,size,700,ink);
  }
  // Find the narrowest column that preserves the original line count.
  // This distributes the words across the lines without shrinking long titles.
  const count=lines(text,width,fullSize,700).length;
  let low=1,high=width;
  while(low<high){
    const mid=Math.floor((low+high)/2);
    if(lines(text,mid,fullSize,700).length>count)low=mid+1;
    else high=mid;
  }
  return label(group,text,38,53,high,fullSize,700,ink);
}
function taskHeading(root,value,y){
  const size=29, inset=16;
  const rows=lines(value,924-inset*2,size,700);
  const width=Math.min(924,Math.ceil(Math.max(...rows.map(row=>measure.measureText(row).width)))+inset*2);
  const height=rows.length*36+12;
  root.append(node('rect',{x:38,y,width,height,rx:4,fill:'#fff0df'}));
  root.append(node('rect',{x:38,y,width:4,height,fill:'#a1511c'}));
  rows.forEach((row,i)=>root.append(node('text',{x:38+inset,y:y+33+i*36,'font-size':size,'font-weight':700,fill:'#74350f'},row)));
  return y+height+13;
}
const inks={
  red:['#f9d9d8','#a12e36'],
  orange:['#ffe2c4','#99511b'],blue:['#d9e8fa','#355f97'],
  teal:['#c4e8dd','#146c5a'],purple:['#e9dff5','#72548e'],neutral:['#f0f4f3','#5e7476']
};
function appearanceLabel(text,palette){
  if(!palette)return text;
  return text.replace(/\b(orange|brown|teal|blue|purple|red|neutral)(?=\s+(?:path|cells?|points?|lines?|curves?|arrows?|boxes|box|highlights?|bands?|regions?|markers?|fill|outline)\b)/gi,word=>{
    const source=word.toLowerCase()==='brown'?'orange':word.toLowerCase();
    const target=palette[source]?.tone;
    if(!target||target===source)return word;
    return word[0]===word[0].toUpperCase()?target[0].toUpperCase()+target.slice(1):target;
  });
}
function applyAppearance(root,palette,prefix){
  if(!palette)return;
  const paints=new Map();
  const defs=node('defs');
  for(const [source,style] of Object.entries(palette)){
    if(!Object.hasOwn(inks,source)||!Object.hasOwn(inks,style.tone))continue;
    const [fill,edge]=inks[style.tone];
    let surface=fill;
    if(['stripes','dots'].includes(style.pattern)){
      const id=prefix+'-'+source;
      const pattern=node('pattern',{id,width:8,height:8,patternUnits:'userSpaceOnUse'});
      pattern.append(node('rect',{width:8,height:8,fill}));
      pattern.append(style.pattern==='dots'?node('circle',{cx:4,cy:4,r:1,fill:edge,opacity:.55}):
        node('path',{d:'M-2 2L2 -2 M0 8L8 0 M6 10L10 6',stroke:edge,opacity:.4,'stroke-width':1}));
      defs.append(pattern);surface='url(#'+id+')';
    }
    for(const c of [inks[source][0],...(source==='orange'?['#fff0df']:[])])paints.set(c,{fill,surface});
    for(const c of [inks[source][1],...(source==='orange'?['#a1511c','#74350f','#b0520e','#876023']:[])])paints.set(c,{fill:edge,surface:edge});
  }
  for(const el of root.querySelectorAll('[style],[fill],[stroke]')){
    for(const prop of ['fill','stroke']){
      const inline=el.style.getPropertyValue(prop);
      // CSSOM can serialize hex as rgb(); preserve the authored paint for lookup.
      const declared=(el.getAttribute('style')||'').match(new RegExp('(?:^|;)\\s*'+prop+':\\s*(#[a-f0-9]{6})\\b','i'));
      const key=(declared?.[1]||el.getAttribute(prop)||'').toLowerCase();
      const paint=paints.get(key);
      if(paint){
        const v=prop==='fill'&&el.localName!=='text'?paint.surface:paint.fill;
        if(inline&&declared)el.setAttribute('style',el.getAttribute('style').replace(declared[0],declared[0].replace(declared[1],v)));
        else el.setAttribute(prop,v);
      }
    }
  }
  for(const el of root.querySelectorAll('text,tspan')){
    for(const child of el.childNodes)if(child.nodeType===3)child.nodeValue=appearanceLabel(child.nodeValue,palette);
  }
  if(defs.childNodes.length)root.prepend(defs);
}

const artCache=new Map();
function cache(spec,svg){
  if(!svg)return;
  const key=JSON.stringify(spec);
  if(artCache.size>=96)artCache.delete(artCache.keys().next().value);
  const measured=spec.kind==='composition'||(spec.kind==='vector'&&spec.views);
  let aspect;
  if(spec.appearance||measured){
    const doc=new DOMParser().parseFromString(svg,'image/svg+xml');
    if(measured){
      const {width,height}=doc.documentElement.viewBox.baseVal;
      if(width>0&&height>0)aspect=height/width;
    }
    if(spec.appearance){
      applyAppearance(doc.documentElement,spec.appearance,'ink');
      svg=new XMLSerializer().serializeToString(doc);
    }
  }
  artCache.set(key,{url:'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg),aspect});
}
export class Plate {
  constructor(svg){this.svg=svg;this.revision=0;}
  async restore(scene,name){
    const revision=++this.revision;
    const specs=[...scene.values()].filter(s=>s.op==='panel');
    const missing=specs.filter(p=>!artCache.has(JSON.stringify(p)));
    if(missing.length){
      const res=await fetch('/api/render',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({panels:missing})});
      const data=await res.json();if(!res.ok)throw Error(data.error||'Figure rendering failed.');
      missing.forEach((p,i)=>cache(p,data.images[i]));
    }
    if(revision===this.revision)this.compose(specs,name);
  }
  async update(scene,name,spec,svg){
    cache(spec,svg);
    // Decode the new art before the swap so the paint estimate includes image readiness.
    if(svg){
      const img=new Image();img.src=artCache.get(JSON.stringify(spec)).url;await img.decode();
    }
    await this.restore(scene,name);
  }
  compose(specs,name){
    const svg=this.svg,root=node('g',{'font-family':'Arial, sans-serif'});
    const headline=specs.find(p=>p.headline)?.headline||(specs.length===1?specs[0].title:name);
    svg.setAttribute('role','img');
    svg.setAttribute('aria-label',headline);
    svg.replaceChildren(root);
    const afterHeadline=headlineLabel(root,headline);
    // The headline returns the baseline of a next line. Start the figure one short gap under the
    // headline itself, so the title and its evidence read as one unit.
    let y=afterHeadline-16;
    const first=specs[0];
    const hasSubtitle=first?.titleRole==='subtitle' ||
      (specs.length===1 && first?.kind==='butterfly' && !first.titleRole);
    const subtitle=hasSubtitle && first.title!==headline ? first : null;
    if(subtitle){
      // label returns the next baseline. Anchor the subtitle to the last title line.
      y=label(root,subtitle.title,38,afterHeadline-10,924,27,600,ink)-3;
    }
    const task=specs[0]?.titleRole==='task'&&specs[0].title!==headline?specs[0]:null;
    if(task){
      const header=node('g');root.append(header);
      y=taskHeading(header,task.title,y-8);
      applyAppearance(header,task.appearance,'task-ink');
    }
    for(let i=0;i<specs.length;){
      const denseGeometry=p=>p?.kind==='geometry'&&p.marks.length>=20;
      const compact=p=>p&&!['projection','window-product','parent-walk','successor','diffusion','curvature','butterfly','threshold','partition','linearization','cohort','links','sampled','schedule','accumulation','linear-map'].includes(p.kind)&&p.kind!=='vector'&&!denseGeometry(p)&&p.kind!=='elimination'&&p.kind!=='codebook'&&p.kind!=='strips'&&p.kind!=='array'&&p.kind!=='trace'&&p.kind!=='spatial'&&p.span!=='full';
      const pair=compact(specs[i])&&compact(specs[i+1]);
      const row=specs.slice(i,i+(pair?2:1));i+=row.length;
      const width=pair?446:924;
      let bottom=y;
      row.forEach((p,j)=>{
        const x=38+j*478;
        const start=!p.title||p===subtitle||p===task||p.title===headline?y:label(root,p.title,x,y+17,width,21,600,ink);
        const art=artCache.get(JSON.stringify(p));
        const h=art?.aspect?width*art.aspect:p.kind==='projection'?width*.45:p.kind==='parent-walk'?width*.46:['diffusion','window-product'].includes(p.kind)?width*.74:p.kind==='successor'?width*6.1/12:p.kind==='curvature'?width*5/11:p.kind==='butterfly'?width*13.55/12:p.kind==='threshold'?width*4.2/9:p.kind==='partition'?width*(1.6+.55*p.bins.length)/9:p.kind==='linearization'?width*.47:p.kind==='cohort'?width*(3.4+1.15*Math.ceil(p.groups.length/2))/10:p.kind==='links'?width*(1.65*p.states.length+.15)/9:p.kind==='sampled'?width*4.5/8:['vector','state-rows','frames','composition'].includes(p.kind)?width*(p.height??600)/1000:denseGeometry(p)?width*.6:p.kind==='elimination'?Math.max(324,84*(p.probes.length+Number(!!p.linear))):p.kind==='codebook'?580+(p.ring?350:0)+87*((p.setup?.length||0)+(p.proof?.length||0)):p.kind==='strips'?84*p.strips.length+18:p.kind==='spatial'?462:p.kind==='trace'?Math.max(300,98*p.steps.length):p.kind==='array'?101+33*(p.brackets?.length||0):pair?247:345;
        if(art){
          const img=node('image',{x,y:start+4,width,height:h,preserveAspectRatio:'xMidYMid meet'});
          img.setAttributeNS(XLINK,'xlink:href',art.url);root.append(img);
        }
        const end=p.key?label(root,appearanceLabel(p.key,p.appearance),x,start+h+28,width,17,400,muted):start+h+17;
        bottom=Math.max(bottom,end);
      });
      y=bottom+22;
    }
    this.height=Math.max(563,Math.ceil(y));svg.setAttribute('viewBox','0 0 1000 '+this.height);
    svg.setAttribute('width','1000');svg.setAttribute('height',this.height);
    root.prepend(node('rect',{width:1000,height:this.height,fill:'white'}));
  }
  exportSvg(){
    const sheet=this.svg.cloneNode(true);
    for(const attr of ['id','style','hidden'])sheet.removeAttribute(attr);
    // Embed actual vector elements. Some slide editors discard nested SVG data images.
    for(const [index,image] of [...sheet.querySelectorAll('image')].entries()){
      const url=image.getAttributeNS(XLINK,'href');
      const source=decodeURIComponent(url.slice(url.indexOf(',')+1));
      const panel=new DOMParser().parseFromString(source,'image/svg+xml').documentElement;
      if(panel.localName!=='svg')throw Error('Could not read figure artwork.');
      const ids=new Map([...panel.querySelectorAll('[id]')].map(el=>[el.id,'panel'+index+'-'+el.id]));
      for(const el of [panel,...panel.querySelectorAll('*')]){
        if(el.id)el.id=ids.get(el.id)||el.id;
        for(const attr of [...el.attributes]){
          const value=attr.value.replace(/url\(#([^)]*)\)/g,(match,id)=>ids.has(id)?'url(#'+ids.get(id)+')':match);
          if(attr.localName==='href'&&ids.has(value.slice(1)))attr.value='#'+ids.get(value.slice(1));
          else if(attr.value!==value)attr.value=value;
        }
      }
      // Matplotlib emits a global stroke style. Scope it to the panel.
      panel.querySelectorAll('style').forEach(el=>el.remove());
      panel.setAttribute('stroke-linejoin','round');panel.setAttribute('stroke-linecap','butt');
      for(const attr of ['x','y','width','height','preserveAspectRatio'])panel.setAttribute(attr,image.getAttribute(attr));
      image.replaceWith(document.importNode(panel,true));
    }
    return new Blob([new XMLSerializer().serializeToString(sheet)],{type:'image/svg+xml;charset=utf-8'});
  }
  async png(width=2400,maxHeight=Infinity){
    const url=URL.createObjectURL(this.exportSvg());
    try{
      const img=new Image();img.src=url;await img.decode();
      const canvas=document.createElement('canvas');
      canvas.width=Math.max(1,Math.min(width,Math.floor(maxHeight*1000/this.height)));
      canvas.height=Math.max(1,Math.round(canvas.width*this.height/1000));
      canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
      if(!blob)throw Error('PNG export failed.');
      return blob;
    }finally{URL.revokeObjectURL(url);}
  }
  async download(name,format='svg'){
    const blob=format==='png'?await this.png():this.exportSvg();
    const url=URL.createObjectURL(blob),a=document.createElement('a');
    a.href=url;a.download=(name.replace(/[^\w-]+/g,'-')||'figure')+'.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
}
