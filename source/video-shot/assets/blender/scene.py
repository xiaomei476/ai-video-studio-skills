"""Cycles cutaway for the local-model cold start shot. Run from its own work folder.
blender.exe -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 5 -P scene.py -- --device CPU --pass draft
This module creates the original 3D layer only. run.py adds screen-space labels and times each run.
"""
import argparse,sys,bpy,math,random,json
from pathlib import Path
from math import sin,cos,pi,atan2,sqrt
from mathutils import Vector,Matrix
from bpy_extras.object_utils import world_to_camera_view

args=argparse.ArgumentParser()
args.add_argument('--device',choices=['CPU','CUDA','OPTIX'],required=True)
args.add_argument('--pass',dest='stage',choices=['draft','keys','full'],required=True)
args.add_argument('--frames',nargs='+',type=int,default=[1,17,31,47,70])
args.add_argument('--samples',type=int,default=12)
run=args.parse_args(sys.argv[sys.argv.index('--')+1:])
dest=Path.cwd()
raw=dest/'scratch'/run.stage
raw.mkdir(exist_ok=True,parents=True)
draft=run.stage=='draft'
R=random.Random(342)
S=bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o,do_unlink=True)
S.render.engine='CYCLES'
S.cycles.samples=3 if draft else run.samples
S.cycles.use_denoising=True
S.cycles.denoiser='OPENIMAGEDENOISE'
if hasattr(S.cycles,'denoising_use_gpu'): S.cycles.denoising_use_gpu=False
S.cycles.max_bounces=3
S.cycles.diffuse_bounces=1
S.cycles.glossy_bounces=2
S.cycles.transmission_bounces=3
S.cycles.transparent_max_bounces=5
S.cycles.sample_clamp_indirect=3
S.cycles.use_adaptive_sampling=False
S.cycles.use_light_tree=True
S.cycles.device='CPU'
if run.device!='CPU':
    cp=bpy.context.preferences.addons['cycles'].preferences
    cp.compute_device_type=run.device
    cp.get_devices_for_type(run.device)
    for d in cp.devices:d.use = d.type==run.device and '5060' in d.name
    enabled=[d.name for d in cp.devices if d.use]
    if not enabled: raise RuntimeError('Requested GPU unavailable; do not silently switch backend')
    S.cycles.device='GPU'
    print('SELECTED_BACKEND',cp.compute_device_type,enabled,'CYCLES',S.cycles.device,flush=True)
else: print('SELECTED_BACKEND CPU',flush=True)
S.render.resolution_x=1920;S.render.resolution_y=1080
S.render.resolution_percentage=40 if draft else 100
S.render.fps=24;S.frame_start=1;S.frame_end=72
S.render.image_settings.file_format='PNG'; S.render.image_settings.color_mode='RGB'
S.render.image_settings.compression=12
S.render.use_persistent_data=True
S.render.threads_mode='FIXED'; S.render.threads=5 if draft else 12
S.view_settings.view_transform='AgX'
S.view_settings.look='AgX - Medium High Contrast'
S.world.use_nodes=True
bg=S.world.node_tree.nodes.get('Background')
bg.inputs[0].default_value=(.045,.063,.091,1);bg.inputs[1].default_value=.4
def rgb(h):return tuple((int(h[i:i+2],16)/255)**2.2 for i in (0,2,4))+(1.,)
def material(n,h,metal=.0,rough=.32,emit=.0,trans=.0):
    m=bpy.data.materials.new(n);m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=rgb(h)
    p.inputs['Metallic'].default_value=metal
    p.inputs['Roughness'].default_value=rough
    if emit:
        p.inputs['Emission Color'].default_value=rgb(h)
        p.inputs['Emission Strength'].default_value=emit
    if trans:
        p.inputs['Transmission Weight'].default_value=trans
        p.inputs['IOR'].default_value=1.48
        # Keep the hardware visible through acrylic even at very low sample counts.
        tr=m.node_tree.nodes.new('ShaderNodeBsdfTransparent')
        mix=m.node_tree.nodes.new('ShaderNodeMixShader')
        mix.inputs[0].default_value=.68
        m.node_tree.links.new(p.outputs[0],mix.inputs[1]);m.node_tree.links.new(tr.outputs[0],mix.inputs[2])
        m.node_tree.links.new(mix.outputs[0],m.node_tree.nodes.get('Material Output').inputs[0])
    return m
floor=material('Anthracite','11191F',.34,.49)
pad=material('Graphite','27383F',.68,.29)
pcb=material('Teal enamel','17524B',.55,.32)
green=material('Module mask','1C736A',.44,.33)
chip=material('Chip package','142630',.31,.41)
die=material('GPU die','116464',.73,.18)
black=material('Polymer','111820',.16,.45)
silver=material('Nickel','ACBEC1',.83,.22)
al=material('Aluminum','637C80',.74,.22)
copper=material('Anodized copper','BB7441',.77,.27)
gold=material('Gold contacts','E1AA56',.7,.22)
trace=material('PCB pathways','346169',.7,.31)
tin=material('Solder','57696A',.72,.31)
aqua=material('Milk etched','91DDCB',.4,.27,.38)
led=material('Mint LEDs','55FFD0',.36,.22,2.4)
orange=material('Data shell','FF460A',.15,.23,1.32)
light=material('Data core','FFAE53',.1,.15,4.3)
glass=material('Acrylic','65DACC',.01,.075,0,.82)
seam=material('Acrylic edge','6CEBC6',.35,.23,.68)
rail=material('Bus edge','87C7B0',.57,.31,.19)
slit=material('Pale amber','FF953E',.31,.3,.52)
sp=material('Data sparks','FF7438',.03,.23,3.6)
camd=bpy.data.cameras.new('Macro');camd.lens=61
cam=bpy.data.objects.new('Dolly',camd);S.collection.objects.link(cam);S.camera=cam
def orient(v):return Vector(v).to_track_quat('-Z','Y').to_euler()
def lamp(name,loc,target,h,pwr,size,shape='DISK',sy=1):
    d=bpy.data.lights.new(name,'AREA')
    d.shape=shape;d.size=size
    if shape=='RECTANGLE':d.size_y=sy
    d.energy=pwr;d.color=rgb(h)[:3]
    o=bpy.data.objects.new(name,d);S.collection.objects.link(o)
    o.location=loc;o.rotation_euler=orient(Vector(target)-Vector(loc))
    return o
lamp('Cool softbox',(-5,-4,9),(-1,0,0),'D8F4FF',1100,6,'RECTANGLE',3)
lamp('Turquoise rim',(2,5,5),(1,0,.7),'59CECC',780,8,'RECTANGLE',.8)
lamp('Amber bounce',(8,-2,4),(3,-1,1),'FFC699',500,4,'RECTANGLE',3)
lamp('Key strip',(-1,-6,3),(-1,0,.5),'C5DBFF',390,6,'RECTANGLE',1)
lamp('Rear edge',(-7,2,3),(-5,0,1),'73DCBA',370,4,'RECTANGLE',.45)
mesh_cache={}
def box(name,pos,dims,mat,r=.0,ang=0):
    # Mesh cache keeps replicated bevels and memory chips inexpensive.
    key=(tuple(round(i,4) for i in dims),mat.name,round(r,4))
    if key not in mesh_cache:
        import bmesh
        bm=bmesh.new()
        bmesh.ops.create_cube(bm,size=1)
        bmesh.ops.scale(bm,vec=Vector(dims),verts=list(bm.verts))
        if r>0:
            bmesh.ops.bevel(bm,geom=list(bm.edges),offset=min(r,min(dims)*.44),segments=3 if r>=.035 else 2,affect='EDGES',profile=.5)
        m=bpy.data.meshes.new(name)
        bm.to_mesh(m);bm.free();m.materials.append(mat)
        mesh_cache[key]=m
    o=bpy.data.objects.new(name,mesh_cache[key]);S.collection.objects.link(o)
    o.location=pos;o.rotation_euler[2]=ang
    return o
def cylinder(name,pos,r,height,mat,n=16):
    import bmesh
    key=(r,height,mat.name,n)
    if key not in mesh_cache:
        bm=bmesh.new()
        bmesh.ops.create_cone(bm,cap_ends=True,cap_tris=False,segments=n,radius1=r,radius2=r,depth=height)
        m=bpy.data.meshes.new(name);bm.to_mesh(m);bm.free();m.materials.append(mat);mesh_cache[key]=m
    o=bpy.data.objects.new(name,mesh_cache[key]);S.collection.objects.link(o);o.location=pos;return o
def point(x,y=0,rot=.39):
    def transform(a,b,z):return (x+a*cos(rot)-b*sin(rot),y+a*sin(rot)+b*cos(rot),z)
    def part(n,loc,dims,mat,r=.01,ang=0):return box(n,transform(*loc),dims,mat,r,rot+ang)
    return transform,part
def screw(t,x,y,z,r=.085):
    cylinder('Steel retainer',t(x,y,z),r,.04,silver)
    for a in (-.67,.9):box('Slot',t(x,y,z+.022),(r*1.54,r*.31,.006),black,0,a)
def tracepath(seq,w,mat,z=.01):
    for (x,y),(u,v) in zip(seq,seq[1:]):
        box('Trace',((x+u)/2,(y+v)/2,z),(math.hypot(u-x,v-y)+w*.6,w,.008),mat,0,atan2(v-y,u-x))
box('PCB base',(0,0,-.31),(54,38,.6),floor)
# Receding circuit traces, capped by plated vias.
for i in range(48):
    side=1 if i%2 else -1
    start=R.uniform(-11,9); y=side*R.uniform(1.15,5.)
    dx=R.choice([-1,1]); l=R.uniform(.5,3)
    for j in range(R.randint(1,4)):
        yy=y+side*.11*j
        tracepath([(start,yy),(start+l*dx,yy),(start+(l+.58)*dx,yy+.58*side),(start+(l+1.2)*dx,yy+.58*side)],.017,pad if i%4 else trace,-.003)
        cylinder('Plated via',(start,yy,-.004),.032,.01,trace,10)
for x in [-9,-7.7,-4,-3.4,1.7,7.9,9.4]:
    for y in [-3.4,2.7,3.6]:
        if R.random()<.23: continue
        for j in range(R.randint(2,7)):
            box('Resistor',(x+.19*j,y,0),(.11,.245,.08),pad,.009)
            for s in (-1,1):box('Tin',(x+.19*j,y+.089*s,.03),(.115,.062,.053),tin,.004)
# Exposed sockets on motherboard.
def dock(t,part,w,h):
    part('Socket',(0,0,.1),(w,h,.18),black,.065)
    part('Nickel edge',(0,0,.205),(w-.05,h-.05,.055),al,.022)
    part('Raised tray',(0,0,.29),(w-.10,h-.10,.13),pad,.048)
    for s in [-1,1]:
        part('Inlay',(s*(w/2-.12),0,.359),(.025,h-.46,.018),rail,.008)
        for k in [-1,1]:screw(t,s*(w/2-.15),k*(h/2-.14),.357,.064)
    for i in range(5):part('Diagnostic LED',(-w*.22+i*.126,-h/2+.04,.28),(.071,.039,.044),led if i<3 else tin,.008)
# NVMe M.2 SSD.
ts,bs=point(-5.67,-.08)
dock(ts,bs,1.98,4.33)
bs('NVMe board',(0,0,.466),(1.38,3.95,.145),pcb,.03)
bs('Card edge',(0,0,.418),(1.395,3.94,.022),gold,.009)
for j in range(23):
    if j in [5,6]:continue
    bs('Contact',((j-11)*.053,-1.84,.554),(.032,.235,.027),gold,.006)
for k,y in enumerate([-1.11,.01,1.13]):
    bs('Package socket',(0,y,.557),(1.13,.991,.06),tin,.017)
    bs('NAND flash',(0,y,.65),(1.1,.96,.16),chip,.045)
    for dy in [.25,.321,.388]:bs('Etched code',(-.18,y+dy,.732),(.48,.012,.005),al,.001)
    cylinder('Pin 1',ts(-.42,y-.33,.732),.03,.006,aqua)
    for s in (-1,1):
        for j in range(8):bs('Connector',(s*.592,y-.38+j*.114,.55),(.065,.052,.045),silver,.003)
screw(ts,0,1.845,.58,.106)
for x in (-.798,.798):bs('Light pipe',(x,0,.445),(.041,3.62,.049),seam,.012)
# Bank of RAM sockets. Big, exposed black packages and gold edge contacts.
tr,br=point(-1.91,.01,.49)
dock(tr,br,2.46,4.51)
for bank,x in enumerate([-.72,0,.72]):
    br('DIMM socket',(x,0,.433),(.37,4.115,.16),black,.025)
    br('DIMM PCB',(x,0,1.063),(.10,3.96,1.16),green,.045)
    for s in [-1,1]:
        br('Latch',(x,s*2.03,.67),(.31,.16,.51),al,.049)
        br('Latch tip',(x,s*1.987,.948),(.34,.24,.09),silver,.022)
        for i in range(36):
            if i in [19,20]:continue
            br('Gold tooth',(x+s*.061,-1.84+i*.105,.625),(.025,.066,.19),gold,.004)
        for i in range(7):
            y=(i-3)*.531
            br('Memory chip',(x+s*.093,y,1.114),(.119,.445,.67),chip,.024)
            for dy in [-.13,0,.13]:br('Trace',(x+s*.058,y+dy,1.525),(.014,.016,.145),aqua,.002)
            br('Chip ID',(x+s*.157,y,1.32),(.008,.25,.016),al,.001)
    br('Acrylic bar',(x,0,1.638),(.178,3.923,.108),glass,.028)
    br('Lamp',(x,0,1.658),(.063,3.89,.039),led if bank==2 else seam,.017)
# PCB under acrylic, exposed GPU at center, VRAM surrounds the compute die.
tv,bv=point(4.48,.02,.31)
dock(tv,bv,4.54,4.26)
for dx in (-1.82,1.82):
    for dy in (-1.56,1.56):
        cylinder('Standoff',tv(dx,dy,.514),.096,.31,copper)
bv('GPU PCB',(0,0,.661),(4.113,3.84,.153),pcb,.061)
bv('GPU PCB cut edge',(0,0,.612),(4.129,3.85,.017),copper,.008)
for k in range(37):
    if k in [9,10]:continue
    bv('PCIe contact',(-1.32+k*.072,-1.862,.734),(.049,.22,.024),gold,.004)
for x in [-1.96,1.96]:
    for y in [-1.81,1.81]:screw(tv,x,y,.763,.078)
for y in (-1.35,1.35):
    for x in [-.72,0,.72]:
        bv('VRAM base',(x,y,.77),(.68,.56,.07),al,.021)
        bv('VRAM chip',(x,y,.859),(.626,.519,.153),black,.026)
        bv('VRAM mint outline',(x,y,.94),(.575,.475,.037),seam,.011)
        bv('VRAM etched',(x,y,.97),(.53,.422,.041),green,.016)
        for j in range(3):bv('Hatch',(x-.125,y-.105+j*.055,.995),(.146,.02,.006),aqua,.002)
for x in [-1.387,1.387]:
    for y in [-.72,0,.72]:
        bv('VRAM base',(x,y,.77),(.56,.68,.07),al,.021)
        bv('VRAM chip',(x,y,.859),(.519,.626,.153),black,.026)
        bv('VRAM outline',(x,y,.94),(.475,.575,.037),seam,.011)
        bv('VRAM etched',(x,y,.97),(.422,.53,.041),green,.016)
        bv('Index mark',(x-.058,y-.185,.995),(.173,.018,.006),aqua,.002)
for s in (-1,1):
    for j in range(13):
        bv('Power stage',(s*1.835,-1.45+j*.245,.826),(.19,.178,.182),tin,.018)
        bv('Capacitor pin',(s*1.835,-1.45+j*.245,.924),(.092,.097,.012),silver,.005)
    for y in [-1.5,1.5]:
        cylinder('Capacitor',tv(s*1.373,y,.88),.153,.292,pad)
        cylinder('Capacitor seal',tv(s*1.373,y,1.031),.145,.019,silver)
        bv('Capacitor slot',(s*1.373,y,1.045),(.216,.02,.012),al,.003)
for rv,h,mat in [(2.07,.795,tin),(1.986,.871,black),(1.86,.947,copper),(1.834,1.023,pad),(1.634,1.10,silver),(1.57,1.176,die)]:
    bv('Processor',(0,0,h),(rv,rv,.078),mat,.026)
for i in range(8):
    for j in range(8):
        bv('Die partition',((i-3.5)*.18,(j-3.5)*.18,1.221),(.159,.159,.01),green if (i+j)%4 else pcb,.004)
bv('Clear lid',(0,0,1.328),(1.64,1.64,.18),glass,.055)
for s in (-1,1):
    bv('Polished seam',(s*.794,0,1.402),(.022,1.55,.021),seam,.007)
    bv('Polished seam',(0,s*.794,1.402),(1.55,.022,.021),seam,.007)
for j in range(11):
    bv('Heatsink fin',((j-5)*.26,1.786,.911),(.11,.19,.324),al,.022)
# Parallel lanes and recessed rails on the backplane.
for a,b,lane_count in [(-5.5,-1.86,5),(-1.85,4.31,9)]:
    for j in range(lane_count):
        y=(j-(lane_count-1)/2)*.154
        box('Bus shield',((a+b)/2,y,.061),(b-a,.113,.098),pad,.017)
        box('Copper lane',((a+b)/2,y,.12),(b-a,.059,.018),copper if j%2 else gold,.008)
        box('Bus illumination',((a+b)/2,y,.132),(b-a,.018,.01),slit,.002)
    for s in (-1,1):
        box('Bus frame',((a+b)/2,s*(lane_count*.077+.043),.079),(b-a,.109,.132),al,.016)
        box('Bus frame edge',((a+b)/2,s*(lane_count*.077+.043),.155),(b-a,.028,.028),rail,.007)
# Physical directional chevrons and indicators.
for group in [[-4.18,-3.895,-3.61],[.32,.643,.966,1.289,1.612]]:
    for x in group:
        for s in (-1,1):box('Chevron',(x,-1+s*.078,.078),(.244,.05,.035),seam,.008,-s*.71)
# Light packets, small fragments and a moving bounce pool.
def path(t):
    # Smooth arrival in each memory bank.
    t=max(0.,min(1.,t))
    if t<.46:
        a=t/.46
        return Vector((-5.66+3.845*a,-.14,.98+.95*a+.119*sin(a*pi)))
    a=(t-.46)/.54
    return Vector((-1.815+4.976*a,-.14-.289*a,1.93-.82*a+.14*sin(a*pi)))
packet=[]
for j in range(7):
    g=[]
    for y in [-.196,.196]:
        g += [(box('Payload',(0,0,0),(.222,.35,.216),orange,.032),(0,y,0)),
              (box('Beacon',(0,0,0),(.053,.30,.014),light,.008),(.047,y,.108))]
    packet.append(g)
motes=[]
for i in range(57):
    size=R.uniform(.013,.049)
    ob=box('Photon',(0,0,0),(size*R.uniform(1.2,4),size,size),light if i%3==0 else sp,.003)
    motes.append((ob,R.random()*.253,R.uniform(-.36,.36),R.uniform(-.10,.25),R.random()*pi*2))
glow=bpy.data.lights.new('Moving light','POINT');glow.color=(1,.21,.025);glow.shadow_soft_size=.63
em=bpy.data.objects.new('Warm reflection',glow);S.collection.objects.link(em)
def ease(t):
    t=max(0.,min(1.,t));return .5-.5*cos(pi*t)
hits=[]
for i in range(3):
    hits.append(bv('Memory active',(-1.387,(i-1)*.72,.999),(.381,.488,.019),led,.008))
def frame(i):
    S.frame_set(i)
    t=(i-1)/71
    blend=ease(t)
    target=Vector((-.58+1.06*blend,.0,1.02+.125*sin(pi*t)))
    alpha=math.radians(35+2.2*blend);az=math.radians(5.85-5.4*blend)
    dist=28.85-1.73*sin(pi*t)
    cam.location=target+dist*Vector((sin(az)*cos(alpha),-cos(az)*cos(alpha),sin(alpha)))
    cam.rotation_euler=orient(target-cam.location)
    phase=t*1.184+.051
    for j,g in enumerate(packet):
        u=phase-.033*j
        w=ease((u+.026)/.046)*ease((1.03-u)/.069)
        p=path(u)
        for ob,off in g:
            ob.location=p+Vector(off)*w;ob.scale=(w,w,w);ob.hide_render=w<.01
    for ob,dt,dy,dz,rnd in motes:
        u=phase-dt
        w=ease((u+.02)/.063)*ease((1.02-u)/.071)*(.6+.4*sin(rnd+t*16))
        ob.location=path(u)+Vector((.0,dy+sin(rnd+t*8)*.125,dz+.17+.09*sin(rnd+t*10)))
        ob.scale=(w,w,w);ob.hide_render=w<.025
    for n,o in enumerate(hits):
        w=ease((phase-1.-n*.03)/.09)
        o.scale=(w,w,1);o.hide_render=w<.01
    em.location=path(phase-.075)+Vector((0,0,.065))
    glow.energy=51*ease((phase+.05)/.13)*ease((1.237-phase)/.151)
    bpy.context.view_layer.update()
    def coords(v):
        pos=world_to_camera_view(S,cam,Vector(v))
        return (round(1920*pos.x),round(1080*(1-pos.y)))
    return [coords(ts(0,1.15,.75)),coords(tr(0,1.32,1.666)),coords((1.10,.694,.16)),coords(tv(-1.387,.72,1.02))]
coords={}
for idx in (range(1,73) if run.stage=='full' else run.frames):
    coords[idx]=frame(idx)
    S.render.filepath=str(raw/f'{idx:03}.png')
    bpy.ops.render.render(write_still=True)
    print('SAVED',idx,coords[idx],flush=True)
(raw/'tracks.json').write_text(json.dumps(coords),encoding='utf8')
