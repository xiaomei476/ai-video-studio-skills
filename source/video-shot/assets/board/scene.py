"""09A • GPU and local memory. A teaching schematic, not PCB manufacturing data.
Blender 5.3, factory startup. Edit layout.svg in work/, then run route.py board keys.
"""
import sys, math, json, re, random
from pathlib import Path
from xml.etree import ElementTree as ET
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from bpy_extras.object_utils import world_to_camera_view

stage, device = sys.argv[sys.argv.index('--')+1:]
keys = stage=='keys'
root = Path.cwd()
S = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj,do_unlink=True)
S.render.engine='CYCLES'
S.cycles.samples=5 if keys else 40
S.cycles.use_denoising=True
S.cycles.denoiser='OPENIMAGEDENOISE'
if hasattr(S.cycles,'denoising_use_gpu'):
    S.cycles.denoising_use_gpu=False
S.cycles.max_bounces=4
S.cycles.sample_clamp_indirect=3
S.cycles.use_adaptive_sampling=False
S.cycles.device='CPU'
enabled=['CPU']
if device!='CPU':
    cp=bpy.context.preferences.addons['cycles'].preferences
    cp.compute_device_type=device
    cp.get_devices_for_type(device)
    for dev in cp.devices:
        dev.use=dev.type==device and '5060' in dev.name
    enabled=[dev.name for dev in cp.devices if dev.use]
    if not enabled:
        raise RuntimeError('Requested backend unavailable. No implicit fallback.')
    S.cycles.device='GPU'
print('CYCLES',device,enabled,flush=True)
S.render.resolution_x,S.render.resolution_y=1920,1080
S.render.resolution_percentage=50 if keys else 100
S.render.image_settings.file_format='PNG'
S.render.image_settings.color_mode='RGB'
S.render.use_persistent_data=True
S.render.fps=24
S.frame_start,S.frame_end=1,48
S.view_settings.view_transform='AgX'
S.view_settings.look='AgX - Medium High Contrast'
S.world.node_tree.nodes.get('Background').inputs[0].default_value=(.026,.049,.083,1)
rng=random.Random(436)

def material(name,rgb,metal=.2,rough=.33,light=0):
    m=bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF').inputs
    m.diffuse_color=(*rgb,1)
    bs['Base Color'].default_value=(*rgb,1)
    bs['Metallic'].default_value=metal
    bs['Roughness'].default_value=rough
    if light:
        bs['Emission Color'].default_value=(*rgb,1)
        bs['Emission Strength'].default_value=light
    return m

fr4=material('Solder mask',(.008,.041,.051),.28,.4)
ink=material('Silkscreen',(.27,.51,.50),.25,.39)
black=material('Carbon',(.005,.011,.017),.15,.3)
ceramic=material('Graphite package',(.031,.049,.074),.42,.32)
nickel=material('Satin nickel',(.36,.46,.55),.85,.26)
gold=material('Gold contacts',(.94,.48,.116),.82,.24)
copper=material('Copper',(.87,.31,.065),.79,.24,.34)
signal=material('Transfer',(.15,.99,.86),.24,.18,5)
white=material('Laser etch',(.81,.94,1),.37,.3,.25)
jade=material('Substrate',(.005,.115,.108),.5,.28)
silicon=material('Die',(.011,.034,.093),.59,.16)
tiles=[material('Array '+str(i),c,.62,.25) for i,c in enumerate(
       [(.025,.18,.25),(.019,.11,.18),(.067,.15,.27),(.08,.29,.3)])]

def link(name,data,loc):
    obj=bpy.data.objects.new(name,data)
    S.collection.objects.link(obj)
    obj.location=loc
    return obj

# Actual ink outlines, transformed in data space before extrusion and bevel.
if 'FINISHED' not in bpy.ops.import_curve.svg(filepath=str(root/'traces.svg')):
    raise RuntimeError('SVG import failed')
tracks=[o for o in S.objects if o.type=='CURVE']
if len(tracks)!=12 or any(len(o.data.splines)!=1 or not o.data.splines[0].use_cyclic_u for o in tracks):
    raise RuntimeError('Expected twelve closed outlines')
bpy.context.view_layer.update()
verts=[o.matrix_world @ v.co for o in tracks for v in o.data.splines[0].bezier_points]
bounds=[(min(v[i] for v in verts),max(v[i] for v in verts)) for i in (0,1)]
scale=4.60/(bounds[0][1]-bounds[0][0])
if abs(scale*(bounds[1][1]-bounds[1][0])-4.20)>.002:
    raise ValueError(bounds)
align=Matrix.Translation((-1.02,.2,0)) @ Matrix.Scale(scale,4) @ Matrix.Translation((-bounds[0][0],-sum(bounds[1])/2,0))
for o in tracks:
    c=o.data
    c.transform(align @ o.matrix_world)
    # SVG unit conversion also scales Bézier radii. Keep the thickness in world units.
    for pt in c.splines[0].bezier_points:
        pt.radius=1.0
    o.matrix_world=Matrix.Identity(4)
    o.location.z=.018
    c.materials.clear()
    c.materials.append(copper)
    c.dimensions='2D'
    c.fill_mode='BOTH'
    c.resolution_u=5
    c.extrude=.012
    c.bevel_depth=.004
    c.bevel_resolution=2

# Centre lines and copper share a single source. Reject unsupported SVG edits.
tree=ET.parse('layout.svg')
if tree.getroot().get('viewBox')!='0 0 460 420' or any('transform' in e.attrib for e in tree.iter()):
    raise ValueError('Bake all SVG transforms, keep the 460 x 420 viewBox')
group=bpy.data.node_groups.new('GN_BusPulse','GeometryNodeTree')
def port(name,side,kind):
    return group.interface.new_socket(name=name,in_out=side,socket_type='NodeSocket'+kind)
port('Geometry','INPUT','Geometry')
port('Geometry','OUTPUT','Geometry')
for name,default in [('Start',.2),('End',.31)]:
    s=port(name,'INPUT','Float')
    s.min_value,s.max_value,s.default_value=0,1,default
def node(kind,x,y):
    n=group.nodes.new(kind)
    n.location=(x,y)
    return n
gi=node('NodeGroupInput',-550,80)
trim=node('GeometryNodeTrimCurve',-320,80)
trim.mode='FACTOR'
circle=node('GeometryNodeCurvePrimitiveCircle',-320,-200)
circle.inputs['Resolution'].default_value=12
circle.inputs['Radius'].default_value=.019
pipe=node('GeometryNodeCurveToMesh',-60,80)
pipe.inputs['Fill Caps'].default_value=True
mat=node('GeometryNodeSetMaterial',160,80)
mat.inputs['Material'].default_value=signal
go=node('NodeGroupOutput',380,80)
for src,x,dst,y in ((gi,'Geometry',trim,'Curve'),(gi,'Start',trim,'Start'),(gi,'End',trim,'End'),
                     (trim,'Curve',pipe,'Curve'),(circle,'Curve',pipe,'Profile Curve'),
                     (pipe,'Mesh',mat,'Geometry'),(mat,'Geometry',go,'Geometry')):
    group.links.new(src.outputs[x],dst.inputs[y])
pulses=[]
for i,element in enumerate(tree.findall('.//{*}path')):
    d=element.attrib['d']
    if not re.fullmatch(r'M [\d.]+,[\d.]+(?: L [\d.]+,[\d.]+)+',d):
        raise ValueError('Use absolute M x,y L x,y polylines')
    pts=[(-1.02+float(x)/100,2.3-float(y)/100,.053,1) for x,y in re.findall(r'([\d.]+),([\d.]+)',d)]
    c=bpy.data.curves.new('Line '+str(i),'CURVE')
    c.dimensions='3D'
    poly=c.splines.new('POLY')
    poly.points.add(len(pts)-1)
    for pt,co in zip(poly.points,pts):
        pt.co=co
    o=link('Pulse '+str(i),c,(0,0,0))
    pulses.append(o)
    mod=o.modifiers.new('Signal','NODES')
    mod.node_group=group
    middle=[.36,.45,.28,.335,.57,.67,.46,.59,.74,.54,.64,.71][i]
    for label,offset in [('Start',0),('End',.072+.02*(i%3))]:
        prop=group.interface.items_tree[label].identifier
        socket=getattr(mod.properties.inputs,prop)
        for t,f in [(1,.055),(24,middle),(48,.84)]:
            socket.value=float(f+offset)
            if not socket.keyframe_insert(data_path='value',frame=t):
                raise RuntimeError('Missing pulse keyframe')

# Model each distinct shape once. Repeated components share mesh data and materials.
cache={}
def box(name,xyz,dims,m,r=.012):
    key=(dims,m,r)
    if key not in cache:
        mesh=bpy.data.meshes.new(name)
        bm=bmesh.new()
        bmesh.ops.create_cube(bm,size=1)
        bmesh.ops.scale(bm,vec=Vector(dims),verts=bm.verts[:])
        if r:
            bmesh.ops.bevel(bm,geom=bm.edges[:],offset=min(r,.41*min(dims)),segments=4,affect='EDGES')
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(m)
        cache[key]=mesh
    return link(name,cache[key],xyz)

def text(body,x,y,z,size,m):
    font=bpy.data.curves.new(body,'FONT')
    font.body=body
    font.align_x='CENTER'
    font.align_y='CENTER'
    font.size=size
    font.extrude=.002
    font.bevel_depth=.001
    font.bevel_resolution=2
    font.materials.append(m)
    return link(body,font,(x,y,z))

def dot(x,y,z,r,h,m):
    key=(r,h,m)
    if key not in cache:
        mesh=bpy.data.meshes.new('Pad')
        bm=bmesh.new()
        bmesh.ops.create_cone(bm,cap_ends=True,segments=32,radius1=r,radius2=r,depth=h)
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(m)
        cache[key]=mesh
    return link('Pad',cache[key],(x,y,z))

def frame(x,y,w,h,z,m,width):
    for s in (-1,1):
        box('Rule',(x+s*w/2,y,z),(width,h,.004),m,0)
        box('Rule',(x,y+s*h/2,z),(w,width,.004),m,0)

box('Board',(0,0,-.145),(23,16,.29),fr4,.06)
critical=[]
gx,gy=-3.2,.2
for title,z,w,h,m,r in [('Socket',.095,4.54,.17,black,.08),('BGA',.215,4.38,.12,jade,.04),
                        ('Rim',.332,3.77,.12,nickel,.05),('Gasket',.397,3.45,.06,black,.022),
                        ('Compute die',.462,3.35,.115,silicon,.046)]:
    critical.append(box(title,(gx,gy,z),(w,w,h),m,r))
for i in range(8):
    for j in range(8):
        if 2<=j<6 and 0<i<7:
            continue
        x,y=gx+(i-3.5)*.391,gy+(j-3.5)*.391
        box('Core',(x,y,.526),(.356,.355,.011),rng.choice(tiles))
        for k in range(4):
            box('Cell',(x-.117+k*.078,y,.534),(.022,.299,.004),silicon,0)
frame(gx,gy,2.24,1.38,.524,jade,.018)
critical.append(text('GPU',gx,gy+.074,.533,.78,white))
for i in range(7):
    box('Index',(gx+(i-3)*.123,gy-.411,.529),(.077,.028,.008),signal)
for s in [-1,1]:
    for i in range(24):
        for x,y in [(gx+s*2.03,gy+(i-11.5)*.162),(gx+(i-11.5)*.162,gy+s*2.03)]:
            box('Contact',(x,y,.285),(.095,.095,.032),gold)
    for t in [-1,1]:
        dot(gx+s*2.036,gy+t*2.036,.286,.083,.032,nickel)
        dot(gx+s*2.036,gy+t*2.036,.305,.036,.013,black)

for i in range(3):
    x,y=4.65,gy+(1-i)*1.8
    frame(x,y,2.82,1.53,.006,ink,.012)
    for s in (-1,1):
        for k in range(13):
            box('Solder',(x+(k-6)*.173,y+s*.637,.047),(.079,.158,.085),nickel)
        for k in range(4):
            box('Readout',(x+s*1.218,y+(k-1.5)*.18,.05),(.245,.098,.066),gold)
    critical.append(box('Memory',(x,y,.151),(2.46,1.26,.22),black,.056))
    critical.append(box('VRAM cap',(x,y,.275),(2.37,1.17,.125),ceramic,.04))
    dot(x-.975,y+.38,.339,.048,.01,gold)
    critical.append(text('VRAM',x,y+.081,.351,.473,white))
    text('M   /   0'+str(i+1),x,y-.305,.351,.132,ink)
    for s in (-1,1):
        box('Etch',(x+s*.735,y-.305,.352),(.37,.012,.005),nickel)
for x in (-.795,3.103):
    for group_idx in (-1,0,1):
        for k in range(4):
            y=.2+group_idx*(.94 if x<0 else 1.80)+(k-1.5)*.18
            dot(x,y,.036,.063,.04,gold)
            dot(x,y,.059,.033,.01,signal)
# Secondary detail kept darker than the explanation.
for s in [-1,1]:
    for i in range(16):
        y=gy+s*(2.84+.097*i)
        box('Fan-out',(0,y,.004),(18,.027,.006),jade if i%4 else black,0)
        for x in (-4.95,-2.85,-.75,1.35,3.45,5.55):
            if i%3==0:
                dot(x+.053*i,y,.009,.045,.012,nickel)
                dot(x+.053*i,y,.018,.024,.009,black)
    for i in range(24):
        x=-6.87+i*.579
        y=gy+s*(3.4 if i%5 else 3.78)
        box('Ceramic',(x,y,.066),(.336,.163,.126),ceramic)
        for t in [-1,1]:
            box('End cap',(x+.142*t,y,.069),(.062,.175,.14),nickel)
    for x in (-6.12,6.67):
        y=gy+s*2.37
        for r,z,h,m in [(.34,.021,.033,gold),(.293,.079,.112,black),(.241,.155,.12,nickel)]:
            dot(x,y,z,r,h,m)
        for angle in (.32,1.891):
            box('Screw drive',(x,y,.214),(.331,.052,.014),black).rotation_euler.z=angle
    for i in range(14):
        x=-6.9+i*.1 if s<0 else 6.32+i*.1
        box('Rails',(x,gy,.004),(.027,3.72,.007),jade,0)
        for t in (-1,1):
            dot(x,gy+t*1.85,.013,.024,.011,ink)
    for i in range(10):
        x=-.66+i*.356
        y=gy+s*2.52
        box('Filter',(x,y,.068),(.179,.32,.13),ceramic)
        for t in (-1,1):
            box('Pads',(x,y+t*.148,.065),(.184,.055,.133),nickel)
for x in (-6.22,6.93):
    for i in range(5):
        y=gy+(i-2)*.697
        box('Choke',(x,y,.142),(.71,.56,.258),black,.045)
        box('Cap',(x,y,.277),(.624,.484,.045),ceramic)
        box('Line',(x-.21,y,.302),(.039,.349,.01),nickel)
for i in range(2):
    y=gy+(-1 if i else 1)*.90
    for j in range(8):
        dot(1.26+j*.176,y,.012,.037,.022,nickel)
        dot(1.26+j*.176,y,.026,.021,.009,black)

def aim(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
def lamp(name,pos,power,size,color,target=(0,0,0)):
    data=bpy.data.lights.new(name,'AREA')
    data.energy=power
    data.shape='DISK'
    data.size=size
    data.color=color
    aim(link(name,data,pos),target)
lamp('Cool key',(-5,1,8),640,6,(.55,.81,1))
lamp('Large softbox',(5,-4,6),480,5,(.87,.94,1))
lamp('Amber rim',(3,6,3.1),680,4,(1,.46,.145))
lamp('Edge',(-5,-4,2),280,3,(.12,.85,1),(-3,0,0))
cam=link('Camera',bpy.data.cameras.new('Camera'),(0,0,15))
cam.data.type='ORTHO'
S.camera=cam
def view(pos,target,scale):
    cam.location=pos
    aim(cam,target)
    cam.data.ortho_scale=scale
    bpy.context.view_layer.update()
views={'hero':((3.5,-11,18),(.12,.12,.17),14.15),
       'plan':((0,0,18),(0,0,0),14.6),
       'macro':((1.25,-11,6.4),(1.27,.08,.17),5.7)}

def geometry(obj,dg):
    evaluated=obj.evaluated_get(dg)
    me=evaluated.to_mesh()
    bm=bmesh.new()
    try:
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm,verts=bm.verts[:],dist=.000001)
        if not bm.faces or not all(math.isfinite(v) for pt in bm.verts for v in pt.co):
            raise ValueError('Invalid geometry: '+obj.name)
        bad=sum(not e.is_manifold for e in bm.edges)
        return len(bm.faces),bad,round(abs(bm.calc_volume()),8)
    finally:
        bm.free()
        evaluated.to_mesh_clear()
view(*views['hero'])
S.frame_set(24)
dg=bpy.context.evaluated_depsgraph_get()
checks=[geometry(o,dg) for o in tracks+pulses]
print('Evaluated mesh (faces, open edges, volume)',checks,flush=True)
if any(bad or v<=0 for _,bad,v in checks):
    raise RuntimeError('Open or flat copper/pulse')
# Check the actual surface and movement, not just the object count or render exit.
def surface(o):
    e=o.evaluated_get(dg)
    me=e.to_mesh()
    try:
        points=[e.matrix_world @ v.co for v in me.vertices]
        if min(v.z for v in points)<0 or max(v.z for v in points)>.036:
            raise ValueError('Out-of-scale copper: '+o.name)
        return BVHTree.FromPolygons(points,[list(p.vertices) for p in me.polygons])
    finally:
        e.to_mesh_clear()
surfaces=[surface(o) for o in tracks]
positions=[]
for t in (1,24,48):
    S.frame_set(t)
    xs=[]
    for obj in pulses:
        e=obj.evaluated_get(dg)
        me=e.to_mesh()
        try:
            pts=[e.matrix_world @ v.co for v in me.vertices]
            xs.append(round(sum(v.x for v in pts)/len(pts),4))
            for pt in pts:
                if not any(bvh.ray_cast(pt+Vector((0,0,.01)),Vector((0,0,-1)),.07)[0] is not None for bvh in surfaces):
                    raise ValueError('Pulse off copper at frame '+str(t)+': '+str(pt))
        finally:
            e.to_mesh_clear()
    positions.append(xs)
if not all(first<mid<last for first,mid,last in zip(*positions)):
    raise RuntimeError('Pulse movement failed')
S.frame_set(24)
uv=[world_to_camera_view(S,cam,ob.matrix_world @ Vector(c)) for ob in critical for c in ob.bound_box]
margin=min(min(v.x,v.y,1-v.x,1-v.y) for v in uv)
if margin<.02:
    raise ValueError('Reframe camera: '+str(margin))
report=dict(blender=bpy.app.version_string,backend=device,enabled=enabled,samples=S.cycles.samples,
            tracks=len(tracks),pulses=len(pulses),checked_faces=sum(f for f,_,_ in checks),
            open_edges=sum(b for _,b,_ in checks),hero_margin=round(margin,4),pulse_x=positions)
Path(stage+'.json').write_text(json.dumps(report,indent=2),encoding='utf8')
if not keys:
    bpy.ops.wm.save_as_mainfile(filepath=str(root/'board.blend'),compress=True)
for name in (views if keys else ['hero']):
    view(*views[name])
    S.render.filepath=str(root/('keys' if keys else '.')/(name+'.png'))
    if 'FINISHED' not in bpy.ops.render.render(write_still=True):
        raise RuntimeError('No render')
