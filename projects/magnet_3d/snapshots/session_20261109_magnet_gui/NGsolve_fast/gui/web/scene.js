import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {TransformControls} from 'three/addons/controls/TransformControls.js';

function prismGeometry(points, interval) {
  const shape = new THREE.Shape(points.map(p=>new THREE.Vector2(p[0],p[1])));
  const geometry = new THREE.ExtrudeGeometry(shape,{depth:interval[1]-interval[0],bevelEnabled:false,curveSegments:64,steps:1});
  const pos=geometry.attributes.position;
  for(let i=0;i<pos.count;i++){const x=pos.getX(i),z=pos.getY(i),y=pos.getZ(i)+interval[0];pos.setXYZ(i,x,y,z);}
  // Swapping extrusion axes changes handedness; reverse each triangle.
  for(let i=0;i<pos.count;i+=3){const a=new THREE.Vector3().fromBufferAttribute(pos,i);const c=new THREE.Vector3().fromBufferAttribute(pos,i+2);pos.setXYZ(i,c.x,c.y,c.z);pos.setXYZ(i+2,a.x,a.y,a.z);}
  geometry.computeVertexNormals();return geometry;
}
export function geometryParts(g) {
  if(g.kind==='union')return (g.parts||[]).flatMap(geometryParts);
  const interval=g.y_interval_mm||[-30,30];
  if(g.kind==='cylinder'){
    const geometry=new THREE.CylinderGeometry(g.radius_mm,g.radius_mm,interval[1]-interval[0],64,1,false);
    geometry.translate(g.center_xz_mm[0],(interval[0]+interval[1])/2,g.center_xz_mm[1]);return [geometry];
  }
  if(g.kind==='arc_support'){
    const R=g.radius_mm,T=g.thickness_mm,a=g.alpha_rad,b=Math.asin(T/R),side=g.side||1,x=g.pivot_x_mm,z=g.z_offset_mm||0;
    const points=[[x,z]];for(let i=0;i<=64;i++){const t=a+(b-a)*i/64;points.push([x+side*R*Math.cos(t),z-R*Math.sin(t)]);}points.push([x,z-T]);
    return [prismGeometry(points,interval)];
  }
  return [prismGeometry(g.vertices_mm||[[-2,-2],[2,-2],[2,2],[-2,2]],interval)];
}
function rawBounds(g){
 if(g.kind==='union'){const box=new THREE.Box3();for(const p of g.parts||[])box.union(rawBounds(p));return box;}
 const [lo,hi]=g.y_interval_mm;let min,max;
 if(g.kind==='cylinder'){const [x,z]=g.center_xz_mm,r=g.radius_mm;min=[x-r,lo,z-r];max=[x+r,hi,z+r];}
 else if(g.kind==='arc_support'){const R=g.radius_mm,T=g.thickness_mm,a=g.alpha_rad,b=Math.asin(T/R),x=g.pivot_x_mm,z=g.z_offset_mm||0,side=g.side||1,xs=[x,x+side*R*Math.cos(a),x+side*R*Math.cos(b)];min=[Math.min(...xs),lo,z-T];max=[Math.max(...xs),hi,z];}
 else{const p=g.vertices_mm;min=[Math.min(...p.map(v=>v[0])),lo,Math.min(...p.map(v=>v[1]))];max=[Math.max(...p.map(v=>v[0])),hi,Math.max(...p.map(v=>v[1]))];}
 return new THREE.Box3(new THREE.Vector3(...min),new THREE.Vector3(...max));
}
export function bodyBounds(body){return rawBounds(body.geometry);}
function textSprite(text,color){const canvas=document.createElement('canvas');canvas.width=128;canvas.height=64;const c=canvas.getContext('2d');c.font='bold 32px Segoe UI';c.fillStyle=color;c.textAlign='center';c.fillText(text,64,43);const texture=new THREE.CanvasTexture(canvas);const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:texture,transparent:true,depthTest:false}));sprite.scale.set(5,2.5,1);return sprite;}
function dispose(root){root.traverse(o=>{o.geometry?.dispose();if(o.material){for(const m of Array.isArray(o.material)?o.material:[o.material])m.dispose();}});}

export class MagnetScene {
  constructor(container,onSelect,onMove){
    this.container=container;this.onSelect=onSelect;this.onMove=onMove;this.selected=null;this.groups=new Map();this.hidden=new Set();this.problemIds=new Set();this.settings={arrows:true,roi:true,transparent:false};
    this.scene=new THREE.Scene();this.camera=new THREE.PerspectiveCamera(36,1,.1,3000);this.camera.up.set(0,0,1);
    this.renderer=new THREE.WebGLRenderer({antialias:true,alpha:true,powerPreference:'high-performance'});this.renderer.setPixelRatio(Math.min(devicePixelRatio,2));this.renderer.setClearColor(0,0);this.renderer.localClippingEnabled=true;this.renderer.outputColorSpace=THREE.SRGBColorSpace;container.prepend(this.renderer.domElement);
    this.controls=new OrbitControls(this.camera,this.renderer.domElement);this.controls.enableDamping=true;this.controls.dampingFactor=.08;this.controls.minDistance=5;this.controls.maxDistance=1500;
    this.scene.add(new THREE.HemisphereLight(0xd5eaff,0x263643,2.4));const l=new THREE.DirectionalLight(0xffffff,2.1);l.position.set(-80,-90,160);this.scene.add(l);const fill=new THREE.DirectionalLight(0xb0e8e6,1.3);fill.position.set(80,70,60);this.scene.add(fill);
    this.model=new THREE.Group();this.arrows=new THREE.Group();this.decoration=new THREE.Group();this.roi=new THREE.Group();this.scene.add(this.model,this.arrows,this.decoration,this.roi);
    this.clipPlane=new THREE.Plane(new THREE.Vector3(0,-1,0),0);
    this.transform=new TransformControls(this.camera,this.renderer.domElement);this.transform.setMode('translate');this.transform.setSize(.65);this.scene.add(this.transform.getHelper());
    this.transform.addEventListener('dragging-changed',e=>{this.controls.enabled=!e.value;});
    this.transform.addEventListener('objectChange',()=>{const group=this.transform.object;if(group?.userData.arrow)group.userData.arrow.position.copy(group.position);});
    this.transform.addEventListener('mouseUp',()=>{const group=this.transform.object;if(!group)return;const delta=group.position.clone().sub(group.userData.origin).toArray();group.position.copy(group.userData.origin);group.userData.arrow?.position.copy(group.position);if(delta.some(v=>Math.abs(v)>1e-5))this.onMove?.(group.userData.bodyId,delta);});
    const ray=new THREE.Raycaster(),p=new THREE.Vector2();let down;
    this.renderer.domElement.addEventListener('pointerdown',e=>{down=[e.clientX,e.clientY];});
    this.renderer.domElement.addEventListener('pointerup',e=>{if(!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>4||this.transform.axis)return;const rect=this.renderer.domElement.getBoundingClientRect();p.set((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1);ray.setFromCamera(p,this.camera);const hits=ray.intersectObjects(this.model.children,true).filter(h=>h.object.isMesh&&h.object.visible&&!this.hidden.has(h.object.userData.bodyId));if(hits.length)this.onSelect(hits[0].object.userData.bodyId);});
    this.resizeObserver=new ResizeObserver(()=>this.resize());this.resizeObserver.observe(container);this.resize();this.renderer.setAnimationLoop(()=>{this.controls.update();this.renderer.render(this.scene,this.camera);});
  }
  resize(){const w=this.container.clientWidth,h=this.container.clientHeight;if(w<2||h<2)return;this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.renderer.setSize(w,h,false);}
  setProject(project,reset=false){this.project=project;this.transform.detach();for(const root of [this.model,this.arrows,this.decoration,this.roi]){dispose(root);root.clear();}this.groups.clear();const box=new THREE.Box3();
    for(const body of project.bodies){const group=new THREE.Group();group.userData.bodyId=body.id;const isYoke=body.role==='yoke',bounds=bodyBounds(body),center=bounds.getCenter(new THREE.Vector3());group.position.copy(center);group.userData.origin=center.clone();
      for(const geometry of geometryParts(body.geometry)){geometry.translate(-center.x,-center.y,-center.z);const material=new THREE.MeshStandardMaterial({color:isYoke?0x647f8d:0x64b9b7,metalness:isYoke?.4:.16,roughness:.55,transparent:isYoke&&this.settings.transparent,opacity:isYoke&&this.settings.transparent?.25:1,side:THREE.DoubleSide,clippingPlanes:this.clipEnabled?[this.clipPlane]:[]});const mesh=new THREE.Mesh(geometry,material);mesh.userData.bodyId=body.id;group.add(mesh);const edges=new THREE.LineSegments(new THREE.EdgesGeometry(geometry,22),new THREE.LineBasicMaterial({color:isYoke?0x364d5a:0x233e43,transparent:true,opacity:.75,clippingPlanes:this.clipEnabled?[this.clipPlane]:[]}));group.add(edges);}
      group.visible=!this.hidden.has(body.id)&&body.visible!==false;this.groups.set(body.id,group);this.model.add(group);box.expandByObject(group);
      const br=body.magnetization?.Br_T;if(br&&body.role==='magnet'){const dir=new THREE.Vector3(...br);if(dir.length()>0){const size=bounds.getSize(new THREE.Vector3());const length=Math.min(8,Math.max(3.2,Math.min(size.x,size.z)*.9));const arrow=new THREE.ArrowHelper(dir.normalize(),center,length,0xf8b75d,length*.28,length*.15);arrow.userData.bodyId=body.id;arrow.visible=group.visible;group.userData.arrow=arrow;this.arrows.add(arrow);}}
    }
    const r=project.roi;if(r){const d=r.full_dimensions_mm||[15,15,3],center=r.center_mm||[0,0,35];const geom=new THREE.SphereGeometry(1,48,24);const mat=new THREE.MeshBasicMaterial({color:0xf9b250,transparent:true,opacity:.12,depthWrite:false,side:THREE.DoubleSide});const mesh=new THREE.Mesh(geom,mat);mesh.scale.set(d[0]/2,Math.max(.02,d[1]/2),d[2]/2);mesh.position.set(...center);this.roi.add(mesh);const lines=new THREE.LineSegments(new THREE.WireframeGeometry(new THREE.SphereGeometry(1,24,12)),new THREE.LineBasicMaterial({color:0xf3b566,transparent:true,opacity:.35}));lines.scale.copy(mesh.scale);lines.position.copy(mesh.position);this.roi.add(lines);box.expandByObject(mesh);}
    this.arrows.visible=this.settings.arrows;this.roi.visible=this.settings.roi;this.box=box;const sz=box.getSize(new THREE.Vector3()),c=box.getCenter(new THREE.Vector3()),extent=Math.ceil(Math.max(sz.x,sz.y)/20)*20+20;
    const grid=new THREE.GridHelper(extent,Math.round(extent/10),0x465464,0x2a3541);grid.rotation.x=Math.PI/2;grid.position.set(c.x,c.y,box.min.z-.8);grid.material.transparent=true;grid.material.opacity=.52;this.decoration.add(grid);
    const axisOrigin=new THREE.Vector3(box.min.x-5,box.min.y-5,box.min.z);[[[1,0,0],0xe4887c,'X','#e4887c'],[[0,1,0],0x83c6a5,'Y','#83c6a5'],[[0,0,1],0x81aef2,'Z','#81aef2']].forEach(([d,col,label,css])=>{const arrow=new THREE.ArrowHelper(new THREE.Vector3(...d),axisOrigin,10,col,1.6,.8);this.decoration.add(arrow);const sprite=textSprite(label,css);sprite.position.copy(axisOrigin).addScaledVector(new THREE.Vector3(...d),13);this.decoration.add(sprite);});
    if(reset)this.view('iso');this.select(this.selected);this.highlightProblems(this.problemIds);
  }
  view(name){if(!this.box)return;const center=this.box.getCenter(new THREE.Vector3()),size=this.box.getSize(new THREE.Vector3()),range=Math.max(size.x,size.y,size.z,30);const distance=range/(2*Math.tan(THREE.MathUtils.degToRad(this.camera.fov/2)))*1.15;const direction={iso:[1.35,-1.8,1.05],front:[0,-1,.001],top:[.001,0,1],side:[1,0,.001]}[name]||[1.35,-1.8,1.05];this.camera.position.copy(center).addScaledVector(new THREE.Vector3(...direction).normalize(),distance);this.controls.target.copy(center);this.camera.near=.1;this.camera.far=Math.max(3000,distance*10);this.camera.updateProjectionMatrix();this.controls.update();}
  select(id){this.selected=id;this.transform.detach();this.groups.forEach((group,key)=>{group.traverse(o=>{if(o.isMesh){o.material.emissive.set(key===id?0xb15f15:this.problemIds.has(key)?0x7d2028:0x000000);o.material.emissiveIntensity=key===id?.38:.3;}});});const body=this.project?.bodies.find(b=>b.id===id),group=this.groups.get(id);if(group&&body&&!body.fixed&&group.visible){this.transform.attach(group);}}
  highlightProblems(ids){this.problemIds=new Set(ids);this.select(this.selected);}
  setVisible(id,visible){visible?this.hidden.delete(id):this.hidden.add(id);const g=this.groups.get(id);if(g)g.visible=visible;this.arrows.children.forEach(a=>{if(a.userData.bodyId===id)a.visible=visible;});this.select(this.selected);}
  setOptions(options){Object.assign(this.settings,options);this.arrows.visible=this.settings.arrows;this.roi.visible=this.settings.roi;this.groups.forEach((group,id)=>{const body=this.project.bodies.find(b=>b.id===id);if(body?.role==='yoke')group.traverse(o=>{if(o.isMesh){o.material.transparent=this.settings.transparent;o.material.opacity=this.settings.transparent?.25:1;}});});}
  clip(enabled,value){this.clipEnabled=enabled;this.clipPlane.constant=value;this.model.traverse(o=>{if(o.material){o.material.clippingPlanes=enabled?[this.clipPlane]:[];o.material.needsUpdate=true;}});}
}
