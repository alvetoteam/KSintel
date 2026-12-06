package main

import (
    "fmt"
    "strings"
)

type cost [7]int64

type building struct {
    Name string
    Tiers [3]cost
}

var troop = [3]cost{
    {486,54,2300,2300,465,115,21600},
    {567,79,2500,2500,500,125,14040},
    {706,187,2950,2950,550,145,21600},
}

// Copied from the Python planner at commit 700610df.
// Community estimates, not verified against the live game.
var buildings = []building{
    {"Town Center", [3]cost{{1080,120,6500,6500,1300,330,144000},{1260,180,7000,7000,1450,360,93600},{1575,420,8000,8000,1650,420,144000}}},
    {"Embassy", [3]cost{{270,30,1300,1300,265,65,95040},{315,43,1450,1450,290,70,61775},{391,103,1650,1650,335,80,95040}}},
    {"Command Center", [3]cost{{216,24,1950,1950,395,95,17280},{252,36,2150,2150,435,105,11230},{315,84,2500,2500,500,125,17280}}},
    {"Infirmary", [3]cost{{216,24,1650,1650,330,80,20160},{252,36,1800,1800,360,90,13100},{315,84,2100,2100,420,105,20160}}},
    {"Barracks", troop},
    {"Stable", troop},
    {"Range", troop},
    {"War Academy", [3]cost{{486,54,3300,3300,650,165,28800},{567,79,3600,3600,700,180,18720},{706,187,4200,4200,800,360,28800}}},
}

func tierTotal(tier int) (cost, error) {
    var total cost
    if tier < 8 || tier > 10 { return total, fmt.Errorf("invalid tier: %d", tier) }
    for _, b := range buildings {
        for i, v := range b.Tiers[tier-8] { total[i] += v }
    }
    return total,nil
}

func duration(minutes int64) string {
    return fmt.Sprintf("%dd %dh %dm",minutes/1440,minutes%1440/60,minutes%60)
}

func number(n int64) string {
    s := fmt.Sprintf("%d",n)
    for i := len(s)-3; i>0; i-=3 { s = s[:i]+","+s[i:] }
    return s
}

func plannerText(tier int) (string,error) {
    total,err := tierTotal(tier)
    if err != nil { return "",err }
    var b strings.Builder
    fmt.Fprintf(&b,"**TG%d → TG%d**\n\n**Total Truegold:** %s · **Tempered:** %s\n**Total Original Upgrade Time:** %s\n\n",tier-1,tier,number(total[0]),number(total[1]),duration(total[6]))
    for _, item := range buildings {
        c := item.Tiers[tier-8]
        fmt.Fprintf(&b,"**%s**\nTG: %s · TTG: %s\nBread / Wood: %s / %s\nStone / Iron: %s / %s\n⏱ Original Upgrade Time: %s\n\n",item.Name,number(c[0]),number(c[1]),number(c[2]*100000),number(c[3]*100000),number(c[4]*100000),number(c[5]*100000),duration(c[6]))
    }
    b.WriteString("Original duration before bonuses or speedups. Totals sum the eight buildings, not parallel queues. Prerequisites and refining excluded. Full completed tiers only. TG9–TG10 are community estimates; TG8 data also requires in-game verification.")
    return b.String(),nil
}
