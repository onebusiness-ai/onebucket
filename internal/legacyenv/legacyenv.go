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

// Package legacyenv keeps deployments configured with the MINIO_*
// environment variable names working. OneBucket reads ONEBUCKET_* names
// only; this package copies every legacy variable to its new name before
// anything reads the environment.
package legacyenv

import (
	"os"
	"sort"
	"strings"
	"sync"
)

const (
	// Prefix is the prefix of every OneBucket environment variable.
	Prefix = "ONEBUCKET_"
	// LegacyPrefix is the prefix accepted for backward compatibility.
	LegacyPrefix = "MINIO_"
)

var (
	mu   sync.Mutex
	used = map[string]struct{}{}
)

// Importing this package is enough to have the legacy names applied before
// the importer's own package-level variables are initialised. That covers
// test binaries, which do not go through internal/init.
func init() {
	Apply()
}

// Canonical returns the ONEBUCKET_* name for a legacy MINIO_* or _MINIO_*
// name. The second result reports whether key was a legacy name.
func Canonical(key string) (string, bool) {
	if rest, ok := strings.CutPrefix(key, LegacyPrefix); ok {
		return Prefix + rest, true
	}
	if rest, ok := strings.CutPrefix(key, "_"+LegacyPrefix); ok {
		return "_" + Prefix + rest, true
	}
	return key, false
}

// Apply copies every legacy variable in the process environment to its
// ONEBUCKET_* name, unless that name is already set: when both are present
// the new name wins. The legacy variable itself is left untouched.
func Apply() {
	for _, kv := range os.Environ() {
		key, value, _ := strings.Cut(kv, "=")
		Set(key, value)
	}
}

// Set stores value under the canonical name of key. For a legacy key it
// does nothing when the canonical name is already set. It reports whether
// the environment was changed.
func Set(key, value string) bool {
	name, legacy := Canonical(key)
	if !legacy {
		return os.Setenv(key, value) == nil
	}
	if _, ok := os.LookupEnv(name); ok {
		return false
	}
	if os.Setenv(name, value) != nil {
		return false
	}
	mu.Lock()
	used[key] = struct{}{}
	mu.Unlock()
	return true
}

// Used returns the sorted legacy names that were copied to new names.
func Used() []string {
	mu.Lock()
	defer mu.Unlock()
	names := make([]string, 0, len(used))
	for name := range used {
		names = append(names, name)
	}
	sort.Strings(names)
	return names
}
