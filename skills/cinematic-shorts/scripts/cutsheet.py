"""python cutsheet.py <film folder> [draft.mp4]  ->  cuts.jpg: every join as 5 frames (before ... after), plus middles. A red cross marks the eye-trace point"""
import json,subprocess,sys,numpy as np
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
d=Path(sys.argv[1]); v=d/(sys.argv[2] if len(sys.argv)>2 else "final.mp4"); F=json.load(open(d/"film.json",encoding="utf8")); w,h=162,288
raw=subprocess.run(["ffmpeg","-v","error","-i",str(v),"-vf",f"scale={w}:{h}","-pix_fmt","rgb24","-f","rawvideo","-"],capture_output=True).stdout
A=np.frombuffer(raw,np.uint8).reshape(-1,h,w,3); e=np.round(np.cumsum([0]+[s["len"] for s in F["shots"]])*24).astype(int); f=ImageFont.truetype(str(Path(__file__).parent/"fonts/TitilliumWeb-Black.ttf"),14)
rows=[]
for i in range(len(e)-1):
    m=(e[i]+e[i+1])//2; r=[e[i]+2 if i==0 else m-(m-e[i])//2,m,m+(e[i+1]-m)//2] + ([e[i+1]-8,e[i+1]-3,e[i+1]-1,e[i+1],e[i+1]+2,e[i+1]+7] if i<len(e)-2 else [e[-1]-12,e[-1]-2]); rows.append(r)
half=-(-len(rows)//2); S=Image.new("RGB",(2*9*w+20,half*(h+4)))
for q,r in enumerate(rows):
    for k,j in enumerate(r):
        j=min(max(j,0),len(A)-1); im=Image.fromarray(A[j]); g=ImageDraw.Draw(im); g.rectangle((0,0,64,16),fill=0); g.text((2,0),f"{q}|{j/24:.2f}",font=f,fill=(255,230,0))
        if 3<=k<=8 and len(r)==9: g.line((w//2-5,h//2,w//2+5,h//2),fill=(255,0,0)); g.line((w//2,h//2-5,w//2,h//2+5),fill=(255,0,0))
        S.paste(im,((q//half)*(9*w+20)+k*w,(q%half)*(h+4)))
S.save(d/"cuts.jpg",quality=85)
