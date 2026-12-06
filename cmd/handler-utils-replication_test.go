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
	"net/textproto"
	"net/url"
	"strings"
	"testing"

	xhttp "github.com/minio/minio/internal/http"
)

// Replication headers must become internal encryption metadata only on a
// replica write (CVE-2026-34204).
func TestExtractMetadataReplicationHeaders(t *testing.T) {
	newReq := func(replica bool) *http.Request {
		r := &http.Request{Header: http.Header{}, Form: url.Values{}}
		r.Header.Set("X-Minio-Replication-Server-Side-Encryption-Sealed-Key", "bogus-key")
		r.Header.Set("X-Minio-Replication-Server-Side-Encryption-Seal-Algorithm", "DAREv2-HMAC-SHA256")
		r.Header.Set("X-Minio-Replication-Server-Side-Encryption-Iv", "bogus-iv")
		r.Header.Set("X-Minio-Replication-Encrypted-Multipart", "")
		r.Header.Set("X-Minio-Replication-Actual-Object-Size", "1")
		r.Header.Set("X-Amz-Meta-Color", "blue")
		// The marker alone does not make a request a replica write.
		r.Header.Set(xhttp.MinIOSourceReplicationRequest, "true")
		if replica {
			r.Header.Set(xhttp.AmzBucketReplicationStatus, "REPLICA")
		}
		return r
	}
	hasInternal := func(m map[string]string) bool {
		for k := range m {
			if strings.HasPrefix(strings.ToLower(k), "x-minio-internal-") {
				return true
			}
		}
		return false
	}

	m, err := extractMetadataFromReq(t.Context(), newReq(false))
	if err != nil {
		t.Fatal(err)
	}
	if hasInternal(m) {
		t.Errorf("ordinary request produced internal metadata: %v", m)
	}
	if m["X-Amz-Meta-Color"] != "blue" {
		t.Errorf("user metadata lost: %v", m)
	}

	m, err = extractMetadataFromReq(t.Context(), newReq(true))
	if err != nil {
		t.Fatal(err)
	}
	if m["X-Minio-Internal-Server-Side-Encryption-Sealed-Key"] != "bogus-key" {
		t.Errorf("replica request lost its encryption metadata: %v", m)
	}

	// Sources that are never replica writes (POST form fields, archive
	// entries), even when they carry the replica status themselves.
	h := textproto.MIMEHeader(newReq(true).Header)
	m, err = extractMetadata(t.Context(), h)
	if err != nil {
		t.Fatal(err)
	}
	if hasInternal(m) {
		t.Errorf("non-request source produced internal metadata: %v", m)
	}
}
