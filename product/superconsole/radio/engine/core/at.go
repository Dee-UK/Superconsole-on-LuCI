package core

import (
	"regexp"
	"strings"
)

var atQuery = regexp.MustCompile(`^AT[+^][A-Z][A-Z0-9_]*=?\?$`)

// IsSingleATQuery accepts one extended query, not a command chain whose last
// command happens to be a query. Model-specific execution-form reads are separate.
func IsSingleATQuery(command string) bool {
	if strings.ContainsAny(command, "\r\n\x00") {
		return false
	}
	s := strings.ToUpper(strings.TrimSpace(command))
	return strings.HasSuffix(s, "?") && atQuery.MatchString(s)
}
