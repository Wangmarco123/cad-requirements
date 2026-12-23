import ezdxf
from titlegrid import check
d=ezdxf.new();m=d.layout()
p=dict(layout=m.name,lines=[[0,0,50,0]],cells=[[0,0,20,10,'比例'],[20,0,50,10,'']])
m.add_line((0,0),(25,0));a=m.add_line((50,0),(25,0))
t=m.add_text('比例').set_placement((2,4))
assert check(d,p)==[]
a.dxf.end=(26,0);assert check(d,p)[0][0]=='gap'
a.dxf.end=(25,0);t.set_placement((32,4));assert len(check(d,p))==2
t.set_placement((2,4));d.layers.add('extra').off();a.dxf.layer='extra'
assert check(d,p)[0][0]=='gap'
print('titlegrid OK')
