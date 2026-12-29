"""Raster symbol proposals. Never infer a connection solely from a crossing."""
import math
from pathlib import Path
import cv2
import numpy as np
import pymupdf


def extract(gray):
    h,w=gray.shape
    if min(h,w)<64:raise ValueError("像素不足")
    bw=cv2.threshold(gray,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)[1]
    # Suppress grids only where several long rows and columns actually intersect.
    row=cv2.morphologyEx(bw,cv2.MORPH_OPEN,np.ones((1,max(20,w//13)),np.uint8))
    col=cv2.morphologyEx(bw,cv2.MORPH_OPEN,np.ones((max(15,h//11),1),np.uint8))
    ix=cv2.bitwise_and(row,col)
    grid=cv2.boxFilter((ix>0).astype(np.float32),-1,(w//8,h//7),normalize=False)
    contours,_=cv2.findContours(bw,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    rr=[]; boxes=[]
    for c in contours:
        a=cv2.contourArea(c)
        if a<12:continue
        length=cv2.arcLength(c,True)
        (x,y),r=cv2.minEnclosingCircle(c)
        if 2<r<h*.16 and a/(math.pi*r*r)>.67 and 4*math.pi*a/(length*length)>.63:
            rr.append((round(x),round(y),round(r)))
        q=cv2.approxPolyDP(c,.025*length,True)
        if len(q)==4 and cv2.isContourConvex(q):
            u,v,b,d=cv2.boundingRect(q)
            if min(b,d)>=h*.011 and max(b,d)<h*.15 and a/(b*d)>.76:
                boxes.append((u,v,b,d))
    # A broken rim may have no closed contour. Verify circular support directly.
    scale=min(1,1300/w)
    small=cv2.resize(gray,None,fx=scale,fy=scale)
    circles=cv2.HoughCircles(cv2.GaussianBlur(small,(3,3),0),cv2.HOUGH_GRADIENT,1,9,
            param1=100,param2=22,minRadius=5,maxRadius=int(h*scale*.15))
    if circles is not None:
        for x,y,r in circles[0]/scale:
            t=np.arange(96)*math.pi/48
            ix=(x+np.cos(t)*r).round().astype(int)
            iy=(y+np.sin(t)*r).round().astype(int)
            if min(ix)<0 or max(ix)>=w or min(iy)<0 or max(iy)>=h:continue
            if (bw[iy,ix]>0).mean()>.6:rr.append(tuple(map(round,(float(x),float(y),float(r)))))
    def rays(x,y,r):
        t=np.arange(72)*math.pi/36
        ds=np.linspace(r+2,r+max(10,h*.021),15)[:,None]
        X=np.clip((x+ds*np.cos(t)).round().astype(int),0,w-1)
        Y=np.clip((y+ds*np.sin(t)).round().astype(int),0,h-1)
        ok=(bw[Y,X]>0).mean(axis=0)>.66
        return [5*int(k) for k in np.where(ok & ~np.roll(ok,1))[0]]
    result=[]
    for x,y,r in sorted(set(rr),key=lambda p:-p[2]):
        if any(math.hypot(x-a['x'],y-a['y'])<max(4,.15*r) for a in result):continue
        arms=rays(x,y,r)
        inner=any(math.hypot(x-u,y-v)<max(3,.1*r) and d<r*.72 for u,v,d in rr)
        core=bw[max(0,y-2):y+3,max(0,x-2):x+3].mean()>110
        if not (inner or arms and (core or len(arms)>1)):continue
        result.append(dict(x=x,y=y,r=r,类型='轮轴或转动副' if inner or r>h*.03 else '转动副',
                           同心环=inner,出线角=arms))
    # Search for a carriage split into several contours by its pin and rod.
    for obj in list(result):
        x,y=obj["x"],obj["y"]
        if obj["r"]>h*.021:continue
        for orient in (0,1):
            u,v=(x,y) if not orient else (y,x)
            a=bw if not orient else bw.T
            j=max(6,int(h*.011));L=j*5
            if min(u-L,v-j*2)<0 or u+L>=a.shape[1] or v+2*j>=a.shape[0]:continue
            roi=a[v-2*j:v+2*j,u-L:u+L]>0
            support=np.minimum(roi[:,:2*j].mean(1),roi[:,-2*j:].mean(1))
            vs=np.where(support>.62)[0]-2*j
            if not any(z<-j*.45 for z in vs) or not any(z>j*.45 for z in vs):continue
            cols=np.where(roi[j:3*j].mean(0)>.69)[0]-L
            if any(-4*j<z<-j for z in cols) and any(j<z<4*j for z in cols):
                result.append(dict(x=x,y=y,类型='移动副',方向='竖直' if orient else '水平',依据='销心两侧导轨及端边'))
    for x,y,b,d in boxes:
        for orient in (0,1):
            a= bw if not orient else bw.T
            u,v,l,j=(x,y,b,d) if not orient else (y,x,d,b)
            n=max(10,l//2)
            if u<n or u+l+n>=a.shape[1] or l<j:continue
            def rail(z):
                t=max(4,round(h*.007))
                pts=a[max(0,z-t):z+t+1]
                return len(pts) and np.max(np.minimum((pts[:,u-n:u]>0).mean(1),
                     (pts[:,u+l:u+l+n]>0).mean(1)))>.68
            if rail(v) and rail(v+j):
                result.append(dict(x=x+b//2,y=y+d//2,类型='移动副',方向='竖直' if orient else '水平',框=[x,y,b,d]))
                break
    # Single-line guides with a rectangular moving sleeve and central pin.
    for rot in (0,1):
        src=bw.T if rot else bw
        k=max(2,round(h*.0025))
        thick=cv2.morphologyEx(src,cv2.MORPH_OPEN,np.ones((k,k),np.uint8))
        bars=cv2.morphologyEx(thick,cv2.MORPH_OPEN,np.ones((1,max(10,round(.031*h))),np.uint8))
        rows=[cv2.boundingRect(c) for c in cv2.findContours(bars,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]]
        for x,y,b,d in rows:
            if b>h*.12:continue
            for X,Y,B,D in rows:
                if abs(x-X)+abs(b-B)>b*.24 or not b*.26<Y-y<b*.9:continue
                u,v=x+b//2,(y+Y+D)//2
                if x<b//2 or x+b+b//2>=src.shape[1]:continue
                mid=thick[v-2*k:v+2*k]
                side=src[y+d:Y,x:x+b]
                if not side.size or not mid.size:continue
                if min((side[:,:3*k]>0).mean(0).max(),(side[:,-3*k:]>0).mean(0).max())<.68:continue
                if max((mid[:,x-b//2:x]>0).mean(1).max(),(mid[:,x+b:x+b+b//2]>0).mean(1).max())<.68:continue
                if (mid[:,u-2*k:u+2*k]>0).mean()<.33:continue
                U,V=(v,u) if rot else (u,v)
                result.append(dict(x=U,y=V,类型='移动副',方向='竖直' if rot else '水平',依据='套筒对边与导向线'))
    filtered=[]
    for obj in result:
        x,y=obj["x"],obj["y"]
        if grid[y,x]>40:continue
        if obj["类型"]=="移动副" and "框" in obj:
            u,v,b,d=obj["框"]
            if not any(u<=z["x"]<=u+b and v<=z["y"]<=v+d and "r" in z for z in result):continue
        if any(math.hypot(x-a["x"],y-a["y"])<max(h*.013,obj.get("r",0)*.55)
               and ("r" in a)==("r" in obj) for a in filtered):continue
        filtered.append(obj)
    return filtered


def scan(path,width=2200):
    with pymupdf.open(path) as doc:
        for i,p in enumerate(doc):
            k=min(width/p.rect.width,3000/p.rect.height)
            pix=p.get_pixmap(matrix=pymupdf.Matrix(k,k),colorspace=pymupdf.csGRAY,alpha=False)
            gray=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)
            objects = extract(gray)
            yield dict(页=i+1,像素=[pix.width,pix.height],候选=objects,机构线索=classify(gray, objects),状态="按左上角像素复核，非连接证明")

def classify(gray, objects):
    """Proposals only. IDs index the original list, starting at zero."""
    nodes = {i: (int(o["x"]),int(o["y"]),int(o["r"])) for i,o in enumerate(objects) if "r" in o}
    ink = cv2.dilate((gray < 155).astype(np.uint8), np.ones((3,3),np.uint8))
    results = []
    edges = {i:set() for i in nodes}

    def add(kind, ids, rule):
        results.append(dict(候选类型=kind,零起索引=list(ids),依据=rule))

    def coverage(x,y,X,Y):
        u = np.linspace(x,X,60).round().astype(int)
        v = np.linspace(y,Y,60).round().astype(int)
        h,w = gray.shape
        if min(u)<0 or max(u)>=w or min(v)<0 or max(v)>=h:
            return 0
        return ink[v,u].mean()

    for i,(x,y,r) in nodes.items():
        for j,(X,Y,R) in nodes.items():
            if j <= i:
                continue
            d = math.hypot(X-x,Y-y)
            if abs(d-r-R) <= max(2,.055*(r+R)):
                add("外啮合齿轮",(i,j),"两轮近外切，复核轮齿")
            if .08*max(r,R) < d < .85*max(r,R)-min(r,R):
                add("偏心盘凸轮",(i,j),"内孔偏心，复核滚子")
            if d > 1.2*(r+R):
                u,v = (X-x)/d,(Y-y)/d
                if coverage(x+r*u,y+r*v,X-R*u,Y-R*v) > .78:
                    edges[i].add(j)
                    edges[j].add(i)
        if r >= 14:
            rays = []
            for deg in range(360):
                t = math.radians(deg)
                u,v = math.cos(t),math.sin(t)
                def spoke(h):
                    return coverage(x+.42*r*u-h*v,y+.42*r*v+h*u,x+.96*r*u-h*v,y+.96*r*v+h*u)
                rays.append(spoke(0)<.55 and any(min(spoke(h),spoke(-h))>.82 for h in range(3,int(r*.24)+1,2)))
            for n in range(3,9):
                if any(all(rays[round(k+360*j/n)%360] for j in range(n)) for k in range(360//n)):
                    add("间歇槽轮",[i],f"{n}向等分径向线，复核槽宽与锁止")
                    break
    seen = set()
    for i in nodes:
        if i in seen:
            continue
        group = set()
        stack = [i]
        while stack:
            k = stack.pop()
            if k not in group:
                group.add(k)
                stack.extend(edges[k])
        seen.update(group)
        if len(group) >= 4:
            add("多杆机构",sorted(group),"四个以上中心有连续线段连接")
    return results
