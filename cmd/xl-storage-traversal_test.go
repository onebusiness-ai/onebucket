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
	"context"
	"os"
	"path/filepath"
	"testing"
)

func TestHasDotDotSegment(t *testing.T) {
	for _, tc := range []struct {
		in   string
		want bool
	}{
		{"", false},
		{"bucket", false},
		{"bucket/object", false},
		{".minio.sys/multipart", false},
		{"a..b/c", false},
		{"a/..b/c", false},
		{"a/b../c", false},
		{"...", false},
		{"..", true},
		{"../etc", true},
		{"a/..", true},
		{"a/../b", true},
		{"/../a", true},
		{"a//../b", true},
	} {
		if got := hasDotDotSegment(tc.in); got != tc.want {
			t.Errorf("hasDotDotSegment(%q) = %v, want %v", tc.in, got, tc.want)
		}
	}
}

// A request that names a path outside the drive must be refused by every
// call, whichever argument carries the "..".
func TestXLStorageRejectsPathTraversal(t *testing.T) {
	disk, drivePath, err := newXLStorageTestSetup(t)
	if err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()

	// A file next to the drive, which a traversal would reach.
	outside := filepath.Join(filepath.Dir(drivePath), "outside-secret")
	if err := os.WriteFile(outside, []byte("secret"), 0o600); err != nil {
		t.Fatal(err)
	}
	defer os.Remove(outside)

	if err := disk.MakeVol(ctx, "bucket"); err != nil {
		t.Fatal(err)
	}
	if err := disk.WriteAll(ctx, "bucket", "dir/file", []byte("data")); err != nil {
		t.Fatal(err)
	}

	// CVE-2026-42600: traversal in the bucket, prefix or file of ReadMultiple.
	for name, req := range map[string]ReadMultipleReq{
		"bucket": {Bucket: "..", Files: []string{"outside-secret"}},
		"prefix": {Bucket: "bucket", Prefix: "../..", Files: []string{"outside-secret"}},
		"file":   {Bucket: "bucket", Files: []string{"../../outside-secret"}},
	} {
		resp := make(chan ReadMultipleResp, 4)
		err := disk.ReadMultiple(ctx, req, resp)
		if err != errInvalidArgument {
			t.Errorf("ReadMultiple with traversal in %s: got error %v, want %v", name, err, errInvalidArgument)
		}
		for r := range resp {
			if len(r.Data) > 0 {
				t.Errorf("ReadMultiple with traversal in %s returned data %q", name, r.Data)
			}
		}
	}

	// A well-formed request still works.
	resp := make(chan ReadMultipleResp, 4)
	if err := disk.ReadMultiple(ctx, ReadMultipleReq{Bucket: "bucket", Prefix: "dir", Files: []string{"file"}}, resp); err != nil {
		t.Fatalf("ReadMultiple of a valid file failed: %v", err)
	}
	got := 0
	for r := range resp {
		if string(r.Data) != "data" {
			t.Errorf("ReadMultiple returned %q, want %q", r.Data, "data")
		}
		got++
	}
	if got != 1 {
		t.Errorf("ReadMultiple returned %d results, want 1", got)
	}

	// The same class of request through other calls.
	if _, err := disk.ReadAll(ctx, "bucket", "../../outside-secret"); err != errInvalidArgument {
		t.Errorf("ReadAll: got %v, want %v", err, errInvalidArgument)
	}
	if _, err := disk.ReadAll(ctx, "bucket/../..", "outside-secret"); err != errInvalidArgument {
		t.Errorf("ReadAll with traversal in the volume: got %v, want %v", err, errInvalidArgument)
	}
	if _, err := disk.ReadXL(ctx, "bucket", "../../outside-secret", true); err != errInvalidArgument {
		t.Errorf("ReadXL: got %v, want %v", err, errInvalidArgument)
	}
	if err := disk.WriteAll(ctx, "bucket", "../../written-outside", []byte("x")); err != errInvalidArgument {
		t.Errorf("WriteAll: got %v, want %v", err, errInvalidArgument)
	}
	if _, err := os.Stat(filepath.Join(filepath.Dir(drivePath), "written-outside")); err == nil {
		t.Errorf("WriteAll created a file outside the drive")
	}
	if err := disk.Delete(ctx, "bucket", "../../outside-secret", DeleteOptions{}); err != errInvalidArgument {
		t.Errorf("Delete: got %v, want %v", err, errInvalidArgument)
	}
	if err := disk.RenameFile(ctx, "bucket", "dir/file", "bucket", "../../moved-outside"); err != errInvalidArgument {
		t.Errorf("RenameFile: got %v, want %v", err, errInvalidArgument)
	}
	if err := disk.DeleteVersion(ctx, "bucket", "dir/file", FileInfo{DataDir: "../../.."}, false, DeleteOptions{}); err != errInvalidArgument {
		t.Errorf("DeleteVersion with traversal in the data dir: got %v, want %v", err, errInvalidArgument)
	}
	errs := disk.DeleteVersions(ctx, "bucket", []FileInfoVersions{{Name: "../../outside-secret", Versions: []FileInfo{{}}}}, DeleteOptions{})
	if len(errs) != 1 || errs[0] != errInvalidArgument {
		t.Errorf("DeleteVersions: got %v, want [%v]", errs, errInvalidArgument)
	}
	if _, err := os.Stat(outside); err != nil {
		t.Errorf("the file outside the drive was touched: %v", err)
	}
}
