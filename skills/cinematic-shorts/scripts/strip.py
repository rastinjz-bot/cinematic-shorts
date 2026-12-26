"""python strip.py out.jpg src step a-b [a-b ...]   exact frames with time, a 0..1 ruler (for `path` in film.json) and a red bar where the source itself cuts"""
import json,subprocess,sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
out,src,step=sys.argv[1],sys.argv[2],float(sys.argv[3]); w,h,cols=256,144,8
C=Path(str(Path(src).resolve())+".cuts.json"); cuts=json.loads(C.read_text()) if C.exists() else []
f=ImageFont.truetype(str(Path(__file__).parent/"fonts/TitilliumWeb-Black.ttf"),15); T=[]
for r in sys.argv[4:]:
    a,b=map(float,r.split("-")); raw=subprocess.run(["ffmpeg","-v","error","-ss",str(a),"-t",str(b-a+.2),"-i",src,"-vf",f"fps=20,scale={w}:{h}","-pix_fmt","rgb24","-f","rawvideo","-"],capture_output=True).stdout
    n=len(raw)//(w*h*3); k=0
    while a+k*step<=b and int(k*step*20)<n:
        i=int(round(k*step*20)); i=min(i,n-1); im=Image.frombytes("RGB",(w,h),raw[i*w*h*3:(i+1)*w*h*3]); d=ImageDraw.Draw(im); t=a+k*step
        for q in range(1,10): d.line([(q*w/10,h-(12 if q==5 else 6)),(q*w/10,h)],fill=(255,255,0))
        d.rectangle((0,0,60,17),fill=0); d.text((2,0),f"{t:.2f}",font=f,fill=(255,230,0))
        c=[x for x in cuts if t<x<=t+step]
        if c: d.rectangle((w-6,0,w,h),fill=(255,0,0)); d.rectangle((w-66,h-32,w-6,h-14),fill=0); d.text((w-64,h-32),f"{c[0]:.2f}",font=f,fill=(255,90,90))
        T.append(im); k+=1
S=Image.new("RGB",(cols*w,-(-len(T)//cols)*(h+3)))
for i,im in enumerate(T): S.paste(im,((i%cols)*w,(i//cols)*(h+3)))
S.save(out,quality=80)
