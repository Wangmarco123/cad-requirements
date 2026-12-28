"""离线扫描页：像素坐标，不从 DPI 推断实物尺寸。"""
import math,re
from pathlib import Path
import cv2
import numpy as np
from functools import lru_cache
from reducer_views import norm,digest


@lru_cache(1)
def engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)


def raster(file,page=1,dpi=160):
    if type(page)!=int or page<1 or not 72<=dpi<=400:raise ValueError('页码或分辨率')
    if Path(file).suffix.lower()=='.pdf':
        import pymupdf
        with pymupdf.open(file) as d:
            p=d[page-1]
            factor=min(dpi/72,4800/max(p.rect.width,p.rect.height))
            pix=p.get_pixmap(matrix=pymupdf.Matrix(factor,factor),colorspace=pymupdf.csGRAY)
            return np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)
    if page!=1:raise ValueError('仅支持单页图像')
    im=cv2.imdecode(np.fromfile(file,np.uint8),0)
    if im is None or im.size>40000000:raise ValueError('图像格式或尺寸')
    return im


def lines_and_hatch(gray):
    h,w=gray.shape
    ink=cv2.threshold(gray,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)[1]
    edges=cv2.HoughLinesP(ink,1,np.pi/360,28,minLineLength=28,maxLineGap=3)
    votes=np.zeros(90);slants=[]
    for x,y,u,v in ([] if edges is None else edges.reshape(-1,4)):
        a=math.degrees(math.atan2(float(v-y),float(u-x)))%180
        length=math.hypot(u-x,v-y)
        if length>min(h,w)*.15:votes[round(a)%90]+=length
        if 20<a<70 or 110<a<160:slants.append((x,y,u,v,a))
    skew=int(votes.argmax())
    if skew>45:skew-=90
    zones=[]
    for lo in (20,110):
        mask=np.zeros_like(gray)
        for x,y,u,v,a in slants:
            if lo<a<lo+50:cv2.line(mask,(x,y),(u,v),255,1)
        grow=cv2.dilate(mask,np.ones((11,11),np.uint8))
        count,labels,stats,_=cv2.connectedComponentsWithStats(grow)
        ids=[labels[y,x] for x,y,u,v,a in slants if lo<a<lo+50]
        from collections import Counter
        for k,n in Counter(ids).items():
            if k and n>=4:zones.append(dict(box=stats[k,:4].tolist(),angle_band=[lo,lo+50],segments=n))
    return skew,zones


def scan(path,page=1,dpi=160,ocr=True):
    image=raster(path,page,dpi)
    skew,zones=lines_and_hatch(image)
    h,w=image.shape
    matrix=cv2.getRotationMatrix2D((w/2,h/2),skew if abs(skew)<=7 else 0,1)
    aligned=cv2.warpAffine(image,matrix,(w,h),borderValue=255)
    inverse=cv2.invertAffineTransform(matrix)
    tokens=[]
    if ocr:
        for y in range(0,h,1344):
            for x in range(0,w,1344):
                tile=aligned[y:y+1536,x:x+1536]
                if min(tile.shape)<32:continue
                found,_=engine()(cv2.cvtColor(tile,cv2.COLOR_GRAY2BGR))
                for points,text,confidence in found or []:
                    poly=(np.array(points)+[x,y])@inverse[:,:2].T+inverse[:,2]
                    center=poly.mean(axis=0)
                    text=norm(text)
                    if not text or any(t['text']==text and math.dist(t['center'],center)<12 for t in tokens):continue
                    tokens.append(dict(text=text,confidence=round(float(confidence),4),center=center.tolist(),box=poly.round(1).tolist()))
    return dict(sha256=digest(path),page=page,size=[w,h],skew_candidate=skew,hatch_candidates=zones,tokens=tokens,
                warnings=['像素证据须对照原图，未校准不得量尺寸','低分或空白不代表缺件'])

def locate(file,page,dpi,templates):
    """同版局部图例，经明确许可提供的本地图块，仅作像素匹配。"""
    image=raster(file,page,dpi)
    results=[]
    for t in templates:
        sample=raster(t['sample'])
        threshold=t.get('threshold',.9)
        if min(sample.shape)<10 or sample.std()<5 or not .7<=threshold<=1 or not t['source'].strip():raise ValueError('模板无效')
        proposals=[]
        for angle in t.get('quarter_turns',[0]):
            if type(angle)!=int or not 0<=angle<=3:raise ValueError('旋转')
            for factor in t.get('scales',[1]):
                if not .25<=factor<=4:raise ValueError('缩放')
                patch=cv2.resize(np.rot90(sample,angle),None,fx=factor,fy=factor)
                h,w=patch.shape
                if h>image.shape[0] or w>image.shape[1] or min(h,w)<8 or patch.std()<5:continue
                score=cv2.matchTemplate(image,patch,cv2.TM_CCOEFF_NORMED)
                for _ in range(200):
                    _,value,_,(x,y)=cv2.minMaxLoc(score)
                    if value<threshold:break
                    proposals.append((value,x,y,w,h))
                    score[max(0,y-h//2):y+h//2+1,max(0,x-w//2):x+w//2+1]=-1
                else:raise ValueError('模板重复过多')
        boxes=[]
        for value,x,y,w,h in sorted(proposals,reverse=True):
            if any(math.dist((x+w/2,y+h/2),(a+c/2,b+d/2))<min(w,h,c,d)/2 for a,b,c,d,_ in boxes):continue
            boxes.append([x,y,w,h,round(value,4)])
        results.append(dict(name=t['name'],expected=t['expected'],boxes=boxes,sha256=digest(t['sample'])))
    return results
