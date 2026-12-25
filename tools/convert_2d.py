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
for p in list(src.rglob('*.unity'))+list(src.rglob('*.prefab')):
    d=dict(docs(p))
    transforms={i:v for i,v in d.items() if 'm_LocalPosition' in v and 'm_GameObject' in v}
    if not transforms: continue
    sprites={fid(v.get('m_GameObject')):v for v in d.values() if 'm_Sprite' in v and 'm_SortingOrder' in v}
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
