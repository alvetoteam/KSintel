package main

import (
    "fmt"
    "log"
    "os"
    "os/signal"
    "runtime"
    "strconv"
    "strings"
    "syscall"
    "time"

    "github.com/bwmarrin/discordgo"
)

const gold = 0xD4AF37
var started = time.Now()

func button(id,label string,style discordgo.ButtonStyle) discordgo.Button {
    return discordgo.Button{CustomID:"ksg:"+id, Label:label, Style:style}
}

func menu() []discordgo.MessageComponent {
    return []discordgo.MessageComponent{discordgo.ActionsRow{Components:[]discordgo.MessageComponent{
        button("planner","Truegold Planner",discordgo.SuccessButton),
        button("health","System Health",discordgo.SecondaryButton),
    }}}
}

func tiers(selected int) []discordgo.MessageComponent {
    row:=discordgo.ActionsRow{}
    for _, tier:=range []int{8,9,10} {
        style:=discordgo.PrimaryButton
        if tier==selected { style=discordgo.SuccessButton }
        row.Components=append(row.Components,button(fmt.Sprintf("tg%d",tier),fmt.Sprintf("TG%d",tier),style))
    }
    row.Components=append(row.Components,button("home","Main Menu",discordgo.SecondaryButton))
    return []discordgo.MessageComponent{row}
}

func respond(s *discordgo.Session,i *discordgo.InteractionCreate,title,desc string,components []discordgo.MessageComponent) {
    kind:=discordgo.InteractionResponseChannelMessageWithSource
    flags:=discordgo.MessageFlagsEphemeral
    if i.Type==discordgo.InteractionMessageComponent { kind=discordgo.InteractionResponseUpdateMessage; flags=0 }
    err:=s.InteractionRespond(i.Interaction,&discordgo.InteractionResponse{
        Type:kind,
        Data:&discordgo.InteractionResponseData{
            Embeds:[]*discordgo.MessageEmbed{{Title:title,Description:desc,Color:gold,Footer:&discordgo.MessageEmbedFooter{Text:"KSintel Go | Experimental • KSA & Nikki"}}},
            Components:components,Flags:flags,
            AllowedMentions:&discordgo.MessageAllowedMentions{},
        },
    })
    if err!=nil {log.Printf("Interaction response failed: %v",err)}
}

func onInteraction(s *discordgo.Session,i *discordgo.InteractionCreate) {
    if i.GuildID!=os.Getenv("KSINTEL_TEST_GUILD_ID") {return}
    switch i.Type {
    case discordgo.InteractionApplicationCommand:
        if i.ApplicationCommandData().Name!="ksintel-go" {return}
        respond(s,i,"👑 KSintel Go","Experimental native Go build. Select a feature below.",menu())
    case discordgo.InteractionMessageComponent:
        id:=i.MessageComponentData().CustomID
        switch id {
        case "ksg:home":
            respond(s,i,"👑 KSintel Go","Select a feature below.",menu())
        case "ksg:planner":
            respond(s,i,"👑 Truegold Planner","Select TG8, TG9 or TG10 to see all eight buildings, materials and original upgrade times.",tiers(0))
        case "ksg:health":
            var mem runtime.MemStats
            runtime.ReadMemStats(&mem)
            desc:=fmt.Sprintf("**Runtime:** %s\n**Uptime:** %s\n**Go heap allocated:** %.2f MiB\n**Go runtime memory obtained:** %.2f MiB\n**Goroutines:** %d\n\nThese are Go memory metrics, not host process RSS.",runtime.Version(),time.Since(started).Round(time.Second),float64(mem.Alloc)/1048576,float64(mem.Sys)/1048576,runtime.NumGoroutine())
            respond(s,i,"System Health",desc,menu())
        default:
            if !strings.HasPrefix(id,"ksg:tg") {return}
            tier,err:=strconv.Atoi(strings.TrimPrefix(id,"ksg:tg"))
            if err!=nil {return}
            desc,err:=plannerText(tier)
            if err!=nil {return}
            respond(s,i,"🏰 Truegold Requirements",desc,tiers(tier))
        }
    }
}

func main() {
    token:=strings.TrimSpace(os.Getenv("KSINTEL_GO_TEST_TOKEN"))
    guild:=strings.TrimSpace(os.Getenv("KSINTEL_TEST_GUILD_ID"))
    if token=="" || guild=="" { log.Fatal("Set KSINTEL_GO_TEST_TOKEN (separate test bot) and KSINTEL_TEST_GUILD_ID") }
    dg,err:=discordgo.New("Bot "+token)
    if err!=nil {log.Fatal(err)}
    dg.Identify.Intents=discordgo.IntentsGuilds
    dg.AddHandler(onInteraction)
    if err:=dg.Open();err!=nil {log.Fatal(err)}
    defer dg.Close()
    user,err:=dg.User("@me")
    if err!=nil {log.Fatal(err)}
    _,err=dg.ApplicationCommandCreate(user.ID,guild,&discordgo.ApplicationCommand{Name:"ksintel-go",Description:"Open the experimental KSintel Go menu"})
    if err!=nil {log.Fatal(err)}
    log.Printf("KSintel Go online as %s | %s | test guild %s",user.Username,runtime.Version(),guild)
    stop:=make(chan os.Signal,1)
    signal.Notify(stop,os.Interrupt,syscall.SIGTERM)
    defer signal.Stop(stop)
    <-stop
}
