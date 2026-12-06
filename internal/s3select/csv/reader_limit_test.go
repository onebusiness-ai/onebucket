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

package csv

import (
	"bytes"
	"io"
	"strings"
	"testing"

	"github.com/minio/minio/internal/s3select/sql"
)

type zeroNoNewline struct{ read int64 }

func (z *zeroNoNewline) Read(p []byte) (int, error) {
	for i := range p {
		p[i] = 'a'
	}
	z.read += int64(len(p))
	return len(p), nil
}

// Input with no record delimiter must fail once the maximum record size is
// passed, instead of being buffered without limit (CVE-2026-39414).
func TestReadLineWithoutNewlineIsBounded(t *testing.T) {
	for _, header := range []string{"NONE", "USE"} {
		src := &zeroNoNewline{}
		args := ReaderArgs{
			FileHeaderInfo:       strings.ToLower(header),
			RecordDelimiter:      "\n",
			FieldDelimiter:       ",",
			QuoteCharacter:       `"`,
			QuoteEscapeCharacter: `"`,
			CommentCharacter:     "#",
			unmarshaled:          true,
		}
		r, err := NewReader(io.NopCloser(src), &args)
		if err == nil {
			var rec sql.Record
			for range 64 {
				if rec, err = r.Read(rec); err != nil {
					break
				}
			}
			r.Close()
		}
		if err == nil {
			t.Fatalf("header %s: expected an error for input without a record delimiter", header)
		}
		if src.read > 8*csvMaxLineSize {
			t.Fatalf("header %s: read %d bytes before failing, want at most %d", header, src.read, 8*csvMaxLineSize)
		}
	}
}

// A record just under the limit is still read.
func TestReadLongLineWithinLimit(t *testing.T) {
	line := strings.Repeat("b", csvMaxLineSize-csvSplitSize-4096)
	input := "x,y\n" + line + ",1\n"
	args := ReaderArgs{
		FileHeaderInfo:       none,
		RecordDelimiter:      "\n",
		FieldDelimiter:       ",",
		QuoteCharacter:       `"`,
		QuoteEscapeCharacter: `"`,
		CommentCharacter:     "#",
		unmarshaled:          true,
	}
	r, err := NewReader(io.NopCloser(bytes.NewReader([]byte(input))), &args)
	if err != nil {
		t.Fatal(err)
	}
	defer r.Close()
	n := 0
	var rec sql.Record
	for {
		rec, err = r.Read(rec)
		if err != nil {
			break
		}
		n++
	}
	if err != io.EOF {
		t.Fatalf("unexpected error: %v", err)
	}
	if n != 2 {
		t.Fatalf("read %d records, want 2", n)
	}
}
