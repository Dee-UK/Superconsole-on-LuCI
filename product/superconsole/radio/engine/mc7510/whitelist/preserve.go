package whitelist

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"hash/crc32"
	"slices"
)

// Stock inputs carry signed AES records. The output uses the same unsigned
// AES envelope already used by the whitelist writer; it does not forge a vendor
// signature. Each unrelated record, including its operator selector and field
// bytes, is retained verbatim. Only a whitelist-only input can supply new data.
type directory struct {
	lid  uint32
	gids []uint32
}
type nvRecord struct {
	lid, gid uint32
	tag      string
	raw      []byte
}
type container struct {
	prefix, metadata []byte
	dirs             []directory
	records          []nvRecord
}

func entrySpans(raw []byte, start, count int) bool {
	if start > len(raw) {
		return false
	}
	for i := 0; i < count; i++ {
		if start+4 > len(raw) {
			return false
		}
		path, width := int(le.Uint16(raw[start:])), int(le.Uint16(raw[start+2:]))
		end := start + 4 + path + width
		next := start + align4(4+path+width)
		if width == 0 || end > len(raw) || next > len(raw) || !isASCII(raw[start+4:start+4+path]) || !allZero(raw[end:next]) {
			return false
		}
		start = next
	}
	return start == len(raw)
}

func decodeContainer(b []byte) (container, error) {
	var c container
	bad := func(why string) (container, error) { return c, fmt.Errorf("invalid OPOTA settings: %s", why) }
	h, end, err := outerHeader(b)
	if err != nil {
		return c, err
	}
	if len(b) > 2<<20 || len(b) < h+56 {
		return bad("size")
	}
	p := b[h:]
	n := uint64(le.Uint32(p[16:]))
	sig := uint64(le.Uint16(p[30:]))
	flags := le.Uint32(p[12:])
	count := int(le.Uint16(p[28:]))
	if le.Uint32(p) != 0x20004 || uint64(le.Uint32(p[4:])) != uint64(len(p)) || le.Uint16(p[8:]) != 0xccaa || le.Uint16(p[10:]) != 0 || n < 16 || n%16 != 0 || 40+n+sig != uint64(len(p)) || count == 0 {
		return bad("part framing")
	}
	switch flags {
	case 8:
		if sig != 0 || le.Uint32(p[32:]) != 0 || le.Uint32(p[36:]) != 0 {
			return bad("unsigned metadata")
		}
	case 0x29:
		// Signature/CRC belong to the retained stock input. They are not treated
		// as authority for an uploaded mixed-settings package.
		if sig == 0 || le.Uint32(p[32:]) == 0 {
			return bad("stock signature metadata")
		}
	default:
		return bad("unsupported payload encoding")
	}
	c.prefix = append([]byte(nil), b[:32]...)
	c.metadata = append([]byte(nil), b[end:h]...)
	byGID := map[uint32]uint32{}
	byLID := map[uint32]bool{}
	low, high := ^uint32(0), uint32(0)
	for pos := 32; pos < end; {
		id, num := le.Uint32(b[pos:]), int(le.Uint32(b[pos+4:]))
		if byLID[id] {
			return bad("duplicate directory LID")
		}
		byLID[id] = true
		d := directory{lid: id}
		low = min(low, id)
		high = max(high, id)
		for i := 0; i < num; i++ {
			g := le.Uint32(b[pos+8+4*i:])
			if _, ok := byGID[g]; ok {
				return bad("ambiguous directory GID")
			}
			byGID[g] = id
			d.gids = append(d.gids, g)
		}
		c.dirs = append(c.dirs, d)
		pos += 8 + 4*num
	}
	if le.Uint32(p[20:]) != low || le.Uint32(p[24:]) != high {
		return bad("LID range")
	}
	plain := cryptPayload(p[40:40+int(n)], true)
	pos := 0
	seen := map[uint32]bool{}
	selectors := map[string]bool{}
	for i := 0; i < count; i++ {
		if pos+12 > len(plain) {
			return bad("truncated record")
		}
		size64 := uint64(le.Uint32(plain[pos:]))
		if size64 < 12 || size64%4 != 0 || uint64(pos)+size64 > uint64(len(plain)) {
			return bad("record span")
		}
		raw := plain[pos : pos+int(size64)]
		g := le.Uint32(raw[4:])
		id, ok := byGID[g]
		if !ok {
			return bad("record absent from directory")
		}
		taglen, fields := int(raw[9]), int(le.Uint16(raw[10:]))
		if raw[8] != 1 || taglen == 0 || 12+taglen > len(raw) || fields == 0 || !isASCII(raw[12:12+taglen]) || bytes.IndexByte(raw[12:12+taglen], 0) >= 0 {
			return bad("record metadata")
		}
		tag := string(raw[12 : 12+taglen])
		start := align4(12 + taglen)
		valid := start <= len(raw) && allZero(raw[12+taglen:start]) && entrySpans(raw, start, fields)
		// Older whitelist-only artifacts did not align unusual-length SBPID tags.
		// Read that legacy framing only for this exact owned whitelist target.
		if !valid && id == lid && g == gid && operatorTag.MatchString(tag) {
			valid = entrySpans(raw, 12+taglen, fields)
		}
		if !valid {
			return bad("field spans or padding")
		}
		key := fmt.Sprintf("%d/%s", g, tag)
		if selectors[key] {
			return bad("duplicate record selector")
		}
		selectors[key] = true
		c.records = append(c.records, nvRecord{lid: id, gid: g, tag: tag, raw: append([]byte(nil), raw...)})
		seen[g] = true
		pos += int(size64)
	}
	if len(seen) != len(byGID) || len(plain)-pos < 4 || len(plain)-pos > 19 || !allZero(plain[pos:]) {
		return bad("directory, terminator or padding")
	}
	return c, nil
}

func encodeContainer(c container) ([]byte, error) {
	if len(c.records) == 0 || len(c.records) > 65535 || len(c.prefix) != 32 {
		return nil, errors.New("invalid OPOTA record count")
	}
	outer := append([]byte(nil), c.prefix...)
	low, high := ^uint32(0), uint32(0)
	for _, d := range c.dirs {
		if len(d.gids) == 0 {
			return nil, errors.New("empty OPOTA directory entry")
		}
		pos := len(outer)
		outer = append(outer, make([]byte, 8+4*len(d.gids))...)
		le.PutUint32(outer[pos:], d.lid)
		le.PutUint32(outer[pos+4:], uint32(len(d.gids)))
		for i, g := range d.gids {
			le.PutUint32(outer[pos+8+4*i:], g)
		}
		low = min(low, d.lid)
		high = max(high, d.lid)
	}
	le.PutUint32(outer[16:], uint32(len(outer)-32))
	outer = append(outer, c.metadata...)
	le.PutUint32(outer[4:], uint32(len(outer)))
	le.PutUint32(outer[28:], 0)
	var plain []byte
	for _, r := range c.records {
		plain = append(plain, r.raw...)
	}
	plain = append(plain, make([]byte, 4)...)
	plain = append(plain, make([]byte, (-len(plain))&15)...)
	part := make([]byte, 40)
	le.PutUint32(part, 0x20004)
	le.PutUint32(part[4:], uint32(40+len(plain)))
	le.PutUint16(part[8:], 0xccaa)
	le.PutUint32(part[12:], 8)
	le.PutUint32(part[16:], uint32(len(plain)))
	le.PutUint32(part[20:], low)
	le.PutUint32(part[24:], high)
	le.PutUint16(part[28:], uint16(len(c.records)))
	blob := append(outer, append(part, cryptPayload(plain, false)...)...)
	token := crc32.ChecksumIEEE(blob)
	if token == 0 {
		token = 1
	}
	le.PutUint32(blob[28:], token)
	return blob, nil
}

func target(r nvRecord) bool { return r.lid == lid && r.gid == gid }

// otherSettings is a byte-exact comparison, including directory order and
// selector order. Hashes are not a substitute for comparing retained bytes.
func otherSettings(c container) container {
	var out container
	out.metadata = c.metadata
	for _, d := range c.dirs {
		keep := directory{lid: d.lid}
		for _, g := range d.gids {
			if d.lid != lid || g != gid {
				keep.gids = append(keep.gids, g)
			}
		}
		if len(keep.gids) > 0 {
			out.dirs = append(out.dirs, keep)
		}
	}
	for _, r := range c.records {
		if !target(r) {
			out.records = append(out.records, r)
		}
	}
	return out
}
func equalOtherSettings(a, b container) bool {
	a, b = otherSettings(a), otherSettings(b)
	if !bytes.Equal(a.metadata, b.metadata) || len(a.dirs) != len(b.dirs) || len(a.records) != len(b.records) {
		return false
	}
	for i, d := range a.dirs {
		if d.lid != b.dirs[i].lid || !slices.Equal(d.gids, b.dirs[i].gids) {
			return false
		}
	}
	for i, r := range a.records {
		if r.lid != b.records[i].lid || r.gid != b.records[i].gid || !bytes.Equal(r.raw, b.records[i].raw) {
			return false
		}
	}
	return true
}

// mergeWhitelist accepts only the existing narrow whitelist-only input. Other
// settings come solely from the installed baseline, never from an upload.
func mergeWhitelist(baseline, incoming []byte) ([]byte, int, error) {
	if _, err := validatePackage(incoming); err != nil {
		return nil, 0, err
	}
	base, err := decodeContainer(baseline)
	if err != nil {
		return nil, 0, err
	}
	add, err := decodeContainer(incoming)
	if err != nil {
		return nil, 0, err
	}
	if !bytes.Equal(base.metadata, add.metadata) {
		return nil, 0, errors.New("local template metadata changed")
	}
	if len(add.records) != 1 || !target(add.records[0]) {
		return nil, 0, errors.New("not a whitelist-only input")
	}
	count := 0
	for _, r := range base.records {
		if target(r) {
			count++
			if r.tag != add.records[0].tag {
				return nil, 0, errors.New("stock whitelist has a different operator selector")
			}
		}
	}
	if count > 1 {
		return nil, 0, errors.New("multiple stock whitelist selectors cannot be replaced")
	}
	out := otherSettings(base)
	out.prefix = base.prefix
	found := false
	for i := range out.dirs {
		if out.dirs[i].lid == lid {
			out.dirs[i].gids = append(out.dirs[i].gids, gid)
			found = true
		}
	}
	if !found {
		out.dirs = append(out.dirs, directory{lid: lid, gids: []uint32{gid}})
	}
	preserved := len(out.records)
	out.records = append(out.records, add.records[0])
	blob, err := encodeContainer(out)
	if err != nil {
		return nil, 0, err
	}
	check, err := decodeContainer(blob)
	if err != nil {
		return nil, 0, err
	}
	if !equalOtherSettings(base, check) {
		return nil, 0, errors.New("non-whitelist settings did not survive the merge")
	}
	return blob, preserved, nil
}

// installedInfo extracts only the owned target for the existing strict parser.
// The complete container's digest, not this projection, binds the receipt.
func installedInfo(b []byte) (PackageInfo, error) {
	if info, err := validatePackage(b); err == nil {
		return info, nil
	}
	c, err := decodeContainer(b)
	if err != nil {
		return PackageInfo{}, err
	}
	var rs []nvRecord
	for _, r := range c.records {
		if target(r) {
			rs = append(rs, r)
		}
	}
	if len(rs) != 1 {
		return PackageInfo{}, errors.New("not a unique whitelist target")
	}
	one := container{prefix: c.prefix, metadata: c.metadata, dirs: []directory{{lid: lid, gids: []uint32{gid}}}, records: rs}
	blob, err := encodeContainer(one)
	if err != nil {
		return PackageInfo{}, err
	}
	info, err := validatePackage(blob)
	if err != nil {
		return info, err
	}
	sum := sha256.Sum256(b)
	info.SHA256 = hex.EncodeToString(sum[:])
	info.Bytes = len(b)
	info.ItemCount = len(c.records)
	info.PreservedRecords = len(c.records) - 1
	return info, nil
}
