import pathlib, re, json, math, yaml
root=pathlib.Path('restored')
src=next(root.rglob('ProjectSettings/ProjectVersion.txt')).parent.parent/'Assets'
dst=pathlib.Path('GodotData')
def docs(p):
    s=p.read_text(errors='replace')
    for m in re.finditer(r'^--- !u!(\d+) &(-?\d+).*\n(.*?)(?=^--- !u!|\Z)',s,re.M|re.S):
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
                if asset and asset.suffix.lower() in {'.png','.jpg','.jpeg','.webp'} and (dst/'assets'/asset.relative_to(src)).exists() and fid(ref)==21300000:
                    rid=str(len(resources)+1); path='res://assets/'+asset.relative_to(src).as_posix()
                    resources.append('[ext_resource type="Texture2D" path='+q(path)+' id='+q(rid)+']')
                    nodes.extend(['[node name="Sprite" type="Sprite2D" parent='+q(paths[i])+']','texture = ExtResource('+q(rid)+')','z_index = '+str(max(-4096,min(4096,int(s.get('m_SortingOrder',0))))),'flip_h = '+str(bool(s.get('m_FlipX',0))).lower(),'flip_v = '+str(bool(s.get('m_FlipY',0))).lower(),'visible = '+str(bool(s.get('m_Enabled',1))).lower(),''])
                else: missing+=1
            del pending[i]; progressed=True
        if not progressed: break
    out=dst/'scenes'/p.relative_to(src).with_suffix(p.suffix+'.tscn');out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text('\n'.join(['[gd_scene load_steps='+str(len(resources)+1)+' format=3]','']+resources+['','[node name="Root" type="Node2D"]','']+nodes))
    report.append(dict(source=str(p.relative_to(src)),transforms=len(transforms),unresolved_sprites=missing,unresolved_transforms=len(pending)))
(dst/'scene-conversion-report.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
if not report: raise SystemExit('No Unity YAML scenes or prefabs converted')
