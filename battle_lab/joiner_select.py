"""Per-report manual confirmation of the four active first Expedition skills.
The report owner selects participants, not arbitrary additional leader heroes.
Manual roster fallback is explicitly labeled user-provided evidence.
"""
import asyncio
import discord
from .hero_model import CATALOG
from .joiner_pages import collect

ROLES=("attacker","defender")
def ordered_roles(total,first):
    if total!=9 or first not in ROLES:raise ValueError("Nine pages and an explicit first side required")
    other=ROLES[1-ROLES.index(first)]
    return {6:first,7:first,8:other,9:other}

def candidates(vision):
    from .ai_vision import merge
    panels=[p["participant_page"] for p in vision if p.get("participant_page")]
    out={}
    for role in ROLES:
        lead=next((merge(vision,s).get("leader_name") for s in ("left","right") if merge(vision,s).get("role")==role),None)
        out[role]=[r for r in collect(panels,role,lead)["rows"] if r["hero"] in CATALOG]
    return out

def selection(rows,ids,levels=None):
    if len(ids)!=4 or len(set(ids))!=4:raise ValueError("Select exactly four distinct participant rows")
    if any(type(n) is not int or not 0<=n<len(rows) for n in ids):raise ValueError("Invalid participant selection")
    if levels is not None and (len(levels)!=4 or any(type(n) is not int or not 1<=n<=5 for n in levels)):
        raise ValueError("Enter four skill levels from 1 to 5")
    return [{"name":rows[n]["hero"],"level":levels[i] if levels is not None else rows[n].get("level"),
             "player":rows[n]["player"],"source":"user_confirmed_participant"} for i,n in enumerate(ids)]

def manual_entries(value):
    # Preserve duplicate hero names: each comma-separated entry is a different joiner slot.
    parts=[x.strip() for x in value.split(",")]
    if len(parts)!=4:raise ValueError("Enter four heroes per side, separated by commas")
    out=[]
    for part in parts:
        name,sep,level=part.rpartition("@")
        if not sep:raise ValueError("Use Hero@skill_level, e.g. Luna@5")
        hero=next((n for n in CATALOG if n.casefold()==name.strip().casefold()),None)
        if not hero or level.strip() not in ("1","2","3","4","5"):
            raise ValueError("Unknown hero or skill level; use exact hero name and level 1–5")
        out.append({"name":hero,"level":int(level),"source":"user_entered_joiner"})
    return out

class LevelModal(discord.ui.Modal):
    def __init__(self,parent):
        super().__init__(title="Confirm first skill levels",timeout=90)
        self.parent_view=parent
        self.inputs={}
        for role in ROLES:
            rows=selection(parent.rows[role],parent.selected[role])
            known=",".join(str(r["level"]) if r["level"] else "?" for r in rows)
            field=discord.ui.TextInput(required=True,max_length=15,default=known,placeholder="5,5,5,5")
            self.inputs[role]=field
            names=" / ".join(r["name"] for r in rows)
            self.add_item(discord.ui.Label(text=role.title()+" skill levels",description=names[:100],component=field))
    async def on_submit(self,i):
        try:
            chosen={}
            for role in ROLES:
                raw=[x.strip() for x in str(self.inputs[role].value).split(",")]
                if len(raw)!=4 or any(x not in ("1","2","3","4","5") for x in raw):
                    raise ValueError("Enter four actual skill levels (1–5) for each side")
                chosen[role]=selection(self.parent_view.rows[role],self.parent_view.selected[role],[int(x) for x in raw])
        except ValueError as e:
            return await i.response.send_message(str(e),ephemeral=True)
        await self.parent_view.finish(i,chosen)

class ManualModal(discord.ui.Modal):
    def __init__(self,parent):
        super().__init__(title="Enter active Joiners",timeout=90)
        self.parent_view=parent;self.inputs={}
        for role in ROLES:
            field=discord.ui.TextInput(required=True,max_length=200,placeholder="Luna@5, Triton@5, Gordon@5, Gordon@5")
            self.inputs[role]=field
            self.add_item(discord.ui.Label(text=role.title()+" — four heroes",description="First Expedition skill only. Hero@level, comma separated. Repeated heroes allowed.",component=field))
    async def on_submit(self,i):
        try:chosen={r:manual_entries(str(self.inputs[r].value)) for r in ROLES}
        except ValueError as e:return await i.response.send_message(str(e),ephemeral=True)
        await self.parent_view.finish(i,chosen)

class JoinerSelection(discord.ui.View):
    def __init__(self,owner,guild,rows,available,timeout=100):
        super().__init__(timeout=timeout)
        self.owner=owner;self.guild=guild;self.rows=rows;self.available=available
        self.selected={r:[] for r in ROLES};self.result=None;self.done=asyncio.Event()
        self.menus={}
        for idx,role in enumerate(ROLES):
            # Do not silently truncate >25 candidates. Use the manual fallback in that case.
            if not 4<=len(rows[role])<=25:continue
            options=[]
            for n,r in enumerate(rows[role]):
                hero=r["hero"];skill=CATALOG[hero]["skills"][0]["name"]
                options.append(discord.SelectOption(label=(hero+" — "+r["player"])[:100],value=str(n),
                    description=(skill+" | Skill Lv."+str(r.get("level") or "?"))[:100]))
            menu=discord.ui.Select(placeholder=role.title()+" — select 4 active Joiners",min_values=4,max_values=4,options=options,row=idx)
            async def select_callback(i,role=role,menu=menu):
                self.selected[role]=[int(x) for x in menu.values]
                for option in menu.options:option.default=int(option.value) in self.selected[role]
                self.refresh_buttons()
                await i.response.edit_message(content=self.message(),view=self)
            menu.callback=select_callback;self.add_item(menu);self.menus[role]=menu
        self.refresh_buttons()
    def refresh_buttons(self):
        ready=all(len(self.selected[r])==4 for r in ROLES)
        self.all_five.disabled=not ready;self.levels.disabled=not ready
        self.confirm_known.disabled=not ready or any(
            not self.rows[r][n].get("level") for r in ROLES for n in self.selected[r])
    def message(self):
        lines=["**Confirm active Joiners**","Select four participant heroes on each side. Only their first Expedition skills will be used."]
        for role in ROLES:
            lines.append(f"**{role.title()} — {len(self.selected[role])}/4 selected** ({len(self.rows[role])} recognized candidates)")
            for n in self.selected[role]:
                r=self.rows[role][n]
                lines.append(f"✓ {r['hero']} — {r['player']} | Lv.{r['level'] or '?'}")
            if role not in self.menus:lines.append("Use Enter manually if the candidate list is incomplete or exceeds 25.")
        lines.append("Confirm skill levels (not hero levels). Select all eight, or enter manually. Skip returns observations only.")
        return "\n".join(lines)[:1950]
    async def allowed(self,i):
        return i.user.id==self.owner and i.guild_id==self.guild and self.available() and not self.done.is_set()
    async def interaction_check(self,i):
        if not await self.allowed(i):
            await i.response.send_message("This report is no longer available or belongs to another user.",ephemeral=True)
            return False
        return True
    async def finish(self,i,result):
        if not await self.allowed(i):
            return await i.response.send_message("This report is no longer available.",ephemeral=True)
        await i.response.defer()
        self.result=result;self.done.set();self.stop()
    @discord.ui.button(label="All skills Lv.5",style=discord.ButtonStyle.success,row=2)
    async def all_five(self,i,b):
        await self.finish(i,{r:selection(self.rows[r],self.selected[r],[5]*4) for r in ROLES})
    @discord.ui.button(label="Set skill levels",style=discord.ButtonStyle.primary,row=2)
    async def levels(self,i,b):
        await i.response.send_modal(LevelModal(self))
    @discord.ui.button(label="Use read levels",style=discord.ButtonStyle.secondary,row=2)
    async def confirm_known(self,i,b):
        await self.finish(i,{r:selection(self.rows[r],self.selected[r]) for r in ROLES})
    @discord.ui.button(label="Enter manually",style=discord.ButtonStyle.secondary,row=3)
    async def manual(self,i,b):
        await i.response.send_modal(ManualModal(self))
    @discord.ui.button(label="Skip",style=discord.ButtonStyle.secondary,row=3)
    async def skip(self,i,b):
        await self.finish(i,None)
    async def on_timeout(self):
        self.done.set();self.stop()
