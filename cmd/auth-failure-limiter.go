// Copyright (c) 2026 OneBucket contributors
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

package cmd

import (
	"net"
	"net/http"
	"strings"
	"sync"
	"time"
)

const (
	// Failed LDAP logins allowed for one username from one client address
	// within authFailureWindow.
	ldapAuthMaxFailuresPerUser = 5
	// Failed LDAP logins allowed from one client address, for any username,
	// within authFailureWindow.
	ldapAuthMaxFailuresPerAddr = 50

	authFailureWindow = time.Minute

	// Upper bound on tracked keys, so the table cannot be grown without limit.
	authFailureMaxKeys = 100000
)

// authFailureLimiter counts failed authentication attempts per key in a
// fixed window. It is local to one server process: in a cluster each node
// counts on its own.
type authFailureLimiter struct {
	mu      sync.Mutex
	window  time.Duration
	entries map[string]*authFailureEntry
	now     func() time.Time
}

type authFailureEntry struct {
	failures int
	limit    int
	start    time.Time
}

// authLimitKey is a key with the number of failures allowed for it.
type authLimitKey struct {
	key   string
	limit int
}

var globalLDAPAuthLimiter = newAuthFailureLimiter(authFailureWindow)

func newAuthFailureLimiter(window time.Duration) *authFailureLimiter {
	return &authFailureLimiter{
		window:  window,
		entries: make(map[string]*authFailureEntry),
		now:     time.Now,
	}
}

// blocked reports whether any of the keys has reached its limit in the
// current window.
func (l *authFailureLimiter) blocked(keys ...authLimitKey) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	now := l.now()
	for _, k := range keys {
		e, ok := l.entries[k.key]
		if !ok {
			continue
		}
		if now.Sub(e.start) >= l.window {
			delete(l.entries, k.key)
			continue
		}
		if e.failures >= k.limit {
			return true
		}
	}
	return false
}

// failed records one failed attempt against every key.
func (l *authFailureLimiter) failed(keys ...authLimitKey) {
	l.mu.Lock()
	defer l.mu.Unlock()
	now := l.now()
	if len(l.entries)+len(keys) > authFailureMaxKeys {
		for k, e := range l.entries {
			if now.Sub(e.start) >= l.window {
				delete(l.entries, k)
			}
		}
		if len(l.entries)+len(keys) > authFailureMaxKeys {
			// Still full of live entries: drop them all rather than stop
			// counting. This briefly forgets failures under a very wide
			// attack, which is preferable to unbounded memory.
			clear(l.entries)
		}
	}
	for _, k := range keys {
		e, ok := l.entries[k.key]
		if !ok || now.Sub(e.start) >= l.window {
			l.entries[k.key] = &authFailureEntry{failures: 1, limit: k.limit, start: now}
			continue
		}
		e.failures++
	}
}

// ldapAuthLimitKeys returns the limiter keys of an LDAP login attempt. The
// client address is the peer address of the connection, not a forwarded
// header, which the client could set to any value.
func ldapAuthLimitKeys(r *http.Request, username string) []authLimitKey {
	addr := r.RemoteAddr
	if host, _, err := net.SplitHostPort(addr); err == nil {
		addr = host
	}
	return []authLimitKey{
		{key: "addr\x00" + addr, limit: ldapAuthMaxFailuresPerAddr},
		{key: "user\x00" + addr + "\x00" + strings.ToLower(username), limit: ldapAuthMaxFailuresPerUser},
	}
}
