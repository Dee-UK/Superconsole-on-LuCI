//go:build operatortool

package mc7510

import (
	"bytes"
	"fmt"
	"os"
	"strings"
	"testing"
)

func TestWhitelistStockOperatorMetadata(t *testing.T) {
	stock := fixture(t, "p35-stock-sbpid15.mcfopota")
	header, err := packageTemplate(stock)
	if err != nil {
		t.Fatal(err)
	}
	if header[10] != 20 {
		t.Fatal("fixture no longer exercises optional ODB metadata")
	}
	absent, err := packageWithoutWhitelist(stock)
	if err != nil || !absent {
		t.Fatalf("stock directory: absent=%v err=%v", absent, err)
	}
	// Extracting a template must never authorize overwriting stock settings.
	if _, err := validatePackage(stock); err == nil {
		t.Fatal("accepted stock settings as a deployable whitelist")
	}
	for _, sbpid := range []int{0, 11, 15, 123, 65535} {
		for _, clear := range []bool{false, true} {
			t.Run(fmt.Sprintf("%d/clear=%v", sbpid, clear), func(t *testing.T) {
				var blob []byte
				if clear {
					blob, err = buildClearPackage(header, sbpid)
				} else {
					blob, err = buildPackage("1AA-3A", header, sbpid)
				}
				if err != nil {
					t.Fatal(err)
				}
				info, err := validatePackage(blob)
				if err != nil || info.SBPID == nil || *info.SBPID != sbpid {
					t.Fatalf("%+v %v", info, err)
				}
				if !samePackageVersion(blob, header) || info.Firmware != "2021.0901.1914132.2135.00.0" {
					t.Fatal("metadata/version changed or conflated")
				}
				if clear && (info.ClearBytes != wlFieldArrayBytes || info.ComboCount != 0) {
					t.Fatal("not a complete clear package")
				}
			})
		}
	}
}

func TestWhitelistMetadataLengthIsGenericAndChecked(t *testing.T) {
	base := fixture(t, "p38-whitelist.mcfopota")
	h, end, err := outerHeader(base)
	if err != nil {
		t.Fatal(err)
	}
	for _, size := range []int{0, 4, 20, 64, 252} {
		t.Run(fmt.Sprint(size), func(t *testing.T) {
			metadata := bytes.Repeat([]byte{'X'}, size)
			blob := append(bytes.Clone(base[:end]), metadata...)
			blob = append(blob, base[end:]...)
			blob[10] = byte(size)
			wlLE.PutUint32(blob[4:], uint32(h+size))
			if _, err := validatePackage(blob); err != nil {
				t.Fatal(err)
			}
			header, err := packageTemplate(blob)
			if err != nil {
				t.Fatal(err)
			}
			clear, err := buildClearPackage(header, 7)
			if err != nil {
				t.Fatal(err)
			}
			if _, err := validatePackage(clear); err != nil || !samePackageVersion(clear, header) {
				t.Fatalf("generic metadata did not survive clear build: %v", err)
			}
			absent, err := packageWithoutWhitelist(blob)
			if err != nil || absent {
				t.Fatal("whitelist directory misidentified as stock-only")
			}
			blob[10]++
			if _, _, err := outerHeader(blob); err == nil {
				t.Fatal("accepted inconsistent metadata length")
			}
		})
	}
}

func TestWhitelistStockSettingsLiveState(t *testing.T) {
	for _, sbpid := range []int{11, 15, 123} {
		for _, enabled := range []bool{false, true} {
			t.Run(fmt.Sprintf("%d/enabled=%v", sbpid, enabled), func(t *testing.T) {
				cfg := fakeSSH(t, "stock-settings")
				t.Setenv("MODEMCTL_TEST_ACTIVE_SBPID", fmt.Sprint(sbpid))
				t.Setenv("MODEMCTL_TEST_FEATURE909", fmt.Sprint(enabled))
				st, err := liveState(cfg)
				if err != nil {
					t.Fatal(err)
				}
				if st.ActiveSBPID != sbpid || st.PackageKind != "stock-settings" || st.Cleared == enabled || st.MatchesPackage || st.Applied {
					t.Fatalf("incorrect stock state: %+v", st)
				}
				// Deployment must still refuse to replace unrelated stock settings.
				header, _ := packageTemplate(fixture(t, "p35-stock-sbpid12.mcfopota"))
				clear, _ := buildClearPackage(header, sbpid)
				_, err = wlDeploy(cfg, clear, DeployOptions{AllowEmpty: true, Disable909: true, Yes: true}, nil)
				if err == nil || !strings.Contains(err.Error(), "non-whitelist package") {
					t.Fatalf("stock overwrite guard failed: %v", err)
				}
				calls, err := os.ReadFile(os.Getenv("MODEMCTL_TEST_LOG"))
				if err != nil {
					t.Fatal(err)
				}
				for _, bad := range []string{"cat >", "mv ", "reboot", "AT+ESBP=5"} {
					if bytes.Contains(calls, []byte(bad)) {
						t.Fatalf("stock guard wrote modem: %s", bad)
					}
				}
			})
		}
	}
}

func TestStockEmptyEnabledIsNotPackageMismatch(t *testing.T) {
	st := LiveState{PackageKind: "stock-settings", RunningCombos: 0, Feature909: "on"}
	finishVerify(&st, true)
	if st.Result != "EMPTY-ENABLED" || st.Cleared || st.Applied {
		t.Fatalf("incorrect stock enabled state: %+v", st)
	}
	st = LiveState{PackageKind: "stock-settings", RunningCombos: 0, Feature909: "off", Cleared: true}
	finishVerify(&st, true)
	if st.Result != "CLEARED" {
		t.Fatalf("clear state regressed: %+v", st)
	}
	st = LiveState{PackageKind: "whitelist", RunningCombos: 0, Feature909: "on"}
	finishVerify(&st, true)
	if st.Result != "NOT-VERIFIED" {
		t.Fatal("unmatched custom package was treated as stock")
	}
}
