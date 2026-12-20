"""原生 DXF 图块和合成算例，单位米。"""
from pathlib import Path
import ezdxf,math,sys

symbols=dict(TREE='乔木',SHRUB='灌木',FLOWER='花卉',PINE='针叶树',PALM='棕榈',HEDGE='绿篱',TREE_ELEV='树立面',PIT='种植穴剖面',BENCH='坐凳',PAVILION='凉亭',BIN='垃圾桶',LIGHT='庭院灯',SPRAY='喷头',DRAIN='雨水口',NORTH='指北针',SCALE='比例尺',LEVEL='标高',SLOPE='坡向',PAVE='铺装样式',PLANTER='花池',SCHEDULE='苗木表行')
plants=list(symbols)[:6]
def library():
    d=ezdxf.new('R2010',setup=True,units=6)
    d.styles.new('ZH',dxfattribs={'font':'msyh.ttf'})
    for i,key in enumerate('SITE GREEN PAVE WATER VOID PIPE EDGE PLANT DEVICE NOTE'.split()):
        d.layers.add('L-'+key,color=i%7+1,lineweight=50 if not i else 25)
    for k in symbols:
        b=d.blocks.new('LS_'+k)
        def line(*pts):b.add_lwpolyline(pts)
        def rect(x,y):line((-x,-y),(x,-y),(x,y),(-x,y),(-x,-y))
        def ring(r):b.add_circle((0,0),r)
        def polar(i,r):return (r*math.cos(math.pi*i/12),r*math.sin(math.pi*i/12))
        if k in plants or k=='PAVILION':
            ring(.09)
            r=dict(SHRUB=.5,FLOWER=.28,HEDGE=.4).get(k,1)
            if k=='TREE':ring(1)
            elif k=='HEDGE':rect(.5,.3)
            else:
                step=4 if k=='PAVILION' else 1
                line(*(polar(i,r if i%2==0 else r*dict(PINE=.45,PALM=.2,FLOWER=.55).get(k,.88)) for i in range(0,25,step)))
            if k in ('PALM','PAVILION','TREE'):
                for i in range(0,24,4):line((0,0),polar(i,r))
        elif k=='TREE_ELEV':b.add_circle((0,1.3),.7);line((0,0),(0,1.3))
        elif k=='PIT':line((-1,0),(-.6,0),(-.4,-.7),(.4,-.7),(.6,0),(1,0));ring(.32)
        elif k in ('LIGHT','SPRAY','LEVEL'):
            ring(.35);line((-.55,0),(.55,0));line((0,-.55),(0,.55))
            if k=='SPRAY':b.add_arc((0,0),.8,0,180)
            if k=='LIGHT':ring(.21)
        elif k in ('NORTH','SLOPE'):
            line((0,-.7),(0,.8),(-.25,.15),(0,.3),(.25,.15),(0,.8))
            if k=='NORTH':b.add_text('N',height=.25).set_placement((-.1,.9))
            else:b.add_line((-.4,-.7),(.4,-.7))
        elif k=='SCALE':
            rect(1,.1)
            for i in range(5):line((i*.5-1,-.1),(i*.5-1,.16))
            b.add_text('0       1       2 m',height=.15).set_placement((-1,.2))
        elif k=='SCHEDULE':
            rect(3,.25)
            for i in (-2,-1,.5,2):line((i,-.25),(i,.25))
        elif k=='PAVE':
            rect(.8,.5)
            b.add_hatch().paths.add_polyline_path([(-.8,-.5),(.8,-.5),(.8,.5),(-.8,.5)],is_closed=True)
            list(b)[-1].set_pattern_fill('ANSI31',scale=.04)
        else:
            x,y={'BENCH':(.9,.25),'PLANTER':(.8,.45),'BIN':(.24,.28)}.get(k,(.4,.25))
            rect(x,y)
            if k in ('BIN','PLANTER'):rect(x-.07,y-.07)
            else:
                for i in range(-3,4):line((x*i/4,-y),(x*i/4,y))
        for j,t in enumerate(('ID','CODE','NAME','SPEC','QTY')):
            pos=([-2.9,-1.9,-.9,.6,2.1][j],-.08) if k=='SCHEDULE' else (1.1,.4-j*.22)
            b.add_attdef(t,pos,height=.14,dxfattribs={'style':'ZH','flags':0 if k=='SCHEDULE' or j==0 else 1})
    return d

def create(path,demo=False):
    if Path(path).exists():raise FileExistsError(path)
    d=library();m=d.modelspace()
    if demo:
        for key,x,y,w,h in [('SITE',0,0,20,10),('GREEN',0,0,10,10),('VOID',7,7,2,2),('PAVE',10,0,10,10)]:
            m.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True,dxfattribs={'layer':'L-'+key})
        m.add_line((0,0),(3,4),dxfattribs={'layer':'L-PIPE'})
        for i in (1,2):
            m.add_blockref('LS_TREE',(i*2,3),dxfattribs={'layer':'L-PLANT'}).add_auto_attribs(dict(ID=str(i),CODE='T',NAME='示例树',SPEC='S1'))
    else:
        for i,(k,v) in enumerate(symbols.items()):
            x,y=i%4*7,-(i//4)*5
            m.add_blockref('LS_'+k,(x,y),dxfattribs={'layer':'L-NOTE'}).add_auto_attribs(dict(ID=str(i+1),NAME=v))
            m.add_text(v+' / '+k,height=.22,dxfattribs={'style':'ZH','layer':'L-NOTE'}).set_placement((x-1,y-1.4))
    d.set_modelspace_vport(height=34,center=(10,-12) if not demo else (10,5))
    d.saveas(path)
if __name__=='__main__':create(sys.argv[1],'--demo' in sys.argv)
