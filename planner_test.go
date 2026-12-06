package main

import (
    "strings"
    "testing"
    "unicode/utf8"
)

func TestTotals(t *testing.T) {
    expected := map[int][2]int64{8:{3726,414},9:{4347,611},10:{5420,1439}}
    for tier,want := range expected {
        got,err:=tierTotal(tier)
        if err!=nil || got[0]!=want[0] || got[1]!=want[1] {t.Fatalf("tier %d: got %v, error %v",tier,got,err)}
        desc,err:=plannerText(tier)
        if err!=nil || utf8.RuneCountInString(desc)>4096 {t.Fatalf("invalid embed tier %d",tier)}
        if strings.Count(desc,"⏱ Original Upgrade Time:")!=8 {t.Fatalf("missing building times tier %d",tier)}
    }
    if _,err:=tierTotal(11);err==nil {t.Fatal("expected invalid tier error")}
}
