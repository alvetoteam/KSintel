import os, json, sqlite3, asyncio, io
import sys, time, shutil, logging, pathlib, importlib.metadata, py_compile
from urllib.parse import quote
import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont
from collections import OrderedDict, deque
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
import re

STARTED=time.monotonic()
logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
log=logging.getLogger("ksintel")
os.makedirs("logs",exist_ok=True)
from logging.handlers import RotatingFileHandler
handler=RotatingFileHandler("logs/ksintel.log",maxBytes=1000000,backupCount=2)
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
logging.getLogger().addHandler(handler)
OWNER = int(os.getenv("OWNER_ID", "0"))
os.makedirs("data", exist_ok=True)
db = sqlite3.connect("data/ksintel.sqlite")
db.execute("CREATE TABLE IF NOT EXISTS settings (guild INTEGER PRIMARY KEY, channel INTEGER, admins TEXT DEFAULT '[]', provider TEXT DEFAULT 'MightPulse')")
db.commit()
PROVIDERS = {"MightPulse": "https://api.mightpulse.com/v1"}
db.execute('CREATE TABLE IF NOT EXISTS api_credentials (guild INTEGER PRIMARY KEY, token TEXT NOT NULL)')
db.commit()
os.chmod('data/ksintel.sqlite',0o600)
tokens = dict(db.execute('SELECT guild, token FROM api_credentials'))
verified = set()
failed = set()
GOLD=0xD4AF37
NAVY="#17232d"
ACTIVITY=OrderedDict()
ACTIVITY_LIMIT=100
RESOURCE={"memory":None,"cpu":None,"storage":None,"level":"Normal","blocked":False}
def memory_limits():
    # Keep protection relative to the actual container memory quota.
    try:
        raw=pathlib.Path("/sys/fs/cgroup/memory.max").read_text().strip()
        if raw!="max":
            mib=int(raw)/1048576
            if 128<=mib<=16384:
                return (int(mib*.70),int(mib*.85))
    except (OSError,ValueError): pass
    return (180,220)
RESOURCE_LIMITS={"memory":memory_limits(),"cpu":(35,45),"storage":(700,850)}
resource_task=None
idle_task=None
timeline_task=None
MANUAL_STOP=False
RESPONSE_LIMIT=2*1024*1024
request_slots=asyncio.Semaphore(3)
map_slots=asyncio.Semaphore(1)

def note(i,message):
    key=(i.guild_id,i.user.id)
    _,entries=ACTIVITY.pop(key,(0,deque(maxlen=5)))
    entries.append(str(message)[:150])
    ACTIVITY[key]=(time.monotonic(),entries)
    while len(ACTIVITY)>ACTIVITY_LIMIT: ACTIVITY.popitem(last=False)

def activity_text(i):
    entries=ACTIVITY.get((i.guild_id,i.user.id),(0,()))[1]
    return "\n".join(entries) or "Ready for your next search."

def royal(i,title,description=""):
    e=discord.Embed(title="◆ KSintel | "+title,description=description,color=GOLD)
    e.add_field(name="Royal Intelligence • Activity",value=activity_text(i)[:1024],inline=False)
    e.set_footer(text="Welcome to KSintel! • Developed by KSA & Nikki ❤️")
    return e



def config(g):
    db.execute("INSERT OR IGNORE INTO settings(guild) VALUES (?)", (g,))
    db.commit()
    return db.execute("SELECT channel,admins,provider FROM settings WHERE guild=?", (g,)).fetchone()

def admin(i):
    return i.user.id == OWNER or i.user.id == i.guild.owner_id or i.user.id in json.loads(config(i.guild_id)[1])

def allowed(i):
    return i.guild_id and config(i.guild_id)[0] == i.channel_id

async def request(g, path, params=None, *, timeout=75, track_activity=True):
    if MANUAL_STOP or RESOURCE["blocked"]:
        raise RuntimeError("KSintel is in standby or resource protection. Check Bot Management.")
    token = tokens.get(g) or os.getenv("MIGHTPULSE_API_KEY")
    if not token:
        raise ValueError("Set API token first.")
    log.info("API request: %s",path)
    active_requests[g]=active_requests.get(g,0)+1
    if track_activity: touch(g)
    try:
        async with request_slots:
            if MANUAL_STOP or RESOURCE["blocked"]:
                raise RuntimeError("KSintel is in standby or resource protection.")
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout), headers={"Authorization": "Bearer "+token, "X-Api-Key":token}) as s:
                async with s.get(PROVIDERS[config(g)[2]]+path, params=params) as r:
                    log.info("API response: HTTP %s",r.status)
                    if r.status != 200:
                        raise ValueError(f"API HTTP {r.status}")
                    data=bytearray()
                    async for chunk in r.content.iter_chunked(65536):
                        data.extend(chunk)
                        if len(data)>RESPONSE_LIMIT:
                            raise ValueError("API response exceeds the safe 2 MiB limit.")
                    return json.loads(data)
    finally:
        count=active_requests.get(g,1)-1
        if count: active_requests[g]=count
        else: active_requests.pop(g,None)
        if track_activity: touch(g)


def unwrap(d):
    if isinstance(d,dict) and isinstance(d.get("data"),dict):
        return d["data"]
    return d

def player(d):
    d=unwrap(d)
    p=d.get("player",d.get("base",d))
    if not isinstance(p,dict):
        raise ValueError("Unexpected player response")
    return p

def val(p,*keys):
    return next((p[k] for k in keys if p.get(k) is not None),None)

def alliance_power_options(rows):
    """Sort by numeric power when supplied; otherwise preserve the power board's rank."""
    def number(value):
        if isinstance(value,bool) or value is None: return None
        try:
            text=str(value).strip().replace(",","")
            if not text.isascii() or not text.isdigit(): return None
            return int(text)
        except (ValueError,TypeError):
            return None
    entries={}
    for row in rows:
        if isinstance(row,str):
            tag=row.strip()
            if tag: entries.setdefault(tag,(tag,None,None))
        elif isinstance(row,dict):
            tag=val(row,"tag","alliance_tag","abbr","abbreviation")
            if not tag: continue
            tag=str(tag)
            name=str(val(row,"name","alliance_name") or tag)
            power=number(val(row,"alliance_power","power","total_power","score","value"))
            rank=number(val(row,"rank","position","ranking"))
            entries.setdefault(tag,(name,power,rank))
    ordered=list(entries.items())
    if ordered and all(v[1] is not None for _,v in ordered):
        ordered.sort(key=lambda item: -item[1][1])
    elif ordered and all(v[2] is not None and v[2]>0 for _,v in ordered):
        ordered.sort(key=lambda item: item[1][2])
    results=[]
    for index,(tag,(name,power,rank)) in enumerate(ordered,1):
        suffix=f" | {power:,}" if power is not None else ""
        prefix=f"#{index} [{tag}] "
        label=prefix+name[:max(0,100-len(prefix)-len(suffix))]+suffix
        results.append((label[:100],tag))
    return results

def coords(p):
    c=p.get("coordinates") or p.get("location") or p
    if not isinstance(c,dict): return None
    try: return int(val(c,"x","X")),int(val(c,"y","Y"))
    except (ValueError,TypeError): return None

def map_font(size):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf","DejaVuSans-Bold.ttf"):
        try: return ImageFont.truetype(path,size)
        except OSError: pass
    return ImageFont.load_default(size=size)

def render(p,zoom=1):
    x,y=coords(p)
    im=Image.new("RGB",(900,650),"#17232d")
    d=ImageDraw.Draw(im)
    step=max(1,100//zoom)
    for a in range(-4,5):
        px=450+a*90
        d.line((px,70,px,580),fill="#40515b")
        d.text((px,585),str(x+a*step),fill="white")
    for a in range(-3,4):
        py=325+a*80
        d.line((80,py,820,py),fill="#40515b")
        d.text((15,py),str(y+a*step),fill="white")
    d.ellipse((437,312,463,338),fill="#ff5555")
    title=str(val(p,"name","nickname","nick_name") or "Player").replace("\n"," ")[:30]
    name_font=map_font(25)
    coord_font=map_font(34)
    label=f"X: {x} | Y: {y}"
    d.rounded_rectangle((165,200,735,302),radius=14,fill="#101923",outline="#D4AF37",width=2)
    d.text((450,225),title,font=name_font,anchor="mm",fill="#F7E7B5")
    d.text((450,269),label,font=coord_font,anchor="mm",fill="white")
    d.text((20,20),"KSintel - schematic coordinate map",font=map_font(17),fill="#D4AF37")
    b=io.BytesIO(); im.save(b,"PNG"); im.close(); b.seek(0)
    return discord.File(b,filename="map.png")

CATEGORY_KEYS={
    "Overview":("base","player","info"),
    "Heroes":("heroes","hero"),
    "Hero Gear":("hero_gear","hero_equipment"),
    "Governor Gear":("gov_gear","governor_gear"),
    "Governor Charms":("gov_charms","governor_charms","charms"),
    "Power & Rankings":("ranks","rankings","power","kills"),
    "Troops":("troops","troop"),
    "Pets":("pets","pet"),
    "Exclusive Gear":("exclusive_gear","exclusive_equipment"),
    "Event Scores":("event_scores","events"),
}
def field_name(key):
    return str(key).replace("_"," ").title()

def readable(value,depth=0):
    if value is None or value=="": return "Not Available"
    if isinstance(value,bool): return "Yes" if value else "No"
    if isinstance(value,(int,float)): return f"{value:,}"
    if isinstance(value,(dict,list)):
        if depth>=3: return "Additional details"
        items=value.items() if isinstance(value,dict) else enumerate(value,1)
        lines=[]
        for key,item in items:
            if len(lines)>=20:
                lines.append("… more entries"); break
            prefix=field_name(key) if isinstance(value,dict) else str(key)
            lines.append(f"**{prefix}:** {readable(item,depth+1)}")
        return "\n".join(lines)[:900] or "Not Available"
    return discord.utils.escape_markdown(str(value))[:300]

def category_values(p,raw,category):
    raw=unwrap(raw) if isinstance(raw,dict) else {}
    if not isinstance(raw,dict): raw={}
    sources={**p,**raw}
    if category=="Overview":
        keys=("id","player_id","governor_id","kingdom","kid","alliance","alliance_tag","power","kills","level","coordinates","location")
        values={k:sources[k] for k in keys if k in sources}
        if not values: values={k:p.get(k) for k in ("id","power","level")}
    elif category=="All API Data":
        values=sources
    else:
        values={k:sources[k] for k in CATEGORY_KEYS[category] if k in sources}
    return values or {"data":"Not Available from the current API response."}

def flatten(value,path="",depth=0):
    if depth<12 and isinstance(value,(dict,list)) and value:
        items=value.items() if isinstance(value,dict) else enumerate(value,1)
        for key,item in items:
            label=field_name(key) if isinstance(value,dict) else str(key)
            yield from flatten(item,(path+" / "+label if path else label)[:240],depth+1)
    else:
        yield path or "Data",readable(value)

def category_embed(i,p,raw,category,page=0):
    from itertools import islice
    name=str(val(p,"name","nickname","nick_name") or p.get("id") or "Player")[:100]
    e=royal(i,category,name+f" | Page {page+1}")
    rows=list(islice(flatten(category_values(p,raw,category)),page*8,page*8+9))
    for label,value in rows[:8]:
        e.add_field(name=label[:200] or "Data",value=value[:400] or "Not Available",inline=False)
    return e,len(rows)>8

class Input(discord.ui.Modal):
    def __init__(self,title,label,callback):
        super().__init__(title=title)
        self.field=discord.ui.TextInput(label=label,max_length=200)
        self.add_item(self.field)
        self.callback_fn=callback
    async def on_submit(self,i):
        if not i.guild_id or not (allowed(i) or admin(i)):
            return await i.response.send_message("Not authorized in this channel.",ephemeral=True)
        if i.guild_id not in last_activity and not (MANUAL_STOP or RESOURCE["blocked"]):
            return await i.response.send_message("KSintel is in standby. Reopen /ksintel.",ephemeral=True)
        touch(i.guild_id)
        await self.callback_fn(i,str(self.field.value).strip())

class Panel(discord.ui.View):
    def __init__(self,i,p=None,zoom=1,raw=None):
        super().__init__(timeout=600)
        self.uid=i.user.id
        self.p=p
        self.zoom=zoom
        self.raw=raw if raw is not None else p
        if p and allowed(i) and i.guild_id in verified and not MANUAL_STOP and not RESOURCE["blocked"]:
            for category in CATEGORY_KEYS:
                async def show(j,c=category): await self.result(j,c)
                self.button(category,show,discord.ButtonStyle.secondary)
            self.button("All API Data",self.all_data,discord.ButtonStyle.primary)
            if coords(p): self.button("Player Location",self.location,discord.ButtonStyle.success)
            self.button("Refresh",self.refresh,discord.ButtonStyle.primary)
            self.button("Main Menu",self.home)
            return
        if allowed(i):
            self.button("Search by Kingdom",self.byalliance,discord.ButtonStyle.primary)
            self.button("Search by Player ID",self.byid,discord.ButtonStyle.primary)
            for item in self.children: item.disabled=i.guild_id not in verified or MANUAL_STOP or RESOURCE["blocked"]
            self.button("Kingdom Timeline",self.timeline,discord.ButtonStyle.primary)
            self.children[-1].disabled=MANUAL_STOP or RESOURCE["blocked"]
            self.button("Truegold Planner",self.truegold,discord.ButtonStyle.success)
            self.children[-1].disabled=MANUAL_STOP or RESOURCE["blocked"]
            self.button("Battle Analyzer",self.battle,discord.ButtonStyle.primary)
            self.children[-1].disabled=MANUAL_STOP or RESOURCE["blocked"]
            if p and coords(p) and i.guild_id in verified:
                self.button("Get Player Location",self.location,discord.ButtonStyle.success)
        if admin(i):
            self.button("Settings",self.settings)
            self.button("AI Laboratory",self.ai_lab,discord.ButtonStyle.success)
            self.children[-1].disabled=MANUAL_STOP or RESOURCE["blocked"]
    async def ai_lab(self,i):
        if not i.guild_id or not admin(i) or not allowed(i) or MANUAL_STOP or RESOURCE["blocked"]:
            return await i.response.send_message("AI Laboratory unavailable or unauthorized.",ephemeral=True)
        from battle_lab.lab_ui import LabView
        view=LabView(i,lambda j: bool(j.guild_id and admin(j) and allowed(j) and not MANUAL_STOP and not RESOURCE["blocked"]),self.home)
        await i.response.edit_message(content=None,embed=view.embed(),view=view,attachments=[])
    def button(self,label,fn,style=discord.ButtonStyle.secondary):
        b=discord.ui.Button(label=label,style=style)
        b.callback=fn
        self.add_item(b)
    async def interaction_check(self,i):
        if i.user.id!=self.uid or (not allowed(i) and not admin(i)):
            await i.response.send_message("Not authorized in this channel.",ephemeral=True)
            return False
        if i.guild_id not in last_activity and not (MANUAL_STOP or RESOURCE["blocked"]):
            await i.response.send_message("KSintel is in standby. Reopen /ksintel.",ephemeral=True)
            return False
        touch(i.guild_id)
        return True
    async def battle(self,i):
        if not allowed(i) or MANUAL_STOP or RESOURCE["blocked"]:
            return await i.response.send_message("Battle Lab unavailable.",ephemeral=True)
        from battle_lab.ai_vision import ready as ai_ready
        ai_allowed=admin(i) and ai_ready()
        if not ai_allowed and (not os.getenv("BATTLE_OCR_URL") or not os.getenv("BATTLE_OCR_TOKEN")):
            return await i.response.send_message("Battle Lab OCR is not configured. Ask an admin to set the host OCR secrets.",ephemeral=True)
        if not hasattr(discord.ui,"FileUpload"):
            return await i.response.send_message("Battle Lab requires discord.py 2.7 or later.",ephemeral=True)
        from battle_lab.discord_ui import UploadReport, analyze_upload
        async def run(j,attachments,simulation=None,use_ai=False,joiner_roles=None,manual_joiners=False):
            if j.user.id!=self.uid or not allowed(j) or MANUAL_STOP or RESOURCE["blocked"]:
                return await j.response.send_message("Battle Lab unavailable or unauthorized.",ephemeral=True)
            g=j.guild_id
            touch(g)
            active_requests[g]=active_requests.get(g,0)+1
            try:
                await analyze_upload(j,attachments,lambda: not MANUAL_STOP and not RESOURCE["blocked"],simulation,use_ai=bool(use_ai and admin(j) and ai_ready()),joiner_roles=joiner_roles,manual_joiners=manual_joiners)
            finally:
                count=active_requests.get(g,1)-1
                if count: active_requests[g]=count
                else: active_requests.pop(g,None)
                touch(g)
        await i.response.send_modal(UploadReport(run,ai_allowed=ai_allowed))
    async def truegold(self,i):
        if not allowed(i) or MANUAL_STOP or RESOURCE["blocked"]:
            return await i.response.send_message("Planner unavailable.",ephemeral=True)
        note(i,"[✓] Truegold Planner opened")
        v=TruegoldView(i)
        await i.response.edit_message(content=None,embed=v.embed(i),view=v,attachments=[])
    async def timeline(self,i):
        if not allowed(i) or MANUAL_STOP or RESOURCE["blocked"]:
            return await i.response.send_message("Timeline is unavailable in this channel or service state.",ephemeral=True)
        await timeline_home(i)
    async def health(self,i):
        if not admin(i): return await i.response.send_message("Admin only.",ephemeral=True)
        await i.response.edit_message(content="Running health checks...",embed=None,attachments=[],view=None)
        report,ok=await health_report(i.guild_id)
        v=Panel(i);v.clear_items();v.button("Refresh",self.health,discord.ButtonStyle.primary);v.button("Back",self.home)
        await i.edit_original_response(content=None,embed=discord.Embed(title="Bot Health | "+("Healthy" if ok else "Attention Needed"),description=report,color=discord.Color.green() if ok else discord.Color.orange()),view=v)
    async def home(self,i):
        note(i,"[✓] Main menu")
        await i.response.edit_message(content=None,embed=summary(i),attachments=[],view=Panel(i))

    async def refresh(self,i):
        await self.lookup(i,str(val(self.p or {},"id","player_id","governor_id") or ""))

    async def all_data(self,i):
        await self.result(i,"All API Data")

    async def result(self,i,category):
        if MANUAL_STOP or RESOURCE["blocked"]:
            return await i.response.send_message("Service in standby or resource protection.",ephemeral=True)
        if not allowed(i) or not self.p:
            return await i.response.send_message("Select a valid player first.",ephemeral=True)
        note(i,"[✓] "+category)
        await i.response.edit_message(embed=royal(i,"Selected Player",str(val(self.p,"name","nickname","nick_name") or self.p.get("id"))),view=Panel(i,self.p,self.zoom,self.raw),content=None,attachments=[])
        e,more=category_embed(i,self.p,self.raw,category)
        v=self.result_view(i,category,0,more)
        await i.followup.send(embed=e,view=v,ephemeral=True)

    def result_view(self,i,category,page=0,more=False):
        v=Panel(i);v.clear_items()
        async def back(j):
            await j.response.defer()
            await j.delete_original_response()
        async def refresh(j):
            await j.response.defer()
            try:
                pid=str(val(self.p,"id","player_id","governor_id"))
                raw=await request(j.guild_id,"/players/"+pid,{"include":"base,heroes,ranks,gov_gear"})
                p=player(raw);p.setdefault("id",pid)
                fresh=Panel(j,p,self.zoom,raw)
                note(j,"[✓] Refreshed "+category)
                e,has_more=category_embed(j,p,raw,category)
                await j.edit_original_response(content=None,embed=e,view=fresh.result_view(j,category,0,has_more))
            except Exception as exc:
                note(j,"[!] Refresh failed")
                await j.edit_original_response(content=str(exc)[:500])
        async def change(j,target):
            e,has_more=category_embed(j,self.p,self.raw,category,target)
            await j.response.edit_message(content=None,embed=e,view=self.result_view(j,category,target,has_more))
        async def prev(j): await change(j,page-1)
        async def nxt(j): await change(j,page+1)
        if page: v.button("Previous",prev)
        if more: v.button("Next",nxt,discord.ButtonStyle.primary)
        v.button("Refresh",refresh,discord.ButtonStyle.primary)
        v.button("Back to Menu",back)
        return v
    def api_view(self,i):
        v=Panel(i); v.clear_items()
        v.button("Set API Token",self.token,discord.ButtonStyle.success if tokens.get(i.guild_id) or os.getenv("MIGHTPULSE_API_KEY") else discord.ButtonStyle.danger)
        v.button("Test Connection",self.test,discord.ButtonStyle.success if i.guild_id in verified else discord.ButtonStyle.danger if i.guild_id in failed else discord.ButtonStyle.secondary)
        v.button("Back",self.settings)
        return v
    async def api(self,i):
        if not admin(i): return await i.response.edit_message(content="Admin only.",view=None)
        await i.response.edit_message(content="API Settings | MightPulse",view=self.api_view(i),embed=None,attachments=[])
    async def token(self,i):
        async def save(j,t):
            if not admin(j): return await j.response.edit_message(content="Admin only.",view=None)
            if not t:
                return await j.response.edit_message(content='Token cannot be empty.',view=self.api_view(j))
            db.execute('INSERT INTO api_credentials(guild,token) VALUES (?,?) ON CONFLICT(guild) DO UPDATE SET token=excluded.token',(j.guild_id,t))
            db.commit()
            tokens[j.guild_id]=t; verified.discard(j.guild_id); failed.discard(j.guild_id)
            await j.response.edit_message(content="API token saved permanently. Test connection next.",view=self.api_view(j))
        await i.response.send_modal(Input("API Token","MightPulse token",save))
    async def test(self,i):
        if not admin(i): return await i.response.edit_message(content="Admin only.",view=None)
        v=self.api_view(i)
        for item in v.children:
            item.disabled=True
            if item.label=="Test Connection": item.style=discord.ButtonStyle.primary
        await i.response.edit_message(content="Testing API connection...",view=v)
        try:
            await request(i.guild_id,"/kingdoms/217")
            verified.add(i.guild_id); failed.discard(i.guild_id)
            msg="API connection successful."
        except Exception as e:
            verified.discard(i.guild_id); failed.add(i.guild_id)
            msg="API connection failed: "+str(e)
        await i.edit_original_response(content=msg,view=self.api_view(i))
    async def settings(self,i):
        if not admin(i): return await i.response.edit_message(content="Admin only.",view=None)
        v=Panel(i);v.clear_items()
        v.button("API Settings",self.api,discord.ButtonStyle.success if i.guild_id in verified else discord.ButtonStyle.danger)
        v.button("Bot Health Check",self.health,discord.ButtonStyle.primary)
        v.button("Bot Management",self.management,discord.ButtonStyle.primary)
        v.button("Set Current Channel",self.channel,discord.ButtonStyle.success if config(i.guild_id)[0] else discord.ButtonStyle.danger)
        v.button("Add Admin",self.addadmin,discord.ButtonStyle.success)
        v.button("Remove Admin",self.removeadmin,discord.ButtonStyle.danger)
        v.button("Admin List",self.adminlist,discord.ButtonStyle.primary)
        v.button("Back",self.home)
        await i.response.edit_message(content=None,view=v,embed=royal(i,"Bot Settings","Channel: "+str(config(i.guild_id)[0] or "Not configured")),attachments=[])
    async def management(self,i):
        if not admin(i): return await i.response.send_message("Admin only.",ephemeral=True)
        v=Panel(i);v.clear_items()
        async def action(j,kind):
            global MANUAL_STOP
            if not admin(j) or j.user.id != (OWNER or j.guild.owner_id):
                return await j.response.send_message("Only the bot or server owner can manage global runtime.",ephemeral=True)
            if kind=="Stop":
                MANUAL_STOP=True
                last_activity.clear();verified.clear();failed.clear();ACTIVITY.clear()
            elif kind=="Start":
                if RESOURCE["blocked"]: return await j.response.send_message("Protection is active; resources must recover first.",ephemeral=True)
                MANUAL_STOP=False
                touch(j.guild_id)
            elif kind=="Restart":
                if RESOURCE["blocked"]: return await j.response.send_message("Protection is active; resources must recover first.",ephemeral=True)
                MANUAL_STOP=False
                verified.clear();failed.clear()
                last_activity.clear()
                touch(j.guild_id)
            if kind in ("Restart","Clean Cache"):
                ACTIVITY.clear()
            note(j,"[✓] "+kind+" completed")
            log.info("Management action %s by authorized owner",kind)
            await self.management(j)
            await update_presence()
        for label,style in (("Start",discord.ButtonStyle.success),("Stop",discord.ButtonStyle.danger),("Restart",discord.ButtonStyle.primary),("Clean Cache",discord.ButtonStyle.secondary)):
            async def call(j,k=label): await action(j,k)
            v.button(label,call,style)
        v.button("Health",self.health,discord.ButtonStyle.primary)
        v.button("Back",self.settings)
        state="Protected" if RESOURCE["blocked"] else "Standby" if MANUAL_STOP or not last_activity else "Online"
        e=royal(i,"Bot Management",f"**Service:** {state}\n**Resource status:** {RESOURCE['level']}\nStart/Stop/Restart control the intelligence service; Discord stays connected. Restart resets transient API state.\nCache cleaning does not delete the database or credentials.")
        for key,(warning,critical) in RESOURCE_LIMITS.items():
            unit="%" if key=="cpu" else " MiB"
            current=RESOURCE[key]
            e.add_field(name=key.title(),value=f"{current if current is not None else 'Unavailable'}{unit}\nWarn {warning}{unit} | Protect {critical}{unit}",inline=True)
        await i.response.edit_message(content=None,embed=e,view=v,attachments=[])

    async def channel(self,i):
        if not admin(i): return await i.response.send_message("Admin only.",ephemeral=True)
        db.execute("UPDATE settings SET channel=? WHERE guild=?",(i.channel_id,i.guild_id));db.commit()
        await i.response.edit_message(content=None,embed=summary(i),view=Panel(i))
    async def changeadmin(self,i,remove=False):
        if not admin(i):
            return await i.response.send_message("Admin only.",ephemeral=True)
        v=Panel(i); v.clear_items()
        if remove:
            ids=json.loads(config(i.guild_id)[1])
            if not ids:
                return await i.response.edit_message(content="No additional admins.",view=Panel(i))
            sel=discord.ui.Select(placeholder="Select admin to remove",options=[
                discord.SelectOption(label=str(i.guild.get_member(uid) or uid)[:100],value=str(uid))
                for uid in ids[:25]])
        else:
            sel=discord.ui.UserSelect(placeholder="Select server members",min_values=1,max_values=10)
        async def save(j):
            if not admin(j):
                return await j.response.send_message("Admin only.",ephemeral=True)
            a=set(json.loads(config(j.guild_id)[1]))
            if remove:
                a.difference_update(int(x) for x in sel.values)
            else:
                a.update(x.id for x in sel.values if not x.bot)
            db.execute("UPDATE settings SET admins=? WHERE guild=?",(json.dumps(sorted(a)),j.guild_id));db.commit()
            await self.settings(j)
        sel.callback=save
        v.add_item(sel)
        v.button("Back",self.settings)
        await i.response.edit_message(content="Remove Admin" if remove else "Add Admin | Select server members",view=v)
    async def addadmin(self,i): await self.changeadmin(i)
    async def removeadmin(self,i): await self.changeadmin(i,True)
    async def adminlist(self,i):
        if not admin(i):
            return await i.response.send_message("Admin only.",ephemeral=True)
        names=", ".join(f"<@{uid}>" for uid in json.loads(config(i.guild_id)[1]))
        v=Panel(i);v.clear_items();v.button("Back",self.settings)
        await i.response.edit_message(content="Admins: "+(names or "None"),view=v,allowed_mentions=discord.AllowedMentions.none())
    async def lookup(self,i,pid):
        if not allowed(i): return await i.response.send_message("Wrong channel.",ephemeral=True)
        if not pid.isdigit(): return await i.response.edit_message(content="Invalid player ID.",view=Panel(i))
        note(i,"[...] Searching player "+pid)
        await i.response.edit_message(content=None,view=None,embed=royal(i,"Player Search","Searching player…"),attachments=[])
        try:
            raw=await request(i.guild_id,"/players/"+pid,{"include":"base,heroes,ranks,gov_gear"})
            p=player(raw);p.setdefault("id",pid)
            verified.add(i.guild_id)
            name=str(val(p,"name","nickname","nick_name") or pid)
            note(i,"[✓] Player selected: "+name)
            await i.edit_original_response(content=None,embed=royal(i,"Selected Player",name+(" | Coordinates available" if coords(p) else " | Coordinates unavailable")),view=Panel(i,p,raw=raw))
        except Exception as e:
            note(i,"[!] Player search failed")
            await i.edit_original_response(content=None,embed=royal(i,"Search Failed",str(e)[:500]),view=Panel(i))
    async def byid(self,i):
        await i.response.send_modal(Input("Player Search","Player ID",self.lookup))
    async def choose(self,i,title,rows,callback,page=0,initial=False):
        v=Panel(i);v.clear_items()
        chunk=rows[page*25:(page+1)*25]
        sel=discord.ui.Select(placeholder="Select an option",options=[discord.SelectOption(label=name[:100],value=str(n)) for n,(name,key) in enumerate(chunk)])
        async def picked(j):
            name,key=chunk[int(sel.values[0])]
            note(j,"[✓] Selected: "+name)
            await callback(j,key)
        sel.callback=picked;v.add_item(sel)
        if page:
            async def prev(j): await self.choose(j,title,rows,callback,page-1)
            v.button("Previous",prev)
        if (page+1)*25<len(rows):
            async def nxt(j): await self.choose(j,title,rows,callback,page+1)
            v.button("Next",nxt,discord.ButtonStyle.primary)
        v.button("Main Menu",self.home)
        e=royal(i,title,f"{len(rows)} results | Page {page+1}/{(len(rows)+24)//25}")
        if initial: await i.edit_original_response(content=None,embed=e,view=v)
        else: await i.response.edit_message(content=None,embed=e,view=v)
    async def byalliance(self,i):
        async def search(j,kid):
            if not allowed(j) or j.guild_id not in verified or not kid.isdigit():
                return await j.response.edit_message(content="Enter a valid kingdom ID and check API connection.",embed=None,view=Panel(j))
            note(j,"[...] Kingdom "+kid)
            await j.response.edit_message(content=None,embed=royal(j,"Kingdom Search","Loading kingdom alliances…"),view=None,attachments=[])
            try:
                d=unwrap(await request(j.guild_id,"/kingdoms/"+kid+"/ranks",{"board":"alliance_power","limit":100}))
                boards=d.get("boards")
                rows=d.get("rows") or (boards[0].get("rows") if isinstance(boards,list) and boards and isinstance(boards[0],dict) else None)
                if not isinstance(rows,list):
                    raise ValueError("API did not return an alliance list for this kingdom.")
                options=alliance_power_options(rows)
                if not options: raise ValueError("No alliance tags returned by API.")
                async def alliance(h,tag):
                    note(h,"[...] Loading "+tag)
                    await h.response.edit_message(content=None,embed=royal(h,"Alliance Search","Loading alliance players…"),view=None)
                    try:
                        data=unwrap(await request(h.guild_id,f"/alliances/{kid}/{quote(tag,safe='')}",{"include":"info,roster","wait":30}))
                        roster=data.get("members") or data.get("roster")
                        if isinstance(roster,dict): roster=roster.get("members") or roster.get("items")
                        if not isinstance(roster,list): raise ValueError("API roster unavailable.")
                        players={}
                        for p in roster:
                            if isinstance(p,dict):
                                pid=val(p,"governor_id","player_id","id","fid")
                                if pid: players[str(pid)]=str(val(p,"nick_name","nickname","name") or pid)
                        if not players: raise ValueError("No players returned.")
                        note(h,f"[✓] {tag}: {len(players)} players")
                        await self.choose(h,f"Select Player | {tag}",[(name,pid) for pid,name in sorted(players.items(),key=lambda x:x[1].casefold())],self.lookup,initial=True)
                    except Exception as e:
                        log.exception("Roster search failed")
                        note(h,"[!] Alliance search failed")
                        await h.edit_original_response(content=None,embed=royal(h,"Search Failed",str(e)[:500]),view=Panel(h))
                note(j,f"[✓] {len(options)} alliances found")
                await self.choose(j,f"Alliance Power | Kingdom {kid}",options,alliance,initial=True)
            except Exception as e:
                log.exception("Kingdom search failed")
                note(j,"[!] Kingdom search failed")
                await j.edit_original_response(content=None,embed=royal(j,"Search Failed",str(e)[:500]),view=Panel(j))
        await i.response.send_modal(Input("Search by Kingdom","Kingdom ID",search))
    async def location(self,i):
        if not allowed(i) or i.guild_id not in verified or not self.p or not coords(self.p):
            return await i.response.send_message("Select a valid player first.",ephemeral=True)
        if MANUAL_STOP or RESOURCE["blocked"]:
            return await i.response.send_message("Service in standby or resource protection.",ephemeral=True)
        note(i,"[✓] Player location")
        await i.response.edit_message(embed=royal(i,"Selected Player",str(val(self.p,"name","nickname","nick_name") or self.p.get("id"))),view=Panel(i,self.p,self.zoom,self.raw),content=None,attachments=[])
        async with map_slots:
            file=await asyncio.to_thread(render,self.p,self.zoom)
        touch(i.guild_id)
        await i.followup.send(embed=self.map_embed(i,self.zoom),file=file,view=self.map_view(i,self.zoom),ephemeral=True)

    def map_embed(self,i,zoom):
        p=self.p;x,y=coords(p)
        e=royal(i,"Player Location",f"**{val(p,'name','nickname','nick_name') or 'Player'}**\n**X: {x} | Y: {y}** • Zoom {zoom}×")
        for k in ("id","kingdom","kid","alliance","power","kills","level"):
            if p.get(k) is not None:e.add_field(name=field_name(k),value=readable(p[k])[:1024])
        e.set_image(url="attachment://map.png")
        return e

    def map_view(self,i,zoom):
        v=Panel(i);v.clear_items()
        async def change(j,new):
            if MANUAL_STOP or RESOURCE["blocked"]: return await j.response.send_message("Service in standby or resource protection.",ephemeral=True)
            await j.response.defer()
            async with map_slots:
                file=await asyncio.to_thread(render,self.p,new)
            touch(j.guild_id)
            await j.edit_original_response(embed=self.map_embed(j,new),attachments=[file],view=self.map_view(j,new))
        async def zoom_in(j): await change(j,min(8,zoom*2))
        async def zoom_out(j): await change(j,max(1,zoom//2))
        async def back(j):
            await j.response.defer()
            await j.delete_original_response()
        v.button("Zoom In",zoom_in,discord.ButtonStyle.primary)
        v.children[-1].disabled=zoom>=8
        v.button("Zoom Out",zoom_out,discord.ButtonStyle.secondary)
        v.children[-1].disabled=zoom<=1
        v.button("Back to Menu",back)
        return v

def summary(i):
    connected=i.guild_id in verified
    status="🟢 Connected" if connected else "🔴 Not Connected"
    description="Welcome to KSintel!\nYour Kingshot Intelligence Center.\n\n**API Status:** "+status+"\n**System Status:** 🟢 Online\n\n"
    if MANUAL_STOP or RESOURCE["blocked"] or i.guild_id not in last_activity:
        description=description.replace("🟢 Online","🟠 Standby / Protected")+"Intelligence requests are paused. Reopen /ksintel or see Bot Management."
    else:
        description+= "Select a search method below." if connected else "Please configure and test your API connection.\nSettings → API Settings → Test Connection"
    e=royal(i,"Royal Intelligence",description)
    return e

bot=commands.Bot(command_prefix="!",intents=discord.Intents.default())
async def health_report(g):
    lines=[]; ok=True
    def check(label,success,detail):
        nonlocal ok
        ok=ok and success
        lines.append(("🟢" if success else "🟠")+" **"+label+":** "+str(detail))
    check("Discord",bot.is_ready(),f"{round(bot.latency*1000)} ms" if bot.is_ready() else "Disconnected")
    lines.append(f"**Uptime:** {int(time.monotonic()-STARTED)//60}m | **Python:** {sys.version.split()[0]}")
    for f in ("main.py","requirements.txt"):
        check(f,pathlib.Path(f).is_file(),"Present" if pathlib.Path(f).is_file() else "Missing")
    try:
        py_compile.compile("main.py",doraise=True)
        check("Python syntax",True,"Passed")
    except Exception:
        check("Python syntax",False,"Failed")
    for pkg in ("discord.py","aiohttp","Pillow"):
        try: check(pkg,True,importlib.metadata.version(pkg))
        except importlib.metadata.PackageNotFoundError: check(pkg,False,"Missing")
    try:
        integrity=db.execute("PRAGMA quick_check").fetchone()[0]
        check("Database",integrity=="ok",integrity)
    except Exception: check("Database",False,"Check failed")
    usage=shutil.disk_usage(".")
    lines.append(f"**Filesystem:** {usage.free//1048576} MiB free (host filesystem, not quota)")
    try:
        used=int(pathlib.Path("/sys/fs/cgroup/memory.current").read_text())
        limit=pathlib.Path("/sys/fs/cgroup/memory.max").read_text().strip()
        lines.append(f"**Memory:** {used//1048576} MiB / "+("Unlimited" if limit=="max" else f"{int(limit)//1048576} MiB"))
    except (OSError,ValueError): lines.append("**Memory:** Unavailable")
    lines.append(f"**Database size:** {os.path.getsize('data/ksintel.sqlite')//1024} KiB")
    lines.append(f"**Resource protection:** {RESOURCE['level']} | CPU: {RESOURCE['cpu']}% | Project storage: {RESOURCE['storage']} MiB")
    check("Bot channel",bool(config(g)[0]),str(config(g)[0] or "Not configured"))
    try:
        await request(g,"/kingdoms/217")
        verified.add(g);failed.discard(g)
        check("MightPulse API",True,"HTTP 200")
    except Exception as e:
        verified.discard(g);failed.add(g)
        check("MightPulse API",False,str(e))
    lines.append(f"**Admins:** {len(json.loads(config(g)[1]))} additional")
    return "\n".join(lines),ok

def resource_read():
    memory=None; cpu_usage=None; capacity=1.0
    try:
        memory=int(pathlib.Path("/sys/fs/cgroup/memory.current").read_text())/1048576
    except (OSError,ValueError):
        try:
            line=next(x for x in pathlib.Path("/proc/self/status").read_text().splitlines() if x.startswith("VmRSS:"))
            memory=int(line.split()[1])/1024
        except (OSError,ValueError,StopIteration): pass
    try:
        stat=dict(line.split() for line in pathlib.Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines())
        cpu_usage=int(stat["usage_usec"])/1_000_000
        quota,period=pathlib.Path("/sys/fs/cgroup/cpu.max").read_text().split()
        capacity=float(quota)/float(period) if quota!="max" else float(os.cpu_count() or 1)
    except (OSError,ValueError,KeyError):
        cpu_usage=time.process_time()
        capacity=1.0
    size=0
    for root,dirs,files in os.walk(".",followlinks=False):
        dirs[:]=[d for d in dirs if d!=".git" and not os.path.islink(os.path.join(root,d))]
        for name in files:
            path=os.path.join(root,name)
            try:
                if not os.path.islink(path): size+=os.path.getsize(path)
            except OSError: pass
    return memory,cpu_usage,capacity,size/1048576

async def resource_alert(level):
    for guild in bot.guilds:
        channel_id=config(guild.id)[0]
        channel=guild.get_channel(channel_id) if channel_id else None
        if channel is None: continue
        try:
            await channel.send(
                f"KSintel Resource Protection: **{level}** | RAM {RESOURCE['memory']} MiB | CPU {RESOURCE['cpu']}% | Storage {RESOURCE['storage']} MiB",
                allowed_mentions=discord.AllowedMentions.none())
        except (discord.Forbidden,discord.HTTPException):
            log.warning("Could not deliver resource alert in guild %s",guild.id)

async def resource_watch():
    previous=None; critical_since=None
    while not bot.is_closed():
        try:
            memory,cpu_usage,capacity,storage=await asyncio.to_thread(resource_read)
            now=time.monotonic()
            cpu=None if previous is None else max(0,(cpu_usage-previous[0])/max(1,now-previous[1])/max(0.01,capacity)*100)
            previous=(cpu_usage,now)
            for k,v in (("memory",memory),("cpu",cpu),("storage",storage)):
                RESOURCE[k]=None if v is None else round(v,1)
            critical=any(RESOURCE[k] is not None and RESOURCE[k]>=limits[1] for k,limits in RESOURCE_LIMITS.items())
            warning=any(RESOURCE[k] is not None and RESOURCE[k]>=limits[0] for k,limits in RESOURCE_LIMITS.items())
            critical_since=(critical_since or now) if critical else None
            blocked=critical_since is not None and now-critical_since>=120
            level="Protected" if blocked else "Critical (grace period)" if critical else "Warning" if warning else "Normal"
            changed=level!=RESOURCE["level"]
            RESOURCE.update(level=level,blocked=blocked)
            if changed:
                log.warning("Resource state: %s | memory=%s CPU=%s storage=%s",level,RESOURCE["memory"],RESOURCE["cpu"],RESOURCE["storage"])
                await resource_alert(level)
            for key,(stamp,_) in list(ACTIVITY.items()):
                if now-stamp>IDLE_SECONDS or blocked: ACTIVITY.pop(key,None)
        except Exception:
            log.exception("Resource monitoring failed")
        await asyncio.sleep(30)

IDLE_SECONDS=600
IDLE_CHECK_SECONDS=10
last_activity={}
activation_locks={}
active_requests={}
presence_state=None

def touch(g):
    if not MANUAL_STOP and not RESOURCE["blocked"]:
        last_activity[g]=time.monotonic()

def expire_idle(now):
    for g,stamp in list(last_activity.items()):
        lock=activation_locks.get(g)
        if now-stamp>=IDLE_SECONDS and not active_requests.get(g) and not (lock and lock.locked()):
            last_activity.pop(g,None)
            verified.discard(g)
            failed.discard(g)
            for key in list(ACTIVITY):
                if key[0]==g: ACTIVITY.pop(key,None)
            log.info("Guild %s entered automatic STANDBY after 10 minutes of inactivity",g)

async def update_presence(force=False):
    global presence_state
    active=bool(last_activity or any(lock.locked() for lock in activation_locks.values()))
    state="Protected" if RESOURCE["blocked"] else "Standby" if MANUAL_STOP or not active else "Online"
    if force or state!=presence_state:
        status=discord.Status.online if state=="Online" else discord.Status.idle
        await bot.change_presence(status=status,activity=discord.Game(name="KSintel | "+state))
        presence_state=state
        log.info("KSintel status: %s",state.upper())

async def idle_watch():
    while not bot.is_closed():
        try:
            expire_idle(time.monotonic())
            if bot.is_ready(): await update_presence()
        except Exception:
            log.exception("Idle monitor failed")
        await asyncio.sleep(IDLE_CHECK_SECONDS)
INTRO_FRAMES=(
"""██╗  ██╗███████╗ █████╗
██║ ██╔╝██╔════╝██╔══██╗
█████╔╝ ███████╗███████║
██╔═██╗ ╚════██║██╔══██║
██║  ██╗███████║██║  ██║
╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝""",
"""   ████    ████
 ███████  ███████
 ████████████████
  ██████████████
    ██████████
      ██████
        ██""",
"""███╗  ██╗██╗██╗ ██╗██╗ ██╗██╗
████╗ ██║██║██║██╔╝██║██╔╝██║
██╔██╗██║██║████╔╝ ████╔╝ ██║
██║╚████║██║██╔██╗ ██╔██╗ ██║
██║ ╚███║██║██║ ██╗██║ ██╗██║
╚═╝  ╚══╝╚═╝╚═╝ ╚═╝╚═╝ ╚═╝╚═╝"""
)
BOOT_LOGO="""       ▄█▄   ▄█▄   ▄█▄
       ███████████████
        ▀███████████▀

██╗  ██╗███████╗
██║ ██╔╝██╔════╝
█████╔╝ ███████╗
██╔═██╗ ╚════██║
██║  ██╗███████║
╚═╝  ╚═╝╚══════╝
  I N T E L L I G E N C E
━━━━━━━━━━━━━━━━━━━━━━━━━━
     Royal Intelligence
        KSA & Nikki
━━━━━━━━━━━━━━━━━━━━━━━━━━"""
def terminal(body):
    return discord.Embed(description="\x60\x60\x60text\n"+body+"\n\x60\x60\x60",color=0xD4AF37)


# Kingdom Timeline: separate persistent settings; no changes to existing tables.
db.execute("""CREATE TABLE IF NOT EXISTS timeline_subscriptions(
    guild INTEGER NOT NULL, kid INTEGER NOT NULL, channel INTEGER NOT NULL,
    interval_hours INTEGER NOT NULL, next_run REAL NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1, last_sent REAL, last_error TEXT,
    PRIMARY KEY(guild,kid))""")
db.commit()
TIMELINE_RETRY=3600
TIMELINE_MAX_PER_GUILD=10
TIMELINE_LINK="https://kingshot.net/kingdom-timeline/"
timeline_busy=set()

def timeline_rows(g):
    return db.execute("SELECT kid,channel,interval_hours,next_run,enabled,last_sent,last_error FROM timeline_subscriptions WHERE guild=? ORDER BY kid",(g,)).fetchall()

def timeline_channel_ok(guild,channel):
    if not isinstance(channel,(discord.TextChannel,discord.Thread)): return False
    if channel.guild.id!=guild.id or guild.me is None: return False
    perms=channel.permissions_for(guild.me)
    if isinstance(channel,discord.Thread):
        return not channel.archived and not channel.locked and perms.view_channel and perms.send_messages_in_threads and perms.embed_links
    return perms.view_channel and perms.send_messages and perms.embed_links

class UnlockParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=None
        self.rows=set()
    def handle_starttag(self,tag,attrs):
        if tag=="a": self.parts=[]
    def handle_data(self,data):
        if self.parts is not None: self.parts.append(data)
    def handle_endtag(self,tag):
        if tag!="a" or self.parts is None: return
        text=" ".join(" ".join(self.parts).split())
        self.parts=None
        match=re.match(r"^(\d{1,2}/\d{1,2}/\d{4})\s*·\s*(.+)$",text)
        if not match: return
        try: date=datetime.strptime(match.group(1),"%m/%d/%Y").date()
        except ValueError: return
        label=match.group(2)
        label=re.split(r"\s+\d{1,2}/\d{1,2}/\d{4}\s+",label,maxsplit=1)[0].strip()
        if label and len(label)<=300: self.rows.add((date,label))

async def unlock_dates(kid):
    # Public reference page; never send the MightPulse key to a third-party site.
    async with request_slots:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.get(TIMELINE_LINK+str(kid),allow_redirects=False) as response:
                if response.status!=200: raise ValueError("Unlock source HTTP "+str(response.status))
                body=bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    body.extend(chunk)
                    if len(body)>RESPONSE_LIMIT: raise ValueError("Unlock source exceeds response limit")
    parser=UnlockParser()
    parser.feed(body.decode("utf-8",errors="replace"))
    if not parser.rows: raise ValueError("No dated milestones returned")
    return sorted(parser.rows)

def timeline_format_interval(hours):
    if hours==168: return "Weekly (7 days)"
    if hours%24==0: return f"Every {hours//24} day(s)"
    return f"Every {hours} hour(s)"

def parse_tracker_kingdom(payload,kid,now):
    if not isinstance(payload,dict) or payload.get("status")!="success":
        raise ValueError("Kingdom tracker returned an unsuccessful response")
    data=payload.get("data")
    servers=data.get("servers") if isinstance(data,dict) else None
    if not isinstance(servers,list):
        raise ValueError("Kingdom tracker response has no servers list")
    for row in servers:
        if not isinstance(row,dict) or str(row.get("kingdomId"))!=str(kid):
            continue
        if row.get("isVerified") is not True:
            continue
        try:
            opened=datetime.fromisoformat(str(row["openTime"]).replace("Z","+00:00"))
        except (KeyError,TypeError,ValueError):
            continue
        if opened.tzinfo is None or opened>now:
            continue
        opened=opened.astimezone(timezone.utc)
        return {"kid":kid,"opened_on":opened.date().isoformat(),
                "age_days":(now-opened).days}
    raise ValueError("No verified opening date for this kingdom")

async def tracker_kingdom(g,kid,now,scheduled=False):
    if MANUAL_STOP or RESOURCE["blocked"]:
        raise RuntimeError("Timeline service paused")
    active_requests[g]=active_requests.get(g,0)+1
    if not scheduled: touch(g)
    try:
        async with request_slots:
            if MANUAL_STOP or RESOURCE["blocked"]:
                raise RuntimeError("Timeline service paused")
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
                async with session.get("https://kingshot.net/api/kingdom-tracker",
                    params={"kingdomId":str(kid),"recent":"1","limit":"20","sort":"openTime-desc"},
                    headers={"Accept":"application/json"},allow_redirects=False) as response:
                    log.info("Kingshot.net kingdom tracker K%s: HTTP %s",kid,response.status)
                    if response.status!=200:
                        raise ValueError(f"Kingdom tracker HTTP {response.status}")
                    body=bytearray()
                    async for chunk in response.content.iter_chunked(65536):
                        body.extend(chunk)
                        if len(body)>RESPONSE_LIMIT:
                            raise ValueError("Kingdom tracker response exceeds limit")
        return parse_tracker_kingdom(json.loads(body),kid,now)
    finally:
        count=active_requests.get(g,1)-1
        if count: active_requests[g]=count
        else: active_requests.pop(g,None)
        if not scheduled: touch(g)

async def timeline_kingdom(g,kid,now,scheduled=False):
    try:
        kingdom=await tracker_kingdom(g,kid,now,scheduled=scheduled)
        log.info("Timeline K%s metadata source: Kingshot.net",kid)
        return kingdom
    except Exception as exc:
        if MANUAL_STOP or RESOURCE["blocked"]:
            raise RuntimeError("Timeline service paused") from exc
        log.warning("Timeline K%s Kingshot.net unavailable (%s); falling back to MightPulse",kid,type(exc).__name__)
    raw=unwrap(await request(g,f"/kingdoms/{kid}",timeout=25,track_activity=not scheduled))
    if not isinstance(raw,dict): raise ValueError("Unexpected kingdom response")
    kingdom=raw.get("kingdom",raw)
    if not isinstance(kingdom,dict) or not any(key in kingdom for key in ("age_days","opened_on")):
        raise ValueError("Kingdom information unavailable from both providers")
    if kingdom.get("kid") is not None and str(kingdom["kid"])!=str(kid):
        raise ValueError("Kingdom ID mismatch")
    log.info("Timeline K%s metadata source: MightPulse",kid)
    return kingdom

async def timeline_report(g,kid,hours=168,scheduled=False):
    now=datetime.now(timezone.utc)
    k=await timeline_kingdom(g,kid,now,scheduled=scheduled)
    age=k.get("age_days")
    opened=k.get("opened_on")
    age_label=f"Day {age}" if age is not None else "Age unavailable"
    header=f"# 📅 Kingdom {kid} Timeline\n## {age_label}\n\n**Opened:** {opened or 'Unavailable'}\n**Report interval:** {timeline_format_interval(hours)}\n**Updated:** <t:{int(now.timestamp())}:f>"
    reference="Unlock dates are estimates and may change after kingdom optimization."
    e=discord.Embed(color=GOLD)
    try:
        milestones=await unlock_dates(kid)
        past=[(d,n) for d,n in milestones if d<now.date()]
        upcoming=[(d,n) for d,n in milestones if d>=now.date()]
        try:
            opened_date=datetime.fromisoformat(str(opened).replace("Z","+00:00")).date()
        except (ValueError,TypeError):
            opened_date=None

        def icon_for(label):
            label=label.lower()
            if "hero" in label: return "🛡️"
            if "truegold" in label: return "🔥"
            if "pet" in label: return "🐾"
            if "master" in label: return "🎓"
            if "gear" in label or "charm" in label: return "⚙️"
            return "◆"

        def format_row(row):
            d,n=row
            offset=(d-now.date()).days
            try: day=int(age)+offset
            except (TypeError,ValueError):
                day=(d-opened_date).days+1 if opened_date else None
            day_label=f" · ~Day {day}" if day is not None else ""
            timestamp=int(datetime(d.year,d.month,d.day,tzinfo=timezone.utc).timestamp())
            return f"### {icon_for(n)} {discord.utils.escape_markdown(n)[:180]}\n{d:%d %b %Y}{day_label} · <t:{timestamp}:R>"

        nearest=upcoming[0][0] if upcoming else None
        next_rows=[r for r in upcoming if r[0]==nearest]
        later=[r for r in upcoming if r[0]!=nearest]
        recent=list(reversed(past[-3:]))
        groups=[
            ("⏩ Next Up",next_rows,"No upcoming unlock listed."),
            ("🗓️ Coming Later",later,"No further dated unlock listed."),
            ("✅ Recently Released (estimated)",recent,"No earlier milestone listed."),
        ]
        # Keep every section visible and stay within Discord's 4096-character description limit.
        def build(limits):
            sections=[header]
            for (title,rows,empty),count in zip(groups,limits):
                body="\n\n".join(format_row(row) for row in rows[:count]) or empty
                if count<len(rows):
                    body+="\n\n*Additional milestones omitted to fit this report.*"
                sections.append(f"## {title}\n\n{body}")
            sections.append(reference)
            return "\n\n\u200b\n\n".join(sections)
        limits=[min(len(next_rows),4),min(len(later),12),len(recent)]
        description=build(limits)
        while len(description)>4000:
            choices=[idx for idx in (1,0,2) if limits[idx]>1]
            if not choices: break
            limits[choices[0]]-=1
            description=build(limits)
        e.description=description if len(description)<=4096 else header+"\n\n"+reference
    except Exception:
        log.warning("Timeline unlock source unavailable for K%s",kid)
        e.description="\n\n\u200b\n\n".join([
            header,
            "## ⏩ Next Up\n\nMilestone data unavailable from the reference source.",
            "## 🗓️ Coming Later\n\nFuture milestone data is temporarily unavailable.",
            "## ✅ Recently Released (estimated)\n\nMilestone data unavailable.",
            reference,
        ])
    e.set_footer(text="Estimated dates (UTC) • Schedules may change • KSintel | KSA & Nikki")
    return e

class TimelineModal(discord.ui.Modal):
    def __init__(self,title,label,callback):
        super().__init__(title=title,timeout=300)
        self.field=discord.ui.TextInput(label=label,max_length=12)
        self.add_item(self.field);self.callback_fn=callback
    async def on_submit(self,i):
        if not i.guild_id or not allowed(i) or MANUAL_STOP or RESOURCE["blocked"]:
            return await i.response.send_message("Timeline unavailable.",ephemeral=True)
        touch(i.guild_id)
        await self.callback_fn(i,str(self.field.value).strip())

class TimelineView(discord.ui.View):
    def __init__(self,i):
        super().__init__(timeout=600)
        self.uid=i.user.id;self.gid=i.guild_id
    async def interaction_check(self,i):
        if i.user.id!=self.uid or i.guild_id!=self.gid or not allowed(i):
            await i.response.send_message("Not authorized.",ephemeral=True)
            return False
        if MANUAL_STOP or RESOURCE["blocked"]:
            await i.response.send_message("Service paused.",ephemeral=True)
            return False
        touch(i.guild_id)
        return True
    def button(self,label,callback,style=discord.ButtonStyle.secondary):
        item=discord.ui.Button(label=label,style=style)
        item.callback=callback;self.add_item(item)

async def timeline_home(i,edited=False):
    e=royal(i,"Kingdom Timeline","Enter a kingdom to view its unlocks, live events and reporting options.")
    rows=timeline_rows(i.guild_id) if admin(i) else []
    if rows:
        e.add_field(name="Saved schedules",value="\n".join(
            f"**K{kid}** • {timeline_format_interval(hours)} • <#{channel}> • "
            +(f"<t:{int(due)}:R>" if enabled else "Paused") for kid,channel,hours,due,enabled,*_ in rows)[:1000],inline=False)
    v=TimelineView(i)
    async def enter(j):
        async def submitted(h,value):
            if not value.isascii() or not value.isdigit() or not 1<=int(value)<=999999:
                return await h.response.send_message("Enter a valid kingdom ID.",ephemeral=True)
            await timeline_open(h,int(value))
        await j.response.send_modal(TimelineModal("Kingdom Timeline","Kingdom ID",submitted))
    async def saved(j):
        if not admin(j): return await j.response.send_message("Admin only.",ephemeral=True)
        await timeline_manage(j)
    async def home(j):
        await j.response.edit_message(content=None,embed=summary(j),view=Panel(j),attachments=[])
    v.button("Enter Kingdom",enter,discord.ButtonStyle.primary)
    if admin(i): v.button("Saved Schedules",saved)
    v.button("Main Menu",home)
    if edited: await i.edit_original_response(content=None,embed=e,view=v,attachments=[])
    else: await i.response.edit_message(content=None,embed=e,view=v,attachments=[])

async def timeline_open(i,kid):
    await i.response.edit_message(content=None,embed=royal(i,"Kingdom Timeline",f"Loading Kingdom {kid}..."),view=None,attachments=[])
    try: e=await timeline_report(i.guild_id,kid)
    except Exception as exc:
        log.warning("Timeline K%s failed: %s",kid,type(exc).__name__)
        await timeline_home(i,edited=True)
        return await i.followup.send("Could not load that kingdom. Check API access and kingdom ID.",ephemeral=True)
    v=TimelineView(i)
    async def weekly(j): await timeline_pick_channel(j,kid,168)
    async def custom(j):
        if not admin(j): return await j.response.send_message("Admin only.",ephemeral=True)
        async def submitted(h,value):
            if not value.isascii() or not value.isdigit() or not 24<=int(value)<=720:
                return await h.response.send_message("Enter 24–720 hours (1–30 days).",ephemeral=True)
            await timeline_pick_channel(h,kid,int(value))
        await j.response.send_modal(TimelineModal("Custom Report Interval","Hours (24–720)",submitted))
    async def back(j): await timeline_home(j)
    if admin(i):
        v.button("Weekly Report",weekly,discord.ButtonStyle.success)
        v.button("Custom Interval",custom,discord.ButtonStyle.primary)
    v.button("Back",back)
    await i.edit_original_response(content=None,embed=e,view=v)

async def timeline_pick_channel(i,kid,hours):
    if not admin(i): return await i.response.send_message("Admin only.",ephemeral=True)
    v=TimelineView(i)
    select=discord.ui.ChannelSelect(placeholder="Choose the report channel",min_values=1,max_values=1,
        channel_types=[discord.ChannelType.text,discord.ChannelType.news,discord.ChannelType.public_thread,discord.ChannelType.private_thread,discord.ChannelType.news_thread])
    async def chosen(j):
        if not admin(j): return await j.response.send_message("Admin only.",ephemeral=True)
        channel=j.guild.get_channel_or_thread(select.values[0].id)
        if not timeline_channel_ok(j.guild,channel):
            return await j.response.send_message("Bot cannot send embeds to this channel or thread.",ephemeral=True)
        if len(timeline_rows(j.guild_id))>=TIMELINE_MAX_PER_GUILD and not any(r[0]==kid for r in timeline_rows(j.guild_id)):
            return await j.response.send_message("Schedule limit reached (10 kingdoms).",ephemeral=True)
        await j.response.edit_message(content=None,embed=royal(j,"Kingdom Timeline","Sending the first report..."),view=None)
        try:
            report=await timeline_report(j.guild_id,kid,hours)
            await channel.send(embed=report,allowed_mentions=discord.AllowedMentions.none())
        except Exception as exc:
            log.warning("First timeline report failed: %s",type(exc).__name__)
            await timeline_home(j,edited=True)
            return await j.followup.send("Report delivery failed; no new schedule was saved.",ephemeral=True)
        now=time.time();due=now+hours*3600
        db.execute("""INSERT INTO timeline_subscriptions(guild,kid,channel,interval_hours,next_run,enabled,last_sent,last_error)
            VALUES(?,?,?,?,?,1,?,NULL) ON CONFLICT(guild,kid) DO UPDATE SET
            channel=excluded.channel,interval_hours=excluded.interval_hours,next_run=excluded.next_run,
            enabled=1,last_sent=excluded.last_sent,last_error=NULL""",(j.guild_id,kid,channel.id,hours,due,now))
        db.commit()
        done=TimelineView(j)
        async def back(h): await timeline_home(h)
        done.button("Back to Timeline",back)
        await j.edit_original_response(embed=royal(j,"Schedule Saved",f"**K{kid}** • {timeline_format_interval(hours)}\n**Channel:** <#{channel.id}>\n**Next report:** <t:{int(due)}:F>\nFirst report sent."),view=done)
    select.callback=chosen;v.add_item(select)
    async def back(j): await timeline_open(j,kid)
    v.button("Back",back)
    await i.response.edit_message(content=None,embed=royal(i,"Report Channel",f"**Kingdom:** {kid}\n**Frequency:** {timeline_format_interval(hours)}\nChoose where the report should be sent."),view=v)

async def timeline_manage(i):
    rows=timeline_rows(i.guild_id)
    v=TimelineView(i)
    if rows:
        select=discord.ui.Select(placeholder="Choose a saved kingdom",options=[discord.SelectOption(label=f"Kingdom {r[0]}",value=str(r[0]),description=("Active" if r[4] else "Paused")+" • "+timeline_format_interval(r[2])) for r in rows])
        async def selected(j):
            if not admin(j): return await j.response.send_message("Admin only.",ephemeral=True)
            await timeline_manage_one(j,int(select.values[0]))
        select.callback=selected;v.add_item(select)
    async def back(j): await timeline_home(j)
    v.button("Back",back)
    await i.response.edit_message(content=None,embed=royal(i,"Saved Schedules",f"{len(rows)} saved kingdom(s). Select one to edit, pause or remove."),view=v)

async def timeline_manage_one(i,kid):
    row=next((r for r in timeline_rows(i.guild_id) if r[0]==kid),None)
    if row is None: return await timeline_manage(i)
    _,channel,hours,due,enabled,last_sent,error=row
    v=TimelineView(i)
    async def toggle(j):
        if not admin(j): return await j.response.send_message("Admin only.",ephemeral=True)
        db.execute("UPDATE timeline_subscriptions SET enabled=?,next_run=? WHERE guild=? AND kid=?",(int(not enabled),time.time()+hours*3600,j.guild_id,kid));db.commit()
        await timeline_manage_one(j,kid)
    async def remove(j):
        if not admin(j): return await j.response.send_message("Admin only.",ephemeral=True)
        db.execute("DELETE FROM timeline_subscriptions WHERE guild=? AND kid=?",(j.guild_id,kid));db.commit()
        await timeline_manage(j)
    async def edit(j): await timeline_open(j,kid)
    async def back(j): await timeline_manage(j)
    v.button("Edit Schedule",edit,discord.ButtonStyle.primary)
    v.button("Pause" if enabled else "Resume",toggle,discord.ButtonStyle.secondary if enabled else discord.ButtonStyle.success)
    v.button("Remove Schedule",remove,discord.ButtonStyle.danger)
    v.button("Back",back)
    await i.response.edit_message(content=None,embed=royal(i,f"Kingdom {kid} Schedule",f"**Channel:** <#{channel}>\n**Interval:** {timeline_format_interval(hours)}\n**Status:** {'Active' if enabled else 'Paused'}\n**Next report:** <t:{int(due)}:F>\n**Last error:** {error or 'None'}"),view=v)

async def timeline_watch():
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            if bot.is_ready() and not MANUAL_STOP and not RESOURCE["blocked"]:
                row=db.execute("SELECT guild,kid,channel,interval_hours FROM timeline_subscriptions WHERE enabled=1 AND next_run<=? ORDER BY next_run LIMIT 1",(time.time(),)).fetchone()
                if row:
                    g,kid,ch,hours=row
                    key=(g,kid)
                    if key not in timeline_busy:
                        timeline_busy.add(key)
                        try:
                            guild=bot.get_guild(g)
                            channel=guild.get_channel_or_thread(ch) if guild else None
                            if not guild or not timeline_channel_ok(guild,channel): raise ValueError("Report channel unavailable")
                            report=await timeline_report(g,kid,hours,scheduled=True)
                            current=db.execute("SELECT channel,interval_hours,enabled FROM timeline_subscriptions WHERE guild=? AND kid=?",(g,kid)).fetchone()
                            if current==(ch,hours,1) and not MANUAL_STOP and not RESOURCE["blocked"]:
                                await channel.send(embed=report,allowed_mentions=discord.AllowedMentions.none())
                                sent=time.time()
                                db.execute("UPDATE timeline_subscriptions SET last_sent=?,next_run=?,last_error=NULL WHERE guild=? AND kid=? AND channel=? AND interval_hours=? AND enabled=1",(sent,sent+hours*3600,g,kid,ch,hours));db.commit()
                                log.info("Scheduled timeline report sent for K%s",kid)
                        except Exception as exc:
                            log.warning("Scheduled timeline report failed for K%s: %s",kid,type(exc).__name__)
                            db.execute("UPDATE timeline_subscriptions SET next_run=?,last_error=? WHERE guild=? AND kid=? AND channel=? AND interval_hours=? AND enabled=1",(time.time()+TIMELINE_RETRY,"Delivery or API error; retry in 1 hour",g,kid,ch,hours));db.commit()
                        finally: timeline_busy.discard(key)
        except Exception:
            log.exception("Timeline scheduler failed")
        await asyncio.sleep(60)



# Truegold Planner (whole completed tiers).
# Community building tables checked 2026-12-06:
# https://kingshotguide.org/data-center/kingshot-truegold-requirements
# https://kingshotguide.org/buildings/war-academy
# https://kingshotguide.org/buildings/embassy
# Per-tier costs: Truegold, Tempered, bread, wood, stone, iron (100k units),
# and summed base construction minutes. Resource columns are rounded in source.
# Includes all five upgrade steps, not only the final step.
TG_TROOP={
    8:(486,54,2300,2300,465,115,21600),
    9:(567,79,2500,2500,500,125,14040),
    10:(706,187,2950,2950,550,145,21600),
}
TG_COSTS={
    "Town Center":{
        8:(1080,120,6500,6500,1300,330,144000),
        9:(1260,180,7000,7000,1450,360,93600),
        10:(1575,420,8000,8000,1650,420,144000),
    },
    "Embassy":{
        8:(270,30,1300,1300,265,65,95040),
        9:(315,43,1450,1450,290,70,61775),
        10:(391,103,1650,1650,335,80,95040),
    },
    "Command Center":{
        8:(216,24,1950,1950,395,95,17280),
        9:(252,36,2150,2150,435,105,11230),
        10:(315,84,2500,2500,500,125,17280),
    },
    "Infirmary":{
        8:(216,24,1650,1650,330,80,20160),
        9:(252,36,1800,1800,360,90,13100),
        10:(315,84,2100,2100,420,105,20160),
    },
    "Barracks":TG_TROOP,"Stable":TG_TROOP,"Range":TG_TROOP,
    "War Academy":{
        8:(486,54,3300,3300,650,165,28800),
        9:(567,79,3600,3600,700,180,18720),
        10:(706,187,4200,4200,800,360,28800),
    },
}
TG_SOURCE="https://kingshotguide.org/data-center/kingshot-truegold-requirements"
TG_PREREQUISITES={
    8:"Embassy TG7 + Stable TG7",
    9:"Embassy TG8 + Barracks TG8",
    10:"Embassy TG9 + Range TG9",
}

def tg_totals(buildings,current,target):
    if not 7<=current<target<=10 or not buildings:
        raise ValueError("Choose buildings and a higher target level.")
    if any(name not in TG_COSTS for name in buildings):
        raise ValueError("Unknown building.")
    rows={}
    for name in dict.fromkeys(buildings):
        rows[name]=tuple(sum(TG_COSTS[name][tier][col] for tier in range(current+1,target+1)) for col in range(7))
    total=tuple(sum(row[col] for row in rows.values()) for col in range(7))
    return rows,total

def tg_time(minutes):
    days,rest=divmod(minutes,1440)
    hours,mins=divmod(rest,60)
    return f"{days}d {hours}h {mins}m"

def tg_amount(units):
    value=units*100000
    return f"{value:,}"

class TruegoldStock(discord.ui.Modal):
    def __init__(self,planner):
        super().__init__(title="Your Truegold Stock",timeout=300)
        self.planner=planner
        self.tg=discord.ui.TextInput(label="Truegold owned",max_length=12,default=str(planner.stock[0]) if planner.stock else "")
        self.ttg=discord.ui.TextInput(label="Tempered Truegold owned",max_length=12,default=str(planner.stock[1]) if planner.stock else "")
        self.add_item(self.tg);self.add_item(self.ttg)
    async def on_submit(self,i):
        if not await self.planner.permitted(i): return
        vals=[str(x.value).strip().replace(",","") for x in (self.tg,self.ttg)]
        if any(not x.isascii() or not x.isdigit() for x in vals):
            return await i.response.send_message("Enter non-negative whole numbers only.",ephemeral=True)
        self.planner.stock=tuple(map(int,vals))
        await self.planner.draw(i)

class TruegoldView(discord.ui.View):
    def __init__(self,i):
        super().__init__(timeout=600)
        self.uid=i.user.id
        self.gid=i.guild_id
        self.buildings=list(TG_COSTS)
        self.current=None
        self.target=None
        self.stock=None
        self.result=False
        self.rebuild()

    async def permitted(self,i):
        if i.user.id!=self.uid or i.guild_id!=self.gid or not allowed(i):
            await i.response.send_message("Not authorized.",ephemeral=True)
            return False
        if MANUAL_STOP or RESOURCE["blocked"]:
            await i.response.send_message("Service paused.",ephemeral=True)
            return False
        touch(i.guild_id)
        return True

    async def interaction_check(self,i):
        return await self.permitted(i)

    def rebuild(self):
        self.clear_items()
        def button(label,style,callback,row,disabled=False):
            b=discord.ui.Button(label=label,style=style,row=row,disabled=disabled)
            b.callback=callback;self.add_item(b)
        def level_callback(level):
            async def select_level(i):
                self.target=level
                self.current=level-1
                self.buildings=list(TG_COSTS)
                self.result=True
                note(i,f"[✓] TG{level} requirements opened")
                await self.draw(i)
            return select_level
        for level in (8,9,10):
            button(f"TG{level}",discord.ButtonStyle.success if self.target==level else discord.ButtonStyle.primary,level_callback(level),0)
        async def home(i):
            await i.response.edit_message(content=None,embed=summary(i),view=Panel(i),attachments=[])
        if self.target is None:
            button("Main Menu",discord.ButtonStyle.secondary,home,1)
            return
        buildings=discord.ui.Select(row=1,placeholder=f"Buildings selected: {len(self.buildings)} / 8",
            min_values=1,max_values=len(TG_COSTS),
            options=[discord.SelectOption(label=name,value=name,default=name in self.buildings) for name in TG_COSTS])
        async def choose_buildings(i):
            self.buildings=list(buildings.values)
            self.result=True
            await self.draw(i)
        buildings.callback=choose_buildings
        self.add_item(buildings)
        current=discord.ui.Select(row=2,placeholder=f"Current level: TG{self.current}",
            options=[discord.SelectOption(label=f"TG{n} completed",value=str(n),default=n==self.current) for n in range(7,self.target)])
        async def choose_current(i):
            self.current=int(current.values[0])
            self.result=True
            await self.draw(i)
        current.callback=choose_current
        self.add_item(current)
        async def stock(i):
            await i.response.send_modal(TruegoldStock(self))
        async def reset(i):
            self.buildings=list(TG_COSTS);self.current=None;self.target=None;self.stock=None;self.result=False
            await self.draw(i)
        button("Set Stock",discord.ButtonStyle.primary,stock,3)
        button("Reset",discord.ButtonStyle.secondary,reset,3)
        button("Main Menu",discord.ButtonStyle.secondary,home,3)

    async def draw(self,i):
        self.rebuild()
        await i.response.edit_message(content=None,embed=self.embed(i),view=self,attachments=[])

    def embed(self,i):
        if self.target is None:
            e=discord.Embed(color=GOLD,description="# 👑 Truegold Planner\n\n## Select a Truegold level\n\n**TG8** • TG7 → TG8\n\n**TG9** • TG8 → TG9\n\n**TG10** • TG9 → TG10\n\nAll building requirements and original upgrade times will appear automatically.\n\n⚠️ TG9–TG10 use estimated community data.")
            e.set_footer(text="KSintel | KSA & Nikki")
            return e
        lines=["# 👑 Truegold Planner",f"## TG{self.current} → TG{self.target}",
               f"**Selected buildings ({len(self.buildings)}/8):** "+", ".join(self.buildings),
               "All requirements are shown automatically. Adjust the building selection or completed current level to recalculate."]
        if self.stock is not None:
            lines.append(f"**Your stock:** {self.stock[0]:,} TG • {self.stock[1]:,} TTG")
        if self.result:
            rows,total=tg_totals(self.buildings,self.current,self.target)
            tg,ttg,bread,wood,stone,iron,minutes=total
            lines.extend(["\u200b","## 🔥 Total Required",
                          f"**Truegold:** {tg:,}\n**Tempered Truegold:** {ttg:,}"])
            if self.stock is not None:
                lines.extend(["### Remaining Materials",f"**TG missing:** {max(0,tg-self.stock[0]):,}\n**TTG missing:** {max(0,ttg-self.stock[1]):,}"])
            lines.extend(["\u200b","## 🏰 Building Breakdown",
                          "\n\n".join(f"### {name}\n**Truegold:** {row[0]:,} · **Tempered:** {row[1]:,}\n**Bread / Wood:** {tg_amount(row[2])} / {tg_amount(row[3])}\n**Stone / Iron:** {tg_amount(row[4])} / {tg_amount(row[5])}\n⏱️ **Original Upgrade Time:** {tg_time(row[6])}" for name,row in rows.items()),
                          "\u200b","## 📦 Other Resources (approx.)",
                          f"**Bread:** {tg_amount(bread)}\n**Wood:** {tg_amount(wood)}\n**Stone:** {tg_amount(stone)}\n**Iron:** {tg_amount(iron)}",
                          f"**Total Original Upgrade Time:** {tg_time(minutes)}\n*Combined base duration before speedups, buffs, construction bonuses or parallel queues.*",
                          "\u200b","## 📋 Prerequisites"])
            if "Town Center" in self.buildings:
                lines.append("\n".join(f"**TC TG{tier}:** {TG_PREREQUISITES[tier]}" for tier in range(self.current+1,self.target+1)))
            if any(name!="Town Center" for name in self.buildings):
                lines.append("Other buildings require Town Center at their target tier. Command Center also requires Embassy at that tier.")
            lines.append("Prerequisite upgrades are not added automatically. Refining costs are excluded.")
        if self.target>=9:
            lines.extend(["\u200b","⚠️ **TG9–TG10: estimated community data.** Verify with the live game when released."])
        lines.append("Full completed tiers only; partially completed substeps are not deducted.")
        e=discord.Embed(color=GOLD,description="\n\n".join(lines))
        e.set_footer(text="Community building tables • 2026-12-06 • KSintel | KSA & Nikki")
        return e


startup_done=False
@bot.event
async def on_ready():
    global startup_done,resource_task,idle_task,timeline_task
    if not startup_done:
        synced=await bot.tree.sync()
        startup_done=True
        resource_task=asyncio.create_task(resource_watch())
        idle_task=asyncio.create_task(idle_watch())
        timeline_task=asyncio.create_task(timeline_watch())
        log.info("KSintel ready | Discord: %s | Slash commands: %s",bot.user,len(synced))
    await update_presence(force=True)

@bot.tree.command(name="ksintel",description="Open KSintel")
@discord.app_commands.guild_only()
async def menu(i:discord.Interaction):
    if not allowed(i) and not (admin(i) and config(i.guild_id)[0] is None):
        return await i.response.send_message("KSintel is restricted to its configured channel.",ephemeral=True)
    g=i.guild_id
    expire_idle(time.monotonic())
    note(i,"[✓] KSintel opened")
    if MANUAL_STOP or RESOURCE["blocked"]:
        return await i.response.send_message(embed=summary(i),view=Panel(i),ephemeral=True)
    if g not in last_activity or time.monotonic()-last_activity[g]>IDLE_SECONDS:
        await i.response.send_message(embed=terminal(INTRO_FRAMES[0]),ephemeral=True)
        async with activation_locks.setdefault(g,asyncio.Lock()):
            await update_presence()
            if g not in last_activity or time.monotonic()-last_activity[g]>IDLE_SECONDS:
                for frame in INTRO_FRAMES[1:]:
                    await asyncio.sleep(1)
                    await i.edit_original_response(embed=terminal(frame))
                await asyncio.sleep(1)
                lines=["> System started [OK]"]
                async def stage(percent):
                    bar="█"*(percent//10)+"░"*(10-percent//10)
                    await i.edit_original_response(embed=terminal(BOOT_LOGO+"\n\n"+"\n".join(lines)+f"\n\n[{bar}] {percent}%"))
                await stage(20)
                try:
                    good=db.execute("PRAGMA quick_check").fetchone()[0]=="ok"
                except Exception:
                    good=False
                lines.append("> Database ["+("OK" if good else "FAILED")+"]")
                await stage(40)
                lines.append("> Checking API...")
                await stage(60)
                try:
                    await request(g,"/kingdoms/217",timeout=12)
                    verified.add(g);failed.discard(g)
                    lines[-1]="> API connected [OK]"
                except Exception:
                    verified.discard(g);failed.add(g)
                    lines[-1]="> API unavailable [CHECK SETTINGS]"
                lines.append("> System online" if good and g in verified else "> System online - attention needed")
                await stage(100)
                await asyncio.sleep(1)
            touch(g)
        await i.edit_original_response(embed=summary(i),view=Panel(i))
    else:
        touch(g)
        await i.response.send_message(embed=summary(i),view=Panel(i),ephemeral=True)

bot.run(os.environ["DISCORD_TOKEN"])
