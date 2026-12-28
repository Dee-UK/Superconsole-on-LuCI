package core

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestBrowserMetadataWithoutStat(t *testing.T) {
	root, err := filepath.EvalSymlinks(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	nested := filepath.Join(root, "nested mount")
	if err := os.Mkdir(nested, 0700); err != nil {
		t.Fatal(err)
	}
	file := filepath.Join(root, "name with\nnewline")
	if err := os.WriteFile(file, []byte("abcde"), 0600); err != nil {
		t.Fatal(err)
	}
	mounts := filepath.Join(root, "mountinfo")
	encoded := strings.ReplaceAll(nested, " ", `\040`)
	if err := os.WriteFile(mounts, []byte("10 0 1:1 / / rw - ext4 root rw\n11 10 1:2 / "+encoded+" rw - ext4 nested rw\n"), 0600); err != nil {
		t.Fatal(err)
	}
	script := "command() { return 1; }\n" + strings.ReplaceAll(browserMetadata, "/proc/self/mountinfo", shellArgument(mounts)) + "\nfile_size " + shellArgument(file) + "\nfilesystem_id " + shellArgument(file) + "\nfilesystem_id " + shellArgument(nested) + "\n"
	out, err := exec.Command("sh", "-c", script).CombinedOutput()
	if err != nil || string(out) != "5\n10\n11\n" {
		t.Fatalf("metadata fallback: %v %q", err, out)
	}
}
