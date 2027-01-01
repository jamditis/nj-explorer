// Conversion helper for tools/town/newark/apply_downtown_facades.py.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTMeshoptCompression, KHRMeshQuantization } from '@gltf-transform/extensions';
import { prune } from '@gltf-transform/functions';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';
import { readFileSync, writeFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';

const [mode,input,arg,output]=process.argv.slice(2);
await Promise.all([MeshoptDecoder.ready,MeshoptEncoder.ready]);
const io=new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'meshopt.decoder':MeshoptDecoder,'meshopt.encoder':MeshoptEncoder,
});
const doc=await io.read(input);
const root=doc.getRoot(),scene=root.listScenes()[0];
const PREFIX=process.env.NEWARK_PATCH_PREFIX||'NW_DowntownFacade_';
const laterPatch=process.env.NEWARK_PATCH_READ_ALL==='1';

function category(name,material=''){
 if(name.startsWith(PREFIX))return null;
 if(laterPatch && PREFIX==='NW_RoofsYards20270101_'){
  if(name.startsWith('NW_StreetsParking20270101_'))return 'mixed';
  if(name.startsWith('NW_PlatformsStreets_'))return 'mixed';
  if(name.startsWith('NW_RailwayNorthWard_'))return 'mixed';
  if(name.startsWith('NW_IronboundBroadNorth_'))return 'mixed';
  if(/^NW_(WestNortheast_|WestOrange_|PennSouth_|PennDoorsGateway_)/.test(name))return 'mixed';
  if(name.startsWith('NW_DowntownFacade_'))return 'building';
  if(/^NW_(wall|roof|trim|window|sign_letters)/.test(name))return 'building';
  if(/^NW_BroadStreet_.*south_building_/.test(name))return 'south';
  if(/^NW_BroadStreet_(road|walk)/.test(name))return 'ground';
  if(/^NW_(far_town|far_road|far_green|SW_asphalt|sidewalk|kerb|yard_worn|city_lawn|track_ballast|rail_steel|rail_tie)/.test(name))return 'ground';
 }
 if(laterPatch && PREFIX==='NW_StreetsParking20270101_'){
  if(name.startsWith('NW_PlatformsStreets_'))return 'mixed';
  if(name.startsWith('NW_RailwayNorthWard_'))return 'mixed';
  if(name.startsWith('NW_IronboundBroadNorth_'))return 'mixed';
  if(/^NW_(WestNortheast_|WestOrange_|PennSouth_|PennDoorsGateway_)/.test(name))return 'mixed';
  if(name.startsWith('NW_DowntownFacade_'))return 'building';
  if(/^NW_(wall|roof|trim|window|sign_letters)/.test(name))return 'building';
  if(/^NW_BroadStreet_.*south_building_/.test(name))return 'south';
  if(/^NW_BroadStreet_(road|walk)/.test(name))return 'ground';
  if(/^NW_(far_town|far_road|far_green|SW_asphalt|sidewalk|kerb|yard_worn|city_lawn|track_ballast|rail_steel|rail_tie)/.test(name))return 'ground';
 }
 if(laterPatch && PREFIX==='NW_PlatformsStreets_'){
  if(name.startsWith('NW_RailwayNorthWard_'))return 'mixed';
  if(name.startsWith('NW_IronboundBroadNorth_'))return 'mixed';
  if(/^NW_(WestNortheast_|WestOrange_|PennSouth_|PennDoorsGateway_)/.test(name))return 'mixed';
  if(name.startsWith('NW_DowntownFacade_'))return 'building';
  if(/^NW_(wall|roof|trim|window|sign_letters)/.test(name))return 'building';
  if(/^NW_BroadStreet_.*south_building_/.test(name))return 'south';
  if(/^NW_BroadStreet_(road|walk)/.test(name))return 'ground';
  if(/^NW_(far_town|far_road|far_green|SW_asphalt|sidewalk|kerb|yard_worn|city_lawn|track_ballast|rail_steel|rail_tie)/.test(name))return 'ground';
 }
 if(laterPatch && PREFIX==='NW_RailwayNorthWard_'){
  if(name.startsWith('NW_IronboundBroadNorth_'))return 'mixed';
  if(/^NW_(WestNortheast_|WestOrange_|PennSouth_|PennDoorsGateway_)/.test(name))return 'mixed';
  if(name.startsWith('NW_DowntownFacade_'))return 'building';
  if(/^NW_(wall|roof|trim|window|sign_letters)/.test(name))return 'building';
  if(/^NW_BroadStreet_.*south_building_/.test(name))return 'south';
  if(/^NW_BroadStreet_(road|walk)/.test(name))return 'ground';
  if(/^NW_(far_town|far_road|far_green|SW_asphalt|sidewalk|kerb|yard_worn|city_lawn|track_ballast|rail_steel|rail_tie)/.test(name))return 'ground';
 }
 if(laterPatch && PREFIX==='NW_IronboundBroadNorth_'){
  if(/^NW_(WestNortheast_|WestOrange_|PennSouth_|PennDoorsGateway_)/.test(name))return 'mixed';
  if(name.startsWith('NW_DowntownFacade_'))return 'building';
  if(/^NW_(wall|roof|trim|window|sign_letters)/.test(name))return 'building';
  if(/^NW_BroadStreet_.*south_building_/.test(name))return 'south';
  if(/^NW_BroadStreet_(road|walk)/.test(name))return 'ground';
  if(/^NW_(far_town|far_road|far_green|SW_asphalt|sidewalk|kerb|yard_worn|city_lawn|track_ballast|rail_steel|rail_tie)/.test(name))return 'ground';
 }
 if(laterPatch){
  if(PREFIX==='NW_WestNortheast_'){
   if(name.startsWith('NW_WestOrange_'))return 'ground';
   if(/freeway|bridge|viaduct|embank|ground|grass|gravel|path|parking|crosswalk|marking/i.test(name+' '+material)
      && !/^NW_(wall|roof|trim|window)/.test(name))return 'ground';
  }
  if(PREFIX==='NW_WestOrange_'){
   if(name.startsWith('NW_PennDoorsGateway_')||name.startsWith('NW_PennSouth_'))return 'previous_detail';
   if(/freeway|bridge|viaduct|embank|ground|grass|gravel|path|parking|crosswalk|marking/i.test(name+' '+material)
      && !/^NW_(wall|roof|trim|window)/.test(name))return 'ground';
  }
  if(PREFIX==='NW_PennDoorsGateway_'&&name.startsWith('NW_PennSouth_'))return 'station_detail';
  if(name.startsWith('NW_DowntownFacade_'))return 'building';
  if(/^NW_BroadStreet_surface_UNVERIFIED_south_building_/.test(name))return 'south';
  if(['SW_asphalt_painted_newark','sidewalk','sidewalk_joint','kerb','yard_worn','far_road',
      'far_town','city_lawn','far_green','track_ballast','rail_steel','rail_tie',
      'median_brick_UNVERIFIED'].includes(material))return 'ground';
  if(/^NW_(BroadStreet_(road|walk|surface)|bank_wall)/.test(name))return 'ground';
 }

 if(/^NW_(wall|roof|trim__|trim_concrete|trim_metal|window|sign_letters)/.test(name))return 'building';
 if(/^NW_BroadStreet_.*south_building_/.test(name))return 'south';
 if(/^NW_BroadStreet_.*prudential_window_/.test(name))return 'building';
 if(name.startsWith('NW_BroadStreet_surface_UNVERIFIED_city_lawn'))return 'beds';
 return null;
}

if(mode==='read'){
 const parts=[],chunks=[],colors=[];let id=0,offset=0;
 for(const node of root.listNodes()){
  const mesh=node.getMesh();if(!mesh)continue;
  for(const pr of mesh.listPrimitives()){
   const current=id++;
   const kind=category(node.getName(),pr.getMaterial()?.getName()||'');
   if(!kind)continue;
   const pos=pr.getAttribute('POSITION'),M=node.getWorldMatrix();
   const ind=pr.getIndices(),count=ind?ind.getCount():pos.getCount();
   const vertices=new Float32Array(pos.getCount()*3);
   for(let i=0;i<pos.getCount();i++){
    const [x,y,z]=pos.getElement(i,[]);
    vertices[i*3]=M[0]*x+M[4]*y+M[8]*z+M[12];
    vertices[i*3+1]=-(M[2]*x+M[6]*y+M[10]*z+M[14]);
    vertices[i*3+2]=M[1]*x+M[5]*y+M[9]*z+M[13];
   }
   const out=new Float32Array(count*3);
   for(let i=0;i<count;i++){
    const j=ind?ind.getScalar(i):i;
    out[i*3]=vertices[j*3];out[i*3+1]=vertices[j*3+1];out[i*3+2]=vertices[j*3+2];
   }
   chunks.push(Buffer.from(out.buffer));
   if(laterPatch){
    const col=pr.getAttribute('COLOR_0');
    const cc=new Float32Array(count*3);
    cc.fill(1);
    if(col)for(let i=0;i<count;i++){
     const j=ind?ind.getScalar(i):i;
     const c=col.getElement(j,[]);
     cc[i*3]=c[0];cc[i*3+1]=c[1];cc[i*3+2]=c[2];
    }
    colors.push(Buffer.from(cc.buffer));
   }
   parts.push({id:current,name:node.getName(),kind,offset,count:count/3});
   offset+=count/3;
  }
 }
 writeFileSync(arg+'.bin',Buffer.concat(chunks));
 if(laterPatch)writeFileSync(arg+'.colors',Buffer.concat(colors));
 writeFileSync(arg+'.json',JSON.stringify({parts,treeList:scene.getExtras().treeList||{kinds:[],rows:[]}}));
}else if(mode==='write'){
 const data=JSON.parse(readFileSync(arg,'utf8'));
 const patch=JSON.parse(gunzipSync(readFileSync(data.patch)).toString('utf8'));
 const buffer=root.listBuffers().find(b=>b.getURI()==='')||root.listBuffers()[0];
 const accessor=(array,type,normalized=false)=>doc.createAccessor().setType(type).setArray(array)
   .setNormalized(normalized).setBuffer(buffer);
 function linear(hex){
  return [1,3,5].map(i=>{
   const c=parseInt(hex.slice(i,i+2),16)/255;
   return c<=.04045?c/12.92:((c+.055)/1.055)**2.4;
  });
 }
 function setMesh(mesh,positions,normals,colors){
  const n=positions.length/3;
  if(!n)return;
  const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
  for(let i=0;i<positions.length;i++){
   const j=i%3;min[j]=Math.min(min[j],positions[i]);max[j]=Math.max(max[j],positions[i]);
  }
  const center=min.map((v,j)=>(v+max[j])/2);
  const half=Math.max(...min.map((v,j)=>(max[j]-v)/2),.001);
  const q=new Int16Array(positions.length),ns=new Int8Array(positions.length);
  for(let i=0;i<positions.length;i++){
   q[i]=Math.round((positions[i]-center[i%3])/half*32767);
   ns[i]=Math.round(Math.max(-1,Math.min(1,normals[i]))*127);
  }
  // Deduplicate identical vertices.
  const lookup=new Map(),keep=[],indices=new Uint32Array(n);
  for(let i=0;i<n;i++){
   let key='';
   for(let j=0;j<3;j++)key+=q[i*3+j]+','+ns[i*3+j]+',';
   if(colors)key+=colors[i*3]+','+colors[i*3+1]+','+colors[i*3+2];
   let k=lookup.get(key);
   if(k===undefined){k=keep.length;lookup.set(key,k);keep.push(i);}
   indices[i]=k;
  }
  const P=new Int16Array(keep.length*3),N=new Int8Array(keep.length*3);
  const C=colors?new Uint8Array(keep.length*3):null;
  keep.forEach((src,dst)=>{
   for(let j=0;j<3;j++){
    P[dst*3+j]=q[src*3+j];N[dst*3+j]=ns[src*3+j];
    if(C)C[dst*3+j]=colors[src*3+j];
   }
  });
  const pr=mesh.listPrimitives()[0]||doc.createPrimitive();
  if(!mesh.listPrimitives().length)mesh.addPrimitive(pr);
  for(const s of pr.listSemantics())pr.setAttribute(s,null);
  pr.setAttribute('POSITION',accessor(P,'VEC3',true));
  pr.setAttribute('NORMAL',accessor(N,'VEC3',true));
  if(C)pr.setAttribute('COLOR_0',accessor(C,'VEC3',true));
  pr.setIndices(accessor(keep.length<=65535?Uint16Array.from(indices):indices,'SCALAR'));
  return {center,half,pr};
 }

 // Retain only the requested faces of existing meshes, keeping their normals and colours.
 const changes=new Map(Object.entries(data.changes).map(([k,v])=>[Number(k),v]));
 let id=0;
 for(const node of [...root.listNodes()]){
  if(node.getName().startsWith(PREFIX)){
   // Keep primitive numbering aligned with the read pass, which counts these primitives too.
   id+=node.getMesh()?.listPrimitives().length||0;
   node.getMesh()?.dispose();node.dispose();continue;
  }
  const mesh=node.getMesh();if(!mesh)continue;
  let hit=false,transform=null;
  for(const pr of mesh.listPrimitives()){
   const current=id++;
   if(!changes.has(current))continue;
   if(mesh.listPrimitives().length!==1||root.listNodes().filter(n=>n.getMesh()===mesh).length!==1)
    throw new Error('Cannot safely replace shared or multiple primitives: '+node.getName());
   const change=changes.get(current);
   const pos=pr.getAttribute('POSITION'),nor=pr.getAttribute('NORMAL'),col=pr.getAttribute('COLOR_0');
   const ind=pr.getIndices(),M=node.getWorldMatrix();
   const P=[],N=[],C=[];
   const colored=Boolean(col);
   const extra=Boolean(change.clip);
   if(!extra){
    const keep=Buffer.from(change.keep,'base64');
    const count=ind?ind.getCount():pos.getCount();
    for(let f=0;f<count/3;f++){
     if(!(keep[f>>3]&(1<<(f&7))))continue;
     for(let k=0;k<3;k++){
      const i=ind?ind.getScalar(f*3+k):f*3+k;
      const [x,y,z]=pos.getElement(i,[]);
      P.push(M[0]*x+M[4]*y+M[8]*z+M[12],M[1]*x+M[5]*y+M[9]*z+M[13],M[2]*x+M[6]*y+M[10]*z+M[14]);
      if(nor){
       const [a,b,c]=nor.getElement(i,[]);
       const v=[M[0]*a+M[4]*b+M[8]*c,M[1]*a+M[5]*b+M[9]*c,M[2]*a+M[6]*b+M[10]*c];
       const l=Math.hypot(...v)||1;N.push(v[0]/l,v[1]/l,v[2]/l);
      }else N.push(0,1,0);
      if(colored)C.push(...col.getElement(i,[]).slice(0,3).map(v=>Math.round(Math.max(0,Math.min(1,v))*255)));
     }
    }
   }else{
    for(const tri of change.clip){
     const a=tri[0],b=tri[1],c=tri[2];
     const u=[b[0]-a[0],b[1]-a[1],b[2]-a[2]],v=[c[0]-a[0],c[1]-a[1],c[2]-a[2]];
     let nn=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
     const l=Math.hypot(...nn)||1;nn=nn.map(x=>x/l);
     for(const p of tri){
      P.push(...p.slice(0,3));N.push(...nn);
      if(colored)C.push(...[0,1,2].map(j=>Math.round(Math.max(0,Math.min(1,p[3+j]||0))*255)));
     }
    }
   }
   hit=true;
   if(!P.length){
    node.getMesh().dispose();node.dispose();break;
   }
   const mat=pr.getMaterial();
   transform=setMesh(mesh,Float32Array.from(P),Float32Array.from(N),colored?Uint8Array.from(C):null);
   transform.pr.setMaterial(mat);
  }
  if(hit&&transform)node.setTranslation(transform.center).setRotation([0,0,0,1])
   .setScale([transform.half,transform.half,transform.half]);
 }

 const palette=patch.palette.map(p=>linear(p.color).map(v=>Math.round(v*255)));
 for(const g of patch.groups){
  const name='downtown_facade_'+g.cat+'_UNVERIFIED';
  const material=doc.createMaterial(name).setBaseColorFactor([1,1,1,1])
   .setRoughnessFactor(g.cat==='glass'?.25:.88).setMetallicFactor(0).setDoubleSided(false)
   .setDoubleSided(true)
   .setExtras(g.cat==='glass'?{cat:g.cat,glass:true}:{cat:g.cat});
  const tiles=new Map();
  for(const f of g.f){
   const x=(g.v[f[0]][0]+g.v[f[1]][0]+g.v[f[2]][0])/3;
   const z=(g.v[f[0]][2]+g.v[f[1]][2]+g.v[f[2]][2])/3;
   const key=Math.floor(x/100)+'_'+Math.floor(z/100);
   if(!tiles.has(key))tiles.set(key,[]);
   tiles.get(key).push(f);
  }
  for(const [key,faces] of tiles){
   const P=new Float32Array(faces.length*9),N=new Float32Array(faces.length*9),C=new Uint8Array(faces.length*9);
   faces.forEach((f,i)=>{
    const [a,b,c]=f.map(j=>g.v[j]);
    const u=b.map((v,j)=>v-a[j]),v=c.map((v,j)=>v-a[j]);
    let nn=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
    const l=Math.hypot(...nn)||1;nn=nn.map(x=>x/l);
    f.forEach((j,k)=>{
     const at=(i*3+k)*3;
     P.set(g.v[j],at);N.set(nn,at);C.set(palette[g.c[j]],at);
    });
   });
   const label=PREFIX+g.cat+'_UNVERIFIED_'+key;
   const mesh=doc.createMesh(label);
   const tr=setMesh(mesh,P,N,C);
   tr.pr.setMaterial(material);
   scene.addChild(doc.createNode(label).setMesh(mesh).setTranslation(tr.center)
    .setScale([tr.half,tr.half,tr.half]));
  }
 }
 scene.setExtras({...scene.getExtras(),treeList:data.treeList});
 await doc.transform(prune({keepLeaves:true,keepExtras:true}));
 doc.createExtension(KHRMeshQuantization).setRequired(true);
 doc.createExtension(EXTMeshoptCompression).setRequired(true)
   .setEncoderOptions({method:EXTMeshoptCompression.EncoderMethod.FILTER});
 await io.write(output,doc);
}else{
 throw new Error('Use read or write');
}
