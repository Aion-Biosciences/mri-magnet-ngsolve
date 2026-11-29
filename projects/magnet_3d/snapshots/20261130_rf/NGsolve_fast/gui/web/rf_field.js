// Display samples preserve complex phase and SI units. No field solve here.
export function rfFieldValues(preview,{component='amplitude',phase_deg=0,axis='z',quantity='B'}={}) {
  if(!preview)return null;
  if(!['B','J','loss'].includes(quantity))throw Error('RF物理量が未対応です。');
  const cloud=quantity!=='B',sample=cloud?preview.conductor_samples:preview;
  if(!sample)throw Error('この結果には導体上の表示サンプルがありません。');
  const points=sample.points_m,shape=cloud?null:preview.axis_shape;
  if(!cloud&&(!Array.isArray(shape)||shape.length!==2||!shape.every(x=>Number.isInteger(x)&&x>=2&&x<=1024)))throw Error('RF場の格子が不正です。');
  const n=cloud?points?.length:shape[0]*shape[1];
  if(!Number.isInteger(n)||n<1||n>200000||!Array.isArray(points)||points.length!==n||!points.every(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite)))throw Error('RF場の表示点が不正です。');
  const validMask=sample.valid_mask===undefined?Array(n).fill(true):sample.valid_mask;
  if(!Array.isArray(validMask)||validMask.length!==n||!validMask.every(x=>typeof x==='boolean'))throw Error('RF場の有効点マスクが不正です。');
  const excludedPoints=validMask.filter(x=>!x).length;
  if(quantity==='loss'){
    const values=sample.loss_W_m3_per_A2;
    if(!Array.isArray(values)||values.length!==n||!values.every(x=>Number.isFinite(x)&&x>=0))throw Error('有限で非負のRF損失が必要です。');
    return {points,shape:null,cloud:true,quantity,validMask,excludedPoints,values:values.map((x,i)=>validMask[i]?x:null),vectors:null,bounds:[0,Math.max(...values.filter((x,i)=>validMask[i]),1e-30)],label:'導体内の平均損失密度 / I²',unit:'W/m³/A²',component:'amplitude',axis,note:sample.note};
  }
  const re=quantity==='B'?sample.B_T_real:sample.J_A_m2_real,im=quantity==='B'?sample.B_T_imag:sample.J_A_m2_imag;
  if(n>200000||![points,re,im].every(a=>Array.isArray(a)&&a.length===n&&a.every(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite))))throw Error('RF場の有限な複素ベクトルが必要です。');
  if(!['amplitude','phase','real'].includes(component)||!['x','y','z'].includes(axis)||!Number.isFinite(phase_deg))throw Error('RF場の表示成分が不正です。');
  const k={x:0,y:1,z:2}[axis],angle=phase_deg*Math.PI/180,c=Math.cos(angle),s=Math.sin(angle);
  const vectors=re.map((v,i)=>validMask[i]?v.map((x,j)=>x*c-im[i][j]*s):null);
  const values=re.map((v,i)=>!validMask[i]?null:component==='amplitude'?Math.hypot(...v,...im[i]):component==='phase'?Math.atan2(im[i][k],v[k])*180/Math.PI:vectors[i][k]);
  const extent=Math.max(...values.filter((x,i)=>validMask[i]).map(Math.abs),1e-30);
  const bounds=component==='phase'?[-180,180]:component==='real'?[-extent,extent]:[0,extent];
  const symbol=quantity==='B'?'B':'J';
  const label=component==='amplitude'?`|${symbol}| / I`:component==='phase'?`arg(${symbol}${axis})`:`Re(${symbol}${axis} · exp(j${phase_deg}°)) / I`;
  return {points,shape,cloud,quantity,validMask,excludedPoints,values,vectors,bounds,label,unit:component==='phase'?'deg':quantity==='B'?'T/A':'m⁻²',component,axis,note:sample.note};
}

export function rfFieldColor(value,bounds){
  const t=Math.max(0,Math.min(1,(value-bounds[0])/(bounds[1]-bounds[0]||1)));
  const stops=[[.08,.15,.40],[.05,.53,.72],[.15,.74,.60],[.91,.83,.32],[.92,.27,.18]];
  const f=t*4,i=Math.min(3,Math.floor(f)),u=f-i;
  return stops[i].map((x,k)=>x*(1-u)+stops[i+1][k]*u);
}
