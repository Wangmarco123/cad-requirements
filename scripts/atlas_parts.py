"""图册专项复算。全部为项目输入，不设配合或经验限值。"""
import math


def check(ok):
    if not ok:raise ValueError('专项参数或依据无效')


def limits(pair):
    x,y=pair
    check(all(type(i) in (float,int) and math.isfinite(i) and i>0 for i in pair) and x<=y)
    return x,y


def evaluate(row):
    kind=row['kind']
    check(row['basis'].strip())
    def values(*keys):
        nums=[row[k] for k in keys]
        check(all(type(x) in (float,int) and math.isfinite(x) and x>0 for x in nums))
        return nums
    if kind=='fit':
        a,b=limits(row['bore']);c,d=limits(row['shaft'])
        out=dict(min_gap=a-d,max_gap=b-c)
    elif kind=='cap':
        od,pcd,hole,register,n=values('outer','pcd','hole','register','count')
        check(type(n)==int and n>=2 and od>pcd>register)
        out=dict(edge=(od-pcd-hole)/2,inner=(pcd-hole-register)/2,bridge=pcd*math.sin(math.pi/n)-hole)
    elif kind=='seal':
        speed,d=values('rpm','diameter')
        out=dict(surface_speed=math.pi*d*speed/60000)
    elif kind=='bearing':
        C,P,n,p=values('C','P','rpm','exponent')
        check(p==3 or abs(p-10/3)<1e-8)
        out=dict(L10h=1e6*(C/P)**p/(60*n))
    elif kind=='window':
        a,b=limits(row['oil']);c,d=limits(row['visible'])
        out=dict(lower_margin=a-c,upper_margin=d-b)
    elif kind=='wheel':
        hub,rim,pcd,hole,count=values('hub','rim_inside','pcd','hole','count')
        check(type(count)==int and count>=2 and hub<pcd<rim)
        out=dict(hub_margin=(pcd-hole-hub)/2,rim_margin=(rim-pcd-hole)/2,bridge=pcd*math.sin(math.pi/count)-hole)
    elif kind=='worm':
        m,q,z,starts=values('axial_module','q','teeth','starts')
        check(row['unshifted'] is True and type(z)==type(starts)==int)
        out=dict(center=m*(q+z)/2,ratio=z/starts,lead_angle=math.degrees(math.atan(starts/q)))
    elif kind=='bevel':
        a,b,m=values('pinion','gear','outer_module')
        check(row['right_angle_straight'] is True and type(a)==type(b)==int)
        out=dict(cone_distance=m*math.hypot(a,b)/2,pinion_angle=math.degrees(math.atan(a/b)),gear_angle=math.degrees(math.atan(b/a)))
    else:raise ValueError('未支持的结构')
    check(set(row['allow'])==set(out))
    issues=[]
    for k,v in out.items():
        lo,hi=row['allow'][k]
        check(all(type(x) in (float,int) and math.isfinite(x) for x in (lo,hi,v)) and lo<=hi)
        if not lo-1e-9<=v<=hi+1e-9:issues.append(k+' 超出项目范围')
        if kind in ('cap','wheel','window') and v<0:issues.append(k+' 几何冲突')
    return dict(values=out,issues=issues)
