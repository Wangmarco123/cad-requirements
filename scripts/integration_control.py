"""同一组输入的四技能调用入口。"""
from pathlib import Path
import sys,json,tempfile
from control79 import mill
root=Path(__file__).resolve().parents[2]
for name in ('3d-design-requirements','animation-requirements','mechanical-visuals'):
    folder=root/name
    if (folder/'skills'/name).is_dir():folder=folder/'skills'/name
    sys.path.insert(0,str(folder/'scripts'))
from wood79 import screen
from join78 import build
from deform79 import fourbar,flex
from fab_peer import trace79,inspect

def audit(nc,machine,wood,loop,surface,image):
    motion,stock=mill(nc,machine)
    visual=inspect(dict(mode='trace79',trace=motion['path'],path=image))
    shape=build(wood)
    return dict(nc=motion,stock=stock,trace=visual,solids=len(shape.Solids()),wood=screen(wood),
                loop=fourbar(**loop),surface=flex(**surface),scope='独立工况离线联查，未签审')

def demo():
    from test_control import program,profile
    wood=dict(style='triple_blind',width=90,depth=40,thickness=30,length=18,tenon_width=10,tenon_depth=12,clearance=.2,force=100,arm=10,bearing_length=8,fv=2,fm=10,fc=4,source='synthetic',grain='demo',load_case='demo')
    loop=dict(ground=5,crank=2,rod=5,rocker=2,angles=[30,60],branch=1,radius=.05,gap=.1)
    tri=[[0,0,0],[1,0,0],[0,1,0]]
    def frame(z):return [tri,[[0,0,z],[1,0,2*z],[0,1,z]]]
    with tempfile.TemporaryDirectory() as d:
        image=Path(d)/'trace.png'
        for n in (4,5):
            nc=program(n);p=profile(n)
            im=trace79(mill(nc,p)[0]['path']);im.save(image)
            r=audit(nc,p,wood,loop,dict(start=frame(-1),end=frame(2),gap=.01),image)
            if r['surface']['status']!='未排除' or r['wood']['overload'] or r['trace']['axes']!=n or r['solids']!=2 or any(x['status']!='已分离' for x in r['loop']):raise ValueError(r)
            im.putpixel((0,0),0);im.save(image)
            try:inspect(dict(mode='trace79',trace=r['nc']['path'],path=image))
            except ValueError:pass
            else:raise ValueError('图像篡改漏检')
            print(n,r['stock']['removed_mm3'],r['nc']['sha256'],'OK')
if __name__=='__main__':
    if len(sys.argv)==1:demo()
    else:
        p=json.loads(Path(sys.argv[1]).read_text('utf8'))
        p['nc']=Path(p['nc']).read_bytes().decode('utf8')
        print(json.dumps(audit(**p),ensure_ascii=False,allow_nan=False))
