//go:build operatortool

package mc7510

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"encoding/binary"
	"errors"
	"io"
	"path"
	"strconv"
	"strings"
)

type scanWireProof struct {
	BeforeCancel bool   `json:"confirmation_before_cancel"`
	StartTXID    uint16 `json:"start_txid"`
	CancelTXID   uint16 `json:"cancel_txid"`
	Result       uint32 `json:"result"`
	Natural      bool   `json:"natural_completion"`
	Frames       int    `json:"frames"`
}

// Validate the actual request and transaction-matched terminal confirmation.
// Callback availability alone cannot distinguish completion before cancellation.
func auditScanWire(blob []byte, mask uint32) (scanWireProof, error) {
	var proof scanWireProof
	z, e := gzip.NewReader(bytes.NewReader(blob))
	if e != nil {
		return proof, e
	}
	defer z.Close()
	r := tar.NewReader(io.LimitReader(z, 16<<20))
	type frame struct {
		seq    int
		id, tx uint16
		ps     byte
		tlv    map[uint16][]byte
	}
	var frames []frame
	for {
		h, e := r.Next()
		if e == io.EOF {
			break
		}
		if e != nil {
			return proof, e
		}
		base := path.Base(h.Name)
		if !strings.HasPrefix(base, "wire-") {
			continue
		}
		if h.Size < 16 || h.Size > 65535 || len(frames) >= 256 {
			return proof, errors.New("native scan frame exceeds bound")
		}
		b, e := io.ReadAll(r)
		if e != nil {
			return proof, e
		}
		if !bytes.Equal(b[:4], []byte{0x84, 0x19, 0x54, 0x24}) || len(b) != 16+int(binary.LittleEndian.Uint16(b[14:])) {
			return proof, errors.New("invalid native frame")
		}
		parts := strings.Split(base, "-")
		if len(parts) != 6 {
			return proof, errors.New("invalid native frame name")
		}
		seq, e := strconv.Atoi(parts[1])
		if e != nil {
			return proof, e
		}
		f := frame{seq: seq, id: binary.LittleEndian.Uint16(b[10:]), tx: binary.LittleEndian.Uint16(b[12:]), ps: b[8], tlv: map[uint16][]byte{}}
		for p := 16; p < len(b); {
			if len(b)-p < 4 {
				return proof, errors.New("truncated native TLV")
			}
			tag, size := binary.LittleEndian.Uint16(b[p:]), int(binary.LittleEndian.Uint16(b[p+2:]))
			if size == 0 {
				size = 12
			}
			if size > len(b)-p-4 {
				return proof, errors.New("invalid native TLV size")
			}
			f.tlv[tag] = b[p+4 : p+4+size]
			p += (size + 11) &^ 7
			if p > len(b) {
				return proof, errors.New("invalid native TLV padding")
			}
		}
		// Only request TX and confirmation RX may establish proof.
		if (parts[2] == "tx" && f.id == 0x44b) || (parts[2] == "rx" && f.id == 0x44c) {
			frames = append(frames, f)
		}
	}
	proof.Frames = len(frames)
	var start, cancel *frame
	for i := range frames {
		f := &frames[i]
		if f.id != 0x44b {
			continue
		}
		a := f.tlv[0x100]
		if len(a) != 1 {
			return proof, errors.New("request missing action")
		}
		if a[0] == 1 {
			if start != nil {
				return proof, errors.New("multiple scan starts")
			}
			start = f
		} else if a[0] == 0 {
			if cancel != nil {
				return proof, errors.New("multiple cancels")
			}
			cancel = f
		}
	}
	if start == nil || cancel == nil {
		return proof, errors.New("scan start/cancel frame missing")
	}
	rat := start.tlv[0x104]
	typ := start.tlv[0x103]
	if len(rat) != 2 || uint32(binary.LittleEndian.Uint16(rat)) != mask || len(typ) != 1 || typ[0] != 0 || start.ps != 0x10 {
		return proof, errors.New("native scan parameters mismatch")
	}
	proof.StartTXID = start.tx
	proof.CancelTXID = cancel.tx
	found := false
	for _, f := range frames {
		if f.id == 0x44c && f.tx == start.tx && f.ps == start.ps {
			if found {
				return proof, errors.New("duplicate scan confirmation")
			}
			v := f.tlv[0]
			if len(v) != 4 {
				return proof, errors.New("native confirmation lacks result")
			}
			proof.Result = binary.LittleEndian.Uint32(v)
			proof.BeforeCancel = f.seq < cancel.seq
			proof.Natural = proof.Result == 0 && proof.BeforeCancel
			found = true
		}
	}
	if !found {
		return proof, errors.New("transaction-matched scan confirmation missing")
	}
	return proof, nil
}

func scanArchiveEntry(blob []byte, name string) ([]byte, error) {
	z, e := gzip.NewReader(bytes.NewReader(blob))
	if e != nil {
		return nil, e
	}
	defer z.Close()
	r := tar.NewReader(io.LimitReader(z, 16<<20))
	for {
		h, e := r.Next()
		if e != nil {
			return nil, e
		}
		if h.Name == "mc7510-cellscan-controlled/"+name {
			if h.Size < 0 || h.Size > 32768 {
				return nil, errors.New("capture entry exceeds bound")
			}
			return io.ReadAll(r)
		}
	}
}
