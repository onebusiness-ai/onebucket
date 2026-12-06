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

package legacyenv

import (
	"os"
	"testing"
)

func TestCanonical(t *testing.T) {
	for _, tc := range []struct {
		in, out string
		legacy  bool
	}{
		{"MINIO_ROOT_USER", "ONEBUCKET_ROOT_USER", true},
		{"_MINIO_DEBUG_NO_EXIT", "_ONEBUCKET_DEBUG_NO_EXIT", true},
		{"ONEBUCKET_ROOT_USER", "ONEBUCKET_ROOT_USER", false},
		{"CONSOLE_MINIO_SERVER", "CONSOLE_MINIO_SERVER", false},
		{"MINIO", "MINIO", false},
		{"PATH", "PATH", false},
	} {
		out, legacy := Canonical(tc.in)
		if out != tc.out || legacy != tc.legacy {
			t.Errorf("Canonical(%q) = %q, %v; want %q, %v", tc.in, out, legacy, tc.out, tc.legacy)
		}
	}
}

func TestApply(t *testing.T) {
	t.Setenv("MINIO_LEGACYENV_ONLY_OLD", "old")
	t.Setenv("MINIO_LEGACYENV_BOTH", "old")
	t.Setenv("ONEBUCKET_LEGACYENV_BOTH", "new")
	t.Setenv("MINIO_LEGACYENV_EMPTY", "")
	// Registered for cleanup; Apply is expected to set these.
	t.Setenv("ONEBUCKET_LEGACYENV_ONLY_OLD", "")
	os.Unsetenv("ONEBUCKET_LEGACYENV_ONLY_OLD")
	t.Setenv("ONEBUCKET_LEGACYENV_EMPTY", "x")
	os.Unsetenv("ONEBUCKET_LEGACYENV_EMPTY")

	Apply()

	if got := os.Getenv("ONEBUCKET_LEGACYENV_ONLY_OLD"); got != "old" {
		t.Errorf("legacy value was not copied: got %q", got)
	}
	if got := os.Getenv("ONEBUCKET_LEGACYENV_BOTH"); got != "new" {
		t.Errorf("new name must win when both are set: got %q", got)
	}
	if got, ok := os.LookupEnv("ONEBUCKET_LEGACYENV_EMPTY"); !ok || got != "" {
		t.Errorf("an empty legacy value must still be copied: got %q, set=%v", got, ok)
	}
	if got := os.Getenv("MINIO_LEGACYENV_ONLY_OLD"); got != "old" {
		t.Errorf("legacy variable must be left in place: got %q", got)
	}
	found := false
	for _, name := range Used() {
		if name == "MINIO_LEGACYENV_BOTH" {
			t.Errorf("a legacy name that lost to the new name must not be reported as used")
		}
		if name == "MINIO_LEGACYENV_ONLY_OLD" {
			found = true
		}
	}
	if !found {
		t.Errorf("Used() does not list the copied legacy name")
	}
}
