import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {buildArrayOverlay, bodySiteMap, visibleIntersection, createClickGesture} from './scene_selection.js';
import {installPoleColors, setPoleColors} from './pole_material.js';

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
    const R=g.radius_mm,T=g.thickness_mm,a=g.alpha_rad,b=Math.asin(Math.min(1,T/R)),side=g.side||1,x=g.pivot_x_mm,z=g.z_offset_mm||0;
    const points=[[x,z]];for(let i=0;i<=64;i++){const t=a+(b-a)*i/64;points.push([x+side*R*Math.cos(t),z-R*Math.sin(t)]);}if(T<R)points.push([x,z-T]);
    return [prismGeometry(points,interval)];
  }
  return [prismGeometry(g.vertices_mm||[[-2,-2],[2,-2],[2,2],[-2,2]],interval)];
}
function rawBounds(g){
 if(g.kind==='union'){const box=new THREE.Box3();for(const p of g.parts||[])box.union(rawBounds(p));return box;}
 const [lo,hi]=g.y_interval_mm;let min,max;
 if(g.kind==='cylinder'){const [x,z]=g.center_xz_mm,r=g.radius_mm;min=[x-r,lo,z-r];max=[x+r,hi,z+r];}
 else if(g.kind==='arc_support'){const R=g.radius_mm,T=g.thickness_mm,a=g.alpha_rad,b=Math.asin(Math.min(1,T/R)),x=g.pivot_x_mm,z=g.z_offset_mm||0,side=g.side||1,xs=[x,x+side*R*Math.cos(a),x+side*R*Math.cos(b)];if(a<0)xs.push(x+side*R);min=[Math.min(...xs),lo,z-Math.min(T,R)];max=[Math.max(...xs),hi,z+Math.max(0,-R*Math.sin(a))];}
 else{const p=g.vertices_mm;min=[Math.min(...p.map(v=>v[0])),lo,Math.min(...p.map(v=>v[1]))];max=[Math.max(...p.map(v=>v[0])),hi,Math.max(...p.map(v=>v[1]))];}
 return new THREE.Box3(new THREE.Vector3(...min),new THREE.Vector3(...max));
}
export function bodyBounds(body){return rawBounds(body.geometry);}
function textSprite(text,color){const canvas=document.createElement('canvas');canvas.width=128;canvas.height=64;const c=canvas.getContext('2d');c.font='bold 32px Segoe UI';c.fillStyle=color;c.textAlign='center';c.fillText(text,64,43);const texture=new THREE.CanvasTexture(canvas);const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:texture,transparent:true,depthTest:false}));sprite.scale.set(5,2.5,1);return sprite;}
function dispose(root){root.traverse(o=>{if(o.isInstancedMesh)o.dispose();o.geometry?.dispose();if(o.material){for(const m of Array.isArray(o.material)?o.material:[o.material]){m.map?.dispose();m.dispose();}}});}

export class MagnetScene {
  constructor(container,onSelect,options={}){
    this.container=container;this.onSelect=onSelect;this.selected=null;this.selectedSite=null;this.groups=new Map();this.hidden=new Set();this.problemIds=new Set();this.settings={arrows:true,roi:true,transparent:false,lattice:true,poles:false};
    this.arrayRecipe=null;this.bodyToSite=new Map();this.selectedBodyIds=new Set();this.setSelectionCallbacks(options);
    this.scene=new THREE.Scene();this.camera=new THREE.PerspectiveCamera(36,1,.1,3000);this.camera.up.set(0,0,1);
    this.renderer=new THREE.WebGLRenderer({antialias:true,alpha:true,powerPreference:'high-performance'});this.renderer.setPixelRatio(Math.min(devicePixelRatio,2));this.renderer.setClearColor(0,0);this.renderer.localClippingEnabled=true;this.renderer.outputColorSpace=THREE.SRGBColorSpace;container.prepend(this.renderer.domElement);
    this.controls=new OrbitControls(this.camera,this.renderer.domElement);this.controls.enableDamping=true;this.controls.dampingFactor=.08;this.controls.minDistance=5;this.controls.maxDistance=1500;
    this.scene.add(new THREE.HemisphereLight(0xd5eaff,0x263643,2.4));const l=new THREE.DirectionalLight(0xffffff,2.1);l.position.set(-80,-90,160);this.scene.add(l);const fill=new THREE.DirectionalLight(0xb0e8e6,1.3);fill.position.set(80,70,60);this.scene.add(fill);
    this.model=new THREE.Group();this.arrows=new THREE.Group();this.decoration=new THREE.Group();this.roi=new THREE.Group();this.arrayOverlay=new THREE.Group();this.rfOverlay=new THREE.Group();this.scene.add(this.model,this.arrows,this.decoration,this.roi,this.arrayOverlay,this.rfOverlay);
    this.clipPlane=new THREE.Plane(new THREE.Vector3(0,-1,0),0);
    const ray=new THREE.Raycaster(),p=new THREE.Vector2(),gesture=createClickGesture();
    this.renderer.domElement.addEventListener('pointerdown',e=>gesture.down(e));
    this.renderer.domElement.addEventListener('pointermove',e=>gesture.move(e));
    this.renderer.domElement.addEventListener('pointercancel',()=>gesture.cancel());
    this.renderer.domElement.addEventListener('pointerup',e=>{
      if(!gesture.up(e))return;
      const rect=this.renderer.domElement.getBoundingClientRect();if(!rect.width||!rect.height)return;
      p.set((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1);
      this.scene.updateMatrixWorld(true);ray.setFromCamera(p,this.camera);
      const hits=ray.intersectObjects([...this.model.children,...this.arrayOverlay.children],true);
      const hit=visibleIntersection(hits,{hidden:this.hidden,clipEnabled:this.clipEnabled,clipPlane:this.clipPlane});
      if(!hit)return;
      const marker=hit.object.userData.markerItems?.[hit.instanceId];
      if(marker){
        if(marker.siteId){this.setSiteSelection(marker.siteId);this.onSiteSelect?.(marker.siteId);}
        else this.onCellSelect?.({i:marker.i,j:marker.j});
        return;
      }
      const id=hit.object.userData.bodyId;if(!id)return;
      this.select(id);this.onSelect?.(id,{siteId:this.bodyToSite.get(id)||null});
    });
    this.resizeObserver=new ResizeObserver(()=>this.resize());this.resizeObserver.observe(container);this.resize();this.renderer.setAnimationLoop(()=>{this.controls.update();this.renderer.render(this.scene,this.camera);});
  }
  resize(){const w=this.container.clientWidth,h=this.container.clientHeight;if(w<2||h<2)return;this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.renderer.setSize(w,h,false);}
  setProject(project,reset=false){this.project=project;for(const root of [this.model,this.arrows,this.decoration,this.roi]){dispose(root);root.clear();}this.groups.clear();const box=new THREE.Box3();
    for(const body of project.bodies){const group=new THREE.Group();group.userData.bodyId=body.id;const isYoke=body.role==='yoke',bounds=bodyBounds(body),center=bounds.getCenter(new THREE.Vector3());group.position.copy(center);group.userData.origin=center.clone();
      for(const geometry of geometryParts(body.geometry)){geometry.translate(-center.x,-center.y,-center.z);const material=new THREE.MeshStandardMaterial({color:isYoke?0x647f8d:0x64b9b7,metalness:isYoke?.4:.16,roughness:.55,transparent:isYoke&&this.settings.transparent,opacity:isYoke&&this.settings.transparent?.25:1,side:THREE.DoubleSide,clippingPlanes:this.clipEnabled?[this.clipPlane]:[]});if(body.role==='magnet')installPoleColors(material,body.magnetization?.Br_T,this.settings.poles);const mesh=new THREE.Mesh(geometry,material);mesh.userData.bodyId=body.id;group.add(mesh);const edges=new THREE.LineSegments(new THREE.EdgesGeometry(geometry,22),new THREE.LineBasicMaterial({color:isYoke?0x364d5a:0x233e43,transparent:true,opacity:.75,clippingPlanes:this.clipEnabled?[this.clipPlane]:[]}));edges.userData.baseColor=isYoke?0x364d5a:0x233e43;group.add(edges);}
      group.visible=!this.hidden.has(body.id)&&body.visible!==false;this.groups.set(body.id,group);this.model.add(group);box.expandByObject(group);
      const br=body.magnetization?.Br_T;if(br&&body.role==='magnet'){const dir=new THREE.Vector3(...br);if(dir.length()>0){const size=bounds.getSize(new THREE.Vector3());const length=Math.min(8,Math.max(3.2,Math.min(size.x,size.z)*.9));const arrow=new THREE.ArrowHelper(dir.normalize(),center,length,0xf8b75d,length*.28,length*.15);arrow.userData.bodyId=body.id;arrow.visible=group.visible;group.userData.arrow=arrow;this.arrows.add(arrow);}}
    }
    const r=project.roi;if(r){const d=r.full_dimensions_mm||[15,15,3],center=r.center_mm||[0,0,35];const geom=new THREE.SphereGeometry(1,48,24);const mat=new THREE.MeshBasicMaterial({color:0xf9b250,transparent:true,opacity:.12,depthWrite:false,side:THREE.DoubleSide});const mesh=new THREE.Mesh(geom,mat);mesh.scale.set(d[0]/2,Math.max(.02,d[1]/2),d[2]/2);mesh.position.set(...center);this.roi.add(mesh);const lines=new THREE.LineSegments(new THREE.WireframeGeometry(new THREE.SphereGeometry(1,24,12)),new THREE.LineBasicMaterial({color:0xf3b566,transparent:true,opacity:.35}));lines.scale.copy(mesh.scale);lines.position.copy(mesh.position);this.roi.add(lines);box.expandByObject(mesh);}
    this.arrows.visible=this.settings.arrows;this.roi.visible=this.settings.roi;this.modelBox=box.clone();this.box=box;const sz=box.getSize(new THREE.Vector3()),c=box.getCenter(new THREE.Vector3()),extent=Math.ceil(Math.max(sz.x,sz.y)/20)*20+20;
    const grid=new THREE.GridHelper(extent,Math.round(extent/10),0x465464,0x2a3541);grid.rotation.x=Math.PI/2;grid.position.set(c.x,c.y,box.min.z-.8);grid.material.transparent=true;grid.material.opacity=.52;this.decoration.add(grid);
    const axisOrigin=new THREE.Vector3(box.min.x-5,box.min.y-5,box.min.z);[[[1,0,0],0xe4887c,'X','#e4887c'],[[0,1,0],0x83c6a5,'Y','#83c6a5'],[[0,0,1],0x81aef2,'Z','#81aef2']].forEach(([d,col,label,css])=>{const arrow=new THREE.ArrowHelper(new THREE.Vector3(...d),axisOrigin,10,col,1.6,.8);this.decoration.add(arrow);const sprite=textSprite(label,css);sprite.position.copy(axisOrigin).addScaledVector(new THREE.Vector3(...d),13);this.decoration.add(sprite);});
    this.setArrayRecipe(project.array_recipe||null);
    if(reset)this.view('iso');this.select(this.selected);this.highlightProblems(this.problemIds);
  }
  fitBounds(box,direction=null,minimum=8){
    if(!box||box.isEmpty())return false;
    const center=box.getCenter(new THREE.Vector3()),size=box.getSize(new THREE.Vector3());
    const range=Math.max(size.x,size.y,size.z,minimum),aspect=Math.min(1,this.camera.aspect);
    const distance=range/(2*Math.tan(THREE.MathUtils.degToRad(this.camera.fov/2))*aspect)*1.3;
    const look=direction?new THREE.Vector3(...direction):this.camera.position.clone().sub(this.controls.target);
    if(look.lengthSq()<1e-12)look.set(1.35,-1.8,1.05);
    this.camera.position.copy(center).addScaledVector(look.normalize(),distance);this.controls.target.copy(center);
    this.controls.maxDistance=Math.max(1500,distance*3);this.camera.near=.1;this.camera.far=Math.max(3000,distance*10);
    this.camera.updateProjectionMatrix();this.controls.update();return true;
  }
  setRFCoil(coil, points=null) {
    const key=JSON.stringify([coil,points]);
    if(key!==this.rfKey){
      this.rfKey=key;dispose(this.rfOverlay);this.rfOverlay.clear();
      const valid=coil && Array.isArray(coil.center_mm) && coil.center_mm.length===3 && coil.center_mm.every(Number.isFinite) && coil.radii_mm?.length && coil.radii_mm.every(r=>Number.isFinite(r)&&r>0) && Number.isFinite(coil.wire_diameter_mm) && coil.wire_diameter_mm>0;
      if(valid){
        const [x,y,z]=coil.center_mm, wire=coil.wire_diameter_mm;
        for(const radius of coil.radii_mm){
          const loop=new THREE.Mesh(new THREE.TorusGeometry(radius,wire/2,12,128),new THREE.MeshStandardMaterial({color:0xe9a450,metalness:.65,roughness:.35}));loop.position.set(x,y,z);this.rfOverlay.add(loop);
        }
        const extent=2*Math.max(...coil.radii_mm)+wire+4;
        const planeZ=Number.isFinite(coil.plane_z_mm)?coil.plane_z_mm:z-wire/2;
        const plane=new THREE.Mesh(new THREE.PlaneGeometry(extent,extent),new THREE.MeshBasicMaterial({color:0x79c4ed,transparent:true,opacity:.045,depthWrite:false,side:THREE.DoubleSide}));plane.position.set(x,y,planeZ);this.rfOverlay.add(plane);
        const outline=new THREE.LineSegments(new THREE.EdgesGeometry(plane.geometry),new THREE.LineDashedMaterial({color:0x7baec9,transparent:true,opacity:.65,dashSize:1,gapSize:.6}));outline.position.copy(plane.position);outline.computeLineDistances();this.rfOverlay.add(outline);
        const center=new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(x-2,y,z),new THREE.Vector3(x+2,y,z),new THREE.Vector3(x,y-2,z),new THREE.Vector3(x,y+2,z)]),new THREE.LineBasicMaterial({color:0xffdf9a,depthTest:false}));this.rfOverlay.add(center);
        const validPoints=(points||[]).filter(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite)).slice(0,6000);
        if(validPoints.length){const geometry=new THREE.BufferGeometry().setFromPoints(validPoints.map(p=>new THREE.Vector3(...p)));this.rfOverlay.add(new THREE.Points(geometry,new THREE.PointsMaterial({color:0xffce70,size:.4,transparent:true,opacity:.6,depthWrite:false})));}
      }
    }
    if(this.modelBox){this.box=this.modelBox.clone();this.box.expandByObject(this.rfOverlay);}
  }
  view(name){return this.fitBounds(this.box,{iso:[1.35,-1.8,1.05],front:[0,-1,.001],top:[.001,0,1],side:[1,0,.001]}[name]||[1.35,-1.8,1.05],30);}
  setSelectionCallbacks({onSiteSelect,onCellSelect}={}){this.onSiteSelect=onSiteSelect;this.onCellSelect=onCellSelect;}
  setArrayRecipe(recipe){
    this.arrayRecipe=recipe;this.bodyToSite=bodySiteMap(this.project,recipe);
    dispose(this.arrayOverlay);this.arrayOverlay.clear();this.markerMesh=null;
    this.overlayData=buildArrayOverlay(recipe);const {segments,markers}=this.overlayData;
    const clippingPlanes=this.clipEnabled?[this.clipPlane]:[];
    if(segments.length){
      const geometry=new THREE.BufferGeometry().setFromPoints(segments.flat().map(p=>new THREE.Vector3(...p)));
      this.arrayOverlay.add(new THREE.LineSegments(geometry,new THREE.LineBasicMaterial({color:0x92abbc,transparent:true,opacity:.48,depthWrite:false,clippingPlanes})));
    }
    if(markers.length){
      const pitch=Math.min(Math.abs(recipe.grid.pitch_x_mm),Math.abs(recipe.grid.pitch_z_mm));
      const radius=Math.max(.22,Math.min(.8,pitch*.1));
      const mesh=new THREE.InstancedMesh(new THREE.SphereGeometry(radius,12,8),new THREE.MeshBasicMaterial({color:0xffffff,transparent:true,opacity:.9,depthWrite:false,clippingPlanes}),markers.length);
      const matrix=new THREE.Matrix4();markers.forEach((marker,index)=>{matrix.makeTranslation(...marker.position);mesh.setMatrixAt(index,matrix);});
      mesh.instanceMatrix.needsUpdate=true;mesh.userData.markerItems=markers;this.arrayOverlay.add(mesh);this.markerMesh=mesh;
    }
    this.arrayOverlay.visible=this.settings.lattice;this.updateHighlights();
  }
  setSiteSelection(siteId,recipe=null){
    if(recipe&&recipe!==this.arrayRecipe)this.setArrayRecipe(recipe);
    this.selectedBodyIds.clear();
    this.selectedSite=siteId||null;
    if(this.selectedSite&&this.selected&&this.bodyToSite.get(this.selected)!==this.selectedSite)this.selected=null;
    this.updateHighlights();
  }
  setBodySelection(ids=[]){this.selectedSite=null;this.selectedBodyIds=new Set(ids);if(this.selected&&!this.selectedBodyIds.has(this.selected))this.selected=null;this.updateHighlights();}
  select(id){this.selected=id;if(id)this.selectedSite=this.bodyToSite.get(id)||null;this.updateHighlights();}
  updateHighlights(){
    this.groups.forEach((group,key)=>{
      const clicked=key===this.selected,site=this.selectedBodyIds.has(key)||Boolean(this.selectedSite&&this.bodyToSite.get(key)===this.selectedSite),problem=this.problemIds.has(key);
      group.traverse(o=>{
        if(o.isMesh){const preservePoles=this.settings.poles&&o.material.userData.poles;o.material.emissive.set(preservePoles?0x000000:clicked?0xffb648:site?0x2185a8:problem?0x7d2028:0x000000);o.material.emissiveIntensity=clicked?.58:site?.48:.3;}
        else if(o.isLineSegments&&o.userData.baseColor!==undefined){o.material.color.set(problem?0xff6570:clicked?0xffdf94:site?0x9fe9ff:o.userData.baseColor);o.material.opacity=problem||site||clicked?1:.75;}
      });
      group.userData.arrow?.setColor(clicked?0xffdf94:site?0x9fe9ff:0xf8b75d);
    });
    if(this.markerMesh){const color=new THREE.Color();this.overlayData.markers.forEach((m,i)=>this.markerMesh.setColorAt(i,color.set(m.siteId&&m.siteId===this.selectedSite?0xffcd71:m.disabled?0x72849b:0x9acbdd)));this.markerMesh.instanceColor.needsUpdate=true;}
  }
  focusSite(siteId=this.selectedSite){
    const box=new THREE.Box3();for(const body of this.project?.bodies||[])if(this.bodyToSite.get(body.id)===siteId&&this.groups.get(body.id)?.visible)box.union(bodyBounds(body));
    if(box.isEmpty()){const point=this.overlayData?.points.get(siteId);if(!point)return false;box.expandByPoint(new THREE.Vector3(...point));}
    return this.fitBounds(box);
  }
  focusSelected(){if(this.selectedBodyIds.size){const box=new THREE.Box3();for(const body of this.project?.bodies||[])if(this.selectedBodyIds.has(body.id)&&this.groups.get(body.id)?.visible)box.union(bodyBounds(body));return this.fitBounds(box);}const body=this.project?.bodies.find(b=>b.id===this.selected);return body?this.fitBounds(bodyBounds(body)):this.focusSite();}
  highlightProblems(ids){this.problemIds=new Set(ids);this.updateHighlights();}
  setVisible(id,visible){visible?this.hidden.delete(id):this.hidden.add(id);const g=this.groups.get(id);if(g)g.visible=visible;this.arrows.children.forEach(a=>{if(a.userData.bodyId===id)a.visible=visible;});this.updateHighlights();}
  setOptions(options){Object.assign(this.settings,options);this.model.traverse(o=>{if(o.isMesh)setPoleColors(o.material,this.settings.poles);});this.updateHighlights();this.arrows.visible=this.settings.arrows;this.roi.visible=this.settings.roi;this.arrayOverlay.visible=this.settings.lattice;this.groups.forEach((group,id)=>{const body=this.project.bodies.find(b=>b.id===id);if(body?.role==='yoke')group.traverse(o=>{if(o.isMesh){o.material.transparent=this.settings.transparent;o.material.opacity=this.settings.transparent?.25:1;}});});}
  clip(enabled,value){this.clipEnabled=enabled;this.clipPlane.constant=value;for(const root of [this.model,this.arrayOverlay])root.traverse(o=>{if(o.material){for(const m of Array.isArray(o.material)?o.material:[o.material]){m.clippingPlanes=enabled?[this.clipPlane]:[];m.needsUpdate=true;}}});}
}

