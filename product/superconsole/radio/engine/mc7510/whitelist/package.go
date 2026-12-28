package whitelist

// Reviewed P35/P38 OP-OTA v4: 32-byte outer prefix, LID/GID directory, stock version
// area, 40-byte part header and AES-256-CBC payload. See docs/MC7510-WHITELIST.md.
import (
	"bytes"
	"crypto/aes"
	"crypto/cipher"
	"encoding/binary"
	"errors"
	"fmt"
	"regexp"
	"strings"

	"modemctl/mtkca"
)

const lid = 0xee0a

var operatorTag = regexp.MustCompile(`^(0|[1-9][0-9]*)_NA_NA$`)

func isASCII(b []byte) bool {
	for _, c := range b {
		if c >= 0x80 {
			return false
		}
	}
	return true
}

var le = binary.LittleEndian
var iv = []byte{0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15}

func packagePath(sbpid int) (string, error) {
	if sbpid < 0 || sbpid > 65535 {
		return "", errors.New("invalid SBPID")
	}
	return fmt.Sprintf("/mnt/vendor/mdota2/mtk_default/MTK_OPOTA_SBPID_%d.mcfopota", sbpid), nil
}

type HeaderInfo struct {
	ItemCount     int    `json:"item_count"`
	HeaderField24 uint32 `json:"header_field_24"`
	Firmware      string `json:"firmware"`
}
type PackageInfo struct {
	HeaderInfo
	Result           string           `json:"result"`
	SBPID            *int             `json:"sbpid"`
	Bytes            int              `json:"bytes"`
	ClearBytes       int              `json:"clear_bytes"`
	SHA256           string           `json:"sha256"`
	Combinations     []string         `json:"combinations"`
	ComboCount       int              `json:"combo_count"`
	Size             mtkca.SizeReport `json:"size"`
	Scope            string           `json:"scope"`
	Output           string           `json:"output,omitempty"`
	PreservedRecords int              `json:"preserved_records,omitempty"`
	Warnings         *[]string        `json:"warnings,omitempty"`
}

// outerHeader validates directory bounds before returning the version area.
// Stock signed packages may contain other LIDs; only their template is read.
func outerHeader(b []byte) (int, int, error) {
	return mtkca.PackageLayout(b)
}

func packageWithoutWhitelist(b []byte) (bool, error) {
	c, err := decodeContainer(b)
	if err != nil {
		return false, err
	}
	for _, r := range c.records {
		if target(r) {
			return false, nil
		}
	}
	return true, nil
}

func packageTemplate(b []byte) ([]byte, error) {
	h, _, err := outerHeader(b)
	if err != nil {
		return nil, err
	}
	if len(b) < h+40 || le.Uint32(b[h:]) != 0x20004 || le.Uint16(b[h+8:]) != 0xccaa || uint64(le.Uint32(b[h+4:])) != uint64(len(b)-h) {
		return nil, errors.New("invalid MC7510 template part")
	}
	return append([]byte(nil), b[:h]...), nil
}
func samePackageVersion(b, header []byte) bool {
	h, e, err := outerHeader(b)
	if err != nil {
		return false
	}
	h2, e2, err := outerHeader(header)
	return err == nil && bytes.Equal(b[e:h], header[e2:h2])
}

func cryptPayload(b []byte, decrypt bool) []byte {
	key := make([]byte, 32)
	copy(key, "MTKTEST") // Firmware's OPOTA format constant, not a user credential.
	block, _ := aes.NewCipher(key)
	out := make([]byte, len(b))
	if decrypt {
		cipher.NewCBCDecrypter(block, iv).CryptBlocks(out, b)
	} else {
		cipher.NewCBCEncrypter(block, iv).CryptBlocks(out, b)
	}
	return out
}
func align4(n int) int { return (n + 3) &^ 3 }

func buildPackage(value string, header []byte, sbpid int) ([]byte, error) {
	combos := []string{}
	if value != "" {
		combos = strings.Split(value, ";")
	}
	if _, _, err := check(combos, false); err != nil {
		return nil, err
	}
	return buildValue(append([]byte(value), 0), header, sbpid)
}
func buildClearPackage(header []byte, sbpid int) ([]byte, error) {
	// LTEH white_list is a NUL-terminated string. Clear its first byte; a
	// 2016-entry array rewrite produced stale/non-text modem state on P38.
	return buildValue(make([]byte, clearTerminatorBytes), header, sbpid)
}
func buildValue(value, header []byte, sbpid int) ([]byte, error) {
	return mtkca.BuildValue(value, header, sbpid)
}

// validatePackage deliberately accepts only whitelist-only, unsigned AES-mask-8
// packages. A stock signed/mixed-settings package must never be deployed here.
func validatePackage(b []byte) (PackageInfo, error) {
	p, err := mtkca.ValidatePackage(b)
	if err != nil {
		return PackageInfo{}, err
	}
	if p.ClearBytes == 0 {
		if _, _, err := check(p.Combinations, false); err != nil {
			return PackageInfo{}, err
		}
	}
	return PackageInfo{HeaderInfo: HeaderInfo{ItemCount: 1, Firmware: p.Firmware}, Result: "PASS", SBPID: &p.SBPID,
		Bytes: p.Bytes, ClearBytes: p.ClearBytes, SHA256: p.SHA256, Combinations: p.Combinations,
		ComboCount: p.ComboCount, Size: sizeOf(p.Combinations), Scope: scope}, nil
}

func allZero(b []byte) bool {
	for _, v := range b {
		if v != 0 {
			return false
		}
	}
	return true
}
