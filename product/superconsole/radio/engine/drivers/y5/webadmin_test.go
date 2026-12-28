package y5

import (
	"bytes"
	"crypto/md5"
	"fmt"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestWebAdminPasswordValidation(t *testing.T) {
	for _, p := range []string{"", "short", strings.Repeat("x", 33), "password\n", "passwordé", "pass\x00word"} {
		if _, err := webAdminSQL(p); err == nil {
			t.Errorf("accepted invalid password")
		}
	}
	p := `quotes'"$;\ fine`
	sql, err := webAdminSQL(p)
	if err != nil {
		t.Fatal(err)
	}
	if bytes.Contains(sql, []byte(p)) {
		t.Fatal("plaintext in SQL")
	}
	if !bytes.Contains(sql, []byte(fmt.Sprintf("%x", md5.Sum([]byte(p))))) {
		t.Fatal("firmware hash absent")
	}
}

func TestWebAdminTransaction(t *testing.T) {
	sqlite, err := exec.LookPath("sqlite3")
	if err != nil {
		t.Skip("sqlite3 unavailable")
	}
	for _, scenario := range []string{"expected", "wrong-role", "missing", "duplicate"} {
		t.Run(scenario, func(t *testing.T) {
			db := filepath.Join(t.TempDir(), "users.sqlite")
			schema := `CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT, password TEXT, roletype TEXT, firstlogin BOOL, hadchangepasswd BOOL, notallowchange BOOL);
INSERT INTO users VALUES(1,'admin','keep-admin','admin',0,1,0),(6,'user','keep-user','user',0,1,0);`
			if scenario != "missing" {
				role := "root"
				if scenario == "wrong-role" {
					role = "admin"
				}
				schema += "INSERT INTO users VALUES(2,'webadmin','old','" + role + "',1,0,0);"
			}
			if scenario == "duplicate" {
				schema += "INSERT INTO users VALUES(8,'webadmin','other','root',1,0,0);"
			}
			if out, err := exec.Command(sqlite, db, schema).CombinedOutput(); err != nil {
				t.Fatalf("fixture: %v %s", err, out)
			}
			before, _ := exec.Command(sqlite, db, "SELECT * FROM users ORDER BY id;").Output()
			sql, _ := webAdminSQL("Test!Password9")
			cmd := exec.Command(sqlite, db)
			cmd.Stdin = bytes.NewReader(sql)
			out, err := cmd.CombinedOutput()
			if scenario != "expected" {
				if err == nil {
					t.Fatal("unexpected account accepted")
				}
				after, _ := exec.Command(sqlite, db, "SELECT * FROM users ORDER BY id;").Output()
				if !bytes.Equal(before, after) {
					t.Fatal("failed transaction changed accounts")
				}
				return
			}
			if err != nil || strings.TrimSpace(string(out)) != "webadmin-updated" {
				t.Fatalf("update: %v %s", err, out)
			}
			rows, _ := exec.Command(sqlite, db, "SELECT * FROM users WHERE id != 2 ORDER BY id;").Output()
			if string(rows) != "1|admin|keep-admin|admin|0|1|0\n6|user|keep-user|user|0|1|0\n" {
				t.Fatalf("other accounts modified: %s", rows)
			}
			row, _ := exec.Command(sqlite, db, "SELECT password,firstlogin,hadchangepasswd,roletype FROM users WHERE id=2;").Output()
			want := fmt.Sprintf("%x|0|1|root\n", md5.Sum([]byte("Test!Password9")))
			if string(row) != want {
				t.Fatal("wrong webadmin state")
			}
		})
	}
}
