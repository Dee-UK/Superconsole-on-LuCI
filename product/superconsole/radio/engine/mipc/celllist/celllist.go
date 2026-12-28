// Package celllist encodes and decodes the shared MediaTek multi-cell lock messages.
// Each provider owns its transport and verifies the serving cell after a change.
package celllist

import (
	"bytes"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"strconv"
	"strings"

	"modemctl/contract"
	"modemctl/control"
)

const (
	MaxPerRAT = 64
	anyPCI    = 65535
)

// Cell is one list entry. PCI may be "any", which locks the channel alone. An LTE band
// follows from its channel, and an NR band is required.
type Cell = contract.ListCell

// Request is one replacement of the list. Clearing sends an empty list.
type Request struct {
	Clear bool
	Cells []Cell
}

// Parse reads a request from a page.
func Parse(data map[string]any) (Request, error) {
	var r Request
	r.Clear, _ = data["clear"].(bool)
	list, _ := data["cells"].([]any)
	for _, item := range list {
		c, _ := item.(map[string]any)
		r.Cells = append(r.Cells, Cell{
			RAT: strings.ToLower(control.Field(c, "rat")), Channel: control.Field(c, "channel"),
			PCI: control.Field(c, "pci"), Band: control.Field(c, "band"),
		})
	}
	_, err := Frame(r, 0)
	return r, err
}

func number(s string, limit int) (uint32, error) {
	if s == "" {
		return 0, errors.New("value required")
	}
	for _, c := range s {
		if c < '0' || c > '9' {
			return 0, errors.New("use a whole number")
		}
	}
	n, err := strconv.ParseUint(s, 10, 32)
	if err != nil || n > uint64(limit) {
		return 0, fmt.Errorf("value must be 0 to %d", limit)
	}
	return uint32(n), nil
}

// Frame builds the request, MIPC 0x44d. The record layouts come from the vendor's
// disassembly: 180 bytes for LTE, 184 for NR.
func Frame(r Request, txn uint16) ([]byte, error) {
	if r.Clear && len(r.Cells) > 0 {
		return nil, errors.New("a clear cannot include cells")
	}
	if !r.Clear && len(r.Cells) == 0 {
		return nil, errors.New("add cells, or clear the list")
	}
	var lte, nr []byte
	lteCount, nrCount := 0, 0
	for i, c := range r.Cells {
		maxPCI, maxChannel := 503, 262143
		switch c.RAT {
		case "nr":
			maxPCI, maxChannel = 1007, 3279165
		case "lte":
		default:
			return nil, fmt.Errorf("cell %d: choose LTE or NR", i+1)
		}
		channel, err := number(c.Channel, maxChannel)
		if err != nil {
			return nil, fmt.Errorf("cell %d channel: %w", i+1, err)
		}
		pci := uint32(anyPCI)
		if p := strings.ToLower(c.PCI); p != "any" && p != "*" && p != "" {
			if pci, err = number(p, maxPCI); err != nil {
				return nil, fmt.Errorf("cell %d PCI: enter a number or any: %w", i+1, err)
			}
		}
		if c.RAT == "lte" {
			if c.Band != "" {
				return nil, fmt.Errorf("cell %d: an LTE band follows from its channel", i+1)
			}
			b := make([]byte, 180)
			binary.LittleEndian.PutUint32(b[12:], channel)
			binary.LittleEndian.PutUint32(b[16:], pci)
			lte = append(lte, b...)
			lteCount++
			continue
		}
		band, err := number(strings.TrimPrefix(strings.ToUpper(c.Band), "N"), 1024)
		if err != nil || band == 0 {
			return nil, fmt.Errorf("cell %d: an NR cell needs its band, such as N78", i+1)
		}
		b := make([]byte, 184)
		binary.LittleEndian.PutUint32(b[16:], pci)
		binary.LittleEndian.PutUint32(b[20:], channel)
		binary.LittleEndian.PutUint32(b[56:], band)
		nr = append(nr, b...)
		nrCount++
	}
	if lteCount > MaxPerRAT || nrCount > MaxPerRAT {
		return nil, fmt.Errorf("a list holds at most %d cells per radio", MaxPerRAT)
	}
	b := make([]byte, 16)
	copy(b, []byte{0x84, 0x19, 0x54, 0x24})
	b[8] = 0x10
	binary.LittleEndian.PutUint16(b[10:], 0x44d)
	binary.LittleEndian.PutUint16(b[12:], txn)
	add := func(tag uint16, v []byte) {
		start := len(b)
		b = append(b, make([]byte, (4+len(v)+7)&^7)...)
		binary.LittleEndian.PutUint16(b[start:], tag)
		binary.LittleEndian.PutUint16(b[start+2:], uint16(len(v)))
		copy(b[start+4:], v)
	}
	add(0x102, []byte{byte(lteCount)})
	if lteCount > 0 {
		add(0x103, lte)
	}
	add(0x104, []byte{byte(nrCount)})
	if nrCount > 0 {
		add(0x105, nr)
	}
	binary.LittleEndian.PutUint16(b[14:], uint16(len(b)-16))
	return b, nil
}

// status reads the modem's answer from a confirmation, MIPC 0x44e, for this transaction.
func status(frame []byte, txn uint16) (uint32, error) {
	if len(frame) < 16 || !bytes.Equal(frame[:4], []byte{0x84, 0x19, 0x54, 0x24}) || binary.LittleEndian.Uint16(frame[8:]) != 0x10 ||
		binary.LittleEndian.Uint16(frame[10:]) != 0x44e || binary.LittleEndian.Uint16(frame[12:]) != txn || int(binary.LittleEndian.Uint16(frame[14:])) != len(frame)-16 {
		return 0, errors.New("invalid or unrelated confirmation")
	}
	found := false
	var value uint32
	for pos := 16; pos < len(frame); {
		if len(frame)-pos < 4 {
			return 0, errors.New("truncated TLV")
		}
		tag, n := binary.LittleEndian.Uint16(frame[pos:]), int(binary.LittleEndian.Uint16(frame[pos+2:]))
		span := (4 + n + 7) &^ 7
		if span > len(frame)-pos {
			return 0, errors.New("truncated TLV payload")
		}
		if tag == 0 {
			if found || n != 4 {
				return 0, errors.New("invalid or duplicate status")
			}
			value, found = binary.LittleEndian.Uint32(frame[pos+4:]), true
		}
		pos += span
	}
	if !found {
		return 0, errors.New("missing modem status")
	}
	return value, nil
}

// Answers from the helper.
const (
	Accepted = "accepted"
	Rejected = "rejected"
	Unknown  = "unknown"
	NotSent  = "not_sent"
)

// Confirm reads what the helper printed. Once it says SUBMITTING, the request may have
// gone, so anything short of one valid confirmation is unknown and is never resent.
func Confirm(out []byte, txn uint16) (string, uint32) {
	text := string(out)
	if strings.Contains(text, "NOT_SENT") && !strings.Contains(text, "SUBMITTING") {
		return NotSent, 0
	}
	var frames []string
	for _, line := range strings.Split(text, "\n") {
		if v, ok := strings.CutPrefix(line, "CONFIRM "); ok {
			frames = append(frames, strings.TrimSpace(v))
		}
	}
	if len(frames) == 1 {
		if raw, err := hex.DecodeString(frames[0]); err == nil {
			if code, err := status(raw, txn); err == nil {
				if code == 0 {
					return Accepted, 0
				}
				return Rejected, code
			}
		}
	}
	return Unknown, 0
}
