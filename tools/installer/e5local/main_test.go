package main

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestFactoryPair(t *testing.T) {
	inputs := os.Getenv("SC_TEST_INPUTS")
	if inputs == "" {
		t.Skip("private build fixtures unavailable")
	}
	var jobs []recipe
	if err := json.Unmarshal(plan, &jobs); err != nil || len(jobs) != 2 {
		t.Fatal("invalid recipe", err)
	}
	t.Chdir(t.TempDir())
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	must(os.MkdirAll("factory/usr/bin", 0700))
	root, err := os.OpenRoot("factory")
	must(err)
	defer root.Close()
	for _, j := range jobs {
		data, err := os.ReadFile(filepath.Join(inputs, "e5", j.Factory.SHA))
		must(err)
		must(os.WriteFile("factory/usr/bin/"+j.Name, data, 0600))
	}
	must(provision(root, true))
	for _, j := range jobs {
		if _, err := os.Stat(j.Name); !os.IsNotExist(err) {
			t.Fatal("check created output", j.Name)
		}
	}
	second := "factory/usr/bin/" + jobs[1].Name
	original, err := os.ReadFile(second)
	must(err)
	bad := bytes.Clone(original)
	bad[0] ^= 1
	must(os.WriteFile(second, bad, 0600))
	if provision(root, false) == nil {
		t.Fatal("accepted modified input")
	}
	if _, err := os.Stat(jobs[0].Name); !os.IsNotExist(err) {
		t.Fatal("partial output")
	}
	must(os.WriteFile(second, original, 0600))
	must(provision(root, false))
	if provision(root, false) == nil {
		t.Fatal("overwrote output")
	}
	for _, j := range jobs {
		b, err := os.ReadFile(j.Name)
		must(err)
		if sum(b) != j.Output.SHA {
			t.Fatal(j.Name)
		}
		if fixture := os.Getenv("SC_WIRED_SIM"); fixture != "" {
			must(os.WriteFile(filepath.Join(fixture, j.Name), b, 0600))
		}
	}
}
