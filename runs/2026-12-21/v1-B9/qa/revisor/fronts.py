import subprocess,numpy as np,sys
from scipy import ndimage
F=sys.argv[1]; W,H=270,480
raw=subprocess.run(['ffmpeg','-v','error','-i',F,'-vf',f'scale={W}:{H},format=gray','-f','rawvideo','-'],capture_output=True).stdout
fr=np.frombuffer(raw,np.uint8).reshape(-1,H,W).astype(int)
multi=[];static=[];last_change=0
for i in range(1,len(fr)):
    d=np.abs(fr[i]-fr[i-1])>40
    d[330:370,:]=False  # caption band approx (logical y478/640 -> 359px)
    lab,n=ndimage.label(ndimage.binary_dilation(d,iterations=6))
    sizes=ndimage.sum(d,lab,range(1,n+1)) if n else []
    big=[s for s in sizes if s>=3]
    if len(big)>1: multi.append((round(i/24,2),len(big)))
    if d.sum()>0: 
        if (i-last_change)/24>=2.0: static.append((round(last_change/24,2),round(i/24,2)))
        last_change=i
print('frames',len(fr)); print('multi-cluster frames',len(multi)); print(multi[:80]); print('static>=2s',static, 'last change',last_change/24)
