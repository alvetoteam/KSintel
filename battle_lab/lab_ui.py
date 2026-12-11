"""Private, admin-only AI Laboratory menus."""
import asyncio
import logging
import discord
from . import knowledge_store as store
from . import visual_refs
from . import lab_client as client
from .ai_vision import ready,VisionError
from .discord_ui import slots,deliver_report

log=logging.getLogger(__name__)

class LabModal(discord.ui.Modal):
    def __init__(self,view,kind):
        super().__init__(title=kind,timeout=300)
        self.view=view; self.kind=kind
        self.text=discord.ui.TextInput(max_length=100 if kind!="Ask Knowledge" else 700,required=kind!="Match Portrait")
        if kind!="Match Portrait":
            self.add_item(discord.ui.Label(text="Question" if kind=="Ask Knowledge" else "Hero name" if kind=="Add Portrait" else "Reference type: hero / gear / charm" if kind=="Match Reference" else "Report ID" if kind=="Verify Battle" else "Topic / correction ID",component=self.text))
        if kind=="Verify Battle":
            self.actual=discord.ui.TextInput(max_length=10,placeholder="attacker / defender / draw")
            self.add_item(discord.ui.Label(text="Actual winner",component=self.actual))
        if kind=="Save Correction":
            self.fact=discord.ui.TextInput(style=discord.TextStyle.paragraph,max_length=700)
            self.source=discord.ui.TextInput(max_length=200)
            self.add_item(discord.ui.Label(text="Confirmed fact",component=self.fact))
            self.add_item(discord.ui.Label(text="Evidence / source",component=self.source))
        if kind in ("Add Portrait","Match Portrait","Match Reference"):
            self.file=discord.ui.FileUpload(required=True,min_values=1,max_values=1)
            self.add_item(discord.ui.Label(text="One tightly cropped game icon",description="PNG/JPEG/WebP, max 2 MiB. No full battle screenshot.",component=self.file))
    async def on_submit(self,i):
        v=self.view
        if not v.authorized(i):
            return await i.response.send_message("Admin only.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        try:
            if self.kind=="Save Correction":
                await asyncio.to_thread(store.add_note,i.guild_id,self.text.value,self.fact.value,self.source.value)
                result="Correction saved locally with evidence. It will be retrieved for related questions."
            elif self.kind=="Verify Battle":
                predicted=await asyncio.to_thread(store.evaluate,i.guild_id,self.text.value,self.actual.value)
                result="Actual result saved. Local baseline: "+predicted+". "+("No baseline available to score." if predicted not in ("attacker","defender","draw") else "Evaluation recorded.")
            elif self.kind in ("Add Portrait","Match Portrait","Match Reference"):
                a=self.file.values[0]
                if a.size>2*1024*1024: raise ValueError("Portrait max 2 MiB.")
                data=await asyncio.wait_for(a.read(),15)
                if self.kind=="Match Reference":
                    match=await asyncio.to_thread(visual_refs.match,data,self.text.value.strip().lower())
                    result="No indexed references." if not match else f"Candidate: {match[0]} | distance {match[1]} | margin {match[2]} | "+("strong candidate; confirm in-game" if match[3] else "ambiguous; do not use in calculations")
                elif self.kind=="Add Portrait":
                    name=await asyncio.to_thread(store.add_portrait,i.guild_id,self.text.value,data)
                    result="Saved local reference: "+name
                else:
                    match=await asyncio.to_thread(store.match_portrait,i.guild_id,data)
                    result="No references yet." if not match else f"Candidate: {match[0]} | image distance {match[1]:.3f} | "+("strong crop match; verify manually" if match[2] else "uncertain; do not auto-assign")
            else:
                if not ready() or slots.locked(): raise ValueError("AI unavailable or Battle Lab busy.")
                async with slots:
                    if not v.authorized(i): raise ValueError("Service paused.")
                    answer,a,b,finish=await client.ask(i.guild_id,self.text.value)
                result=f"Model tokens: {a+b} (hosting debit may differ). Finish: {finish}\n\n"+answer
            await deliver_report(i,result)
        except (ValueError,VisionError) as e:
            await i.edit_original_response(content=str(e)[:300])
        except Exception as e:
            log.warning("AI Lab action failed: %s",type(e).__name__)
            await i.edit_original_response(content="AI Lab action failed. Check console.")

class LabView(discord.ui.View):
    def __init__(self,i,authorize,home):
        super().__init__(timeout=600)
        self.uid=i.user.id; self.gid=i.guild_id
        self.check=authorize; self.home_callback=home
        for label,fn in (("Ask Knowledge",self.ask),("Save Correction",self.correct),("Hero Library",self.heroes),("Battle Memory",self.memory),("Training Cases",self.training),("Verify Battle",self.verify),("AI Testing",self.test),("Tool Test",self.tool),("Token Usage",self.usage),("Validation",self.validation),("Replay Audit",self.replay_audit),("Buff Impact",self.buff_impact),("Back",self.back)):
            b=discord.ui.Button(label=label,style=discord.ButtonStyle.primary if label in ("Ask Knowledge","AI Testing") else discord.ButtonStyle.secondary)
            b.callback=fn; self.add_item(b)
    def authorized(self,i):
        return i.user.id==self.uid and i.guild_id==self.gid and self.check(i)
    async def interaction_check(self,i):
        if self.authorized(i): return True
        await i.response.send_message("Admin only or service paused.",ephemeral=True)
        return False
    def embed(self):
        from .loadout_reference import coverage
        ref=coverage()
        from .combat_sources import coverage as combat_coverage
        sources=combat_coverage()
        n,p,b,c,a,o=store.stats(self.gid)
        return discord.Embed(title="KSintel | AI Laboratory",description=f"AI: {'Configured' if ready() else 'Unavailable'}\nKnowledge corrections: {n} | Portraits: {p} | Saved battles: {b}\nNumeric references: {ref['heroes']} heroes / {ref['expedition_skills']} Expedition skills / {ref['widget_levels']} widget levels / {ref['gear_level_rows']} gear rows\nCombat reference: {sum(sources['research'].values())} research / {sources['masters']} Masters / {sources['pets']} Pets\nToday (local): {c} requests / {a+o:,} model tokens\nPaid requests only via Ask Knowledge, AI Testing, Tool Test or Battle Analyzer AI ON. Admin AI report summaries are saved locally; no raw battle screenshots stored. Portrait matching is experimental and requires cropped images.",color=0xD4AF37)
    async def ask(self,i): await i.response.send_modal(LabModal(self,"Ask Knowledge"))
    async def correct(self,i): await i.response.send_modal(LabModal(self,"Save Correction"))
    async def heroes(self,i):
        sub=discord.ui.View(timeout=300)
        for label in ("Add Portrait","Match Portrait","Match Reference"):
            async def run(j,label=label):
                if not self.authorized(j): return await j.response.send_message("Admin only.",ephemeral=True)
                await j.response.send_modal(LabModal(self,label))
            b=discord.ui.Button(label=label,style=discord.ButtonStyle.primary); b.callback=run; sub.add_item(b)
        async def back(j):
            if not self.authorized(j): return await j.response.send_message("Admin only.",ephemeral=True)
            await j.response.edit_message(embed=self.embed(),view=self)
        b=discord.ui.Button(label="Back");b.callback=back;sub.add_item(b)
        cov=visual_refs.coverage()
        await i.response.edit_message(embed=discord.Embed(title="Visual Reference Library",description=f"Indexed candidates: {cov['hero']} heroes | {cov['gear']} gear variants | {cov['charm']} charm levels/types. Match Reference uses a cropped icon and local fingerprints; no AI charge. Source labels are provisional. Full screenshot icon detection and automatic assignment are not implemented.",color=0xD4AF37),view=sub)
    async def verify(self,i): await i.response.send_modal(LabModal(self,"Verify Battle"))
    async def memory(self,i):
        rows=store.recent_battles(i.guild_id)
        n,scored,correct=store.evaluation_stats(i.guild_id)
        text=f"Verified labels: {n} | scorable baselines: {scored} | correct: {correct}\n\n"+("\n\n".join("Report "+d[:10]+"\n"+s[:270] for d,s,_ in rows) or "No saved AI reports yet.")
        await i.response.send_message(text[:1900],ephemeral=True,allowed_mentions=discord.AllowedMentions.none())
    async def training(self,i):
        if not self.authorized(i):return await i.response.send_message("Admin only.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        from .training_cases import recent_cases
        rows=await asyncio.to_thread(recent_cases,i.guild_id,i.user.id)
        lines=["**Training cases | latest five**","Structured observations; actual outcomes separate. Joiners user-confirmed. No model weights updated."]
        for row in rows:
            audit=row["audit"]
            lines.append("**Case "+row["id"][:12]+"** | "+("Ready" if audit["ready"] else "Not complete"))
            lines.append("Checks: "+str(sum(x["ok"] for x in audit["checks"]))+"/"+str(len(audit["checks"])))
            lines.append("Joiners: "+"; ".join(role+": "+", ".join(x["name"]+"@"+str(x["level"]) for x in rs) for role,rs in row["inputs"]["confirmed_joiners"].items()))
            lines.append("Observed outcome: "+str(row["actual"]["outcomes"]))
            lines.append("Missing: "+"; ".join(audit["missing"]))
        if not rows:lines.append("No five-page training cases saved by you yet.")
        await deliver_report(i,"\n".join(lines))
    async def buff_impact(self,i):
        if slots.locked(): return await i.response.send_message("Battle Lab is busy.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        from .buff_impact import format_report
        async with slots:
            if not self.authorized(i): return await i.edit_original_response(content="Service paused.")
            report=await asyncio.to_thread(format_report)
        await deliver_report(i,report)
    async def replay_audit(self,i):
        if slots.locked(): return await i.response.send_message("Battle Lab is busy.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        from .replay_audit import format_audit
        async with slots:
            if not self.authorized(i): return await i.edit_original_response(content="Service paused.")
            report=await asyncio.to_thread(format_audit)
        await deliver_report(i,report)
    async def validation(self,i):
        if slots.locked(): return await i.response.send_message("Battle Lab is busy.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        from .validation import format_benchmark
        async with slots:
            report=await asyncio.to_thread(format_benchmark)
        await i.edit_original_response(content=report[:1900])
    async def usage(self,i):
        n,p,b,c,a,o=store.stats(i.guild_id)
        await i.response.send_message(f"Today UTC: {c} requests | input {a:,} | output {o:,} | total {a+o:,}. This is local model usage, not the host balance or historic charges.",ephemeral=True)
    async def test(self,i):
        await self.run_test(i,False)
    async def tool(self,i):
        await self.run_test(i,True)
    async def run_test(self,i,tool):
        if not ready() or slots.locked(): return await i.response.send_message("AI unavailable or Battle Lab busy.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        try:
            async with slots:
                if not self.authorized(i): raise ValueError("Service paused.")
                if tool:
                    ok,value,a,b=await client.tool_test(i.guild_id)
                    result=f"Tool call: {'PASS' if ok else 'FAIL'} | local remainder: {value}"
                else:
                    correct,a,b=await client.logic_test(i.guild_id)
                    result=f"Logic / JSON test: {len(correct)}/4 | "+", ".join(correct)
            await i.edit_original_response(content=result+f"\nModel tokens: {a+b}")
        except Exception as e:
            log.warning("AI Lab test failed: %s",type(e).__name__)
            await i.edit_original_response(content="Test unavailable: "+(str(e)[:100] if isinstance(e,(VisionError,ValueError)) else type(e).__name__))
    async def back(self,i): await self.home_callback(i)
