/* Reusable dependency-free WebGL2 solid renderer. Opaque surfaces, depth test;
 * no alpha sorting, no network, no FEM code. Coordinates are physical mm. */
class DepthSolidViewer {
  constructor(canvas, overlay, scene) {
    this.canvas=canvas;this.overlay=overlay;this.scene=scene;
    this.gl=canvas.getContext('webgl2',{alpha:false,antialias:true,depth:true,preserveDrawingBuffer:true});
    if(!this.gl) throw Error('WebGL2 unavailable. No painter-order fallback is used.');
    const gl=this.gl;
    this.program=this.makeProgram(`#version 300 es
      in vec3 pos; in vec3 normal; uniform mat4 mvp; out vec3 n;
      void main(){gl_Position=mvp*vec4(pos,1.0);n=normal;}`,
      `#version 300 es
      precision highp float; in vec3 n; uniform vec3 color; uniform int flatColor; out vec4 frag;
      void main(){float a=1.0;if(flatColor==0){vec3 N=normalize(n);a=.62+.26*max(dot(N,normalize(vec3(-.5,-.6,1.))),0.)+.12*max(dot(N,normalize(vec3(.6,.5,.7))),0.);}frag=vec4(color*a,1.0);}`);
    this.loc={pos:gl.getAttribLocation(this.program,'pos'),normal:gl.getAttribLocation(this.program,'normal'),mvp:gl.getUniformLocation(this.program,'mvp'),color:gl.getUniformLocation(this.program,'color'),flat:gl.getUniformLocation(this.program,'flatColor')};
    this.buffers=scene.solids.map((solid,i)=>{
      const v=solid.vertices_mm,tri=solid.triangle_indices,arr=[];
      for(let t=0;t<tri.length;t+=3){const a=v[tri[t]],b=v[tri[t+1]],c=v[tri[t+2]],n=this.unit(this.cross(this.sub(b,a),this.sub(c,a)));for(const p of [a,b,c])arr.push(...p,...n);}
      return {solid,id:i+1,mesh:this.buffer(arr),count:arr.length/6};
    });
    this.az=-58;this.el=32;this.zoom=1;this.viewName='default';this.drag=null;
    canvas.addEventListener('pointerdown',e=>{this.drag=[e.clientX,e.clientY,this.az,this.el];canvas.setPointerCapture(e.pointerId)});
    canvas.addEventListener('pointermove',e=>{if(this.drag){this.az=this.drag[2]+(e.clientX-this.drag[0])*.35;this.el=Math.max(-85,Math.min(89.8,this.drag[3]+(e.clientY-this.drag[1])*.25));this.viewName='custom';this.render()}});
    canvas.addEventListener('pointerup',()=>this.drag=null);
    canvas.addEventListener('wheel',e=>{e.preventDefault();this.zoom=Math.max(.55,Math.min(2.5,this.zoom*Math.exp(-e.deltaY*.001)));this.render()},{passive:false});
    window.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();if(e.key==='ArrowLeft')this.az-=5;if(e.key==='ArrowRight')this.az+=5;if(e.key==='ArrowUp')this.el=Math.min(89.8,this.el+5);if(e.key==='ArrowDown')this.el=Math.max(-85,this.el-5);this.viewName='custom';this.render()}});
    this.canvas.style.touchAction='none';
    window.addEventListener('resize',()=>this.render());
  }
  sub(a,b){return a.map((v,i)=>v-b[i])} dot(a,b){return a.reduce((s,v,i)=>s+v*b[i],0)}
  cross(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}
  unit(a){const l=Math.hypot(...a);return a.map(v=>v/l)}
  rgb(hex){return [1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255)}
  buffer(arr){const g=this.gl,b=g.createBuffer();g.bindBuffer(g.ARRAY_BUFFER,b);g.bufferData(g.ARRAY_BUFFER,new Float32Array(arr),g.STATIC_DRAW);return b}
  makeProgram(v,f){const g=this.gl,p=g.createProgram();for(const [src,type] of [[v,g.VERTEX_SHADER],[f,g.FRAGMENT_SHADER]]){const s=g.createShader(type);g.shaderSource(s,src);g.compileShader(s);if(!g.getShaderParameter(s,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(s));g.attachShader(p,s);}g.linkProgram(p);if(!g.getProgramParameter(p,g.LINK_STATUS))throw Error(g.getProgramInfoLog(p));return p}
  mul(a,b){const c=new Array(16).fill(0);for(let j=0;j<4;j++)for(let i=0;i<4;i++)for(let k=0;k<4;k++)c[4*j+i]+=a[4*k+i]*b[4*j+k];return c}
  matrix(){
    const rad=Math.PI/180,a=this.az*rad,e=this.el*rad,target=[0,0,6],eye=[160*Math.cos(e)*Math.cos(a),160*Math.cos(e)*Math.sin(a),6+160*Math.sin(e)];
    const z=this.unit(this.sub(eye,target)),x=this.unit(this.cross([0,0,1],z)),y=this.cross(z,x);this.eye=eye;this.cameraAxes={x,y,z};
    const V=[x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-this.dot(x,eye),-this.dot(y,eye),-this.dot(z,eye),1];
    const h=47/this.zoom,w=h*this.canvas.width/this.canvas.height,near=1,far=400;
    const P=[1/w,0,0,0,0,1/h,0,0,0,0,-2/(far-near),0,0,0,-(far+near)/(far-near),1];
    this.mvp=this.mul(P,V);return this.mvp;
  }
  project(p){const a=this.mvp,q=[...p,1],r=[0,0,0,0];for(let i=0;i<4;i++)for(let j=0;j<4;j++)r[i]+=a[j*4+i]*q[j];return [(r[0]/r[3]+1)*this.canvas.width/2,(1-r[1]/r[3])*this.canvas.height/2,(r[2]/r[3]+1)/2]}
  bind(b){const g=this.gl;g.bindBuffer(g.ARRAY_BUFFER,b);g.enableVertexAttribArray(this.loc.pos);g.vertexAttribPointer(this.loc.pos,3,g.FLOAT,false,24,0);g.enableVertexAttribArray(this.loc.normal);g.vertexAttribPointer(this.loc.normal,3,g.FLOAT,false,24,12)}
  setView(name){const views={default:[-58,32],opposite:[122,32],front:[-90,12],back:[90,12],left:[180,25],right:[0,25],top:[-90,89.8]};[this.az,this.el]=views[name]||views.default;this.zoom=1;this.viewName=name;this.render()}
  solidPass(id=false,reverse=false){
    const g=this.gl;g.useProgram(this.program);g.uniformMatrix4fv(this.loc.mvp,false,new Float32Array(this.mvp));g.uniform1i(this.loc.flat,id?1:0);
    g.enable(g.DEPTH_TEST);g.depthFunc(g.LESS);g.depthMask(true);g.disable(g.BLEND);g.disable(g.CULL_FACE);g.disable(g.DITHER);
    if(!id){g.enable(g.POLYGON_OFFSET_FILL);g.polygonOffset(1,1)}
    for(const o of (reverse?[...this.buffers].reverse():this.buffers)){this.bind(o.mesh);g.uniform3fv(this.loc.color,id?[o.id/255,0,0]:this.rgb(o.solid.color));g.drawArrays(g.TRIANGLES,0,o.count)}
    g.disable(g.POLYGON_OFFSET_FILL);
  }
  lineSegments(segments,color){
    const g=this.gl,arr=[];for(const [a,b] of segments)arr.push(...a,0,0,1,...b,0,0,1);
    const b=this.buffer(arr);this.bind(b);g.uniform1i(this.loc.flat,1);g.uniform3fv(this.loc.color,this.rgb(color));g.drawArrays(g.LINES,0,arr.length/6);g.deleteBuffer(b);
  }
  decorations(){
    const g=this.gl;g.depthFunc(g.LEQUAL);
    const ground=[];for(let k=-30;k<=30;k+=10){ground.push([[-30,k,-5.2],[30,k,-5.2]],[[k,-30,-5.2],[k,30,-5.2]])}this.lineSegments(ground,'#cbd2da');
    for(const o of this.buffers)this.lineSegments(o.solid.edges.map(([i,j])=>[o.solid.vertices_mm[i],o.solid.vertices_mm[j]]),'#354453');
    const ring=[],rc=this.scene.roi.center_mm,rr=this.scene.roi.semiaxes_xz_mm;for(let i=0;i<160;i++){let a=i*2*Math.PI/160,b=(i+1)*2*Math.PI/160;ring.push([[rc[0]+rr[0]*Math.cos(a),rc[1],rc[2]+rr[1]*Math.sin(a)],[rc[0]+rr[0]*Math.cos(b),rc[1],rc[2]+rr[1]*Math.sin(b)]])}this.lineSegments(ring,this.scene.roi.color);
    const axes=[[[-33,-33,-5],[34,-33,-5]],[[-33,-33,-5],[-33,34,-5]],[[-33,-33,-5],[-33,-33,22]]];this.lineSegments(axes,'#58697a');
    // Magnetization arrows sit on the near end, offset only for annotation.
    const yEnd=(this.eye[1]<0?-1:1)*(this.scene.depth_mm/2+.02);
    for(const o of this.buffers){const s=o.solid,d=s.magnetization_xyz;if(!d)continue;const c=[s.center_mm[0],yEnd,s.center_mm[2]],length=s.name.startsWith('mag_inner')?2:4;
      const a=c.map((v,i)=>v-d[i]*length/2),b=c.map((v,i)=>v+d[i]*length/2),perp=[-d[2],0,d[0]],h=.6;
      this.lineSegments([[a,b],[b,b.map((v,i)=>v-.9*d[i]+h*perp[i])],[b,b.map((v,i)=>v-.9*d[i]-h*perp[i])]],'#253348');}
  }
  labels(){
    const ctx=this.overlay.getContext('2d');ctx.clearRect(0,0,this.overlay.width,this.overlay.height);ctx.font='14px Segoe UI, sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';
    const label=(p,text,color='#26384b',box=true)=>{const [x,y]=this.project(p);ctx.font='14px Segoe UI, sans-serif';if(box){const w=ctx.measureText(text).width+10;ctx.fillStyle='#ffffffed';ctx.fillRect(x-w/2,y-11,w,22)}ctx.fillStyle=color;ctx.fillText(text,x,y)};
    label([38,-33,-5],'x [mm]');label([-33,39,-5],'y [mm]');label([-33,-33,25],'z [mm]');
    for(const k of [-30,-10,10,30]){label([k,-35,-5],String(k),'#596879');label([-35,k,-5],String(k),'#596879')}
    const c=this.scene.roi.center_mm;label([c[0],c[1],c[2]+4],`ROI section: y = ${c[1]}`,'#087e82');
    for(const o of this.buffers){const s=o.solid;if(s.name==='steel')continue;const y=(this.eye[1]<0?-1:1)*this.scene.depth_mm/2;label([s.center_mm[0],y,s.center_mm[2]+1.2],s.label);}
  }
  render(){
    const g=this.gl,r=this.canvas.getBoundingClientRect();this.canvas.width=Math.round(r.width);this.canvas.height=Math.round(r.height);this.overlay.width=this.canvas.width;this.overlay.height=this.canvas.height;
    this.matrix();g.bindFramebuffer(g.FRAMEBUFFER,null);g.viewport(0,0,this.canvas.width,this.canvas.height);g.clearColor(.975,.98,.986,1);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);this.solidPass();this.decorations();this.labels();
    const el=document.getElementById('view-name');if(el)el.textContent=`${this.viewName} · azimuth ${this.az.toFixed(0)}° / elevation ${this.el.toFixed(0)}°`;
  }
  idImage(reverse=false){
    const g=this.gl,w=this.canvas.width,h=this.canvas.height,fb=g.createFramebuffer(),tex=g.createTexture(),rb=g.createRenderbuffer();
    g.bindTexture(g.TEXTURE_2D,tex);g.texImage2D(g.TEXTURE_2D,0,g.RGBA8,w,h,0,g.RGBA,g.UNSIGNED_BYTE,null);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.NEAREST);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAG_FILTER,g.NEAREST);
    g.bindRenderbuffer(g.RENDERBUFFER,rb);g.renderbufferStorage(g.RENDERBUFFER,g.DEPTH_COMPONENT24,w,h);g.bindFramebuffer(g.FRAMEBUFFER,fb);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,tex,0);g.framebufferRenderbuffer(g.FRAMEBUFFER,g.DEPTH_ATTACHMENT,g.RENDERBUFFER,rb);
    if(g.checkFramebufferStatus(g.FRAMEBUFFER)!==g.FRAMEBUFFER_COMPLETE)throw Error('Depth QA framebuffer incomplete');g.viewport(0,0,w,h);g.clearColor(0,0,0,1);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);this.solidPass(true,reverse);
    const pixels=new Uint8Array(w*h*4);g.readPixels(0,0,w,h,g.RGBA,g.UNSIGNED_BYTE,pixels);
    g.bindFramebuffer(g.FRAMEBUFFER,null);g.deleteFramebuffer(fb);g.deleteTexture(tex);g.deleteRenderbuffer(rb);return pixels;
  }
  rayID(px,py){
    // Independent CPU ray/triangle intersection, excluding edge-tie samples.
    const w=this.canvas.width,h=this.canvas.height,halfH=47/this.zoom,halfW=halfH*w/h,{x,y,z}=this.cameraAxes;
    const sx=(2*(px+.5)/w-1)*halfW,sy=(2*(py+.5)/h-1)*halfH;
    const origin=this.eye.map((v,i)=>v+sx*x[i]+sy*y[i]),dir=z.map(v=>-v);let best=Infinity,id=0,margin=1;
    for(const o of this.buffers){const v=o.solid.vertices_mm,tri=o.solid.triangle_indices;for(let i=0;i<tri.length;i+=3){const a=v[tri[i]],e1=this.sub(v[tri[i+1]],a),e2=this.sub(v[tri[i+2]],a),p=this.cross(dir,e2),det=this.dot(e1,p);if(Math.abs(det)<1e-10)continue;const s=this.sub(origin,a),u=this.dot(s,p)/det,q=this.cross(s,e1),vv=this.dot(dir,q)/det,t=this.dot(e2,q)/det;if(u<0||vv<0||u+vv>1||t<0)continue;if(t<best-1e-6){best=t;id=o.id;margin=Math.min(u,vv,1-u-vv)}}}
    return {id,edgeMargin:margin};
  }
  qa(){
    const a=this.idImage(false),b=this.idImage(true),w=this.canvas.width,h=this.canvas.height;let changed=0;const visible={};
    for(let i=0;i<a.length;i+=4){if(a[i]!==b[i])changed++;if(a[i])visible[a[i]]=(visible[a[i]]||0)+1;}
    let checked=0,mismatch=0;const examples=[];
    for(let y=3;y<h;y+=17)for(let x=5;x<w;x+=17){const cpu=this.rayID(x,y);if(cpu.id&&cpu.edgeMargin<.015)continue;checked++;const gpu=a[4*(y*w+x)];if(cpu.id!==gpu){mismatch++;if(examples.length<10)examples.push({x,y,cpu:cpu.id,gpu});}}
    const ext=this.gl.getExtension('WEBGL_debug_renderer_info');const q={view:this.viewName,width:w,height:h,depthBits:this.gl.getParameter(this.gl.DEPTH_BITS),depthTest:this.gl.isEnabled(this.gl.DEPTH_TEST),blend:this.gl.isEnabled(this.gl.BLEND),
      opaqueDrawOrderChangedPixels:changed,rayComparedPixels:checked,rayMismatchPixels:mismatch,examples,visibleSolidPixels:Object.fromEntries(this.buffers.map(o=>[o.solid.name,visible[o.id]||0])),
      renderer:ext?this.gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):this.gl.getParameter(this.gl.RENDERER),
      scope:'Opaque solid pass only; CPU triangle ray checks skip near-edge samples. Labels/arrows are annotations; ROI is a curve, not a volume.'};
    this.render();return q;
  }
}
window.DepthSolidViewer=DepthSolidViewer;
