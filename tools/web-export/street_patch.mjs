// Intermediate conversion for tools/town/newark/apply_broad_street.py.
//   node street_patch.mjs read IN.glb DATA.json
//   node street_patch.mjs write IN.glb DATA.json OUT.glb
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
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
      if ((!ground.has(material) && !furniture) || node.getName().startsWith('NW_BroadStreet_')) continue;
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

  // The packer expects ordinary world-space coordinates. Convert unchanged quantized nodes too.
  id=0;
  const changedIds=new Set(changes.keys());
  for(const node of root.listNodes()){
   const mesh=node.getMesh();
   if(!mesh||node.getName().startsWith('NW_BroadStreet_'))continue;
   const primitives=mesh.listPrimitives();
   const already=primitives.some(()=>false)||primitives.map(()=>id++).some(i=>changedIds.has(i));
   if(already)continue;
   const M=node.getWorldMatrix();
   for(const pr of primitives){
    const pos=pr.getAttribute('POSITION'),nor=pr.getAttribute('NORMAL');
    const n=pos.getCount(),P=new Float32Array(n*3),N=new Float32Array(n*3);
    for(let i=0;i<n;i++){
     const [x,y,z]=pos.getElement(i,[]);
     P.set([M[0]*x+M[4]*y+M[8]*z+M[12],
            M[1]*x+M[5]*y+M[9]*z+M[13],
            M[2]*x+M[6]*y+M[10]*z+M[14]],i*3);
     if(nor){
      const [a,b,c]=nor.getElement(i,[]);
      const q=[M[0]*a+M[4]*b+M[8]*c,M[1]*a+M[5]*b+M[9]*c,M[2]*a+M[6]*b+M[10]*c];
      const l=Math.hypot(...q)||1;
      N.set(q.map(v=>v/l),i*3);
     }
    }
    pr.setAttribute('POSITION',accessor(P,'VEC3'));
    if(nor)pr.setAttribute('NORMAL',accessor(N,'VEC3'));
   }
   node.setTranslation([0,0,0]).setRotation([0,0,0,1]).setScale([1,1,1]);
  }
  for(const ext of root.listExtensionsUsed()){
   if(['KHR_mesh_quantization','EXT_meshopt_compression'].includes(ext.extensionName))ext.dispose();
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
    sidewalk_joint_UNVERIFIED:{color:'#807c73',cat:'concrete'},
    median_brick_UNVERIFIED:{color:'#754b3e',cat:'brick'},
  };
  for (const [name,faces] of other) {
    let mat=root.listMaterials().find(m=>m.getName()===name);
    if (!mat) {
      const e=extra[name];
      if (!e) throw new Error('Missing material '+name);
      mat=doc.createMaterial(name).setBaseColorFactor([...linear(e.color),1])
        .setRoughnessFactor(.9).setMetallicFactor(0).setExtras({cat:e.cat});
    }
    const suffix=name==='sidewalk'||name==='kerb'?'walk':'surface';
    const label=name==='SW_asphalt_painted_newark'?'road':
      name==='sidewalk_joint_UNVERIFIED'?'walk_joint':suffix;
    const pr=doc.createPrimitive().setMaterial(mat);
    replace(pr,faces,Boolean(name==='SW_asphalt_painted_newark'));
    const mesh=doc.createMesh('NW_BroadStreet_'+label+'_UNVERIFIED_'+name).addPrimitive(pr);
    scene.addChild(doc.createNode(mesh.getName()).setMesh(mesh));
  }
  scene.setExtras({...scene.getExtras(),treeList:data.treeList});
  // Drop unused extensions so the standard packer starts from an ordinary raw model.
  await io.write(output,doc);
} else {
  throw new Error('Use read or write');
}
