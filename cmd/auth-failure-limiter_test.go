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
	"net/http"
	"testing"
	"time"
)

func TestAuthFailureLimiter(t *testing.T) {
	now := time.Unix(1000, 0)
	l := newAuthFailureLimiter(time.Minute)
	l.now = func() time.Time { return now }

	req := func(addr string) *http.Request { return &http.Request{RemoteAddr: addr} }
	alice := ldapAuthLimitKeys(req("10.0.0.1:5000"), "Alice")
	aliceOtherPort := ldapAuthLimitKeys(req("10.0.0.1:6000"), "alice")
	bob := ldapAuthLimitKeys(req("10.0.0.1:5000"), "bob")
	aliceElsewhere := ldapAuthLimitKeys(req("10.0.0.2:5000"), "alice")

	for i := range ldapAuthMaxFailuresPerUser {
		if l.blocked(alice...) {
			t.Fatalf("blocked after %d failures, limit is %d", i, ldapAuthMaxFailuresPerUser)
		}
		l.failed(alice...)
	}
	if !l.blocked(alice...) {
		t.Fatal("not blocked after reaching the per-user limit")
	}
	if !l.blocked(aliceOtherPort...) {
		t.Fatal("a new connection or a different case of the username escaped the limit")
	}
	if l.blocked(bob...) {
		t.Fatal("another user from the same address was blocked by the per-user limit")
	}
	if l.blocked(aliceElsewhere...) {
		t.Fatal("the same user from another address was blocked")
	}

	// Many usernames from one address reach the per-address limit.
	for i := ldapAuthMaxFailuresPerUser; i < ldapAuthMaxFailuresPerAddr; i++ {
		l.failed(ldapAuthLimitKeys(req("10.0.0.1:5000"), "user"+string(rune('a'+i%26))+string(rune('a'+i/26)))...)
	}
	if !l.blocked(bob...) {
		t.Fatal("address not blocked after reaching the per-address limit")
	}
	if l.blocked(aliceElsewhere...) {
		t.Fatal("another address was blocked")
	}

	// The window passes.
	now = now.Add(time.Minute)
	if l.blocked(alice...) || l.blocked(bob...) {
		t.Fatal("still blocked after the window passed")
	}
}
