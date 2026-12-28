package y5

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

func fail(format string, args ...any) {
	fmt.Fprintf(os.Stderr, "error: "+format+"\n", args...)
	os.Exit(2)
}

// reorderGlobalFlags moves known global dash-options ahead of positionals so
// forms like `login --save-password` work with Go's flag.Parse (which stops
// at the first non-flag). Only names in knownFlags are moved — subcommand
// flags such as -lte/-sa/-nsa stay with the command.
func reorderGlobalFlags(args []string, knownFlags, valueFlags map[string]bool) []string {
	var flags, rest []string
	for i := 0; i < len(args); i++ {
		a := args[i]
		if a == "--" {
			rest = append(rest, args[i:]...)
			break
		}
		if a == "-" || !strings.HasPrefix(a, "-") {
			rest = append(rest, a)
			continue
		}
		name := strings.TrimLeft(a, "-")
		if eq := strings.IndexByte(name, '='); eq >= 0 {
			name = name[:eq]
		}
		if !knownFlags[name] {
			rest = append(rest, a)
			continue
		}
		flags = append(flags, a)
		if strings.Contains(a, "=") {
			continue
		}
		if valueFlags[name] {
			if i+1 >= len(args) {
				break
			}
			i++
			flags = append(flags, args[i])
		}
	}
	return append(flags, rest...)
}

func expandHome(p string) string {
	if p == "~" || strings.HasPrefix(p, "~/") {
		home, _ := os.UserHomeDir()
		return filepath.Join(home, strings.TrimPrefix(p, "~/"))
	}
	return p
}

func asMap(raw json.RawMessage) (map[string]any, error) {
	var v map[string]any
	if err := json.Unmarshal(raw, &v); err != nil {
		return nil, err
	}
	return v, nil
}

func str(v any) string {
	if v == nil {
		return "-"
	}
	switch x := v.(type) {
	case string:
		if x == "" {
			return "-"
		}
		return x
	case float64:
		if x == float64(int64(x)) {
			return strconv.FormatInt(int64(x), 10)
		}
		return strconv.FormatFloat(x, 'f', -1, 64)
	default:
		return fmt.Sprint(x)
	}
}

func field(m map[string]any, names ...string) string {
	for _, n := range names {
		if v, ok := m[n]; ok {
			return str(v)
		}
	}
	return "-"
}

func unit(v, u string) string {
	if v == "" || v == "-" || strings.HasSuffix(strings.ToLower(v), strings.ToLower(u)) {
		return v
	}
	return v + u
}

// blankRadioMetric hides modem sentinels that are not real measurements.
// Y5 CA/SCC rows commonly report CINR -19.5 and per-antenna RSRP -140 when
// the SCell has no usable quality sample yet.
func blankRadioMetric(v string) string {
	v = strings.TrimSpace(v)
	switch v {
	case "", "-", "-19.5", "-19.0", "-20", "-20.0", "-255", "-255.0",
		"-140", "-140.0", "-145", "-145.0", "-32768":
		return "-"
	}
	return v
}

func printJSON(v any) {
	b, _ := json.MarshalIndent(v, "", "  ")
	fmt.Println(string(b))
}

func printTable(headers []string, rows [][]string) {
	if len(rows) == 0 {
		fmt.Println("(no rows)")
		return
	}
	w := make([]int, len(headers))
	for i, h := range headers {
		w[i] = len(h)
	}
	for _, r := range rows {
		for i, s := range r {
			if i < len(w) && len(s) > w[i] {
				w[i] = len(s)
			}
		}
	}
	line := func(r []string) {
		for i, s := range r {
			if i > 0 {
				fmt.Print("  ")
			}
			if i < len(w) {
				fmt.Printf("%-*s", w[i], s)
			} else {
				fmt.Print(s)
			}
		}
		fmt.Println()
	}
	line(headers)
	sep := make([]string, len(w))
	for i, n := range w {
		sep[i] = strings.Repeat("-", n)
	}
	line(sep)
	for _, r := range rows {
		line(r)
	}
}

func bandLabel(mode, v string) string {
	v = strings.ToUpper(str(v))
	if v == "-" {
		return v
	}
	if strings.HasPrefix(v, "B") || strings.HasPrefix(v, "N") {
		return v
	}
	if mode == "5G" || strings.EqualFold(mode, "nr") {
		return "N" + v
	}
	return "B" + v
}

func bandNum(s string) int {
	n, _ := strconv.Atoi(strings.TrimLeft(s, "BNbn"))
	return n
}

func confirm(description string, yes bool) bool {
	if yes {
		return true
	}
	fmt.Fprintf(os.Stderr, "%s [y/N]: ", description)
	line, _ := bufio.NewReader(os.Stdin).ReadString('\n')
	line = strings.ToLower(strings.TrimSpace(line))
	return line == "y" || line == "yes"
}

// confirmChange asks y/N before a mutating REST call. --apply is not used
// here; only raw non-read-only `at` commands still require --apply.
func confirmChange(cfg Config, g Globals, description string, reconnects bool) bool {
	prompt := description + " on " + cfg.Router
	if reconnects {
		prompt += " (this will reconnect the modem)"
	}
	prompt += "?"
	if !confirm(prompt, g.yes) {
		fmt.Fprintln(os.Stderr, "cancelled")
		return false
	}
	return true
}

func contains(a []string, s string) bool {
	for _, x := range a {
		if x == s {
			return true
		}
	}
	return false
}

func trimMHz(value string) string {
	if len(value) >= 3 && strings.EqualFold(value[len(value)-3:], "mhz") {
		return value[:len(value)-3]
	}
	return value
}

func cleanAntenna(s string) string {
	a := strings.Index(s, "(")
	b := strings.LastIndex(s, ")")
	if a < 0 || b < a {
		return s
	}
	var keep []string
	for _, v := range strings.Split(s[a+1:b], ",") {
		v = strings.TrimSpace(v)
		if blankRadioMetric(v) == "-" || v == "0" || v == "0.0" {
			continue
		}
		keep = append(keep, v)
	}
	head := blankRadioMetric(strings.TrimSpace(s[:a]))
	if len(keep) == 0 {
		if head == "-" {
			return ""
		}
		return head
	}
	if head == "-" {
		head = strings.TrimSpace(s[:a])
	}
	return head + "(" + strings.Join(keep, ",") + ")"
}

func mustJSON(v any) []byte {
	b, _ := json.MarshalIndent(v, "", "  ")
	return append(b, '\n')
}
