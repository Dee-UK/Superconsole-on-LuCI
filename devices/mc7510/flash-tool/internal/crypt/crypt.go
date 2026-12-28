// Package crypt computes password hashes on the computer, so the password itself never
// reaches the modem. ZTE's side can only check MD5-crypt; OpenWrt's side gets SHA-512-crypt.
package crypt

import (
	"crypto/md5"
	"crypto/rand"
	"crypto/sha512"
	"fmt"
	"strings"
)

const alphabet = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

// Salt returns n random salt characters.
func Salt(n int) string {
	b := make([]byte, n)
	rand.Read(b) // never fails: crypto/rand stops the program instead
	for i := range b {
		b[i] = alphabet[b[i]&63]
	}
	return string(b)
}

// encode writes three bytes as n characters, lowest six bits first.
func encode(out *strings.Builder, a, b, c byte, n int) {
	v := uint(a)<<16 | uint(b)<<8 | uint(c)
	for ; n > 0; n-- {
		out.WriteByte(alphabet[v&63])
		v >>= 6
	}
}

// fill returns sum repeated to n bytes.
func fill(sum []byte, n int) []byte {
	out := make([]byte, 0, n+len(sum))
	for len(out) < n {
		out = append(out, sum...)
	}
	return out[:n]
}

// MD5 returns the "$1$" hash. The salt has at most eight characters.
func MD5(password, salt string) string {
	key := []byte(password)
	inner := md5.Sum([]byte(password + salt + password))
	h := md5.New()
	h.Write([]byte(password + "$1$" + salt))
	h.Write(fill(inner[:], len(key)))
	for n := len(key); n > 0; n >>= 1 {
		if n&1 == 1 {
			h.Write([]byte{0})
		} else {
			h.Write(key[:1])
		}
	}
	sum := h.Sum(nil)
	for i := range 1000 {
		h.Reset()
		if i&1 == 1 {
			h.Write(key)
		} else {
			h.Write(sum)
		}
		if i%3 != 0 {
			h.Write([]byte(salt))
		}
		if i%7 != 0 {
			h.Write(key)
		}
		if i&1 == 1 {
			h.Write(sum)
		} else {
			h.Write(key)
		}
		sum = h.Sum(nil)
	}
	out := &strings.Builder{}
	fmt.Fprintf(out, "$1$%s$", salt)
	for i := range 5 {
		last := i + 12
		if i == 4 {
			last = 5
		}
		encode(out, sum[i], sum[i+6], sum[last], 4)
	}
	encode(out, 0, 0, sum[11], 2)
	return out.String()
}

// SHA512 returns the "$6$rounds=N$" hash. The salt has at most sixteen characters.
func SHA512(password, salt string, rounds int) string {
	key := []byte(password)
	inner := sha512.Sum512([]byte(password + salt + password))
	h := sha512.New()
	h.Write([]byte(password + salt))
	h.Write(fill(inner[:], len(key)))
	for n := len(key); n > 0; n >>= 1 {
		if n&1 == 1 {
			h.Write(inner[:])
		} else {
			h.Write(key)
		}
	}
	sum := h.Sum(nil)
	h.Reset()
	for range len(key) {
		h.Write(key)
	}
	p := fill(h.Sum(nil), len(key))
	h.Reset()
	for range 16 + int(sum[0]) {
		h.Write([]byte(salt))
	}
	s := fill(h.Sum(nil), len(salt))
	for i := range rounds {
		h.Reset()
		if i&1 == 1 {
			h.Write(p)
		} else {
			h.Write(sum)
		}
		if i%3 != 0 {
			h.Write(s)
		}
		if i%7 != 0 {
			h.Write(p)
		}
		if i&1 == 1 {
			h.Write(sum)
		} else {
			h.Write(p)
		}
		sum = h.Sum(nil)
	}
	out := &strings.Builder{}
	fmt.Fprintf(out, "$6$rounds=%d$%s$", rounds, salt)
	a, b, c := 0, 21, 42
	for range 21 {
		encode(out, sum[a], sum[b], sum[c], 4)
		a, b, c = b+1, c+1, a+1
	}
	encode(out, 0, 0, sum[63], 2)
	return out.String()
}
