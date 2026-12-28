package control

import (
	"fmt"
	"strconv"
	"strings"
)

// Invalid returns the common invalid_request refusal.
func Invalid(format string, a ...any) error {
	return Refusal{Code: "invalid_request", Message: fmt.Sprintf(format, a...)}
}

// Field reads a string or JSON number from a change request.
func Field(data map[string]any, key string) string {
	switch v := data[key].(type) {
	case string:
		return strings.TrimSpace(v)
	case float64:
		return strconv.FormatFloat(v, 'f', -1, 64)
	}
	return ""
}

// Number checks a canonical decimal integer against inclusive bounds.
func Number(value, label string, low, high int) (string, error) {
	n, err := strconv.Atoi(value)
	if err != nil || n < low || n > high || value != strconv.Itoa(n) {
		return "", Invalid("%s must be a number from %d to %d.", label, low, high)
	}
	return value, nil
}
