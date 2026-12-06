import gzip
import json

from lib.util import expect_error

AREA = "S3 Select"

CSV = "name,city,amount\nalice,Paris,10\nbob,Berlin,25\ncarol,Paris,40\ndave,Rome,5\n"


def _select(s3, bucket, key, expression, input_ser, output_ser=None):
    resp = s3.select_object_content(Bucket=bucket, Key=key, ExpressionType="SQL", Expression=expression,
                                    InputSerialization=input_ser, OutputSerialization=output_ser or {"CSV": {}})
    out, stats = b"", None
    for event in resp["Payload"]:
        if "Records" in event:
            out += event["Records"]["Payload"]
        if "Stats" in event:
            stats = event["Stats"]["Details"]
    return out.decode(), stats


def test_csv_filter(s3, bucket):
    """SELECT with a WHERE clause over CSV with a header row"""
    s3.put_object(Bucket=bucket, Key="d.csv", Body=CSV.encode())
    out, stats = _select(s3, bucket, "d.csv", "select s.name, s.amount from s3object s where s.city = 'Paris'",
                         {"CSV": {"FileHeaderInfo": "USE"}})
    assert out == "alice,10\ncarol,40\n"
    assert stats["BytesScanned"] == len(CSV)


def test_csv_aggregates(s3, bucket):
    """COUNT, SUM, MIN and MAX with a numeric cast"""
    s3.put_object(Bucket=bucket, Key="d.csv", Body=CSV.encode())
    out, _ = _select(s3, bucket, "d.csv",
                     "select count(*), sum(cast(s.amount as int)), min(cast(s.amount as int)), max(cast(s.amount as int)) from s3object s",
                     {"CSV": {"FileHeaderInfo": "USE"}})
    assert out.strip() == "4,80,5,40"


def test_csv_positional_columns_and_limit(s3, bucket):
    """Positional columns, a custom delimiter and LIMIT"""
    s3.put_object(Bucket=bucket, Key="p.csv", Body=b"1|one\n2|two\n3|three\n")
    out, _ = _select(s3, bucket, "p.csv", "select s._2 from s3object s limit 2",
                     {"CSV": {"FileHeaderInfo": "NONE", "FieldDelimiter": "|"}})
    assert out == "one\ntwo\n"


def test_json_lines(s3, bucket):
    """SELECT over JSON lines with JSON output"""
    lines = "\n".join(json.dumps({"id": i, "tags": {"kind": "even" if i % 2 == 0 else "odd"}}) for i in range(10))
    s3.put_object(Bucket=bucket, Key="d.json", Body=lines.encode())
    out, _ = _select(s3, bucket, "d.json", "select s.id from s3object s where s.tags.kind = 'even' and s.id > 3",
                     {"JSON": {"Type": "LINES"}}, {"JSON": {}})
    assert [json.loads(l)["id"] for l in out.strip().splitlines()] == [4, 6, 8]


def test_gzip_input(s3, bucket):
    """SELECT over a gzip-compressed CSV"""
    s3.put_object(Bucket=bucket, Key="d.csv.gz", Body=gzip.compress(CSV.encode()))
    out, _ = _select(s3, bucket, "d.csv.gz", "select count(*) from s3object",
                     {"CSV": {"FileHeaderInfo": "USE"}, "CompressionType": "GZIP"})
    assert out.strip() == "4"


def test_string_functions_and_like(s3, bucket):
    """String functions and LIKE"""
    s3.put_object(Bucket=bucket, Key="d.csv", Body=CSV.encode())
    out, _ = _select(s3, bucket, "d.csv", "select upper(s.name), char_length(s.city) from s3object s where s.name like '%o%'",
                     {"CSV": {"FileHeaderInfo": "USE"}})
    assert out == "BOB,6\nCAROL,5\n"


def test_invalid_sql_is_rejected(s3, bucket):
    """Invalid SQL returns an error"""
    s3.put_object(Bucket=bucket, Key="d.csv", Body=CSV.encode())
    with expect_error():
        _select(s3, bucket, "d.csv", "selec nonsense frm", {"CSV": {"FileHeaderInfo": "USE"}})


def test_oversized_record_is_rejected(s3, bucket):
    """A CSV with no record delimiter fails instead of being read into memory (CVE-2026-39414)"""
    s3.put_object(Bucket=bucket, Key="nonl.csv.gz", Body=gzip.compress(b"a" * (64 * 1024 * 1024), compresslevel=1))
    try:
        out, _ = _select(s3, bucket, "nonl.csv.gz", "select count(*) from s3object",
                         {"CSV": {"FileHeaderInfo": "NONE"}, "CompressionType": "GZIP"})
    except Exception as e:
        assert "CSV" in str(e) or "parsing" in str(e).lower() or "InternalError" in str(e), str(e)
        return
    raise AssertionError("query over a 64 MiB record succeeded: %r" % out[:100])
