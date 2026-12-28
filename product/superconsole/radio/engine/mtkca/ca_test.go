package mtkca

import "testing"

func TestBoundedExpansion(t *testing.T) {
	for _, s := range []string{"1-2-3-4-5-6", "0-3", "9999999999999999999999-3", "257-3"} {
		if _, err := ExpandList([]string{s}, 2, 1); err == nil {
			t.Fatal(s)
		}
	}
	for _, v := range [][2]int{{6, 1}, {1, 2}, {1, -1}} {
		if _, err := ExpandList([]string{"1-3"}, v[0], v[1]); err == nil {
			t.Fatal(v)
		}
	}
	got, err := ExpandList([]string{"1-3-32"}, 2, 1)
	if err != nil || len(got) != 3 {
		t.Fatalf("%v %v", got, err)
	}
}

func TestExpandPreservesFullySpecified(t *testing.T) {
	for _, combo := range []string{"1AA-3A-7AA", "1A-3A-7A"} {
		got, err := ExpandList([]string{combo}, 1, 1)
		if err != nil || len(got) != 1 || got[0] != combo {
			t.Fatalf("%s: %v %v", combo, got, err)
		}
	}
	expanded, err := ExpandList([]string{"1-3-7"}, 2, 1)
	if err != nil || len(expanded) < 2 {
		t.Fatalf("%v %v", expanded, err)
	}
	mixed, err := ExpandList([]string{"1AA-3A-7AA", "1-3-7"}, 2, 1)
	if err != nil || len(mixed) != len(expanded) || mixed[0] != "1AA-3A-7AA" {
		t.Fatalf("%v %v", mixed, err)
	}
	for _, bad := range []string{"1AA-1A", "1AA-32AA", "257AA-3A"} {
		if _, err := ExpandList([]string{bad}, 2, 1); err == nil {
			t.Fatalf("accepted %s", bad)
		}
	}
}
