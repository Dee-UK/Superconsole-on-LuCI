package mtkca

// MediaTek OP-OTA v4 whitelist packages (MTK_OPOTA_SBPID_<n>.mcfopota): 32-byte outer
// prefix, LID/GID directory, stock version area, 40-byte part header and AES-256-CBC
// payload holding NV item LID 0xee0a / GID 0x409, the CA-combination whitelist text.
// Shared form of the reviewed MC7510 implementation (drivers/mc7510/wl_package.go, see
// docs/MC7510-WHITELIST.md). Observed 9 Dec 2026: the ER701 T830's stock SBPID 11
// package has the same framing and validates as a one-byte clear whitelist, and a
// package built from its header validates.

import (
	"bytes"
	"crypto/aes"
	"crypto/cipher"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"hash/crc32"
	"regexp"
	"strconv"
	"strings"
)

const (
	opotaLID = 0xee0a
	opotaGID = 0x409
	// FieldBytes is the modem's whitelist field.
	FieldBytes = 2016
	// MaxPackageBytes bounds a whitelist-only package.
	MaxPackageBytes = 32768
)

var (
	opotaLE     = binary.LittleEndian
	opotaIV     = []byte{0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15}
	opotaTagExp = regexp.MustCompile(`^(0|[1-9][0-9]*)_NA_NA$`)
)

// Package describes a validated whitelist-only package.
type Package struct {
	SBPID        int        `json:"sbpid"`
	Firmware     string     `json:"firmware"`
	Bytes        int        `json:"bytes"`
	ClearBytes   int        `json:"clear_bytes"`
	SHA256       string     `json:"sha256"`
	Combinations []string   `json:"combinations"`
	ComboCount   int        `json:"combo_count"`
	Size         SizeReport `json:"size"`
}

// PackageName is the file name the modem reads for an operator profile.
func PackageName(sbpid int) (string, error) {
	if sbpid < 0 || sbpid > 65535 {
		return "", errors.New("invalid SBPID")
	}
	return fmt.Sprintf("MTK_OPOTA_SBPID_%d.mcfopota", sbpid), nil
}

// PackageLayout validates the outer directory and returns its metadata bounds.
// It permits stock mixed-setting templates; deployment validation is separate.
func PackageLayout(b []byte) (int, int, error) {
	fail := func() (int, int, error) { return 0, 0, errors.New("invalid OP-OTA v4 outer header") }
	if len(b) < 44 || opotaLE.Uint32(b) != 0x10004 || opotaLE.Uint16(b[8:]) != 0xaacc || opotaLE.Uint32(b[12:]) != 0x1000b || string(b[20:28]) != "OP-OTA\x00\x00" {
		return fail()
	}
	h64, end64 := uint64(opotaLE.Uint32(b[4:])), uint64(32)+uint64(opotaLE.Uint32(b[16:]))
	if h64 > uint64(len(b)) || h64 > 4096 || h64%4 != 0 || end64 > h64 || end64 < 44 {
		return fail()
	}
	h, end := int(h64), int(end64)
	for p := 32; p < end; {
		if p+8 > end {
			return fail()
		}
		n := uint64(opotaLE.Uint32(b[p+4:]))
		next := uint64(p) + 8 + 4*n
		if n == 0 || next > uint64(end) {
			return fail()
		}
		p = int(next)
	}
	// Byte 10 is the optional ODB description length before the 28-byte version string.
	if b[11] != 16 || h-end != int(b[10])+28 || b[h-1] != 0 || !opotaASCII(b[end:h]) {
		return fail()
	}
	return h, end, nil
}

// PackageTemplate returns the outer header and version area of a stock package, the
// only part reused when building.
func PackageTemplate(b []byte) ([]byte, error) {
	h, _, err := PackageLayout(b)
	if err != nil {
		return nil, err
	}
	if len(b) < h+40 || opotaLE.Uint32(b[h:]) != 0x20004 || opotaLE.Uint16(b[h+8:]) != 0xccaa || uint64(opotaLE.Uint32(b[h+4:])) != uint64(len(b)-h) {
		return nil, errors.New("invalid OP-OTA template part")
	}
	return append([]byte(nil), b[:h]...), nil
}

func opotaCrypt(b []byte, decrypt bool) []byte {
	key := make([]byte, 32)
	copy(key, "MTKTEST") // The firmware's OP-OTA format constant, not a credential.
	block, _ := aes.NewCipher(key)
	out := make([]byte, len(b))
	if decrypt {
		cipher.NewCBCDecrypter(block, opotaIV).CryptBlocks(out, b)
	} else {
		cipher.NewCBCEncrypter(block, opotaIV).CryptBlocks(out, b)
	}
	return out
}

func opotaAlign4(n int) int { return (n + 3) &^ 3 }

// BuildPackage builds a whitelist package for combos (already checked) on header.
func BuildPackage(combos []string, header []byte, sbpid int) ([]byte, error) {
	value := strings.Join(combos, ";")
	if value == "" {
		return nil, errors.New("an empty whitelist is a clear package")
	}
	return BuildValue(append([]byte(value), 0), header, sbpid)
}

// BuildClearPackage builds a clear whitelist package (one zero byte, the T830 stock form).
func BuildClearPackage(header []byte, sbpid int) ([]byte, error) {
	return BuildValue([]byte{0}, header, sbpid)
}

// BuildValue frames an already validated whitelist field. Callers retain their
// modem-specific grammar policy and clear width; this function bounds the field.
func BuildValue(value, header []byte, sbpid int) ([]byte, error) {
	if _, err := PackageName(sbpid); err != nil {
		return nil, err
	}
	h, end, err := PackageLayout(header)
	if err != nil {
		return nil, err
	}
	if len(value) < 1 || len(value) > FieldBytes {
		return nil, errors.New("invalid whitelist size")
	}
	tag := []byte(fmt.Sprintf("%d_NA_NA", sbpid))
	plain := make([]byte, 12)
	plain = append(plain, tag...)
	opotaLE.PutUint32(plain[4:], opotaGID)
	plain[8] = 1
	plain[9] = byte(len(tag))
	opotaLE.PutUint16(plain[10:], uint16(len(value)))
	for i, c := range value {
		path := []byte(strconv.Itoa(i) + "$")
		entry := make([]byte, opotaAlign4(4+len(path)+1))
		opotaLE.PutUint16(entry, uint16(len(path)))
		opotaLE.PutUint16(entry[2:], 1)
		copy(entry[4:], path)
		entry[4+len(path)] = c
		plain = append(plain, entry...)
	}
	opotaLE.PutUint32(plain, uint32(len(plain)))
	plain = append(plain, 0, 0, 0, 0)
	plain = append(plain, make([]byte, (-len(plain))&15)...)
	outer := make([]byte, 44)
	copy(outer, header[:32])
	opotaLE.PutUint32(outer[4:], uint32(44+h-end))
	opotaLE.PutUint32(outer[16:], 12)
	opotaLE.PutUint32(outer[28:], 0)
	opotaLE.PutUint32(outer[32:], opotaLID)
	opotaLE.PutUint32(outer[36:], 1)
	opotaLE.PutUint32(outer[40:], opotaGID)
	outer = append(outer, header[end:h]...)
	part := make([]byte, 40)
	opotaLE.PutUint32(part, 0x20004)
	opotaLE.PutUint32(part[4:], uint32(40+len(plain)))
	opotaLE.PutUint16(part[8:], 0xccaa)
	opotaLE.PutUint32(part[12:], 8)
	opotaLE.PutUint32(part[16:], uint32(len(plain)))
	opotaLE.PutUint32(part[20:], opotaLID)
	opotaLE.PutUint32(part[24:], opotaLID)
	opotaLE.PutUint16(part[28:], 1)
	blob := append(outer, append(part, opotaCrypt(plain, false)...)...)
	// Content-derived change token: a convention, not a stock checksum or signature.
	token := crc32.ChecksumIEEE(blob)
	if token == 0 {
		token = 1
	}
	opotaLE.PutUint32(blob[28:], token)
	return blob, nil
}

// ValidatePackage validates whitelist-only unsigned framing and field termination.
// Callers must apply their radio grammar policy to Combinations before deployment.
// It accepts a one-byte or full-field clear.
func ValidatePackage(b []byte) (Package, error) {
	fail := func(msg string) (Package, error) { return Package{}, errors.New(msg) }
	h, end, err := PackageLayout(b)
	if err != nil {
		return Package{}, err
	}
	if end != 44 || opotaLE.Uint32(b[32:]) != opotaLID || opotaLE.Uint32(b[36:]) != 1 || opotaLE.Uint32(b[40:]) != opotaGID {
		return fail("not a whitelist-only package directory")
	}
	if len(b) < h+56 || len(b) > MaxPackageBytes {
		return fail("invalid package size")
	}
	p := b[h:]
	n := int(opotaLE.Uint32(p[16:]))
	if opotaLE.Uint32(p) != 0x20004 || int(opotaLE.Uint32(p[4:])) != len(p) || opotaLE.Uint16(p[8:]) != 0xccaa || opotaLE.Uint16(p[10:]) != 0 || opotaLE.Uint32(p[12:]) != 8 || n%16 != 0 || n < 16 || n != len(p)-40 {
		return fail("invalid part framing or AES span")
	}
	if opotaLE.Uint32(p[20:]) != opotaLID || opotaLE.Uint32(p[24:]) != opotaLID || opotaLE.Uint16(p[28:]) != 1 || !bytes.Equal(p[30:40], make([]byte, 10)) {
		return fail("invalid target, count or signature metadata")
	}
	plain := opotaCrypt(p[40:], true)
	stride := int(opotaLE.Uint32(plain))
	tagLen := int(plain[9])
	count := int(opotaLE.Uint16(plain[10:]))
	if stride < 12+tagLen || stride > len(plain)-4 || opotaLE.Uint32(plain[4:]) != opotaGID || plain[8] != 1 || tagLen < 7 || tagLen > 11 || count < 1 || count > FieldBytes {
		return fail("invalid whitelist record")
	}
	m := opotaTagExp.FindSubmatch(plain[12 : 12+tagLen])
	if m == nil {
		return fail("invalid operator tag")
	}
	sbpid, err := strconv.Atoi(string(m[1]))
	if err != nil {
		return fail("invalid SBPID")
	}
	if _, err = PackageName(sbpid); err != nil {
		return Package{}, err
	}
	pos := 12 + tagLen
	value := make([]byte, 0, count)
	for i := 0; i < count; i++ {
		if pos+4 > stride {
			return fail("truncated whitelist entry")
		}
		pathLen, width := int(opotaLE.Uint16(plain[pos:])), int(opotaLE.Uint16(plain[pos+2:]))
		stop := pos + 4 + pathLen + width
		next := pos + opotaAlign4(4+pathLen+width)
		if width != 1 || pathLen < 2 || pathLen > 5 || stop > stride || next > stride {
			return fail("invalid whitelist entry bounds")
		}
		if string(plain[pos+4:stop-1]) != strconv.Itoa(i)+"$" {
			return fail("non-contiguous or duplicate whitelist index")
		}
		if !opotaZero(plain[stop:next]) {
			return fail("nonzero entry padding")
		}
		value = append(value, plain[stop-1])
		pos = next
	}
	if pos != stride || len(plain)-stride < 4 || len(plain)-stride > 19 || !opotaZero(plain[stride:]) {
		return fail("invalid terminator or padding")
	}
	clear := 0
	combos := []string{}
	if opotaZero(value) {
		clear = len(value)
		if clear != FieldBytes && clear != 1 {
			return fail("partial clear is not supported")
		}
	} else {
		if value[len(value)-1] != 0 || bytes.IndexByte(value[:len(value)-1], 0) >= 0 || !opotaASCII(value) {
			return fail("invalid whitelist termination")
		}
		combos = strings.Split(string(value[:len(value)-1]), ";")
	}
	sum := sha256.Sum256(b)
	return Package{SBPID: sbpid, Firmware: string(bytes.TrimRight(b[end+int(b[10]):h], "\x00")), Bytes: len(b),
		ClearBytes: clear, SHA256: hex.EncodeToString(sum[:]), Combinations: combos, ComboCount: len(combos),
		Size: Size(combos, FieldBytes)}, nil
}

// SameVersion reports whether a package was built on header (same version area).
func SameVersion(b, header []byte) bool {
	h, e, err := PackageLayout(b)
	if err != nil {
		return false
	}
	h2, e2, err := PackageLayout(header)
	return err == nil && bytes.Equal(b[e:h], header[e2:h2])
}

func opotaZero(b []byte) bool {
	for _, v := range b {
		if v != 0 {
			return false
		}
	}
	return true
}

func opotaASCII(b []byte) bool {
	for _, c := range b {
		if c >= 0x80 {
			return false
		}
	}
	return true
}
