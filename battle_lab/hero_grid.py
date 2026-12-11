"""Choose the actual active first skills, without participant screenshots."""
import asyncio
import discord
from .hero_model import CATALOG
ROLES=("attacker","defender")
NAMES=tuple(CATALOG)
SIZE=15

def confirmed(chosen,levels):
    if set(chosen)!=set(ROLES) or set(levels)!=set(ROLES):raise ValueError("Both sides required")
    out={}
    for role in ROLES:
        names,lv=chosen[role],levels[role]
        if len(names)!=4 or len(lv)!=4 or any(n not in CATALOG for n in names) or any(type(x) is not int or not 1<=x<=5 for x in lv):
            raise ValueError("Four known heroes and actual skill levels 1–5 per side required")
        out[role]=[{"name":n,"level":v,"source":"user_confirmed"} for n,v in zip(names,lv)]
    return out

class Levels(discord.ui.Modal):
    def __init__(self,parent):
        super().__init__(title="Confirm Expedition skill levels",timeout=90)
        self.parent_view=parent
        self.chosen={r:list(parent.chosen[r]) for r in ROLES}
        self.fields={}
        for role in ROLES:
            field=discord.ui.TextInput(required=True,max_length=15,placeholder="5,5,5,5")
            self.fields[role]=field
            self.add_item(discord.ui.Label(text=role.title()+" skill levels",description=" / ".join(self.chosen[role])[:100],component=field))
    async def on_submit(self,i):
        try:
            if self.chosen!=self.parent_view.chosen:raise ValueError("Selection changed; reopen this form")
            levels={}
            for role,field in self.fields.items():
                parts=[v.strip() for v in str(field.value).split(",")]
                if len(parts)!=4 or any(v not in ("1","2","3","4","5") for v in parts):raise ValueError("Enter four actual skill levels per side")
                levels[role]=list(map(int,parts))
            result=confirmed(self.chosen,levels)
        except ValueError as e:return await i.response.send_message(str(e),ephemeral=True)
        await self.parent_view.finish(i,result)

class HeroGrid(discord.ui.View):
    def __init__(self,owner,guild,available,timeout=120):
        super().__init__(timeout=timeout)
        self.owner=owner;self.guild=guild;self.available=available
        self.chosen={r:[] for r in ROLES}
        self.side="attacker";self.page=0
        self.done=asyncio.Event();self.result=None
        self.rebuild()
    @property
    def last_page(self):return (len(NAMES)-1)//SIZE
    @property
    def ready(self):return all(len(self.chosen[r])==4 for r in ROLES)
    def message(self):
        lines=["**Select active Joiners | Five-page training report**","Tap hero = add first Expedition skill. Tap again for a duplicate. Undo removes the last choice."]
        for role in ROLES:
            names=self.chosen[role]
            lines.append(f"**{role.title()} {len(names)}/4:** "+(" / ".join(names) if names else "Not selected"))
        lines.append(f"Picking: **{self.side.title()}** | Hero page {self.page+1}/{self.last_page+1}")
        lines.append("Confirm skill levels. All eight selections apply only to this report.")
        return "\n".join(lines)
    def button(self,label,row,callback,style=discord.ButtonStyle.secondary,disabled=False):
        b=discord.ui.Button(label=label,row=row,style=style,disabled=disabled)
        b.callback=callback;self.add_item(b)
    def rebuild(self):
        self.clear_items()
        for idx,name in enumerate(NAMES[self.page*SIZE:(self.page+1)*SIZE]):
            count=self.chosen[self.side].count(name)
            async def pick(i,name=name):
                if len(self.chosen[self.side])>=4:return await i.response.send_message("Four selected. Undo or switch side.",ephemeral=True)
                self.chosen[self.side].append(name)
                await self.update(i)
            self.button(("✓ "+name+(f" ×{count}" if count>1 else "")) if count else name,idx//5,pick,discord.ButtonStyle.success if count else discord.ButtonStyle.secondary,len(self.chosen[self.side])>=4)
        async def prev(i):self.page=max(0,self.page-1);await self.update(i)
        async def next_page(i):self.page=min(self.last_page,self.page+1);await self.update(i)
        async def switch(i):self.side=ROLES[1-ROLES.index(self.side)];self.page=0;await self.update(i)
        async def undo(i):
            if self.chosen[self.side]:self.chosen[self.side].pop()
            await self.update(i)
        async def clear(i):self.chosen[self.side]=[];await self.update(i)
        async def maxed(i):
            if not self.ready:return await i.response.send_message("Select four per side.",ephemeral=True)
            await self.finish(i,confirmed(self.chosen,{r:[5]*4 for r in ROLES}))
        async def levels(i):
            if not self.ready:return await i.response.send_message("Select four per side.",ephemeral=True)
            await i.response.send_modal(Levels(self))
        async def cancel(i):await self.finish(i,None)
        self.button("‹",3,prev,disabled=self.page==0)
        self.button("›",3,next_page,disabled=self.page==self.last_page)
        self.button("Defender" if self.side=="attacker" else "Attacker",3,switch,discord.ButtonStyle.primary)
        self.button("Undo",3,undo,disabled=not self.chosen[self.side])
        self.button("Clear",3,clear,disabled=not self.chosen[self.side])
        self.button("All skills Lv.5",4,maxed,discord.ButtonStyle.success,not self.ready)
        self.button("Set skill levels",4,levels,discord.ButtonStyle.primary,not self.ready)
        self.button("Cancel",4,cancel)
    async def update(self,i):
        self.rebuild()
        await i.response.edit_message(content=self.message(),view=self)
    async def interaction_check(self,i):
        if i.user.id!=self.owner or i.guild_id!=self.guild or self.done.is_set() or not self.available():
            await i.response.send_message("This report is unavailable to you.",ephemeral=True);return False
        return True
    async def finish(self,i,result):
        if not await self.interaction_check(i):return
        self.result=result;self.done.set();self.stop()
        await i.response.defer()
    async def on_timeout(self):
        self.done.set();self.stop()
