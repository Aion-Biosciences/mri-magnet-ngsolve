import * as THREE from 'three';
import {MagnetScene} from './scene.js';
import {rfFieldValues,rfFieldColor} from './rf_field.js';

const mm=x=>x*1000;
const point=p=>new THREE.Vector3(...p.map(mm));
function dispose(group){group.traverse(o=>{o.geometry?.dispose();for(const m of o.material?(Array.isArray(o.material)?o.material:[o.material]):[])m.dispose();});group.clear();}
function validPath(path){return Array.isArray(path)&&path.length>=2&&path.every(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite));}
export function ribbonGeometry(path,width,height) {
  const vertices=[],indices=[];
  for(let i=0;i<path.length;i++){
    const before=path[Math.max(0,i-1)],after=path[Math.min(path.length-1,i+1)],dx=after[0]-before[0],dy=after[1]-before[1],len=Math.hypot(dx,dy)||1;
    const nx=-dy/len*width/2,ny=dx/len*width/2,[x,y,z]=path[i];
    vertices.push(x+nx,y+ny,z-height/2,x-nx,y-ny,z-height/2,x-nx,y-ny,z+height/2,x+nx,y+ny,z+height/2);
    if(i<path.length-1)for(let side=0;side<4;side++){const a=i*4+side,b=i*4+(side+1)%4,c=b+4,d=a+4;indices.push(a,b,d,b,c,d);}
  }
  const end=(path.length-1)*4;indices.push(0,2,1,0,3,2,end,end+1,end+2,end,end+2,end+3);
  const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));geometry.setIndex(indices);geometry.computeVertexNormals();return geometry;
}
class PolylineCurve extends THREE.Curve {
  constructor(points){super();this.points=points;this.lengths=[0];for(let i=1;i<points.length;i++)this.lengths.push(this.lengths.at(-1)+points[i].distanceTo(points[i-1]));}
  getPoint(t,target=new THREE.Vector3()){
    const distance=Math.max(0,Math.min(1,t))*this.lengths.at(-1);let lo=1,hi=this.lengths.length-1;
    while(lo<hi){const mid=(lo+hi)>>1;if(this.lengths[mid]<distance)lo=mid+1;else hi=mid;}
    const i=lo,span=this.lengths[i]-this.lengths[i-1];return target.copy(this.points[i-1]).lerp(this.points[i],span?(distance-this.lengths[i-1])/span:0);
  }
}
export function buildRFOverlay(geometry) {
  const group=new THREE.Group();group.name='rf-design-conductors';
  if(!geometry)return group;
  const colors=[0xf0ae64,0xe0bf78,0xc99465,0xffd59a];
  for(const c of geometry.conductors||[]){
    if(!validPath(c.path_m))continue;
    const path=c.path_m.map(p=>p.map(mm)),s=c.section||{},rectangle=s.kind==='rectangle';
    let shape;
    if(rectangle&&s.width_m>0&&s.height_m>0){
      if(path.length===2&&Math.hypot(path[1][0]-path[0][0],path[1][1]-path[0][1])<1e-8&&Math.abs(path[1][2]-path[0][2])>1e-8){
        shape=new THREE.BoxGeometry(mm(s.height_m),mm(s.width_m),Math.abs(path[1][2]-path[0][2]));shape.translate(...path[0].map((x,i)=>(x+path[1][i])/2));
      }else shape=ribbonGeometry(path,mm(s.width_m),mm(s.height_m));
    }
    else if(s.diameter_m>0)shape=new THREE.TubeGeometry(new PolylineCurve(path.map(p=>new THREE.Vector3(...p))),Math.min(1800,Math.max(12,path.length*2)),mm(s.diameter_m)/2,8,false);
    if(!shape)continue;
    const mesh=new THREE.Mesh(shape,new THREE.MeshStandardMaterial({color:colors[(c.layer||0)%colors.length],metalness:.55,roughness:.35,side:THREE.DoubleSide}));mesh.userData.rfConductor=c.id;group.add(mesh);
    const wire=new THREE.Line(new THREE.BufferGeometry().setFromPoints(path.map(p=>new THREE.Vector3(...p))),new THREE.LineBasicMaterial({color:0xffdcaf,transparent:true,opacity:.4}));wire.userData.rfPath=c.id;group.add(wire);
  }
  for(const substrate of geometry.substrates||[]){
    if(!substrate.center_m||!substrate.size_m)continue;
    const mesh=new THREE.Mesh(new THREE.BoxGeometry(...substrate.size_m.map(mm)),new THREE.MeshStandardMaterial({color:0x42776a,transparent:true,opacity:.22,depthWrite:false,side:THREE.DoubleSide}));mesh.position.copy(point(substrate.center_m));mesh.userData.rfSubstrate=substrate.id;group.add(mesh);
  }
  for(const terminal of geometry.terminals||[]){
    if(!terminal.position_m)continue;
    const mesh=new THREE.Mesh(new THREE.SphereGeometry(.24,12,8),new THREE.MeshBasicMaterial({color:terminal.id==='port_2'?0xb6d7ff:0xffdb8b}));mesh.position.copy(point(terminal.position_m));mesh.userData.rfTerminal=terminal.id;group.add(mesh);
  }
  for(const body of geometry.finished_bodies||[]){
    if(!(body.additional_cu_m>0)||!body.bounds_m)continue;
    const [lo,hi]=body.bounds_m,box=new THREE.BoxGeometry(...hi.map((v,k)=>mm(v-lo[k])));
    const edges=new THREE.LineSegments(new THREE.EdgesGeometry(box),new THREE.LineDashedMaterial({color:0xd79559,transparent:true,opacity:.5,dashSize:.3,gapSize:.3}));edges.position.set(...hi.map((v,k)=>mm((v+lo[k])/2)));edges.computeLineDistances();edges.userData.rfCoatingEnvelope=body.body_id;group.add(edges);box.dispose();
  }
  if(geometry.bounds_m&&Number.isFinite(geometry.support_plane_z_m)){
    const [lo,hi]=geometry.bounds_m,x=(lo[0]+hi[0])*500,y=(lo[1]+hi[1])*500,z=mm(geometry.support_plane_z_m);
    const plane=new THREE.PlaneGeometry(Math.max(1,mm(hi[0]-lo[0])+2),Math.max(1,mm(hi[1]-lo[1])+2));
    const mesh=new THREE.Mesh(plane,new THREE.MeshBasicMaterial({color:0x75bde9,transparent:true,opacity:.025,depthWrite:false,side:THREE.DoubleSide}));mesh.position.set(x,y,z);group.add(mesh);
    const edges=new THREE.LineSegments(new THREE.EdgesGeometry(plane),new THREE.LineDashedMaterial({color:0x75bde9,transparent:true,opacity:.6,dashSize:.5,gapSize:.4}));edges.position.copy(mesh.position);edges.computeLineDistances();group.add(edges);
  }
  return group;
}
export function rfHandlePositions(geometry,design) {
  if(!geometry||!design)return null;
  const center=(geometry.handles?.center_m||geometry.center_m||[...design.coil.center_xy_m,geometry.support_plane_z_m||0]).map(mm);
  const radius=mm(design.coil.inner_diameter_m)/2,outer=mm(geometry.summary?.outer_diameter_m||design.coil.inner_diameter_m)/2;
  return {center,xy:[center[0],center[1],center[2]+.6],height:[center[0]-outer-2,center[1],center[2]+2],diameter:[center[0]+radius,center[1],center[2]+.6]};
}
export class RFScene extends MagnetScene {
  constructor(container,onChange){
    super(container,()=>{});this.onRFChange=onChange;this.handleOverlay=new THREE.Group();this.rfCoatingOverlay=new THREE.Group();this.scene.add(this.handleOverlay,this.rfCoatingOverlay);this.handlesVisible=true;this.active=false;
    this.rfFieldOverlay=new THREE.Group();this.scene.add(this.rfFieldOverlay);
    this.rfFieldLegend=document.createElement('div');this.rfFieldLegend.className='rf-field-legend hidden';container.append(this.rfFieldLegend);
    this.rfRay=new THREE.Raycaster();this.rfPointer=new THREE.Vector2();
    const canvas=this.renderer.domElement;
    canvas.addEventListener('pointerdown',event=>this.rfDown(event),true);
    canvas.addEventListener('pointermove',event=>this.rfMove(event),true);
    canvas.addEventListener('pointerup',event=>this.rfUp(event),true);
    canvas.addEventListener('pointercancel',event=>this.rfUp(event,true),true);
    this.setActive(false);
  }
  setActive(active){this.active=active;this.renderer.setAnimationLoop(active?()=>{this.controls.update();this.renderer.render(this.scene,this.camera);}:null);if(active)this.resize();}
  setRFField(preview,options={}){
    dispose(this.rfFieldOverlay);this.rfFieldLegend.classList.add('hidden');
    if(!preview)return;
    const data=rfFieldValues(preview,options),positions=data.points.flatMap(p=>p.map(mm)),colors=data.values.flatMap(v=>v===null?[0,0,0]:rfFieldColor(v,data.bounds)),indices=[];
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));geometry.setAttribute('color',new THREE.Float32BufferAttribute(colors,3));
    if(data.cloud){
      geometry.setIndex(data.validMask.flatMap((valid,index)=>valid?[index]:[]));
      this.rfFieldOverlay.add(new THREE.Points(geometry,new THREE.PointsMaterial({vertexColors:true,size:.4,sizeAttenuation:true,depthTest:false,transparent:true,opacity:.95})));
    }else{
      const [rows,cols]=data.shape;
      for(let y=0;y<rows-1;y++)for(let x=0;x<cols-1;x++){const a=y*cols+x,b=a+1,c=a+cols,d=c+1;for(const triangle of [[a,b,d],[a,d,c]])if(triangle.every(i=>data.validMask[i]))indices.push(...triangle);}
      geometry.setIndex(indices);
      this.rfFieldOverlay.add(new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({vertexColors:true,side:THREE.DoubleSide,transparent:true,opacity:.86,depthWrite:false})));
      const length=Math.max(1,Math.abs(positions[(cols-1)*3]-positions[0]))/cols*2.4;
      const peak=Math.max(...data.vectors.filter(v=>v!==null).map(v=>Math.hypot(...v)),1e-30);
      for(let row=0;row<rows;row+=3)for(let col=0;col<cols;col+=3){const i=row*cols+col;if(!data.validMask[i])continue;const v=new THREE.Vector3(...data.vectors[i]),m=v.length();if(m<peak*1e-6)continue;
        const arrow=new THREE.ArrowHelper(v.normalize(),point(data.points[i]),length*m/peak,0xf2f7ff,length*.22,length*.12);this.rfFieldOverlay.add(arrow);
      }
    }
    this.rfFieldLegend.classList.remove('hidden');
    this.rfFieldLegend.textContent=`${data.label} [${data.unit}] · ${data.bounds.map(x=>Number(x).toPrecision(3)).join(' ～ ')} · ${(preview.frequency_hz/1e6).toFixed(5)} MHz\n${data.cloud?data.note:'保存した複素RF場の補間表示 · 矢印は指定位相の実部'} · 1 A RMS換算${data.excludedPoints?`\n解析領域外・除外された金属内部など ${data.excludedPoints} 点を非表示（磁場ゼロではありません）`:''}`;
  }
  setSavedProject(project,reset=false){if(!project)return;const key=JSON.stringify([project.source,project.bodies,project.roi]);if(key!==this.sourceKey){this.sourceKey=key;this.setProject(project,true);this.setOptions({lattice:false,arrows:false,roi:true});}else if(reset)this.view('iso');}
  setRFDesign(geometry,design){
    if(this.drag){this.pendingRF=[geometry,design];return;}
    this.rfGeometry=geometry;this.rfDesign=design?structuredClone(design):null;dispose(this.rfOverlay);dispose(this.rfCoatingOverlay);const overlay=buildRFOverlay(geometry);for(const child of [...overlay.children])if(child.userData.rfCoatingEnvelope)this.rfCoatingOverlay.add(child);this.rfOverlay.add(overlay);this.rfOverlay.position.set(0,0,0);this.buildHandles();
    if(this.modelBox){this.box=this.modelBox.clone();this.box.expandByObject(this.rfOverlay);}
  }
  buildHandles(){
    dispose(this.handleOverlay);this.handleOverlay.position.set(0,0,0);this.handleOverlay.visible=this.handlesVisible;
    const positions=rfHandlePositions(this.rfGeometry,this.rfDesign);if(!positions)return;
    for(const [kind,color] of [['xy',0x76cfef],['height',0x92de9d],['diameter',0xffb758]]){
      const mesh=new THREE.Mesh(new THREE.SphereGeometry(.65,16,12),new THREE.MeshBasicMaterial({color,depthTest:false,transparent:true,opacity:.95}));mesh.renderOrder=20;mesh.position.set(...positions[kind]);mesh.userData.rfHandle=kind;this.handleOverlay.add(mesh);
      const start=kind==='height'?[positions.height[0],positions.height[1],positions.center[2]-2]:positions.center;
      const line=new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...start),new THREE.Vector3(...positions[kind])]),new THREE.LineBasicMaterial({color,depthTest:false,transparent:true,opacity:.7}));line.renderOrder=19;this.handleOverlay.add(line);
    }
  }
  setHandlesVisible(visible){this.handlesVisible=visible;this.handleOverlay.visible=visible;}
  fitCoil(){const box=new THREE.Box3().setFromObject(this.rfOverlay);if(!box.isEmpty()){if(this.project?.roi){const r=this.project.roi,c=new THREE.Vector3(...r.center_mm);box.expandByPoint(c);}this.fitBounds(box,null,10);}}
  setRay(event){const r=this.renderer.domElement.getBoundingClientRect();this.rfPointer.set((event.clientX-r.left)/r.width*2-1,-(event.clientY-r.top)/r.height*2+1);this.scene.updateMatrixWorld(true);this.rfRay.setFromCamera(this.rfPointer,this.camera);}
  rfDown(event){
    if(event.button!==0||!this.handlesVisible||!this.rfDesign||!this.rfGeometry)return;
    this.setRay(event);const hit=this.rfRay.intersectObjects(this.handleOverlay.children).find(x=>x.object.userData.rfHandle);if(!hit)return;
    const kind=hit.object.userData.rfHandle,origin=hit.object.position.clone(),normal=new THREE.Vector3(0,0,1);
    if(kind==='height'){normal.subVectors(this.camera.position,origin);normal.z=0;if(normal.lengthSq()<1e-6)normal.set(0,-1,0);normal.normalize();}
    const plane=new THREE.Plane().setFromNormalAndCoplanarPoint(normal,origin),start=this.rfRay.ray.intersectPlane(plane,new THREE.Vector3());if(!start)return;
    this.drag={kind,plane,start,design:structuredClone(this.rfDesign),object:hit.object,origin,patch:null};this.controls.enabled=false;this.renderer.domElement.setPointerCapture(event.pointerId);event.preventDefault();event.stopImmediatePropagation();
  }
  rfMove(event){
    if(!this.drag)return;event.preventDefault();event.stopImmediatePropagation();this.setRay(event);const world=this.rfRay.ray.intersectPlane(this.drag.plane,new THREE.Vector3());if(!world)return;
    const delta=world.clone().sub(this.drag.start),coil=this.drag.design.coil;
    if(this.drag.kind==='xy'){
      this.drag.patch={center_xy_m:[coil.center_xy_m[0]+delta.x/1000,coil.center_xy_m[1]+delta.y/1000]};this.rfOverlay.position.set(delta.x,delta.y,0);this.handleOverlay.position.set(delta.x,delta.y,0);
    }else if(this.drag.kind==='height'){
      const lift=Math.max(0,coil.lift_m+delta.z/1000),dz=(lift-coil.lift_m)*1000;this.drag.patch={lift_m:lift};this.rfOverlay.position.set(0,0,dz);this.handleOverlay.position.set(0,0,dz);
    }else{
      const value=Math.max(.0001,coil.inner_diameter_m+2*delta.x/1000);this.drag.patch={inner_diameter_m:value};this.drag.object.position.x=this.drag.origin.x+(value-coil.inner_diameter_m)*500;
    }
    // Keep the last validated shape until release; the colored handle is the proposed dimension.
  }
  rfUp(event,cancel=false){
    if(!this.drag)return;event.preventDefault();event.stopImmediatePropagation();const patch=this.drag.patch;this.drag=null;this.controls.enabled=true;
    if(this.renderer.domElement.hasPointerCapture(event.pointerId))this.renderer.domElement.releasePointerCapture(event.pointerId);
    if(this.pendingRF){const pending=this.pendingRF;this.pendingRF=null;this.setRFDesign(...pending);}else this.setRFDesign(this.rfGeometry,this.rfDesign);
    if(!cancel&&patch)this.onRFChange?.(patch);
  }
}
