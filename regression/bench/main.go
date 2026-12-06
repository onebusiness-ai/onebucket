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

// Command bench is the load generator of the OneBucket regression suite.
//
// It measures PUT, GET, STAT, LIST, DELETE and a mixed workload against an
// S3 endpoint, for several object sizes, and writes the results as JSON for
// the report generator. It is configured through BENCH_* environment
// variables; see regression/README.md.
package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/json"
	"fmt"
	"io"
	"math"
	mrand "math/rand"
	"os"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/minio/minio-go/v7"
	"github.com/minio/minio-go/v7/pkg/credentials"
)

type latency struct {
	AvgMs float64 `json:"avg_ms"`
	P50Ms float64 `json:"p50_ms"`
	P90Ms float64 `json:"p90_ms"`
	P99Ms float64 `json:"p99_ms"`
	MaxMs float64 `json:"max_ms"`
}

type result struct {
	Workload    string   `json:"workload"`
	Operation   string   `json:"operation"`
	ObjectSize  int64    `json:"object_size"`
	SizeLabel   string   `json:"size_label"`
	Concurrency int      `json:"concurrency"`
	Seconds     float64  `json:"seconds"`
	Ops         int64    `json:"ops"`
	Errors      int64    `json:"errors"`
	Bytes       int64    `json:"bytes"`
	OpsPerSec   float64  `json:"ops_per_sec"`
	MiBPerSec   float64  `json:"mib_per_sec"`
	Latency     latency  `json:"latency"`
	TTFB        *latency `json:"ttfb,omitempty"`
	FirstError  string   `json:"first_error,omitempty"`
	Note        string   `json:"note,omitempty"`
}

type report struct {
	Endpoint    string    `json:"endpoint"`
	Started     time.Time `json:"started"`
	Finished    time.Time `json:"finished"`
	Duration    string    `json:"duration_per_workload"`
	Concurrency int       `json:"concurrency"`
	Sizes       []string  `json:"sizes"`
	MaxBytes    int64     `json:"max_bytes_per_size"`
	ClientCPUs  int       `json:"client_cpus"`
	Results     []result  `json:"results"`
}

// sample is one finished operation.
type sample struct {
	d, ttfb time.Duration
	bytes   int64
}

type opFunc func(ctx context.Context, worker int, seq int64) (bytes int64, ttfb time.Duration, err error)

func summarize(ds []time.Duration) latency {
	if len(ds) == 0 {
		return latency{}
	}
	sort.Slice(ds, func(i, j int) bool { return ds[i] < ds[j] })
	var sum time.Duration
	for _, d := range ds {
		sum += d
	}
	pct := func(p float64) float64 {
		i := int(math.Ceil(p*float64(len(ds)))) - 1
		if i < 0 {
			i = 0
		}
		return ms(ds[i])
	}
	return latency{AvgMs: ms(sum / time.Duration(len(ds))), P50Ms: pct(0.50), P90Ms: pct(0.90), P99Ms: pct(0.99), MaxMs: ms(ds[len(ds)-1])}
}

func ms(d time.Duration) float64 { return math.Round(float64(d)/float64(time.Millisecond)*100) / 100 }

// run executes op from `concurrency` workers until the duration passes, maxOps
// operations have started (when maxOps > 0), or stop reports true.
func run(name, opName string, size int64, concurrency int, dur time.Duration, maxOps int64, stop func() bool, op opFunc) result {
	ctx, cancel := context.WithTimeout(context.Background(), dur+2*time.Minute)
	defer cancel()
	var (
		wg       sync.WaitGroup
		seq      atomic.Int64
		errCount atomic.Int64
		firstErr atomic.Value
		perW     = make([][]sample, concurrency)
	)
	start := time.Now()
	deadline := start.Add(dur)
	for w := 0; w < concurrency; w++ {
		wg.Add(1)
		go func(w int) {
			defer wg.Done()
			for time.Now().Before(deadline) {
				if stop != nil && stop() {
					return
				}
				n := seq.Add(1)
				if maxOps > 0 && n > maxOps {
					return
				}
				t0 := time.Now()
				b, ttfb, err := op(ctx, w, n)
				if err != nil {
					errCount.Add(1)
					firstErr.CompareAndSwap(nil, err.Error())
					continue
				}
				perW[w] = append(perW[w], sample{d: time.Since(t0), ttfb: ttfb, bytes: b})
			}
		}(w)
	}
	wg.Wait()
	elapsed := time.Since(start)

	var ds, ttfbs []time.Duration
	var total int64
	for _, ss := range perW {
		for _, s := range ss {
			ds = append(ds, s.d)
			if s.ttfb > 0 {
				ttfbs = append(ttfbs, s.ttfb)
			}
			total += s.bytes
		}
	}
	r := result{
		Workload: name, Operation: opName, ObjectSize: size, SizeLabel: sizeLabel(size), Concurrency: concurrency,
		Seconds: math.Round(elapsed.Seconds()*100) / 100, Ops: int64(len(ds)), Errors: errCount.Load(), Bytes: total,
		OpsPerSec: math.Round(float64(len(ds))/elapsed.Seconds()*10) / 10,
		MiBPerSec: math.Round(float64(total)/(1<<20)/elapsed.Seconds()*10) / 10,
		Latency:   summarize(ds),
	}
	if len(ttfbs) > 0 {
		t := summarize(ttfbs)
		r.TTFB = &t
	}
	if e, ok := firstErr.Load().(string); ok {
		r.FirstError = e
	}
	fmt.Printf("%-10s %-7s %8s  %9.1f ops/s %9.1f MiB/s  p50 %8.2f ms  p99 %8.2f ms  ops %-7d errors %d\n",
		name, opName, r.SizeLabel, r.OpsPerSec, r.MiBPerSec, r.Latency.P50Ms, r.Latency.P99Ms, r.Ops, r.Errors)
	return r
}

func parseSize(s string) (int64, error) {
	s = strings.TrimSpace(s)
	for _, u := range []struct {
		suffix string
		mult   int64
	}{{"KiB", 1 << 10}, {"MiB", 1 << 20}, {"GiB", 1 << 30}, {"B", 1}} {
		if strings.HasSuffix(s, u.suffix) {
			n, err := strconv.ParseFloat(strings.TrimSuffix(s, u.suffix), 64)
			return int64(n * float64(u.mult)), err
		}
	}
	return strconv.ParseInt(s, 10, 64)
}

func sizeLabel(n int64) string {
	switch {
	case n == 0:
		return "-"
	case n >= 1<<30 && n%(1<<30) == 0:
		return fmt.Sprintf("%dGiB", n>>30)
	case n >= 1<<20 && n%(1<<20) == 0:
		return fmt.Sprintf("%dMiB", n>>20)
	case n >= 1<<10 && n%(1<<10) == 0:
		return fmt.Sprintf("%dKiB", n>>10)
	}
	return fmt.Sprintf("%dB", n)
}

func env(name, def string) string {
	if v := os.Getenv(name); v != "" {
		return v
	}
	return def
}

func fatal(err error, what string) {
	if err != nil {
		fmt.Fprintf(os.Stderr, "bench: %s: %v\n", what, err)
		os.Exit(1)
	}
}

// keySet is a concurrent set of object keys with random pick and removal.
type keySet struct {
	mu   sync.Mutex
	keys []string
}

func (k *keySet) add(key string) {
	k.mu.Lock()
	k.keys = append(k.keys, key)
	k.mu.Unlock()
}

func (k *keySet) pick(r *mrand.Rand) string {
	k.mu.Lock()
	defer k.mu.Unlock()
	if len(k.keys) == 0 {
		return ""
	}
	return k.keys[r.Intn(len(k.keys))]
}

func (k *keySet) take(r *mrand.Rand) string {
	k.mu.Lock()
	defer k.mu.Unlock()
	if len(k.keys) == 0 {
		return ""
	}
	i := r.Intn(len(k.keys))
	key := k.keys[i]
	k.keys[i] = k.keys[len(k.keys)-1]
	k.keys = k.keys[:len(k.keys)-1]
	return key
}

func (k *keySet) snapshot() []string {
	k.mu.Lock()
	defer k.mu.Unlock()
	return append([]string(nil), k.keys...)
}

func main() {
	endpoint := env("BENCH_ENDPOINT", "lb:9000")
	dur, err := time.ParseDuration(env("BENCH_DURATION", "15s"))
	fatal(err, "BENCH_DURATION")
	concurrency, err := strconv.Atoi(env("BENCH_CONCURRENCY", "16"))
	fatal(err, "BENCH_CONCURRENCY")
	maxBytes, err := parseSize(env("BENCH_MAX_BYTES", "1GiB"))
	fatal(err, "BENCH_MAX_BYTES")
	var sizes []int64
	var labels []string
	for _, s := range strings.Split(env("BENCH_SIZES", "4KiB,1MiB,16MiB"), ",") {
		n, err := parseSize(s)
		fatal(err, "BENCH_SIZES")
		sizes = append(sizes, n)
		labels = append(labels, sizeLabel(n))
	}
	output := env("BENCH_OUTPUT", "bench.json")

	client, err := minio.New(endpoint, &minio.Options{
		Creds:  credentials.NewStaticV4(env("BENCH_ACCESS_KEY", ""), env("BENCH_SECRET_KEY", ""), ""),
		Secure: env("BENCH_SECURE", "false") == "true",
	})
	fatal(err, "client")

	ctx := context.Background()
	bucket := fmt.Sprintf("rt-bench-%d", time.Now().Unix())
	fatal(client.MakeBucket(ctx, bucket, minio.MakeBucketOptions{}), "create bucket")

	rep := report{Endpoint: endpoint, Started: time.Now().UTC(), Duration: dur.String(), Concurrency: concurrency,
		Sizes: labels, MaxBytes: maxBytes, ClientCPUs: runtime.NumCPU()}
	rngs := make([]*mrand.Rand, concurrency)
	for i := range rngs {
		rngs[i] = mrand.New(mrand.NewSource(int64(i) + time.Now().UnixNano()))
	}
	fmt.Printf("endpoint %s, %d workers, %s per workload, sizes %s\n\n", endpoint, concurrency, dur, strings.Join(labels, ","))

	put := func(key string, payload []byte) opFunc {
		return func(ctx context.Context, w int, n int64) (int64, time.Duration, error) {
			k := key
			if k == "" {
				return 0, 0, nil
			}
			_, err := client.PutObject(ctx, bucket, fmt.Sprintf("%s/w%02d-%08d", k, w, n), bytes.NewReader(payload), int64(len(payload)),
				minio.PutObjectOptions{ContentType: "application/octet-stream", SendContentMd5: false, DisableContentSha256: true})
			return int64(len(payload)), 0, err
		}
	}
	get := func(ctx context.Context, key string) (int64, time.Duration, error) {
		t0 := time.Now()
		obj, err := client.GetObject(ctx, bucket, key, minio.GetObjectOptions{})
		if err != nil {
			return 0, 0, err
		}
		defer obj.Close()
		first := make([]byte, 1)
		n1, err := io.ReadFull(obj, first)
		if err != nil {
			return 0, 0, err
		}
		ttfb := time.Since(t0)
		n, err := io.Copy(io.Discard, obj)
		return n + int64(n1), ttfb, err
	}

	for _, size := range sizes {
		payload := make([]byte, size)
		_, _ = rand.Read(payload)
		prefix := "size-" + sizeLabel(size)
		keys := &keySet{}
		var written atomic.Int64

		// PUT: unique keys, stops early once the byte budget for this size is used.
		putOp := put(prefix, payload)
		r := run("single", "PUT", size, concurrency, dur, 0, func() bool { return written.Load() >= maxBytes },
			func(ctx context.Context, w int, n int64) (int64, time.Duration, error) {
				b, t, err := putOp(ctx, w, n)
				if err == nil {
					written.Add(b)
					keys.add(fmt.Sprintf("%s/w%02d-%08d", prefix, w, n))
				}
				return b, t, err
			})
		if written.Load() >= maxBytes {
			r.Note = "stopped at the byte budget"
		}
		rep.Results = append(rep.Results, r)

		rep.Results = append(rep.Results, run("single", "GET", size, concurrency, dur, 0, nil,
			func(ctx context.Context, w int, _ int64) (int64, time.Duration, error) {
				return get(ctx, keys.pick(rngs[w]))
			}))

		rep.Results = append(rep.Results, run("single", "STAT", size, concurrency, dur, 0, nil,
			func(ctx context.Context, w int, _ int64) (int64, time.Duration, error) {
				_, err := client.StatObject(ctx, bucket, keys.pick(rngs[w]), minio.StatObjectOptions{})
				return 0, 0, err
			}))

		if size == sizes[0] {
			// LIST: one operation is a full recursive listing of this size's prefix.
			var listed atomic.Int64
			lr := run("single", "LIST", size, 4, dur, 0, nil, func(ctx context.Context, _ int, _ int64) (int64, time.Duration, error) {
				for o := range client.ListObjects(ctx, bucket, minio.ListObjectsOptions{Prefix: prefix + "/", Recursive: true}) {
					if o.Err != nil {
						return 0, 0, o.Err
					}
					listed.Add(1)
				}
				return 0, 0, nil
			})
			lr.Note = fmt.Sprintf("each operation lists all %d objects; %.0f objects/s", len(keys.snapshot()), float64(listed.Load())/lr.Seconds)
			rep.Results = append(rep.Results, lr)

			// MIXED: 45% GET, 30% STAT, 15% PUT, 10% DELETE over the same objects.
			var mu sync.Mutex
			mixed := map[string][]time.Duration{}
			mixedStart := time.Now()
			mr := run("mixed", "ALL", size, concurrency, dur, 0, nil, func(ctx context.Context, w int, n int64) (int64, time.Duration, error) {
				t0 := time.Now()
				p := rngs[w].Intn(100)
				var b int64
				var err error
				var name string
				switch {
				case p < 45:
					name = "GET"
					b, _, err = get(ctx, keys.pick(rngs[w]))
				case p < 75:
					name = "STAT"
					_, err = client.StatObject(ctx, bucket, keys.pick(rngs[w]), minio.StatObjectOptions{})
				case p < 90:
					name = "PUT"
					key := fmt.Sprintf("%s/mixed-w%02d-%08d", prefix, w, n)
					_, err = client.PutObject(ctx, bucket, key, bytes.NewReader(payload), size, minio.PutObjectOptions{DisableContentSha256: true})
					if err == nil {
						keys.add(key)
						b = size
					}
				default:
					name = "DELETE"
					if key := keys.take(rngs[w]); key != "" {
						err = client.RemoveObject(ctx, bucket, key, minio.RemoveObjectOptions{})
					}
				}
				if err != nil {
					// A GET or STAT can race with a DELETE of the same key; that is not a server error.
					if minio.ToErrorResponse(err).Code == "NoSuchKey" {
						err = nil
					} else {
						return 0, 0, err
					}
				}
				mu.Lock()
				mixed[name] = append(mixed[name], time.Since(t0))
				mu.Unlock()
				return b, 0, nil
			})
			mixedElapsed := time.Since(mixedStart).Seconds()
			mr.Note = "45% GET, 30% STAT, 15% PUT, 10% DELETE"
			rep.Results = append(rep.Results, mr)
			for _, name := range []string{"GET", "STAT", "PUT", "DELETE"} {
				ds := mixed[name]
				rep.Results = append(rep.Results, result{Workload: "mixed", Operation: name, ObjectSize: size, SizeLabel: sizeLabel(size),
					Concurrency: concurrency, Seconds: math.Round(mixedElapsed*100) / 100, Ops: int64(len(ds)),
					OpsPerSec: math.Round(float64(len(ds))/mixedElapsed*10) / 10, Latency: summarize(ds)})
			}
		}

		// DELETE: remove every object of this size, each once.
		all := keys.snapshot()
		rep.Results = append(rep.Results, run("single", "DELETE", size, concurrency, 10*time.Minute, int64(len(all)), nil,
			func(ctx context.Context, _ int, n int64) (int64, time.Duration, error) {
				return 0, 0, client.RemoveObject(ctx, bucket, all[n-1], minio.RemoveObjectOptions{})
			}))
		fmt.Println()
	}

	_ = client.RemoveBucket(ctx, bucket)
	rep.Finished = time.Now().UTC()
	buf, err := json.MarshalIndent(rep, "", " ")
	fatal(err, "encode")
	fatal(os.MkdirAll(dirOf(output), 0o755), "output directory")
	fatal(os.WriteFile(output, buf, 0o644), "write "+output)
	fmt.Println("results written to", output)
}

func dirOf(p string) string {
	if i := strings.LastIndex(p, "/"); i > 0 {
		return p[:i]
	}
	return "."
}
