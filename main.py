import os, json, sqlite3, asyncio, io
import sys, time, shutil, logging, pathlib, importlib.metadata, py_compile
from urllib.parse import quote
import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageDraw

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


def config(g):
    db.execute("INSERT OR IGNORE INTO settings(guild) VALUES (?)", (g,))
    db.commit()
    return db.execute("SELECT channel,admins,provider FROM settings WHERE guild=?", (g,)).fetchone()

def admin(i):
    return i.user.id == OWNER or i.user.id == i.guild.owner_id or i.user.id in json.loads(config(i.guild_id)[1])

def allowed(i):
    return i.guild_id and config(i.guild_id)[0] == i.channel_id

async def request(g, path, params=None):
    token = tokens.get(g) or os.getenv("MIGHTPULSE_API_KEY")
    if not token:
        raise ValueError("Set API token first.")
    log.info("API request: %s",path)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=75), headers={"Authorization": "Bearer "+token, "X-Api-Key":token}) as s:
        async with s.get(PROVIDERS[config(g)[2]]+path, params=params) as r:
            log.info("API response: HTTP %s",r.status)
            if r.status != 200:
                raise ValueError(f"API HTTP {r.status}")
            return await r.json()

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

def coords(p):
    c=p.get("coordinates") or p.get("location") or p
    if not isinstance(c,dict): return None
    try: return int(val(c,"x","X")),int(val(c,"y","Y"))
    except (ValueError,TypeError): return None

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
    d.text((465,290),f"X: {x} | Y: {y}",fill="white")
    d.text((20,20),"KSintel - schematic coordinate map",fill="white")
    b=io.BytesIO(); im.save(b,"PNG"); b.seek(0)
    return discord.File(b,filename="map.png")

class Input(discord.ui.Modal):
    def __init__(self,title,label,callback):
        super().__init__(title=title)
        self.field=discord.ui.TextInput(label=label,max_length=200)
        self.add_item(self.field)
        self.callback_fn=callback
    async def on_submit(self,i):
        await self.callback_fn(i,str(self.field.value).strip())

class Panel(discord.ui.View):
    def __init__(self,i,p=None,zoom=1):
        super().__init__(timeout=600)
        self.uid=i.user.id
        self.p=p
        self.zoom=zoom
        if allowed(i):
            self.button("Search by Kingdom",self.byalliance,discord.ButtonStyle.primary)
            self.button("Search by Player ID",self.byid,discord.ButtonStyle.primary)
            for item in self.children: item.disabled=i.guild_id not in verified
            if p and coords(p) and i.guild_id in verified:
                self.button("Get Player Location",self.location,discord.ButtonStyle.success)
        if admin(i):
            self.button("Settings",self.settings)
    def button(self,label,fn,style=discord.ButtonStyle.secondary):
        b=discord.ui.Button(label=label,style=style)
        b.callback=fn
        self.add_item(b)
    async def interaction_check(self,i):
        if i.user.id!=self.uid or (not allowed(i) and not admin(i)):
            await i.response.send_message("Not authorized in this channel.",ephemeral=True)
            return False
        last_activity[i.guild_id]=time.monotonic()
        return True
    async def health(self,i):
        if not admin(i): return await i.response.send_message("Admin only.",ephemeral=True)
        await i.response.edit_message(content="Running health checks...",embed=None,attachments=[],view=None)
        report,ok=await health_report(i.guild_id)
        v=Panel(i);v.clear_items();v.button("Refresh",self.health,discord.ButtonStyle.primary);v.button("Back",self.home)
        await i.edit_original_response(content=None,embed=discord.Embed(title="Bot Health | "+("Healthy" if ok else "Attention Needed"),description=report,color=discord.Color.green() if ok else discord.Color.orange()),view=v)
    async def home(self,i):
        await i.response.edit_message(content=None,embed=summary(i),attachments=[],view=Panel(i))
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
        v.button("Set Current Channel",self.channel,discord.ButtonStyle.success if config(i.guild_id)[0] else discord.ButtonStyle.danger)
        v.button("Add Admin",self.addadmin,discord.ButtonStyle.success)
        v.button("Remove Admin",self.removeadmin,discord.ButtonStyle.danger)
        v.button("Admin List",self.adminlist,discord.ButtonStyle.primary)
        v.button("Back",self.home)
        await i.response.edit_message(content="Bot Settings | Channel: "+str(config(i.guild_id)[0] or "Not configured"),view=v,embed=None,attachments=[])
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
        await i.response.edit_message(content="Searching player...",view=None,embed=None,attachments=[])
        try:
            raw=await request(i.guild_id,"/players/"+pid,{"include":"base,heroes,ranks,gov_gear"})
            p=player(raw);p.setdefault("id",pid)
            verified.add(i.guild_id)
            await i.edit_original_response(content="Selected: "+str(val(p,"name","nickname","nick_name") or pid)+(" | Coordinates available" if coords(p) else " | Coordinates unavailable"),view=Panel(i,p))
        except Exception as e: await i.edit_original_response(content=str(e),view=Panel(i))
    async def byid(self,i):
        await i.response.send_modal(Input("Player Search","Player ID",self.lookup))
    async def choose(self,i,title,rows,callback,page=0,initial=False):
        v=Panel(i);v.clear_items()
        chunk=rows[page*25:(page+1)*25]
        sel=discord.ui.Select(placeholder="Select an option",options=[discord.SelectOption(label=name[:100],value=str(n)) for n,(name,key) in enumerate(chunk)])
        async def picked(j): await callback(j,chunk[int(sel.values[0])][1])
        sel.callback=picked;v.add_item(sel)
        if page:
            async def prev(j): await self.choose(j,title,rows,callback,page-1)
            v.button("Previous",prev)
        if (page+1)*25<len(rows):
            async def nxt(j): await self.choose(j,title,rows,callback,page+1)
            v.button("Next",nxt,discord.ButtonStyle.primary)
        v.button("Main Menu",self.home)
        e=discord.Embed(title=title,description=f"{len(rows)} results | Page {page+1}/{(len(rows)+24)//25}",color=0xD4AF37)
        if initial: await i.edit_original_response(content=None,embed=e,view=v)
        else: await i.response.edit_message(content=None,embed=e,view=v)
    async def byalliance(self,i):
        async def search(j,kid):
            if not allowed(j) or j.guild_id not in verified or not kid.isdigit():
                return await j.response.edit_message(content="Enter a valid kingdom ID and check API connection.",embed=None,view=Panel(j))
            await j.response.edit_message(content="Loading kingdom alliances...",embed=None,view=None,attachments=[])
            try:
                d=unwrap(await request(j.guild_id,"/kingdoms/"+kid+"/ranks",{"board":"alliance_power","limit":100}))
                boards=d.get("boards")
                rows=d.get("rows") or (boards[0].get("rows") if isinstance(boards,list) and boards and isinstance(boards[0],dict) else None)
                if not isinstance(rows,list):
                    raise ValueError("API did not return an alliance list for this kingdom.")
                options={}
                for row in rows:
                    if isinstance(row,str): options[row]=row
                    elif isinstance(row,dict):
                        tag=val(row,"tag","alliance_tag","abbr","abbreviation")
                        if tag: options[str(tag)]=str(val(row,"name","alliance_name") or tag)
                if not options: raise ValueError("No alliance tags returned by API.")
                async def alliance(h,tag):
                    await h.response.edit_message(content="Loading alliance players...",embed=None,view=None)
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
                        await self.choose(h,f"Select Player | {tag}",[(name,pid) for pid,name in sorted(players.items(),key=lambda x:x[1].casefold())],self.lookup,initial=True)
                    except Exception as e:
                        log.exception("Roster search failed")
                        await h.edit_original_response(content=str(e),embed=None,view=Panel(h))
                await self.choose(j,f"Select Alliance | Kingdom {kid}",[(f"[{tag}] {name}",tag) for tag,name in sorted(options.items())],alliance,initial=True)
            except Exception as e:
                log.exception("Kingdom search failed")
                await j.edit_original_response(content=str(e),embed=None,view=Panel(j))
        await i.response.send_modal(Input("Search by Kingdom","Kingdom ID",search))
    async def location(self,i):
        if not allowed(i) or i.guild_id not in verified or not self.p or not coords(self.p):
            return await i.response.send_message("Select a valid player first.",ephemeral=True)
        p=self.p;x,y=coords(p)
        e=discord.Embed(title=str(val(p,"name","nickname") or "Player"),description=f"X: {x} | Y: {y}")
        for k in ("id","kingdom","kid","alliance","power","kills","level"):
            if p.get(k) is not None:e.add_field(name=k.title(),value=str(p[k])[:1024])
        e.set_image(url="attachment://map.png")
        await i.response.edit_message(content=None,embed=e,attachments=[render(p,self.zoom)],view=Panel(i,p,self.zoom))

def summary(i):
    connected=i.guild_id in verified
    status="🟢 Connected" if connected else "🔴 Not Connected"
    description="Welcome to KSintel!\nYour Kingshot Intelligence Center.\n\n**API Status:** "+status+"\n**System Status:** 🟢 Online\n\n"
    description+= "Select a search method below." if connected else "Please configure and test your API connection.\nSettings → API Settings → Test Connection"
    e=discord.Embed(title="👑 KSintel | Royal Intelligence",description=description,color=0xD4AF37)
    e.set_footer(text="Developed by KSA & Nikki ❤️")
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

IDLE_SECONDS=600
last_activity={}
activation_locks={}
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

startup_done=False
@bot.event
async def on_ready():
    global startup_done
    if startup_done:return
    startup_done=True
    synced=await bot.tree.sync()
    log.info("KSintel standby | Discord: %s | Slash commands: %s",bot.user,len(synced))

@bot.tree.command(name="ksintel",description="Open KSintel")
@discord.app_commands.guild_only()
async def menu(i:discord.Interaction):
    if not allowed(i) and not (admin(i) and config(i.guild_id)[0] is None):
        return await i.response.send_message("KSintel is restricted to its configured channel.",ephemeral=True)
    g=i.guild_id
    if time.monotonic()-last_activity.get(g,-IDLE_SECONDS)>IDLE_SECONDS:
        await i.response.send_message(embed=terminal(INTRO_FRAMES[0]),ephemeral=True)
        async with activation_locks.setdefault(g,asyncio.Lock()):
            if time.monotonic()-last_activity.get(g,-IDLE_SECONDS)>IDLE_SECONDS:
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
                    await request(g,"/kingdoms/217")
                    verified.add(g);failed.discard(g)
                    lines[-1]="> API connected [OK]"
                except Exception:
                    verified.discard(g);failed.add(g)
                    lines[-1]="> API unavailable [CHECK SETTINGS]"
                lines.append("> System online" if good and g in verified else "> System online - attention needed")
                await stage(100)
                await asyncio.sleep(1)
            last_activity[g]=time.monotonic()
        await i.edit_original_response(embed=summary(i),view=Panel(i))
    else:
        last_activity[g]=time.monotonic()
        await i.response.send_message(embed=summary(i),view=Panel(i),ephemeral=True)

bot.run(os.environ["DISCORD_TOKEN"])
