// Intermediate conversion for tools/town/newark/apply_broad_street.py.
//   node street_patch.mjs read IN.glb DATA.json
//   node street_patch.mjs write IN.glb DATA.json OUT.glb
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTMeshoptCompression, KHRMeshQuantization } from '@gltf-transform/extensions';
import { prune } from '@gltf-transform/functions';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';
import { readFileSync, writeFileSync } from 'node:fs';

const [mode, input, dataPath, output] = process.argv.slice(2);
await Promise.all([MeshoptDecoder.ready, MeshoptEncoder.ready]);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'meshopt.decoder': MeshoptDecoder, 'meshopt.encoder': MeshoptEncoder,
});
const doc = await io.read(input);
const scene = doc.getRoot().listScenes()[0];

if (mode === 'read') {
  const parts = [];
  const ground = new Set(['SW_asphalt_painted_newark', 'sidewalk', 'kerb', 'yard_worn',
    'far_road', 'far_town', 'city_lawn', 'freeway_asphalt']);
  let id = 0;
  for (const node of doc.getRoot().listNodes()) {
    const mesh = node.getMesh();
    if (!mesh) continue;
    for (const pr of mesh.listPrimitives()) {
      const current = id++;
      const material = pr.getMaterial()?.getName() || '';
      const furniture=/^NW_(trim_metal_UNVERIFIED|lamp|signal)/.test(node.getName());
      const distantBuilding=/^NW_(wall__|roof__|trim__|far_)/.test(node.getName());
      if ((!ground.has(material) && !furniture && !distantBuilding) || node.getName().startsWith('NW_BroadStreet_')) continue;
      const pos = pr.getAttribute('POSITION');
      const col = pr.getAttribute('COLOR_0');
      const M = node.getWorldMatrix();
      const vertices = [];
      for (let i = 0; i < pos.getCount(); i++) {
        const [x, y, z] = pos.getElement(i, []);
        const v = [
          M[0]*x + M[4]*y + M[8]*z + M[12],
          M[1]*x + M[5]*y + M[9]*z + M[13],
          M[2]*x + M[6]*y + M[10]*z + M[14],
        ];
        vertices.push(col ? [...v, ...col.getElement(i, []).slice(0, 3)] : v);
      }
      const ind = pr.getIndices();
      const count = ind ? ind.getCount() : pos.getCount();
      const faces = [];
      for (let i = 0; i < count; i += 3) {
        faces.push([0, 1, 2].map(k => ind ? ind.getScalar(i+k) : i+k));
      }
      parts.push({id: current, name: node.getName(), material, vertices, faces});
    }
  }
  writeFileSync(dataPath, JSON.stringify({parts, treeList: scene.getExtras().treeList || {kinds: [], rows: []}}));
} else if (mode === 'write') {
  const data = JSON.parse(readFileSync(dataPath, 'utf8'));
  const root = doc.getRoot();
  let buffer = root.listBuffers().find(b => b.getURI() === '') || root.listBuffers()[0];

  function linear(hex) {
    return [1, 3, 5].map(i => {
      const c = parseInt(hex.slice(i, i+2), 16) / 255;
      return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4;
    });
  }

  function accessor(array, type) {
    return doc.createAccessor().setType(type).setArray(array).setBuffer(buffer);
  }

  // Mesh geometry below is in world coordinates. Vertices are [x, height, south, optional rgb].
  function replace(pr, faces, colored) {
    const n = faces.length * 3;
    const pos = new Float32Array(n*3), nor = new Float32Array(n*3);
    const col = colored ? new Uint8Array(n*4) : null;
    let k = 0;
    for (const [a,b,c] of faces) {
      const u = [b[0]-a[0],b[1]-a[1],b[2]-a[2]];
      const v = [c[0]-a[0],c[1]-a[1],c[2]-a[2]];
      let q = [u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
      const len = Math.hypot(...q);
      if (len < 1e-12) continue;
      q = q.map(x => x/len);
      for (const p of [a,b,c]) {
        pos.set(p.slice(0,3),k*3);
        nor.set(q,k*3);
        if (col) {
          for (let j=0;j<3;j++) col[k*4+j] = Math.round(Math.max(0,Math.min(1,p[3+j]))*255);
          col[k*4+3] = 255;
        }
        k++;
      }
    }
    for (const name of pr.listSemantics()) pr.setAttribute(name,null);
    pr.setIndices(doc.createAccessor().setType('SCALAR')
      .setArray(Uint32Array.from({length:k},(_,i)=>i)).setBuffer(buffer));
    pr.setAttribute('POSITION',accessor(pos.slice(0,k*3),'VEC3'));
    pr.setAttribute('NORMAL',accessor(nor.slice(0,k*3),'VEC3'));
    if (col) pr.setAttribute('COLOR_0',accessor(col.slice(0,k*4),'VEC4').setNormalized(true));
  }

  const changes = new Map(data.changed.map(c => [c.id,c.faces]));
  let id = 0;
  for (const node of root.listNodes()) {
    if (node.getName().startsWith('NW_BroadStreet_')) {
      node.getMesh()?.dispose();
      node.dispose();
      continue;
    }
    const mesh = node.getMesh();
    if (!mesh) continue;
    let hit = false;
    for (const pr of mesh.listPrimitives()) {
      const current=id++;
      if (changes.has(current)) {
        replace(pr,changes.get(current),Boolean(pr.getAttribute('COLOR_0')));
        hit=true;
      }
    }
    if (hit) {
      // A shared mesh would change other nodes; the Newark export has one mesh per node.
      if (root.listNodes().filter(n => n.getMesh()===mesh).length !== 1) {
        throw new Error('Shared mesh: '+node.getName());
      }
      node.setTranslation([0,0,0]).setRotation([0,0,0,1]).setScale([1,1,1]);
    }
  }

  // Keep unchanged meshes and their original transforms exactly as stored.
  const rewrite=new Set();
  id=0;
  for(const node of root.listNodes()){
   const mesh=node.getMesh();
   if(!mesh||node.getName().startsWith('NW_BroadStreet_'))continue;
   for(const pr of mesh.listPrimitives()){
    if(changes.has(id++))rewrite.add(node);
   }
  }

  const patch=data.patch;
  const road=[];
  const other=new Map();
  for (const [name,g] of Object.entries(patch.groups)) {
    const style=patch.materials[name];
    const faces=g.f.map(f=>f.map(i=>{
      const p=g.v[i];
      return style.color ? [...p,...linear(style.color)] : p;
    }));
    if (style.material==='SW_asphalt_painted_newark') road.push(...faces);
    else other.set(style.material,[...(other.get(style.material)||[]),...faces]);
  }
  other.set('SW_asphalt_painted_newark',road);

  const extra={
    sidewalk_joint_UNVERIFIED:{color:patch.materials.Sidewalk_joint_UNVERIFIED?.color||'#625e55',cat:'concrete'},
    median_brick_UNVERIFIED:{color:'#754b3e',cat:'brick'},
    prudential_window_glass_UNVERIFIED:{color:'#3b474b',cat:'glass'},
    prudential_window_frame_UNVERIFIED:{color:'#555550',cat:'metal'},
    prudential_window_stone_UNVERIFIED:{color:'#cfccc2',cat:'concrete'},
  };
  for (const style of Object.values(patch.materials)) {
    if (style.material.startsWith('south_building_')) {
      extra[style.material]={color:style.color,cat:style.cat||'concrete'};
    }
  }
  for (const [name,faces] of other) {
    let mat=root.listMaterials().find(m=>m.getName()===name);
    if(mat && name==='sidewalk_joint_UNVERIFIED'){
      mat.setBaseColorFactor([...linear(extra[name].color),1]);
    }
    if (!mat) {
      const e=extra[name];
      if (!e) throw new Error('Missing material '+name);
      mat=doc.createMaterial(name).setBaseColorFactor([...linear(e.color),1])
        .setRoughnessFactor(.9).setMetallicFactor(0).setExtras({cat:e.cat});
    }
    if(name.startsWith('south_building_') && extra[name]?.cat==='glass'){
      mat.setRoughnessFactor(.25).setExtras({cat:'glass',glass:true});
    }
    if(name==='prudential_window_glass_UNVERIFIED'){
      mat.setRoughnessFactor(.25).setExtras({cat:'glass',glass:true});
    }
    // Blender renders both sides of the exported facade details, including inward-facing windows.
    if(name.startsWith('south_building_'))mat.setDoubleSided(true);
    const suffix=name==='sidewalk'||name==='kerb'?'walk':'surface';
    const label=name==='SW_asphalt_painted_newark'?'road':
      name==='sidewalk_joint_UNVERIFIED'?'walk_joint':suffix;
    const pr=doc.createPrimitive().setMaterial(mat);
    replace(pr,faces,Boolean(name==='SW_asphalt_painted_newark'));
    const mesh=doc.createMesh('NW_BroadStreet_'+label+'_UNVERIFIED_'+name).addPrimitive(pr);
    scene.addChild(doc.createNode(mesh.getName()).setMesh(mesh));
  }
  for(const node of root.listNodes()){
   if(node.getName().startsWith('NW_BroadStreet_')||rewrite.has(node)){
    rewrite.add(node);
    continue;
   }
   const pos=node.getMesh()?.listPrimitives()[0]?.getAttribute('POSITION');
   if(pos && pos.getComponentType()===5126){
    // A raw town-kit build has not been packed yet.
    const M=node.getWorldMatrix();
    for(const pr of node.getMesh().listPrimitives()){
     const p=pr.getAttribute('POSITION'),nr=pr.getAttribute('NORMAL');
     const P=new Float32Array(p.getCount()*3);
     const N=nr?new Float32Array(nr.getCount()*3):null;
     for(let i=0;i<p.getCount();i++){
      const [x,y,z]=p.getElement(i,[]);
      P.set([M[0]*x+M[4]*y+M[8]*z+M[12],
             M[1]*x+M[5]*y+M[9]*z+M[13],
             M[2]*x+M[6]*y+M[10]*z+M[14]],i*3);
      if(nr){
       const [a,b,c]=nr.getElement(i,[]);
       const q=[M[0]*a+M[4]*b+M[8]*c,M[1]*a+M[5]*b+M[9]*c,M[2]*a+M[6]*b+M[10]*c];
       const l=Math.hypot(...q)||1;
       N.set(q.map(v=>v/l),i*3);
      }
     }
     pr.setAttribute('POSITION',accessor(P,'VEC3'));
     if(nr)pr.setAttribute('NORMAL',accessor(N,'VEC3'));
    }
    node.setTranslation([0,0,0]).setRotation([0,0,0,1]).setScale([1,1,1]);
    rewrite.add(node);
   }
  }

  // Split the new street along its length into smaller grids, preserving slivers between joints.
  for(const node of [...rewrite]){
   if(!node.getName().startsWith('NW_BroadStreet_'))continue;
   const mesh=node.getMesh();
   const pr=mesh.listPrimitives()[0];
   const pos=pr.getAttribute('POSITION').getArray();
   const count=pos.length/3;
   let lo=Infinity,hi=-Infinity;
   for(let i=0;i<count;i++){lo=Math.min(lo,pos[i*3+2]);hi=Math.max(hi,pos[i*3+2]);}
   const tiles=Math.max(1,Math.ceil((hi-lo)/60));
   if(tiles===1)continue;
   const groups=Array.from({length:tiles},()=>[]);
   const ind=pr.getIndices();
   const n=ind?ind.getCount():count;
   for(let i=0;i<n;i+=3){
    const f=[0,1,2].map(k=>ind?ind.getScalar(i+k):i+k);
    const z=f.reduce((sum,k)=>sum+pos[k*3+2],0)/3;
    const t=Math.min(tiles-1,Math.max(0,Math.floor((z-lo)/(hi-lo)*tiles)));
    groups[t].push(...f);
   }
   const attrs=pr.listSemantics().map(name=>[name,pr.getAttribute(name)]);
   const material=pr.getMaterial();
   let first=true;
   for(let t=0;t<tiles;t++){
    const ids=groups[t];if(!ids.length)continue;
    const np=doc.createPrimitive().setMaterial(material);
    for(const [name,at] of attrs){
     const size=at.getElementSize(),src=at.getArray();
     const dst=new src.constructor(ids.length*size);
     for(let i=0;i<ids.length;i++)for(let c=0;c<size;c++)dst[i*size+c]=src[ids[i]*size+c];
     np.setAttribute(name,accessor(dst,at.getType()).setNormalized(at.getNormalized()));
    }
    np.setIndices(accessor(Uint32Array.from({length:ids.length},(_,i)=>i),'SCALAR'));
    if(first){
     mesh.removePrimitive(pr);pr.dispose();mesh.addPrimitive(np);first=false;
    }else{
     const label=node.getName()+'_part'+t;
     const nm=doc.createMesh(label).addPrimitive(np);
     const nn=doc.createNode(label).setMesh(nm);
     scene.addChild(nn);rewrite.add(nn);
    }
   }
  }

  // Give each rewritten mesh its own 16-bit grid, keeping the narrow joints and paint of the street.
  for(const node of rewrite){
   for(const pr of node.getMesh().listPrimitives()){
    const pos=pr.getAttribute('POSITION');
    const P=pos.getArray();
    const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
    for(let i=0;i<P.length;i++){
     const j=i%3;min[j]=Math.min(min[j],P[i]);max[j]=Math.max(max[j],P[i]);
    }
    if(!P.length)continue;
    const center=min.map((v,j)=>(v+max[j])/2);
    const half=Math.max(...min.map((v,j)=>(max[j]-v)/2),.001);
    const scale=[half,half,half];
    const Q=new Int16Array(P.length);
    for(let i=0;i<P.length;i++){
     const j=i%3;Q[i]=Math.round((P[i]-center[j])/scale[j]*32767);
    }
    pr.setAttribute('POSITION',accessor(Q,'VEC3').setNormalized(true));
    const nr=pr.getAttribute('NORMAL');
    if(nr){
     const N=nr.getArray(),NN=new Int8Array(N.length);
     for(let i=0;i<N.length;i++)NN[i]=Math.round(Math.max(-1,Math.min(1,N[i]))*127);
     pr.setAttribute('NORMAL',accessor(NN,'VEC3').setNormalized(true));
    }

    // Share identical vertices after quantization.
    const attrs=pr.listSemantics().map(n=>pr.getAttribute(n));
    const count=pos.getCount();
    const lookup=new Map(),remap=new Uint32Array(count),keep=[];
    for(let i=0;i<count;i++){
     let key='';
     for(const at of attrs)key+=at.getElement(i,[]).join(',')+';';
     let k=lookup.get(key);
     if(k===undefined){k=keep.length;lookup.set(key,k);keep.push(i);}
     remap[i]=k;
    }
    for(let j=0;j<attrs.length;j++){
     const at=attrs[j],size=at.getElementSize(),src=at.getArray();
     const dst=new src.constructor(keep.length*size);
     for(let i=0;i<keep.length;i++){
      for(let c=0;c<size;c++)dst[i*size+c]=src[keep[i]*size+c];
     }
     at.setArray(dst);
    }
    const ind=pr.getIndices();
    const indices=keep.length<=65535?new Uint16Array(ind?ind.getCount():count):new Uint32Array(ind?ind.getCount():count);
    for(let i=0;i<indices.length;i++)indices[i]=remap[ind?ind.getScalar(i):i];
    pr.setIndices(accessor(indices,'SCALAR'));
    node.setTranslation(center).setRotation([0,0,0,1]).setScale(scale);
   }
  }

  scene.setExtras({...scene.getExtras(),treeList:data.treeList});
  for(const node of rewrite){
   if(node.getName().startsWith('NW_BroadStreet_')){
    for(const pr of node.getMesh().listPrimitives()){
     if(!pr.getMaterial())throw new Error('Street mesh without material: '+node.getName());
    }
   }
  }
  await doc.transform(prune({keepLeaves:true,keepExtras:true}));
  doc.createExtension(KHRMeshQuantization).setRequired(true);
  doc.createExtension(EXTMeshoptCompression).setRequired(true)
    .setEncoderOptions({method:EXTMeshoptCompression.EncoderMethod.FILTER});
  await io.write(output,doc);
} else {
  throw new Error('Use read or write');
}
