// Helpers for QuickJS drawing programs. Coordinates in frame methods use data units.
const fig = (() => {
  const ink = '#263445';
  let palette = {};
  // A role name, a palette entry or a literal color gives the same stroke and tint.
  function tone(color) {
    if (color && typeof color === 'object' && typeof color.ink === 'string') return color;
    if (typeof color === 'string' && palette[color]) return palette[color];
    return {ink: typeof color === 'string' ? color : ink, fill: '#ffffff'};
  }
  function text(x, y, content, size = 18, color = ink, anchor = 'middle', weight = 600) {
    draw('text', {x, y, fill: tone(color).ink, 'font-size': size, 'font-weight': weight === 'bold' ? 700 : weight,
      'text-anchor': anchor, 'dominant-baseline': 'middle'}, content);
  }
  // A labeled shape returns its outline, so a link can stop at the edge.
  function box([x, y, width, height], label = '', color = ink, {size = 18, weight = 600, rx = 8} = {}) {
    if (![x, y, width, height].every(Number.isFinite) || width <= 0 || height <= 0)
      throw Error('A box needs [left, top, width, height].');
    const c = tone(color);
    draw('rect', {x, y, width, height, rx, fill: c.fill, stroke: c.ink, 'stroke-width': 2});
    label = String(label ?? '');
    if (label.trim()) {
      const oneLine = !label.includes('\n') && label.length * size * .62 <= width - 8 && size + 6 <= height;
      if (oneLine) text(x + width / 2, y + height / 2, label, size, ink, 'middle', weight);
      else textBox([x + 5, y + 2, width - 10, height - 4], label, {size, weight, align: 'center'});
    }
    return {x, y, width, height, cx: x + width / 2, cy: y + height / 2};
  }
  function node([cx, cy], label = '', color = ink, r = 20) {
    if (![cx, cy, r].every(Number.isFinite) || r <= 0) throw Error('A node needs [x, y] and a radius.');
    const c = tone(color);
    draw('circle', {cx, cy, r, fill: c.fill, stroke: c.ink, 'stroke-width': 2});
    label = String(label ?? '');
    if (label.trim()) text(cx, cy, label, Math.max(14, Math.min(20, Math.round(r * .95))), ink);
    return {cx, cy, r};
  }
  function edgePoint(shape, toward, gap = 4) {
    if (Array.isArray(shape)) return shape;
    const from = [shape.cx, shape.cy], dx = toward[0] - from[0], dy = toward[1] - from[1];
    const length = Math.hypot(dx, dy);
    if (!length) return from;
    const reach = 'r' in shape ? shape.r
      : Math.min(dx ? shape.width / 2 / Math.abs(dx / length) : Infinity,
                 dy ? shape.height / 2 / Math.abs(dy / length) : Infinity);
    const step = Math.min(reach + gap, length / 2);
    return [from[0] + dx * step / length, from[1] + dy * step / length];
  }
  // An arrow between two shapes or points, trimmed at each outline, with an optional label beside it.
  function link(a, b, color = ink, label = '') {
    const center = s => Array.isArray(s) ? s : [s?.cx, s?.cy];
    const ca = center(a), cb = center(b);
    if (![...ca, ...cb].every(Number.isFinite)) throw Error('Link two boxes, nodes or [x, y] points.');
    const start = edgePoint(a, cb), end = edgePoint(b, ca), c = tone(color).ink;
    arrow(start, end, c);
    label = String(label ?? '');
    if (label.trim()) {
      const dx = end[0] - start[0], dy = end[1] - start[1], length = Math.hypot(dx, dy) || 1;
      // Put the label on the upper side of the line, or to the right of a vertical one.
      let nx = dy / length, ny = -dx / length;
      if (ny > 0 || (Math.abs(ny) < .2 && nx < 0)) { nx = -nx; ny = -ny; }
      const anchor = Math.abs(nx) < .35 ? 'middle' : nx > 0 ? 'start' : 'end';
      text((start[0] + end[0]) / 2 + nx * 13, (start[1] + end[1]) / 2 + ny * 13, label, 15, c, anchor);
    }
  }
  function textBox([x, y, width, height], content, {
    size = 19, minSize, weight = 600, color = ink, align = 'left'
  } = {}) {
    // The same weight words and fractional sizes that fig.text takes.
    weight = weight === 'bold' ? 700 : weight === 'normal' ? 600 : weight;
    size = Math.max(Math.round(size), 14);
    minSize ??= Math.min(size, 15);
    draw('textBox', {x, y, width, height, size, minSize, weight, color, align}, content);
  }
  function line(a, b, color = ink, width = 2) {
    color = tone(color).ink;
    draw('line', {x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: color, 'stroke-width': width});
  }
  function guide(a, b, color = '#788996') {
    color = tone(color).ink;
    draw('line', {x1:a[0], y1:a[1], x2:b[0], y2:b[1], stroke:color,
      'stroke-width':1.5, 'stroke-dasharray':'5 4'});
  }
  function arrow(a, b, color = ink) {
    const dx=b[0]-a[0], dy=b[1]-a[1], length=Math.hypot(dx,dy);
    if (!length) return;
    color = tone(color).ink;
    const size=Math.min(10,length*.36), u=dx/length, v=dy/length;
    line(a,b,color,3);
    const base=[b[0]-size*u,b[1]-size*v];
    const points=[b,[base[0]-size*.48*v,base[1]+size*.48*u],
                     [base[0]+size*.48*v,base[1]-size*.48*u]];
    draw('polygon',{points:points.map(p=>p.join(',')).join(' '),fill:color});
  }
  function circle(x,y,r,color=ink){
    draw('circle',{cx:x,cy:y,r,fill:tone(color).ink});
  }
  function symbol([x,y],shape,color=ink,r=6) {
    if (shape==='dot') circle(x,y,r,color);
    else if (shape==='ring') draw('circle',{cx:x,cy:y,r,fill:'#fff',stroke:color,'stroke-width':1.7});
    else if (shape==='diamond') path([[x-r,y],[x,y-r],[x+r,y],[x,y+r]],'#fff',color,1.4);
    else if (shape==='line') line([x-r,y],[x+r,y],color,2.2);
    else if (shape==='tick') line([x,y-r],[x,y+r],color,2.2);
    else if (shape==='arrow') arrow([x-r,y],[x+r,y],color);
    else throw Error('Use a dot, ring, diamond, line, tick or arrow symbol.');
  }
  function legend([x,y,width,height],items,{columns=items?.length,size=16}={}) {
    if (![x,y,width,height].every(Number.isFinite) || !Array.isArray(items) || !items.length ||
        !Number.isInteger(columns) || columns<1 || columns>items.length ||
        width/columns<68 || height/Math.ceil(items.length/columns)<18 ||
        !items.every(item=>Array.isArray(item) && typeof item[1]==='string' && item[1].trim()))
      throw Error('Give the key a separate rectangle with room for each symbol and label.');
    const cell=width/columns, row=height/Math.ceil(items.length/columns);
    items.forEach(([shape,label,color],i)=>{
      const left=x+(i%columns)*cell, top=y+Math.floor(i/columns)*row;
      symbol([left+16,top+row/2],shape,color,shape==='arrow'||shape==='line'?9:5.5);
      // A tight row keeps its place and uses the smallest readable size.
      textBox([left+31,top,cell-37,row],label,{size:row<24?14:size,minSize:14});
    });
  }
  function motion(a,b,{color=ink,radius=6}={}) {
    const dx=b[0]-a[0],dy=b[1]-a[1],length=Math.hypot(dx,dy);
    if(length<2)return;
    const tip=length>radius+8 ? [b[0]-dx*radius/length,b[1]-dy*radius/length] : b;
    line(a,tip,'#fff',5);
    if(length>radius+8)arrow(a,tip,color);
    else line(a,tip,color,2);
    if(length>radius+3)symbol(a,'ring',color,3);
  }
  function rect(attributes) {
    // An outline given without a fill is an outline. SVG would fill it black.
    const outline=attributes&&attributes.stroke!==undefined&&attributes.fill===undefined;
    draw('rect',outline?Object.assign({},attributes,{fill:'none'}):attributes);
  }
  function path(points, color = ink, fill = 'none', weight = 3, lineTag = 'polyline') {
    color = color == null ? ink : tone(color).ink;
    if (fill && typeof fill === 'object') fill = fill.fill ?? 'none';
    if (fill == null || fill === false) fill = 'none';
    if (weight == null) weight = 3;
    if (typeof fill === 'number') {
      weight = fill;
      fill = 'none';
    }
    draw(fill === 'none' ? lineTag : 'polygon', {
      points: points.map(p => p.map(n => n.toFixed(2)).join(',')).join(' '),
      fill, stroke: color, 'stroke-width': weight, 'stroke-linejoin': 'round'});
  }
  function stepVertices(points, where) {
    if (!Array.isArray(points) || points.length<2 || points.length>4000 ||
        !points.every((p,i)=>Array.isArray(p) && p.length===2 && p.every(Number.isFinite) &&
          (!i || p[0]>points[i-1][0])) || !['post','mid'].includes(where))
      throw Error('Provide two or more increasing [x,y] samples and where:"post" or "mid".');
    const result=[points[0]];
    for (let i=1;i<points.length;i++) {
      const [a,b]=points[i-1], [x,y]=points[i];
      const boundary=where==='mid' ? (a+x)/2 : x;
      result.push([boundary,b]);
      if (b!==y) result.push([boundary,y]);
    }
    if (where==='mid') result.push(points[points.length-1]);
    return result;
  }
  function frame([left, top, width, height], xRange, yRange) {
    if (yRange===undefined && Array.isArray(xRange) && xRange.length===4)
      [xRange,yRange]=[xRange.slice(0,2),xRange.slice(2,4)];
    if (!Array.isArray(xRange) || !Array.isArray(yRange) || xRange.length!==2 || yRange.length!==2)
      throw Error('frame needs [xmin,xmax] and [ymin,ymax] or one list of all four limits');
    const [xmin,xmax]=xRange, [ymin,ymax]=yRange;
    if (![left,top,width,height,xmin,xmax,ymin,ymax,xmax-xmin,ymax-ymin].every(Number.isFinite) ||
        !(width > 0 && height > 0 && xmax > xmin && ymax > ymin))
      throw Error('frame needs positive dimensions and increasing limits');
    const at = (x, y) => [left + width * (x-xmin)/(xmax-xmin), top + height * (ymax-y)/(ymax-ymin)];
    function dataPath(points, color, fill, weight) {
      path(points.map(p => at(...p)), color, fill, weight, 'dataPolyline');
    }
    function curve(fn, lo = xmin, hi = xmax, color = ink, fillTo) {
      const points = Array.from({length: 513}, (_, i) => {
        const t=lo+(hi-lo)*i/512, point=fn(t);
        return typeof point==='number' ? [t,point] : point;
      });
      if (!points.every(p=>Array.isArray(p) && p.length===2 && p.every(Number.isFinite)))
        throw Error('A curve callback returns a finite y value or a finite [x,y] pair.');
      if (fillTo !== undefined) {
        if (!Number.isFinite(fillTo)) throw Error('Use a finite fill baseline.');
        const area = [[points[0][0], fillTo], ...points, [points[512][0], fillTo]];
        dataPath(area, 'none', color, 0);
      }
      dataPath(points, color);
    }
    function band(a,b,lo = xmin,hi = xmax,fill = '#d9e8fa') {
      const read=(value,x)=>typeof value==='function'?value(x):value;
      const points=Array.from({length:513},(_,i)=>{
        const x=lo+(hi-lo)*i/512, y=read(a,x), z=read(b,x);
        if(![x,y,z].every(Number.isFinite))throw Error('Band boundaries must be finite y values.');
        return [x,Math.max(y,z),Math.min(y,z)];
      });
      dataPath([...points.map(([x,y])=>[x,y]),...points.reverse().map(([x,,y])=>[x,y])],'none',fill,0);
    }
    function gap(from, to, label = '', color = ink) {
      const point = p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite);
      if (!point(from) || !point(to)) throw Error('Give gap two points in data coordinates.');
      const [dx, dy] = from.map((n, i) => Math.abs(n - to[i]));
      if (Math.min(dx, dy) > 1e-8) throw Error('A gap measures two positions that share x or y.');
      const p = at(...from), q = at(...to);
      const value = Math.max(dx, dy);
      const vertical = dx < dy;
      const side = vertical ? 0 : 1;
      const middle = vertical ? left + width / 2 : top + height / 2;
      const offset = (p[side] + q[side]) / 2 <= middle ? 14 : -14;
      const [a, b] = [p, q].map(pair => pair.map((v, i) => v + (side === i ? offset : 0)));
      if (Math.hypot(b[0] - a[0], b[1] - a[1]) >= .5) {
        for (const [actual, lifted] of [[p, a], [q, b]]) {
          draw('line', {x1:actual[0], y1:actual[1], x2:lifted[0], y2:lifted[1], stroke:color,
                        'stroke-width':1.2, 'stroke-dasharray':'4 4'});
          line(lifted.map((n, i) => n - (i === side ? 5 : 0)),
               lifted.map((n, i) => n + (i === side ? 5 : 0)), color, 2);
        }
        line(a, b, color, 2);
      }
      const anchor = value ? a.map((n, i) => (n + b[i]) / 2) : p;
      const prefix = String(label ?? '').trim();
      const measured = String(+value.toPrecision(5));
      const caption = prefix && !Number.isFinite(Number(prefix.replace('−','-')))
        ? `${prefix} ${measured}` : measured;
      callout(anchor, caption, color);
      return value;
    }
    function step(points, color=ink, {where='post',width=3}={}) {
      dataPath(stepVertices(points,where),color,'none',width);
    }
    function stepBand(rows, color='#d9e8fa', {where='post'}={}) {
      if (!Array.isArray(rows) || !rows.every(r=>Array.isArray(r) && r.length===3 && r[1]<=r[2]))
        throw Error('Give a band increasing [x, lower, upper] samples.');
      const lower=stepVertices(rows.map(([x,y])=>[x,y]),where);
      const upper=stepVertices(rows.map(([x,,y])=>[x,y]),where);
      dataPath([...upper,...lower.reverse()],'none',color,0);
    }
    return {at,path:dataPath,curve,band,gap,step,stepBand,
      line: (from,to,color,width) => line(at(...from),at(...to),color,width),
      guide: (from,to,color) => guide(at(...from),at(...to),color),
      arrow: (from,to,color) => arrow(at(...from),at(...to),color)};
  }
  function axisTicks([lo,hi], count) {
    const approx=(hi-lo)/count, scale=10**Math.floor(Math.log10(approx));
    const step=scale*[1,2,2.5,5,10].reduce((a,b)=>
      Math.abs(Math.log(b*scale/approx)) < Math.abs(Math.log(a*scale/approx)) ? b : a);
    const first=Math.ceil((lo-1e-8*step)/step), last=Math.floor((hi+1e-8*step)/step);
    return Array.from({length:Math.min(20,last-first+1)},(_,i)=>(i+first)*step);
  }
  // The rectangle includes room for axis labels. All returned plot helpers use data units.
  function axes([left,top,width,height], {x,y,xLabel='',yLabel='',xTicks,yTicks,title='',gridlines=true,xLabelGap=20}={}) {
    if (width<180 || height<135 || ![left,top,width,height].every(Number.isFinite))
      throw Error('Give axes a rectangle at least 180 wide and 135 high.');
    if (!Number.isFinite(xLabelGap) || xLabelGap<0 || xLabelGap>55)
      throw Error('Use a nonnegative xLabelGap up to 55.');
    const inset=title && yLabel ? 26 : 0;
    const extraGap=Math.max(0,height-79-inset-42);
    xLabelGap=Math.min(Math.max(20,xLabelGap),20+extraGap);
    const w=width-75,h=height-79-inset-(xLabel ? xLabelGap-20 : 0);
    const horizontal=[left+56,top+32+inset,w,h];
    const f=frame(horizontal,x,y);
    const ticks = (specified,limits,target) => {
      if (specified===undefined) return axisTicks(limits,target);
      if (!Array.isArray(specified) || specified.length>16 ||
          !specified.every(value=>Number.isFinite(value) && value>=limits[0] && value<=limits[1]))
        throw Error('Axis ticks must be finite values inside the axis limits.');
      return [...new Set(specified)].sort((a,b)=>a-b);
    };
    const [xmin,xmax]=x,[ymin,ymax]=y;
    const muted='#4f6472', grid='#dce5ec';
    const number = value => String(+value.toPrecision(4)).replace('-', '−');
    const bottom=f.at(xmin,ymin)[1];
    for (const tick of ticks(xTicks,x,Math.max(2,Math.min(8,Math.floor(w/67))))) {
      const p=f.at(tick,ymin);
      if(gridlines)line(p,f.at(tick,ymax),grid,1);
      text(p[0],bottom+15,number(tick),15,muted);
    }
    const verticalTicks=ticks(yTicks,y,Math.max(2,Math.min(7,Math.floor(h/44))));
    const tickLabels=new Set();
    // Keep the zero label first, then favor the ends when the axis is short.
    for(const tick of [0,verticalTicks[0],verticalTicks[verticalTicks.length-1],...verticalTicks]) {
      if(verticalTicks.includes(tick) && [...tickLabels].every(other=>Math.abs(tick-other)*h/(ymax-ymin)>=18))
        tickLabels.add(tick);
    }
    for (const tick of verticalTicks) {
      const p=f.at(xmin,tick);
      if(gridlines)line(p,f.at(xmax,tick),grid,1);
      if(tickLabels.has(tick))text(p[0]-8,p[1],number(tick),15,muted,'end');
    }
    f.line([xmin,ymin],[xmax,ymin],muted,1.5);
    f.line([xmin,ymin],[xmin,ymax],muted,1.5);
    // A fitted title can shrink to 15, so the axis labels are 15: the title is never the smaller one,
    // and it is the heavier one.
    if(title)textBox([horizontal[0],top,w,30],title,{size:20,weight:700});
    if(yLabel)text(horizontal[0],top+15+inset,yLabel,15,ink,'start');
    if(xLabel)text(horizontal[0]+w/2,bottom+15+xLabelGap,xLabel,15,ink);
    return f;
  }
  function mirrorBars([x,y,width,height], {
    rows, left, right, labels=['Left','Right'], rowLabel='', valueLabel='', focus=[],
    order='numeric',
    palette=[{ink:'#285f89',fill:'#6797bb'},{ink:'#197064',fill:'#54a395'}]
  }) {
    if (![x,y,width,height].every(Number.isFinite) || width<340 || height<170 ||
        !Array.isArray(rows) || rows.length<2 || rows.length>240 ||
        !['numeric','input'].includes(order) ||
        ![left,right].every(series=>Array.isArray(series) && series.length===rows.length &&
          series.every(v=>Number.isFinite(v) && v>=0)) ||
        !focus.every(i=>Number.isInteger(i) && i>=0 && i<rows.length))
      throw Error('Mirror bars need two nonnegative series and a label per row.');
    const maximum = Math.max(...left,...right) || 1;
    const scaleMax = maximum*1.06;
    const center = x+width/2, leftZero=center-34, rightZero=center+34;
    const span = width/2-47, top=y+36, bottom=y+height-57, pitch=(bottom-top)/rows.length;
    const indices=rows.map((_,i)=>i);
    if(order==='numeric' && rows.every(Number.isFinite))indices.sort((a,b)=>rows[a]-rows[b]);
    const ranks=new Map(indices.map((i,rank)=>[i,rank]));
    const rowY = i => bottom-(ranks.get(i)+.5)*pitch;
    const at = (i,value,side='right') =>
      [side==='left' ? leftZero-span*value/scaleMax : rightZero+span*value/scaleMax,rowY(i)];
    for (const [side,name,zero,tone,series] of [
      ['left',labels[0],leftZero,palette[0],left],
      ['right',labels[1],rightZero,palette[1],right]
    ]) {
      const sign=side==='left'?-1:1;
      text(zero+sign*span/2,y+17,name,20,tone.ink);
      for (const v of axisTicks([0,scaleMax],Math.max(2,Math.floor(span/57)))) {
        const [px]=at(0,v,side);
        line([px,top],[px,bottom],v?'#dce5ec':'#80909e',1);
        text(px,bottom+16,v,14,'#4f6472');
      }
      series.forEach((value,i)=>{
        const bw=span*value/scaleMax, bh=pitch*Math.min(.94,1-1/Math.max(6,pitch*4));
        rect({x:side==='left'?zero-bw:zero,y:rowY(i)-bh/2,width:bw,height:bh,
          fill:focus.includes(i)?tone.ink:tone.fill});
      });
    }
    if(rowLabel)text(center,y+17,rowLabel,16,ink);
    const stride=stepsForRows(rows.length, pitch);
    const wanted=[...new Set([...focus,...indices.filter((_,i)=>i%stride===0)])];
    const placed=[];
    for (const i of wanted) {
      if(placed.some(j=>Math.abs(rowY(i)-rowY(j))<20) || (!focus.includes(i) &&
          focus.some(j=>Math.abs(rowY(i)-rowY(j))<22)))continue;
      text(center,rowY(i),rows[i],focus.includes(i)?16:14,focus.includes(i)?ink:'#4f6472');
      placed.push(i);
    }
    if(valueLabel)text(center,bottom+39,valueLabel,17,ink);
    return {at};
  }
  function stepsForRows(count, pitch) {
    if(pitch>=24)return 1;
    const target=Math.max(Math.ceil(29/pitch),Math.round(count/10));
    return [2,5,10,20,25,50,100,200,240].find(step=>step>=target) ?? count;
  }
  function cellExtent(centers) {
    if (!Array.isArray(centers) || centers.length<2 || !centers.every(Number.isFinite))
      throw Error('A heatmap axis needs two or more finite bin centers.');
    const last=centers[centers.length-1], step=(last-centers[0])/(centers.length-1);
    if (!(step>0) || centers.some((v,i)=>Math.abs(v-centers[0]-i*step)>step*1e-5))
      throw Error('A heatmap uses regular, ascending bin centers.');
    return [centers[0]-step/2,last+step/2];
  }
  function heatmap([left,top,width,height], {
    columns, rows, values, divisor=1, range, palette='magma', legend='Value',
    x=cellExtent(columns), y=cellExtent(rows), ...labels
  }) {
    const xd=cellExtent(columns), yd=cellExtent(rows);
    const f=axes([left,top,width-142,height],{x,y,...labels,gridlines:false});
    const plot=([a,b],[c,d])=>{
      const [sx,sy]=f.at(a,d), [ex,ey]=f.at(b,c);
      return [sx,sy,ex-sx,ey-sy];
    };
    if (!Array.isArray(values) || values.length!==rows.length ||
        values.some(row=>!Array.isArray(row)||row.length!==columns.length))
      throw Error('Use one heatmap row per vertical bin and one value per horizontal bin.');
    if (!(Number.isFinite(divisor) && divisor>0))
      throw Error('The heatmap divisor must be positive.');
    if (range===undefined) {
      const raw=values.flat();
      const lo=Math.min(...raw)/divisor, hi=Math.max(...raw)/divisor;
      range=lo===hi?[lo-.5,hi+.5]:[lo,hi];
    }
    const clip=plot(x,y);
    const raster=(bounds,grid,scale,area)=>marks.push(['rasterGrid',{bounds,clip:area,grid,scale,range,palette},'']);
    raster(plot(xd,yd),values,divisor,clip);
    const legendHeight = legend.length > 16 ? 60 : 36;
    const sx=clip[0]+clip[2]+19, sy=clip[1]+legendHeight+14;
    const sh=Math.min(220,clip[3]-legendHeight-24);
    if(sh<18)throw Error('Give the heatmap legend more vertical room.');
    textBox([sx,clip[1]-1,125,legendHeight],legend,{size:16,weight:700});
    const [low,high]=range;
    raster([sx,sy,16,sh],Array.from({length:64},(_,i)=>[low+(high-low)*i/63]),1);
    for(const v of [high,(low+high)/2,low]){
      const yy=sy+sh*(high-v)/(high-low);
      line([sx+16,yy],[sx+22,yy],ink,1);
      text(sx+28,yy,String(+v.toPrecision(4)),15,ink,'start');
    }
    return f;
  }
  function grid([left, top, width, height], rows, columns) {
    if (!(width > 0 && height > 0 && Number.isInteger(rows) && rows > 0 &&
          Number.isInteger(columns) && columns > 0)) throw Error('Invalid grid size');
    return {cell(row,col,label,fill='#d9e8fa',span=1) {
      if (![row,col,span].every(Number.isInteger) || row<0 || row>=rows || col<0 ||
          span<1 || col+span>columns) throw Error('Cell outside grid');
      const x=left+col*width/columns, y=top+row*height/rows;
      const w=span*width/columns, h=height/rows;
      draw('rect',{x:x+1,y:y+1,width:Math.max(0,w-2),height:Math.max(0,h-2),rx:3,fill});
      if (label !== '' && label != null) text(x+w/2,y+h/2,label,Math.min(19,h*.65));
    }};
  }
  const neutral = {fill: '#edf1f3', ink: '#43596a'};
  function strip([left, top, width, height], values, {
    columns = values.length, tone = neutral, style = 'tint', size = 19,
    captions = [], brackets = [], palette = {}, previous
  } = {}) {
    if (!Array.isArray(values) || !values.length || !Number.isInteger(columns) ||
        columns < values.length || columns > 32 ||
        ![left,top,width,height].every(Number.isFinite) || width/columns < 20 ||
        (captions.length && captions.length !== values.length))
      throw Error('A strip needs 1–32 cells and one caption per cell, when captions are used.');
    const pitch = width/columns, offset = (columns-values.length)*pitch/2;
    const middle = index => left+offset+(index+.5)*pitch;
    const gap = Math.min(4,pitch*.12), edge = index => middle(index)-pitch/2;
    const body = height-(captions.length ? 34 : 0)-(brackets.length ? 46 : 0);
    if (body < 23) throw Error('Give the strip room for the cells, captions and brackets.');
    let changes = 0;
    for (const [i, item] of values.entries()) {
      const [label, color = palette[String(item)] ?? tone, cellStyle = style] =
        Array.isArray(item) ? item : [item];
      const changed = previous !== undefined && label !== previous;
      if (changed) changes++;
      if (previous !== undefined) previous = label;
      if (!['tint','solid','outline'].includes(cellStyle))
        throw Error('Use tint, solid or outline for a strip cell.');
      if (label !== null) {
        const fill = cellStyle === 'solid' ? color.ink : cellStyle === 'outline' ? '#ffffff' : color.fill;
        const stroke = changed ? tone.ink : cellStyle === 'outline' ? color.ink : 'none';
        rect({x:edge(i)+gap/2,y:top,width:pitch-gap,height:body,rx:4,fill,stroke});
        if (label !== '') textBox([edge(i)+gap/2+1,top,pitch-gap-2,body],String(label),{
          size,minSize:14,weight:700,color:cellStyle === 'solid' ? '#ffffff' : color.ink,align:'center'
        });
      }
      if (captions[i] != null && captions[i] !== '')
        textBox([edge(i)+1,top+body+2,pitch-2,30],String(captions[i]),{
          size:15,minSize:14,weight:700,color:color.ink,align:'center'
        });
    }
    const y = top+body+(captions.length ? 34 : 0);
    let last = -1;
    for (const [index, [first,end,label,color = tone]] of brackets.entries()) {
      if (![first,end].every(Number.isInteger) || first<=last || end<first || end>=values.length)
        throw Error('Strip brackets need ordered, disjoint, zero-based ranges.');
      const a=edge(first)+gap/2, b=edge(end+1)-gap/2;
      path([[a,y+2],[a,y+9],[b,y+9],[b,y+2]],color.ink,1.8);
      // Give each caption the surrounding free space up to the neighboring bracket.
      const lo = index ? (edge(last+1)+edge(first))/2 : left;
      const hi = index+1<brackets.length ? (edge(end+1)+edge(brackets[index+1][0]))/2 : left+width;
      const center = (a+b)/2, boxWidth = Math.min(hi-lo,Math.max(b-a,190));
      const x = Math.max(lo,Math.min(hi-boxWidth,center-boxWidth/2));
      textBox([x,y+11,boxWidth,33],String(label),{size:16,weight:700,color:color.ink,align:'center'});
      last=end;
    }
    return {x:middle,pitch,changes};
  }
  // A sampled trace and any strips below it share the same equal-width columns.
  function sampleTrace([left, top, width, height], values, {
    range, guides = [], band, focus = [], accent = {fill:'#eeeaf5',ink:'#70489b'}, focusDepth = height
  } = {}) {
    if (!Array.isArray(values) || values.length<2 || values.length>24 ||
        ![left,top,width,height,focusDepth].every(Number.isFinite) || focusDepth<height ||
        !Array.isArray(range) || range.length!==2 || !range.every(Number.isFinite) ||
        range[1]<=range[0] || values.some(v=>!Number.isFinite(v)||v<range[0]||v>range[1]) ||
        !focus.every(i=>Number.isInteger(i)&&i>=0&&i<values.length))
      throw Error('A sampled trace needs finite samples within an increasing vertical range.');
    const gutter = guides.length ? Math.min(175,width*.26) : 0;
    const plotWidth=width-gutter, pitch=plotWidth/values.length;
    if (pitch<22 || height<125)
      throw Error('Give the trace room for the reading and step numbers under every sample.');
    const x = index => left+(index+.5)*pitch;
    const y = value => top+8+(height-65)*(range[1]-value)/(range[1]-range[0]);
    const gap = 37, guideTop = top+16, guideBottom = top+height-60;
    if (guides.length && (guides.length-1)*gap > guideBottom-guideTop)
      throw Error('Give each guide a readable label lane beside the trace.');
    if (band) {
      const [lo,hi,color]=band;
      if (!Number.isFinite(lo) || !Number.isFinite(hi) || lo<range[0] || hi>range[1] || lo>=hi)
        throw Error('Keep a shaded band inside the trace range.');
      rect({x:left,y:y(hi),width:plotWidth,height:y(lo)-y(hi),fill:color.fill,'fill-opacity':.55});
    }
    for (const i of focus)
      rect({x:x(i)-pitch*.4,y:top,width:pitch*.8,height:focusDepth,fill:accent.fill,'fill-opacity':.6});
    const ordered = [...guides].sort(([a],[b])=>b-a);
    let previous = guideTop-gap;
    for (const [i,[level,label,color,width = 1.5]] of ordered.entries()) {
      if (!Number.isFinite(level) || level<range[0] || level>range[1])
        throw Error('Keep guide values within the trace range.');
      draw('line',{x1:left,y1:y(level),x2:left+plotWidth,y2:y(level),stroke:color.ink,
        'stroke-width':width,'stroke-dasharray':'6 5'});
      const actual=y(level), latest=guideBottom-(ordered.length-i-1)*gap;
      const lane=Math.min(latest,Math.max(previous+gap,actual));
      if (Math.abs(lane-actual)>2)
        line([left+plotWidth,actual],[left+plotWidth+7,lane],color.ink,1.2);
      textBox([left+plotWidth+7,lane-16,gutter-7,32],label,{
        size:16,weight:700,color:color.ink
      });
      previous=lane;
    }
    path(values.map((value,i)=>[x(i),y(value)]),ink,3.5);
    for (const [i,value] of values.entries()) {
      const selected=focus.includes(i), color=selected ? accent.ink : ink;
      draw('circle',{cx:x(i),cy:y(value),r:selected?6:4.5,fill:color,stroke:'#ffffff','stroke-width':1.5});
      textBox([left+i*pitch,top+height-46,pitch,24],String(value),{
        size:18,weight:700,color,align:'center'
      });
      text(x(i),top+height-10,i+1,15,neutral.ink);
    }
    return {left,width:plotWidth,x};
  }
  // Orthographic geometry with one equal spatial scale and a declared domain.
  function space3d([left, top, width, height], [lo, hi], [azimuth, elevation] = [35, 26]) {
    const position = point => Array.isArray(point) && point.length === 3 && point.every(Number.isFinite);
    if (![left,top,width,height,azimuth,elevation].every(Number.isFinite) ||
        width <= 0 || height <= 0 || Math.abs(elevation) >= 90 || !position(lo) || !position(hi) ||
        lo.some((x,i)=>x>hi[i]) || lo.every((x,i)=>x===hi[i]))
      throw Error('space3d needs a rectangle and ordered three-dimensional bounds.');
    const radians = Math.PI / 180;
    const a = azimuth * radians, e = elevation * radians;
    const ca = Math.cos(a), sa = Math.sin(a), ce = Math.cos(e), se = Math.sin(e);
    const right = [-sa,ca,0], up = [-se*ca,-se*sa,ce], towardsViewer = [ce*ca,ce*sa,se];
    const dot = (p,q) => p[0]*q[0]+p[1]*q[1]+p[2]*q[2];
    const project = p => [dot(p,right), -dot(p,up)];
    const vertices = (a,b) => [a[0],b[0]].flatMap(x =>
      [a[1],b[1]].flatMap(y => [a[2],b[2]].map(z => [x,y,z])));
    const outline = vertices(lo,hi).map(project);
    const xs = outline.map(p=>p[0]), ys = outline.map(p=>p[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const size = Math.min(x1>x0 ? width/(x1-x0) : Infinity, y1>y0 ? height/(y1-y0) : Infinity);
    if (!Number.isFinite(size)) throw Error('Choose a camera angle that shows the geometry.');
    function at(p) {
      if (!position(p)) throw Error('Use [X,Y,Z] coordinates.');
      const [x,y] = project(p);
      return [left+width/2+size*(x-(x0+x1)/2),top+height/2+size*(y-(y0+y1)/2)];
    }
    function faces(items) {
      const depth = points => points.reduce((sum,p)=>sum+dot(p,towardsViewer),0)/points.length;
      if (!Array.isArray(items) || !items.length || items.length>200 ||
          !items.every(face=>Array.isArray(face.points) && face.points.length>=3 && face.points.every(position)))
        throw Error('Supply 1–200 faces with at least three points each.');
      [...items].sort((a,b)=>depth(a.points)-depth(b.points)).forEach(({points,fill,stroke})=>
        path(points.map(at),stroke||ink,fill||'#f1f5f8',1.5));
    }
    function box(a,b,color = ink, fill = 'none') {
      if (!position(a) || !position(b) || a.some((value,i)=>value>=b[i]))
        throw Error('A 3D box needs distinct lower and upper corners.');
      const points = vertices(a,b);
      if (fill == null || fill === false || fill === 'none') {
        for (let i=0;i<8;i++) {
          for (const bit of [1,2,4]) if (!(i&bit)) line(at(points[i]),at(points[i|bit]),color,1.8);
        }
        return;
      }
      const sides = [[[0,2,3,1],[4,5,7,6]],[[0,1,5,4],[2,6,7,3]],[[0,4,6,2],[1,3,7,5]]];
      faces(sides.map((choices,i)=>({points:choices[Number(towardsViewer[i]>=0)].map(j=>points[j]),fill,stroke:color})));
    }
    function scatter(points, {groups, palette=[ink], radius=3, opacity=.85}={}) {
      const fills = palette.map(color => typeof color === 'string' ? color : color?.ink);
      if (!Array.isArray(points) || points.length>4000 || !points.every(position) ||
          !fills.length || !fills.every(color=>typeof color==='string') ||
          (groups!==undefined && (!Array.isArray(groups)||groups.length!==points.length||
           groups.some(i=>!Number.isInteger(i)||i<0||i>=palette.length))))
        throw Error('Give 3D points and one palette index per point.');
      points.forEach((point,i)=>{
        const [cx,cy]=at(point);
        draw('circle',{cx,cy,r:radius,opacity,fill:fills[groups?.[i]??0]});
      });
    }
    function triad([x,y,size=66],color='#526777') {
      if (![x,y,size].every(Number.isFinite) || x<0 || y<0 || size<50)
        throw Error('Reserve a square at least 50 units wide for the axis key.');
      const origin=[x+size/2,y+size/2], arm=Math.min(19,size/2-13);
      const labels=[];
      [[1,0,0],[0,1,0],[0,0,1]].forEach((point,i)=>{
        const [dx,dy]=project(point), length=Math.hypot(dx,dy);
        if(length<1e-6)return;
        const along = n => [origin[0]+n*dx/length,origin[1]+n*dy/length];
        const [tx,ty]=along(arm+5);
        const side= offset=>[Math.max(x+6,Math.min(x+size-6,tx-dy*offset/length)),
                             Math.max(y+8,Math.min(y+size-8,ty+dx*offset/length))];
        const label=[side(0),side(12),side(-12),along(arm-9)].find(
          ([a,b])=>labels.every(([c,d])=>Math.abs(a-c)>10||Math.abs(b-d)>14))||side(0);
        arrow(origin,along(arm),color);
        text(...label,'xyz'[i],13,color);
        labels.push(label);
      });
    }
    return {at, faces, box, scatter, triad,
      symbol: (point,shape,color,radius)=>symbol(at(point),shape,color,radius),
      motion: (a,b,options)=>motion(at(a),at(b),options),
      line: (a,b,color,width)=>line(at(a),at(b),color,width),
      arrow: (a,b,color)=>arrow(at(a),at(b),color),
      path: (points,color,fill,weight)=>path(points.map(at),color,fill,weight,'dataPolyline'),
      label: (point,content,color)=>callout(at(point),content,color)};
  }
  // Label snapshots once and compare each value at the same column across rows.
  function stateRows([left, top, width, height], columns, rows) {
    const count = columns.length;
    const literal = value => typeof value === 'string' || Number.isFinite(value);
    if (![left,top,width,height].every(Number.isFinite) || width <= 0 || height <= 0 ||
        count < 1 || count > 12 || rows.length < 2 || rows.length > 10 ||
        !columns.every(c => typeof c === 'string' && c.trim()) || new Set(columns).size !== count ||
        !rows.every(([label, values, focus]) => typeof label === 'string' && label.trim() &&
          Array.isArray(values) && values.length === count && values.every(literal) &&
          (focus === undefined || Number.isInteger(focus) && focus >= 0 && focus < count)))
      throw Error('State rows need unique column names and one value per column. Focus is a zero-based column index.');
    const labelWidth = Math.min(width * .46, Math.max(120, ...rows.map(([label]) => 24 + label.length * 14)));
    const rowHeight = height / (rows.length + 1), cellWidth = (width - labelWidth) / count;
    function fit(content, available) {
      const size = Math.min(21, rowHeight * .52, available / (String(content).length || 1) / .92);
      if (size < 14) throw Error('Shorten the state labels or give the rows more space.');
      return size;
    }
    const center = (col) => left + labelWidth + (col + .5) * cellWidth;
    columns.forEach((label, col) => {
      const y = top + rowHeight / 2, usable = cellWidth - 12;
      const maximum = Math.floor(usable / (14 * .92));
      if (label.length <= maximum) {
        text(center(col), y, label, fit(label, usable), '#4c6072');
        return;
      }
      const words = label.trim().split(/\s+/);
      const breakAt = words.findIndex((_, index) => index > 0 &&
        words.slice(0,index).join(' ').length <= maximum && words.slice(index).join(' ').length <= maximum);
      if (breakAt < 0 || rowHeight < 36)
        throw Error('Shorten the state column headings or give the rows more space.');
      text(center(col), y - 9, words.slice(0,breakAt).join(' '), 14, '#4c6072');
      text(center(col), y + 9, words.slice(breakAt).join(' '), 14, '#4c6072');
    });
    rows.forEach(([label, values, focus], row) => {
      const y = top + (row + 1) * rowHeight;
      text(left + 4, y + rowHeight / 2, label, fit(label, labelWidth - 12), ink, 'start');
      values.forEach((value, col) => {
        const changed = row > 0 && value !== rows[row - 1][1][col];
        const focused = col === focus;
        draw('rect', {x:center(col) - cellWidth / 2 + 4, y:y + 3, width:cellWidth - 8, height:rowHeight - 6,
          rx:5, fill:changed ? '#d9e8fa' : '#f1f5f8', stroke:focused ? '#355f97' : '#dce5eb',
          'stroke-width':focused ? 3 : 1});
        text(center(col), y + rowHeight / 2, value, fit(value, cellWidth - 12),
          changed ? '#284e7a' : ink);
      });
    });
  }
  // Both views use the same vertex order and the same off-diagonal weights.
  function couplings(vertices, matrix, [left,top,side], focus) {
    const n=vertices.length;
    if (n<1 || n>8 || matrix.length!==n || ![left,top,side].every(Number.isFinite) || side/n<=2 ||
        !vertices.every(v=>v.length===3 && Number.isFinite(v[1]) && Number.isFinite(v[2])) ||
        new Set(vertices.map(v=>v[0])).size!==n ||
        !matrix.every(row=>row.length===n && row.every(Number.isFinite)))
      throw Error('Supply labeled positions and one square matrix in matching order.');
    if (focus && !(focus.length===2 && focus.every(i=>Number.isInteger(i) && i>=0 && i<n)))
      throw Error('Choose an existing matrix entry to highlight.');
    const selected=(i,j)=>focus && ((focus[0]===i && focus[1]===j) || (focus[0]===j && focus[1]===i));
    const accent='#9a541e', normal='#556a75', cell=side/n;
    for(let i=0;i<n;i++) {
      for(let j=i+1;j<n;j++) {
        if(matrix[i][j]!==matrix[j][i]) throw Error('Couplings need a symmetric matrix.');
        if(matrix[i][j]!==0)
          line(vertices[i].slice(1),vertices[j].slice(1),selected(i,j)?accent:normal,selected(i,j)?4:2);
      }
    }
    for(let i=0;i<n;i++) {
      const [name,x,y]=vertices[i];
      draw('circle',{cx:x,cy:y,r:16,fill:'#fff',stroke:normal,'stroke-width':2});
      text(x,y,name,15);
      text(left+(i+.5)*cell,top-13,name,15);
      text(left-12,top+(i+.5)*cell,name,15,ink,'end');
      for(let j=0;j<n;j++) {
        const value=matrix[i][j], active=selected(i,j);
        draw('rect',{x:left+j*cell+1,y:top+i*cell+1,width:cell-2,height:cell-2,
          fill:active?'#f7dcbd':value===0?'#f4f6f7':'#e1eaf1'});
        text(left+(j+.5)*cell,top+(i+.5)*cell,String(+value.toPrecision(3)),
             Math.min(17,cell*.39),active?accent:value===0?'#627078':ink);
      }
    }
  }
  function paintView(x, y, width, height, state, paint) {
    if (!state || typeof state.label !== 'string' || !state.label.trim())
      throw Error('Give every view an action or state label.');
    text(x + 4, y + 15, state.label, 21, ink, 'start');
    marks.push(['viewport', {x, y: y + 31, width, height}, '']);
    paint(state, width, height);
    marks.push(['endViewport', {}, '']);
  }
  // Equal local viewports keep comparison geometry independent of the page layout.
  function compare([x, y, width, height], views, paint) {
    const gap = 28;
    if (!Array.isArray(views) || views.length < 2 || views.length > 4 ||
        ![x,y,width,height].every(Number.isFinite) || height < 110 || typeof paint !== 'function')
      throw Error('Give two to four labeled views and a drawing callback.');
    const pane = (width - gap * (views.length - 1)) / views.length;
    if (pane < 160) throw Error('Give each comparison view at least 160 px of width.');
    views.forEach((view, index) => paintView(x + index * (pane + gap), y, pane, height - 36, view, paint));
  }
  // Mark the exact witness and place its label clear of the marker.
  function probe(at, label, offset = [26,-24], color = '#355f97') {
    const point = p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite);
    if (!point(at) || !point(offset) || typeof label !== 'string' || !label.trim())
      throw Error('A probe needs a point, label and label offset.');
    const [x,y] = at, [dx,dy] = offset, length = Math.hypot(dx,dy);
    if (length < 20 || (Math.abs(dx) < 16 && Math.abs(dy) < 25))
      throw Error('Give the probe label room beside the marker.');
    const along = distance => [x + dx * distance / length, y + dy * distance / length];
    line(along(7),along(length - 11),'#ffffff',5);
    line(along(7),along(length - 11),color,1.8);
    circle(x,y,8,'#ffffff');
    circle(x,y,5.5,color);
    const anchor = Math.abs(dx) < 16 ? 'middle' : dx > 0 ? 'start' : 'end';
    text(x + dx,y + dy,label,18,color,anchor);
  }
  // The SVG renderer measures the label and places it in its own view.
  function callout(at, label, color = ink) {
    if (!Array.isArray(at) || at.length !== 2 || !at.every(Number.isFinite) ||
        typeof label !== 'string' || !label.trim())
      throw Error('A callout needs a point and a readable label.');
    draw('callout',{x:at[0],y:at[1],fill:color},label);
  }
  // Each state uses the same local coordinate system inside its own SVG viewport.
  function snapshots([x, y, width, height], states, paint) {
    if (!Array.isArray(states) || states.length < 2 || states.length > 4 ||
        ![x,y,width,height].every(Number.isFinite) || width <= 0 ||
        height / states.length < 72 || typeof paint !== 'function')
      throw Error('Use two to four snapshots with room for each state.');
    const pitch = height / states.length, body = pitch - 36;
    states.forEach((state, index) => paintView(x,y + index * pitch,width,body,state,paint));
  }
  // Center on the existing header baseline. Reserve one line above the evidence.
  function section(x, y, width, marker, label, color = '#355f97') {
    if (![x,y,width].every(Number.isFinite) || width < 120 || !String(marker).trim() || !String(label).trim())
      throw Error('A section heading needs a position, width, marker and label.');
    draw('rect',{x,y:y-15,width,height:30,fill:'#eef3f7'});
    circle(x+17,y,12,color);
    text(x+17,y,marker,16,'#ffffff');
    text(x+40,y,label,19,ink,'start');
  }
  return {frame,axes,heatmap,mirrorBars,grid,strip,sampleTrace,space3d,text,textBox,line,guide,path,arrow,circle,rect,box,node,link,symbol,legend,motion,couplings,snapshots,compare,probe,callout,stateRows,section,
    use(colors) { palette = colors || {}; }};
})();
