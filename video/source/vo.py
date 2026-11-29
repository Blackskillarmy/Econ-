import sys, json, numpy as np, soundfile as sf, subprocess, os
from kokoro_onnx import Kokoro
T=sys.argv[1]; B=sys.argv[2]
k=Kokoro(T+"/kokoro.onnx", T+"/voices.bin")
L=[(0.15,3.2,"This fifty-dollar bill hasn't changed in years.","THIS FIFTY-DOLLAR BILL\nHASN'T CHANGED IN YEARS."),
(3.25,6.15,"Same paper. Same number. Same face.","SAME PAPER. SAME NUMBER.\nSAME FACE."),
(6.2,11.0,"So why does it buy less, every time Thomas spends it?","SO WHY DOES IT BUY LESS\nEVERY TIME HE SPENDS IT?"),
(11.3,15.0,"He remembers when fifty dollars filled a basket.","HE REMEMBERS WHEN $50\nFILLED A BASKET."),
(15.2,19.1,"Bread. Milk. Coffee. A little extra for the weekend.","BREAD. MILK. COFFEE.\nA LITTLE EXTRA."),
(19.4,22.1,"Today... he walks the same aisle.","TODAY, HE WALKS\nTHE SAME AISLE."),
(22.3,27.0,"Picks up the same things. And puts some of them back.","PICKS UP THE SAME THINGS.\nAND PUTS SOME BACK."),
(27.4,30.2,"Same fifty dollars. Fewer groceries.","SAME $50.\nFEWER GROCERIES."),
(32.0,35.0,"The bill didn't change. The prices did.","THE BILL DIDN'T CHANGE.\nTHE PRICES DID."),
(35.0,39.4,"When prices across the economy rise over time, that's inflation.","WHEN PRICES RISE OVER TIME,\nTHAT'S INFLATION."),
(39.45,42.4,"And every dollar quietly buys a little less.","EVERY DOLLAR BUYS\nA LITTLE LESS.")]
SR=48000; out=np.zeros(int(50*SR)); meta=[]
for i,(st,en,txt,sub) in enumerate(L):
    slot=en-st-0.1
    for sp in [0.86,0.9,0.95,1.0,1.05,1.1,1.15,1.2]:
        a,sr=k.create(txt,voice="am_michael",speed=sp,lang="en-us")
        # trim silence
        idx=np.where(np.abs(a)>0.01)[0]; a=a[max(0,idx[0]-200):idx[-1]+2000]
        if len(a)/sr*1.03<=slot: break
    sf.write(f"{B}/l{i}.wav",a,sr)
    # deepen: pitch down ~5% keeping tempo, resample to 48k
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i",f"{B}/l{i}.wav","-af",f"asetrate={sr}*0.95,aresample={SR},atempo=1.0526,lowshelf=f=150:g=3,highshelf=f=7000:g=-2",f"{B}/d{i}.wav"],check=True)
    d,_=sf.read(f"{B}/d{i}.wav")
    s=int(st*SR); out[s:s+len(d)]+=d
    meta.append({"start":st,"end":st+len(d)/SR,"sub":sub,"speed":sp})
    print(i,sp,round(len(d)/SR,2),"slot",round(slot,2))
sf.write(f"{B}/vo.wav",out,SR); json.dump(meta,open(f"{B}/vo.json","w"),indent=1)
