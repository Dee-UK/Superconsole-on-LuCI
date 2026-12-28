package mtkca

import (
	"crypto/sha256"
	"fmt"
	"testing"
)

// Synthetic inputs, compared with the pre-refactor implementation at 907b85cd.
// This detects simultaneous builder/validator changes that round trips miss.
func TestExistingPackageByteIdentity(t *testing.T) {
	for _, c := range []struct {
		name  string
		value []byte
		sha   string
	}{
		{"clear_one", []byte{0}, "1ef85ef2aa2ad1da58b7dce9885266c5650b57fa0d8c03de823ac077a39635fa"},
		{"clear_full", make([]byte, 2016), "43b7ed09412188c817fa7d305c4cc41231274e85cd894839c1b1a34dcc8d5226"},
		{"list", []byte("1A-3A;3A-20A\x00"), "f9f9b227b667ff782d87902b2c17a85f2789149ffaf52eeb3ccf26a4e50f4591"},
		{"flagged_list", []byte("1A-3A-010\x00"), "54137f32fabf5f9aea620c556c458587d16a49d62ce6f189b323524bddd2e31d"},
	} {
		t.Run(c.name, func(t *testing.T) {
			b, err := BuildValue(c.value, opotaHeader(), 11)
			if err != nil || fmt.Sprintf("%x", sha256.Sum256(b)) != c.sha {
				t.Fatalf("package bytes changed: %v", err)
			}
		})
	}
}
