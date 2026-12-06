// Copyright (c) 2015-2021 MinIO, Inc.
//
// This file is part of MinIO Object Storage stack
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Affero General Public License for more details.
//
// You should have received a copy of the GNU Affero General Public License
// along with this program.  If not, see <http://www.gnu.org/licenses/>.

// Originally from https://github.com/gorilla/handlers with following license
// https://raw.githubusercontent.com/gorilla/handlers/master/LICENSE, forked
// and heavily modified for MinIO's internal needs.

package handlers

import (
	"crypto/rand"
	"crypto/subtle"
	"encoding/hex"
	"fmt"
	"net"
	"net/http"
	"regexp"
	"strings"
	"sync"

	"github.com/minio/minio/internal/config"
	"github.com/minio/pkg/v3/env"
)

var (
	// De-facto standard header keys.
	xForwardedFor    = http.CanonicalHeaderKey("X-Forwarded-For")
	xForwardedHost   = http.CanonicalHeaderKey("X-Forwarded-Host")
	xForwardedPort   = http.CanonicalHeaderKey("X-Forwarded-Port")
	xForwardedProto  = http.CanonicalHeaderKey("X-Forwarded-Proto")
	xForwardedScheme = http.CanonicalHeaderKey("X-Forwarded-Scheme")
	xRealIP          = http.CanonicalHeaderKey("X-Real-IP")
)

var (
	// RFC7239 defines a new "Forwarded: " header designed to replace the
	// existing use of X-Forwarded-* headers.
	// e.g. Forwarded: for=192.0.2.60;proto=https;by=203.0.113.43
	forwarded = http.CanonicalHeaderKey("Forwarded")
	// Allows for a sub-match of the first value after 'for=' to the next
	// comma, semi-colon or space. The match is case-insensitive.
	forRegex = regexp.MustCompile(`(?i)(?:for=)([^(;|,| )]+)(.*)`)
	// Allows for a sub-match for the first instance of scheme (http|https)
	// prefixed by 'proto='. The match is case-insensitive.
	protoRegex = regexp.MustCompile(`(?i)^(;|,| )+(?:proto=)(https|http)`)
)

// Used to disable all processing of the X-Forwarded-For header in source IP discovery.
var enableXFFHeader = env.Get("_ONEBUCKET_API_XFF_HEADER", config.EnableOn) == config.EnableOn

// GetSourceScheme retrieves the scheme from the X-Forwarded-Proto and RFC7239
// Forwarded headers (in that order).
func GetSourceScheme(r *http.Request) string {
	var scheme string

	// Retrieve the scheme from X-Forwarded-Proto.
	if proto := r.Header.Get(xForwardedProto); proto != "" {
		scheme = strings.ToLower(proto)
	} else if proto = r.Header.Get(xForwardedScheme); proto != "" {
		scheme = strings.ToLower(proto)
	} else if proto := r.Header.Get(forwarded); proto != "" {
		// match should contain at least two elements if the protocol was
		// specified in the Forwarded header. The first element will always be
		// the 'for=', which we ignore, subsequently we proceed to look for
		// 'proto=' which should precede right after `for=` if not
		// we simply ignore the values and return empty. This is in line
		// with the approach we took for returning first ip from multiple
		// params.
		if match := forRegex.FindStringSubmatch(proto); len(match) > 1 {
			if match = protoRegex.FindStringSubmatch(match[2]); len(match) > 1 {
				scheme = strings.ToLower(match[2])
			}
		}
	}

	return scheme
}

// GetSourceIPFromHeaders retrieves the IP from the X-Forwarded-For, X-Real-IP
// and RFC7239 Forwarded headers (in that order)
func GetSourceIPFromHeaders(r *http.Request) string {
	var addr string

	if enableXFFHeader {
		if fwd := r.Header.Get(xForwardedFor); fwd != "" {
			// Each proxy appends the address it received the request from, so
			// the list reads client, proxy1, proxy2 and anything a client sent
			// itself is on the left. Walk from the right past the trusted
			// proxies; the first other address is the client as seen by a
			// proxy we trust.
			addr = clientFromForwardedFor(fwd)
		}
	}

	if addr == "" {
		if fwd := r.Header.Get(xRealIP); fwd != "" {
			// X-Real-IP should only contain one IP address (the client making the
			// request).
			addr = fwd
		} else if fwd := r.Header.Get(forwarded); fwd != "" {
			// match should contain at least two elements if the protocol was
			// specified in the Forwarded header. The first element will always be
			// the 'for=' capture, which we ignore. In the case of multiple IP
			// addresses (for=8.8.8.8, 8.8.4.4, 172.16.1.20 is valid) we only
			// extract the first, which should be the client IP.
			if match := forRegex.FindStringSubmatch(fwd); len(match) > 1 {
				// IPv6 addresses in Forwarded headers are quoted-strings. We strip
				// these quotes.
				addr = strings.Trim(match[1], `"`)
			}
		}
	}

	return addr
}

// GetSourceIPRaw retrieves the IP from the request headers
// and falls back to r.RemoteAddr when necessary.
// however returns without bracketing.
//
// The headers are honoured only when the request arrives from a trusted proxy
// (see SetTrustedProxies) or from this process itself (see ForwardToken).
// From any other peer they are ignored, because the
// client can set them to any value, and the address is used in access policy
// conditions (aws:SourceIp), in audit logs and in notifications.
func GetSourceIPRaw(r *http.Request) string {
	var addr string
	if isTrustedForwarder(r) {
		addr = GetSourceIPFromHeaders(r)
	}
	if addr == "" {
		addr = r.RemoteAddr
	}

	// Default to remote address if headers not set.
	raddr, _, _ := net.SplitHostPort(addr)
	if raddr == "" {
		return addr
	}
	return raddr
}

// GetSourceIP retrieves the IP from the request headers
// and falls back to r.RemoteAddr when necessary.
func GetSourceIP(r *http.Request) string {
	addr := GetSourceIPRaw(r)
	if strings.ContainsRune(addr, ':') {
		return "[" + addr + "]"
	}
	return addr
}

// EnvTrustedProxies names the proxies whose forwarding headers are honoured:
// a comma-separated list of IP addresses and CIDR ranges.
const EnvTrustedProxies = "ONEBUCKET_API_TRUSTED_PROXIES"

var (
	trustedProxiesMu   sync.RWMutex
	trustedProxies     []*net.IPNet
	trustedProxiesOnce sync.Once
)

// ParseTrustedProxies parses a comma-separated list of IP addresses and CIDR
// ranges.
func ParseTrustedProxies(list string) ([]*net.IPNet, error) {
	var nets []*net.IPNet
	for _, item := range strings.Split(list, ",") {
		item = strings.TrimSpace(item)
		if item == "" {
			continue
		}
		if !strings.Contains(item, "/") {
			ip := net.ParseIP(item)
			if ip == nil {
				return nil, fmt.Errorf("invalid trusted proxy address %q", item)
			}
			bits := 128
			if ip.To4() != nil {
				bits = 32
			}
			item = fmt.Sprintf("%s/%d", ip.String(), bits)
		}
		_, n, err := net.ParseCIDR(item)
		if err != nil {
			return nil, fmt.Errorf("invalid trusted proxy range %q", item)
		}
		nets = append(nets, n)
	}
	return nets, nil
}

// SetTrustedProxies sets the proxies whose X-Forwarded-For, X-Real-IP and
// Forwarded headers are honoured. An empty list trusts none.
func SetTrustedProxies(list string) error {
	nets, err := ParseTrustedProxies(list)
	if err != nil {
		return err
	}
	trustedProxiesOnce.Do(func() {})
	trustedProxiesMu.Lock()
	trustedProxies = nets
	trustedProxiesMu.Unlock()
	return nil
}

func loadTrustedProxies() []*net.IPNet {
	// Read the environment on first use, unless SetTrustedProxies ran first.
	trustedProxiesOnce.Do(func() {
		if nets, err := ParseTrustedProxies(env.Get(EnvTrustedProxies, "")); err == nil {
			trustedProxiesMu.Lock()
			trustedProxies = nets
			trustedProxiesMu.Unlock()
		}
	})
	trustedProxiesMu.RLock()
	defer trustedProxiesMu.RUnlock()
	return trustedProxies
}

// ForwardTokenHeader carries ForwardToken on requests this process sends to
// its own S3 API on behalf of a client: the embedded console and the FTP and
// SFTP servers do that, and put the client's address in X-Forwarded-For.
const ForwardTokenHeader = "X-Onebucket-Forward-Token"

var (
	forwardToken     string
	forwardTokenOnce sync.Once
)

// ForwardToken returns a secret generated at process start. A request that
// carries it in ForwardTokenHeader was made by this process, so its
// forwarding headers are honoured.
func ForwardToken() string {
	forwardTokenOnce.Do(func() {
		var b [32]byte
		if _, err := rand.Read(b[:]); err != nil {
			panic(err) // no entropy: nothing sensible can run
		}
		forwardToken = hex.EncodeToString(b[:])
	})
	return forwardToken
}

// isTrustedForwarder reports whether the forwarding headers of r may be
// believed: it was sent by this process, or it arrives from a trusted proxy.
func isTrustedForwarder(r *http.Request) bool {
	if tok := r.Header.Get(ForwardTokenHeader); tok != "" &&
		subtle.ConstantTimeCompare([]byte(tok), []byte(ForwardToken())) == 1 {
		return true
	}
	return isTrustedProxy(r.RemoteAddr)
}

// TrustedSourceIP is GetSourceIPRaw for callers outside this module.
func TrustedSourceIP(r *http.Request) string { return GetSourceIPRaw(r) }

// isTrustedProxy reports whether addr, an address with or without a port, is
// a trusted proxy.
func isTrustedProxy(addr string) bool {
	nets := loadTrustedProxies()
	if len(nets) == 0 {
		return false
	}
	addr = strings.TrimSpace(addr)
	if host, _, err := net.SplitHostPort(addr); err == nil {
		addr = host
	}
	ip := net.ParseIP(strings.Trim(addr, "[]"))
	if ip == nil {
		return false
	}
	for _, n := range nets {
		if n.Contains(ip) {
			return true
		}
	}
	return false
}

// clientFromForwardedFor returns the rightmost address of an X-Forwarded-For
// value that is not a trusted proxy, or the leftmost address when every
// entry is one.
func clientFromForwardedFor(fwd string) string {
	parts := strings.Split(fwd, ",")
	for i := len(parts) - 1; i >= 0; i-- {
		p := strings.TrimSpace(parts[i])
		if p == "" {
			continue
		}
		if !isTrustedProxy(p) {
			return p
		}
	}
	return strings.TrimSpace(parts[0])
}
