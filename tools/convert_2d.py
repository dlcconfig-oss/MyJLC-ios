import pathlib, re, json, math, yaml
root=pathlib.Path('restored')
src=next(root.rglob('ProjectSettings/ProjectVersion.txt')).parent.parent/'Assets'
dst=pathlib.Path('GodotData')
def docs(p):
    s=p.read_text(errors='replace')
    for m in re.finditer(r'^--- !u!(\d+) &(-?\d+)[^\n]*\n(.*?)(?=^--- !u!|\Z)',s,re.M|re.S):
        try:
            d=yaml.safe_load(m[3])
            if isinstance(d,dict): yield int(m[2]),next(iter(d.values()))
        except yaml.YAMLError: continue
def fid(v): return int((v or {}).get('fileID',0))
def q(v): return json.dumps(str(v),ensure_ascii=False)
guid={}
for p in src.rglob('*.meta'):
    m=re.search(r'^guid:\s*(\w+)',p.read_text(errors='replace'),re.M)
    if m: guid[m[1]]=p.with_suffix('')
from PIL import Image
sprite_cache={}
def resolve_sprite(ref):
    asset=guid.get(ref.get('guid'))
    if not asset: return None
    if asset.suffix.lower() in {'.png','.jpg','.jpeg','.webp'}:
        return asset.relative_to(src).as_posix(), None, 100, (0,0)
    if asset.suffix!='.asset': return None
    if asset in sprite_cache: return sprite_cache[asset]
    result=None
    for _,s in docs(asset):
        rd=s.get('m_RD') or {}
        tex=guid.get((rd.get('texture') or {}).get('guid'))
        if not tex or not tex.is_file(): continue
        rect=rd.get('textureRect') or s.get('m_Rect') or {}
        try:
            with Image.open(tex) as im: h=im.height
            x,y,w,hh=[float(rect[k]) for k in ('x','y','width','height')]
            pivot=s.get('m_Pivot') or {'x':0.5,'y':0.5}
            result=(tex.relative_to(src).as_posix(),(x,h-y-hh,w,hh),float(s.get('m_PixelsToUnits',100)),((0.5-float(pivot.get('x',0.5)))*w,(float(pivot.get('y',0.5))-0.5)*hh))
        except (KeyError,ValueError,OSError): pass
        break
    sprite_cache[asset]=result
    return result
report=[]
def vec(v,scale=1):
    return f'Vector2({float(v.get("x",0))*scale}, {-float(v.get("y",0))*scale})'
def rgba(v):
    return 'Color('+', '.join(str(float(v.get(k,1))) for k in ('r','g','b','a'))+')'
def tex_resource(resources,rel):
    rid=str(len(resources)+1)
    resources.append('[ext_resource type="Texture2D" path='+q('res://assets/'+rel)+' id='+q(rid)+']')
    return 'ExtResource('+q(rid)+')'
def add_ui(nodes,resources,components,path,v):
    size=v.get('m_SizeDelta') or {}
    w=max(1,float(size.get('x',100))); h=max(1,float(size.get('y',30)))
    pivot=v.get('m_Pivot') or {'x':.5,'y':.5}
    for j,s in enumerate(components):
        if 'm_Text' in s or 'm_text' in s:
            nodes.extend(['[node name="Label'+str(j)+'" type="Label" parent='+q(path)+']',f'offset_left = {-w*float(pivot.get("x",.5))}',f'offset_top = {-h*(1-float(pivot.get("y",.5)))}',f'offset_right = {w*(1-float(pivot.get("x",.5)))}',f'offset_bottom = {h*float(pivot.get("y",.5))}','text = '+q(s.get('m_Text',s.get('m_text',''))),'mouse_filter = 2',''])
        elif 'm_Sprite' in s and 'm_RaycastTarget' in s:
            resolved=resolve_sprite(s.get('m_Sprite') or {})
            if not resolved: continue
            rel,rect,ppu,offset=resolved
            tex=tex_resource(resources,rel)
            nodes.extend(['[node name="Image'+str(j)+'" type="Sprite2D" parent='+q(path)+']','texture = '+tex,'modulate = '+rgba(s.get('m_Color') or {}),''])
            if rect: nodes.extend(['region_enabled = true','region_rect = Rect2('+', '.join(map(str,rect))+')',f'scale = Vector2({w/max(1,rect[2])}, {h/max(1,rect[3])})',''])
        elif 'm_OnClick' in s:
            nodes.extend(['[node name="Button'+str(j)+'" type="Button" parent='+q(path)+']',f'offset_left = {-w/2}',f'offset_top = {-h/2}',f'offset_right = {w/2}',f'offset_bottom = {h/2}','flat = true','disabled = '+str(not bool(s.get('m_Interactable',1))).lower(),''])

for p in list(src.rglob('*.unity'))+list(src.rglob('*.prefab')):
    d=dict(docs(p))
    transforms={i:v for i,v in d.items() if 'm_LocalPosition' in v and 'm_GameObject' in v}
    if not transforms: continue
    sprites={fid(v.get('m_GameObject')):v for v in d.values() if 'm_Sprite' in v and 'm_SortingOrder' in v}
    components={}
    for comp in d.values():
        if isinstance(comp,dict) and 'm_GameObject' in comp:
            components.setdefault(fid(comp.get('m_GameObject')),[]).append(comp)
    resources=[]; nodes=[]; paths={0:'.'}; pending=dict(transforms); missing=0
    while pending:
        progressed=False
        for i,v in list(pending.items()):
            parent=fid(v.get('m_Father'))
            if parent not in paths and parent in transforms: continue
            go=fid(v.get('m_GameObject')); obj=d.get(go,{})
            name=re.sub(r'[.:@/\\\\%"]','_',str(obj.get('m_Name','Node'))) +'_'+str(i).replace('-','n')
            pp=paths.get(parent,'.'); paths[i]=name if pp=='.' else pp+'/'+name
            pos=v.get('m_LocalPosition',{}); sc=v.get('m_LocalScale',{}); rot=v.get('m_LocalRotation',{})
            angle=-math.atan2(2*(rot.get('w',1)*rot.get('z',0)+rot.get('x',0)*rot.get('y',0)),1-2*(rot.get('y',0)**2+rot.get('z',0)**2))
            nodes.extend(['[node name='+q(name)+' type="Node2D" parent='+q(pp)+']',f'position = Vector2({pos.get("x",0)*100}, {-pos.get("y",0)*100})',f'rotation = {angle}',f'scale = Vector2({sc.get("x",1)}, {sc.get("y",1)})','visible = '+str(bool(obj.get('m_IsActive',1))).lower(),''])
            if 'm_AnchorMin' in v:
                add_ui(nodes,resources,components.get(go,[]),paths[i],v)
            for camera in components.get(go,[]):
                if 'orthographic size' in camera and 'orthographic' in camera:
                    zoom=360/max(1,float(camera.get('orthographic size',5))*100)
                    nodes.extend(['[node name="Camera" type="Camera2D" parent='+q(paths[i])+']',f'zoom = Vector2({zoom}, {zoom})','enabled = '+str(bool(camera.get('m_Enabled',1))).lower(),''])
            if go in sprites:
                s=sprites[go]; ref=s.get('m_Sprite') or {}; asset=guid.get(ref.get('guid'))
                # Only bind directly exported image sprites; atlas subregions need separate metadata conversion.
                resolved=resolve_sprite(ref)
                if resolved:
                    rel,rect,ppu,offset=resolved
                    rid=str(len(resources)+1); path='res://assets/'+rel
                    resources.append('[ext_resource type="Texture2D" path='+q(path)+' id='+q(rid)+']')
                    nodes.extend(['[node name="Sprite" type="Sprite2D" parent='+q(paths[i])+']','texture = ExtResource('+q(rid)+')','z_index = '+str(max(-4096,min(4096,int(s.get('m_SortingOrder',0))))),'flip_h = '+str(bool(s.get('m_FlipX',0))).lower(),'flip_v = '+str(bool(s.get('m_FlipY',0))).lower(),'visible = '+str(bool(s.get('m_Enabled',1))).lower(),f'scale = Vector2({100/ppu}, {100/ppu})',f'offset = Vector2({offset[0]}, {offset[1]})'])
                    if rect: nodes.extend(['region_enabled = true','region_rect = Rect2('+', '.join(map(str,rect))+')'])
                    nodes.append('')
                else: missing+=1
            del pending[i]; progressed=True
        if not progressed: break
    out=dst/'scenes'/p.relative_to(src).with_suffix(p.suffix+'.tscn');out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text('\n'.join(['[gd_scene load_steps='+str(len(resources)+1)+' format=3]','']+resources+['','[node name="Root" type="Node2D"]','']+nodes))
    report.append(dict(source=str(p.relative_to(src)),transforms=len(transforms),unresolved_sprites=missing,unresolved_transforms=len(pending)))
(dst/'scene-conversion-report.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
if not report: raise SystemExit('No Unity YAML scenes or prefabs converted')

# Export supported transform curves as standalone Godot Animation resources.
anim_report=[]
for p in src.rglob('*.anim'):
    for _,a in docs(p):
        tracks=[]
        for key,prop,scale in [('m_PositionCurves','position',100),('m_ScaleCurves','scale',1)]:
            for curve in a.get(key) or []:
                keys=(curve.get('curve') or {}).get('m_Curve') or []
                if not keys: continue
                values=[]
                for k in keys:
                    val=k.get('value') or {}
                    if not isinstance(val,dict): continue
                    x=float(val.get('x',0))*scale
                    y=float(val.get('y',0))*scale*(-1 if prop=='position' else 1)
                    values.append((float(k.get('time',0)),f'Vector2({x}, {y})'))
                if values: tracks.append((curve.get('path',''),prop,values))
        for curve in a.get('m_RotationCurves') or []:
            values=[]
            for k in (curve.get('curve') or {}).get('m_Curve') or []:
                v=k.get('value') or {}
                if not isinstance(v,dict): continue
                x,y,z,w=[float(v.get(n,1 if n=='w' else 0)) for n in ('x','y','z','w')]
                angle=-math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))
                values.append((float(k.get('time',0)),str(angle)))
            if values: tracks.append((curve.get('path',''),'rotation',values))
        for curve in a.get('m_EulerCurves') or []:
            values=[(float(k.get('time',0)),str(-math.radians(float(k['value'].get('z',0))))) for k in (curve.get('curve') or {}).get('m_Curve') or [] if isinstance(k.get('value'),dict)]
            if values: tracks.append((curve.get('path',''),'rotation',values))
        # Scalar color/visibility curves; preserve individual channels.
        for curve in a.get('m_FloatCurves') or []:
            attr=curve.get('attribute','')
            mapping={'m_Color.r':'modulate:r','m_Color.g':'modulate:g','m_Color.b':'modulate:b','m_Color.a':'modulate:a','m_IsActive':'visible','m_Enabled':'visible'}
            prop=mapping.get(attr)
            if not prop: continue
            path=curve.get('path','')
            if attr.startswith('m_Color.') and int(curve.get('classID',0))==212:
                path=(path+'/' if path else '')+'Sprite'
            values=[]
            for k in (curve.get('curve') or {}).get('m_Curve') or []:
                v=k.get('value')
                if not isinstance(v,(int,float)): continue
                values.append((float(k.get('time',0)),str(bool(v)).lower() if prop=='visible' else str(float(v))))
            if values: tracks.append((path,prop,values))
        lines=['[gd_resource type="Animation" format=3]','','[resource]','resource_name = '+q(a.get('m_Name',p.stem))]
        duration=max([t for _,_,vs in tracks for t,_ in vs]+[.001])
        lines.append('length = '+str(duration))
        for i,(path,prop,vs) in enumerate(tracks):
            prefix=f'tracks/{i}/'
            lines.extend([prefix+'type = "value"',prefix+'path = NodePath('+q((path or '.')+':'+prop)+')',prefix+'interp = 1',prefix+'keys = {"times": PackedFloat32Array('+', '.join(str(t) for t,_ in vs)+'), "transitions": PackedFloat32Array('+', '.join('1' for _ in vs)+'), "update": 0, "values": ['+', '.join(v for _,v in vs)+']}'])
        if tracks:
            out=dst/'animations'/p.relative_to(src).with_suffix('.tres');out.parent.mkdir(parents=True,exist_ok=True);out.write_text('\n'.join(lines))
        anim_report.append({'source':str(p.relative_to(src)),'tracks':len(tracks)})
(dst/'animation-conversion-report.json').write_text(json.dumps(anim_report,indent=2))
print('Animation clips with supported tracks:',sum(bool(a['tracks']) for a in anim_report),'/',len(anim_report))

# Set a deterministic startup scene for the initial rendering test.
intro=dst/'scenes/Scenes/intro.unity.tscn'
if intro.exists():
    project=dst/'project.godot'
    config=project.read_text()
    config=config.replace('[application]\n','[application]\nrun/main_scene="res://scenes/Scenes/intro.unity.tscn"\n')
    config+='\n[display]\nwindow/size/viewport_width=1280\nwindow/size/viewport_height=720\nwindow/stretch/mode="canvas_items"\n'
    project.write_text(config)
