"""Public reference index, non-reconstructive image fingerprints, no copied artwork.
Run explicitly: python -m battle_lab.visual_refs --refresh
No network requests at bot runtime. Source labels are provisional, not game verification.
"""
import io,json,re,time
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit,parse_qs
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
from PIL import Image,ImageOps

DEST=Path("data/visual_refs.json")
SOURCES=(
 ("hero","https://kingshotoptimizer.com/heroes/browse/"),
 ("gear","https://kingshotoptimizer.com/governor-gear/references/"),
 ("charm","https://kingshotoptimizer.com/charms/references/"),
 ("charm","https://kingshot.net/database/governor-charm"),
)
class Images(HTMLParser):
    def __init__(self):
        super().__init__();self.rows=[]
    def handle_starttag(self,tag,attrs):
        if tag=="img":
            a=dict(attrs); src=a.get("src","")
            if src.startswith("/_next/image?"):
                src=parse_qs(urlsplit(src).query).get("url",[src])[0]
            self.rows.append((a.get("alt",""),src))

def fetch(url,limit):
    if urlsplit(url).hostname not in ("kingshotoptimizer.com","kingshot.net"): raise ValueError("Unapproved host")
    with urlopen(Request(url,headers={"User-Agent":"KSintel visual reference audit"}),timeout=10) as r:
        if urlsplit(r.geturl()).hostname not in ("kingshotoptimizer.com","kingshot.net"): raise ValueError("Unexpected redirect")
        raw=r.read(limit+1)
    if len(raw)>limit: raise ValueError("Reference too large")
    return raw

def discover():
    rows={}
    for kind,page in SOURCES:
        p=Images();p.feed(fetch(page,4_000_000).decode("utf-8","replace"))
        for alt,src in p.rows:
            label=None
            if kind=="hero" and "/heroes-art/portraits/" in src and " portrait:" in alt:
                label=alt.split(" portrait:")[0]
            elif kind=="gear":
                m=re.search(r"/governor-gear-cards/((?:infantry|cavalry|archer)_gear_[12])_(green|blue|purple|gold|red)_t(\d+)_s(\d+)\.webp$",src)
                if m: label=f"{m[1]} {m[2]} T{m[3]} {m[4]} stars"
            elif kind=="charm":
                m=re.search(r"/(?:charms-cards|governor-charms)/(infantry|cavalry|archer)(?:_lvl|-level-)(\d+)\.(?:webp|png)$",src)
                if m and 1<=int(m[2])<=22: label=f"{m[1]} Lv.{m[2]}"
            if label:
                u=urljoin(page,src); rows[(kind,label,u)]={"kind":kind,"label":label,"url":u,"source":page}
    # The public source exposes these three additional slot filenames;
    # verify each asset by actually fetching/decoding it before indexing.
    for key,r in list(rows.items()):
        if r["kind"]=="gear" and r["label"].startswith("infantry_gear_1 "):
            for slot in ("infantry_gear_2","cavalry_gear_1","cavalry_gear_2","archer_gear_1","archer_gear_2"):
                label=r["label"].replace("infantry_gear_1",slot)
                url=r["url"].replace("infantry_gear_1",slot.replace("archer_","archery_"))
                rows[("gear",label,url)]={**r,"label":label,"url":url}
    for typ,slug in (("cavalry","cavalry"),("archer","archery")):
        url=f"https://kingshotoptimizer.com/images/charms-cards/{slug}_lvl22.webp"
        label=f"{typ} Lv.22"
        rows[("charm",label,url)]={"kind":"charm","label":label,"url":url,"source":"https://kingshotoptimizer.com/charms/references/"}
    return list(rows.values())

def fingerprint(payload):
    with Image.open(io.BytesIO(payload)) as im:
        if im.width*im.height>4_000_000 or min(im.size)<16: raise ValueError("Invalid dimensions")
        im=ImageOps.exif_transpose(im).convert("RGBA")
        bg=Image.new("RGBA",im.size,(110,110,110,255)); bg.alpha_composite(im)
        im=bg.convert("RGB")
        # Two directional perceptual hashes; no original image or pixel grid retained.
        g=ImageOps.fit(im.convert("L"),(9,9),method=Image.Resampling.LANCZOS)
        px=list(g.getdata()); h=v=0
        for y in range(8):
            for x in range(8):
                h=(h<<1)|(px[y*9+x]>px[y*9+x+1])
                v=(v<<1)|(px[y*9+x]>px[(y+1)*9+x])
        rgb=im.resize((1,1),Image.Resampling.BOX).getpixel((0,0))
        return {"h":f"{h:016x}","v":f"{v:016x}","color":[round(c/16) for c in rgb]}

def distance(a,b):
    return ((int(a["h"],16)^int(b["h"],16)).bit_count()+(int(a["v"],16)^int(b["v"],16)).bit_count())/128+sum(abs(x-y) for x,y in zip(a["color"],b["color"]))/144

def index_one(row):
    try:
        return dict(row,fingerprint=fingerprint(fetch(row["url"],2_000_000)))
    except Exception as e:
        return dict(row,error=type(e).__name__)

def load(path=DEST):
    try: return json.loads(Path(path).read_text())["rows"]
    except (OSError,ValueError,KeyError): return []

def coverage(rows=None):
    rows=load() if rows is None else rows
    return {k:len({r["label"] for r in rows if r["kind"]==k and "fingerprint" in r}) for k in ("hero","gear","charm")}

def match(payload,kind,rows=None):
    if kind not in ("hero","gear","charm"): raise ValueError("Enter hero, gear or charm.")
    f=fingerprint(payload); scores={}
    for r in load() if rows is None else rows:
        if r["kind"]!=kind or "fingerprint" not in r: continue
        d=distance(f,r["fingerprint"]); scores[r["label"]]=min(d,scores.get(r["label"],2))
    ranked=sorted(scores.items(),key=lambda x:x[1])
    if not ranked: return None
    label,d=ranked[0]
    margin=ranked[1][1]-d if len(ranked)>1 else 0
    # Always a candidate, never auto-confirm an identity from a hash.
    return label,round(d,3),round(margin,3),d<=.10 and margin>=.05

def refresh():
    refs=discover()
    old={(r["kind"],r["label"],r["url"]):r for r in load() if "fingerprint" in r}
    # Reuse previously fetched references, fetch only missing assets.
    missing=[r for r in refs if (r["kind"],r["label"],r["url"]) not in old]
    with ThreadPoolExecutor(max_workers=4) as pool: new=list(pool.map(index_one,missing))
    for r in new:
        if "fingerprint" in r:old[(r["kind"],r["label"],r["url"])]=r
    rows=list(old.values())
    if coverage(rows)!={"hero":40,"gear":348,"charm":66}:
        raise ValueError("Reference coverage incomplete; preserve installed index: "+str(coverage(rows)))
    DEST.parent.mkdir(parents=True,exist_ok=True)
    tmp=DEST.with_suffix(".tmp")
    tmp.write_text(json.dumps({"updated":int(time.time()),"rows":rows},ensure_ascii=False),encoding="utf-8")
    tmp.replace(DEST)
    print(json.dumps({"discovered":len(refs),"indexed":coverage(rows),"failures":sum("error" in r for r in new)}))

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--refresh"]: refresh()
    else: print(json.dumps(coverage()))
