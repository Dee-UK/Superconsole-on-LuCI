package modem

import (
	"encoding/hex"
	"fmt"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// Assess decides from the modem's own answers whether the installer may continue. Problems stop
// it; the owner decides about warnings. spaceKB is what the installation needs in the modem's memory.
func Assess(facts map[string]string, spaceKB int, now time.Time) (problems, warnings []string) {
	stop := func(format string, args ...any) { problems = append(problems, fmt.Sprintf(format, args...)) }
	warn := func(format string, args ...any) { warnings = append(warnings, fmt.Sprintf(format, args...)) }
	number := func(key string) int { n, _ := strconv.Atoi(facts[key]); return n }

	if facts["user"] != "0" {
		stop("This sign-in is not root. Sign in as root.")
	}
	firmware := facts["firmware"]
	if !strings.Contains(firmware, "MC7510") {
		stop("This is not a ZTE MC7510 running ZTE's firmware (it reports %q).", firmware)
		return
	}
	if facts["system"] == "openwrt" {
		stop("OpenWrt is running. Restart the modem into ZTE's firmware first (System > Reboot), then run this again.")
		return
	}
	if version := regexp.MustCompile(`B\d+$`).FindString(firmware); version != "B05" {
		warn("This modem has firmware %s. The installer was made for B05 and has not been tested on any other version.", firmware)
	}
	if facts["slot"] != "a" && facts["slot"] != "b" {
		stop("The running slot could not be established.")
	} else if err := bootBlock(facts["bootblock"], facts["slot"]); err != nil {
		stop("%s", err)
	}
	if facts["root"] != "ok" {
		stop("The modem did not start from the slot it reports.")
	}
	if facts["board"] != "mediatek,evb6990_cpe_mt7990_emmc" {
		stop("The board is not the one this installer supports (%q).", facts["board"])
	}
	for key, text := range map[string]string{
		"partitions": "These partitions are missing or differ between the slots: %s.",
		"tools":      "These commands are missing on the modem: %s.",
		"changed":    "These system files were changed on this modem and would hide the new system's own: %s. Restore them first.",
	} {
		if value, known := facts[key]; !known || value != "" {
			stop(text, value)
		}
	}
	if facts["serial"] != "ok" {
		stop("The modem did not give its serial number, which OpenWrt needs.")
	}
	if facts["bridge"] != "ok" {
		stop("ZTE's network settings are not in the expected form.")
	}
	if facts["stockapp"] == "none" && facts["port8443"] == "used" {
		stop("Another program uses port 8443, which the SuperConsole app needs. Stop it first.")
	}
	if free := min(number("tmpfree"), number("memory")); free < spaceKB {
		stop("The modem has %d MB of free memory and the installation needs %d MB. Restart the modem and try again.", free/1024, spaceKB/1024)
	}
	if number("datafree") < 32*1024 {
		stop("The modem's data partition has less than 32 MB free.")
	}
	if clock := time.Unix(int64(number("clock")), 0); clock.Sub(now).Abs() > 24*time.Hour {
		warn("The modem's clock says %s. Browsers may refuse certificates made with a wrong date.", clock.UTC().Format("2 January 2006"))
	}
	return
}

// bootBlock checks ZTE's boot choice: the layout this installer knows, a good running slot and
// no update of ZTE's own in progress.
func bootBlock(text, slot string) error {
	unknown := fmt.Errorf("the modem's boot choice is not in the expected form")
	b, err := hex.DecodeString(text)
	if err != nil || len(b) != 32 || text[:24] != "000000004243414201020000" || b[16] != 0 || strings.Trim(text[42:], "0") != "" {
		return unknown
	}
	entries := map[string][]byte{"a": b[12:16], "b": b[17:21]}
	for _, e := range entries {
		if e[3] == 2 || e[3] == 4 {
			return fmt.Errorf("a ZTE firmware update is in progress. Let it finish, then try again")
		}
	}
	if live := entries[slot]; live[0] == 0 || live[2] != 1 {
		return fmt.Errorf("the running slot is not marked as good, so it could not serve as the fallback")
	}
	return nil
}
