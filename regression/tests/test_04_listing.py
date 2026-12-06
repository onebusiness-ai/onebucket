import pytest

AREA = "Listing"


@pytest.fixture
def tree(s3, bucket):
    keys = ["a.txt", "b.txt", "docs/one.txt", "docs/two.txt", "docs/sub/three.txt", "img/x.png", "img/y.png", "zzz"]
    for k in keys:
        s3.put_object(Bucket=bucket, Key=k, Body=k.encode())
    return bucket, sorted(keys)


def test_list_v2_all(s3, tree):
    """ListObjectsV2 returns every key in order"""
    bucket, keys = tree
    resp = s3.list_objects_v2(Bucket=bucket)
    assert [o["Key"] for o in resp["Contents"]] == keys
    assert resp["KeyCount"] == len(keys) and resp["IsTruncated"] is False


def test_list_v1_all(s3, tree):
    """ListObjects (v1) returns every key in order"""
    bucket, keys = tree
    assert [o["Key"] for o in s3.list_objects(Bucket=bucket)["Contents"]] == keys


def test_prefix(s3, tree):
    """Prefix filter"""
    bucket, _ = tree
    resp = s3.list_objects_v2(Bucket=bucket, Prefix="docs/")
    assert [o["Key"] for o in resp["Contents"]] == ["docs/one.txt", "docs/sub/three.txt", "docs/two.txt"]


def test_delimiter_common_prefixes(s3, tree):
    """Delimiter groups keys into common prefixes"""
    bucket, _ = tree
    resp = s3.list_objects_v2(Bucket=bucket, Delimiter="/")
    assert [o["Key"] for o in resp["Contents"]] == ["a.txt", "b.txt", "zzz"]
    assert [p["Prefix"] for p in resp["CommonPrefixes"]] == ["docs/", "img/"]
    resp = s3.list_objects_v2(Bucket=bucket, Prefix="docs/", Delimiter="/")
    assert [o["Key"] for o in resp["Contents"]] == ["docs/one.txt", "docs/two.txt"]
    assert [p["Prefix"] for p in resp["CommonPrefixes"]] == ["docs/sub/"]


def test_pagination_v2(s3, tree):
    """MaxKeys with continuation tokens walks the whole listing"""
    bucket, keys = tree
    seen, token = [], None
    while True:
        kw = {"Bucket": bucket, "MaxKeys": 3}
        if token:
            kw["ContinuationToken"] = token
        resp = s3.list_objects_v2(**kw)
        assert len(resp.get("Contents", [])) <= 3
        seen += [o["Key"] for o in resp.get("Contents", [])]
        if not resp["IsTruncated"]:
            break
        token = resp["NextContinuationToken"]
    assert seen == keys


def test_pagination_v1_marker(s3, tree):
    """v1 listing paginates with Marker"""
    bucket, keys = tree
    first = s3.list_objects(Bucket=bucket, MaxKeys=4)
    assert first["IsTruncated"] is True
    marker = first.get("NextMarker") or first["Contents"][-1]["Key"]
    second = s3.list_objects(Bucket=bucket, Marker=marker)
    assert [o["Key"] for o in first["Contents"]] + [o["Key"] for o in second["Contents"]] == keys


def test_start_after(s3, tree):
    """StartAfter skips keys up to and including the given one"""
    bucket, keys = tree
    resp = s3.list_objects_v2(Bucket=bucket, StartAfter="docs/two.txt")
    assert [o["Key"] for o in resp["Contents"]] == [k for k in keys if k > "docs/two.txt"]


def test_empty_listing(s3, bucket):
    """An empty bucket lists no keys"""
    resp = s3.list_objects_v2(Bucket=bucket)
    assert resp["KeyCount"] == 0 and "Contents" not in resp


def test_url_encoding_type(s3, bucket):
    """EncodingType=url returns keys that decode to the original"""
    key = "enc/space and+plus/é.txt"
    s3.put_object(Bucket=bucket, Key=key, Body=b"x")
    import urllib.parse
    resp = s3.list_objects_v2(Bucket=bucket, EncodingType="url")
    raw = resp["Contents"][0]["Key"]
    assert resp.get("EncodingType") == "url" and " " not in raw
    assert urllib.parse.unquote_plus(raw) == key


def test_fetch_owner(s3, bucket):
    """FetchOwner adds owner information"""
    s3.put_object(Bucket=bucket, Key="o", Body=b"x")
    resp = s3.list_objects_v2(Bucket=bucket, FetchOwner=True)
    assert "Owner" in resp["Contents"][0]


def test_large_listing_is_complete(s3, bucket):
    """A listing of 2,300 objects is complete and has no duplicates"""
    from concurrent.futures import ThreadPoolExecutor
    keys = ["many/%05d" % i for i in range(2300)]
    with ThreadPoolExecutor(32) as pool:
        list(pool.map(lambda k: s3.put_object(Bucket=bucket, Key=k, Body=b"x"), keys))
    seen = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="many/"):
        assert len(page.get("Contents", [])) <= 1000
        seen += [o["Key"] for o in page.get("Contents", [])]
    assert seen == keys


def test_listing_reflects_deletes(s3, bucket):
    """A deleted key disappears from the listing immediately"""
    for k in ("k1", "k2", "k3"):
        s3.put_object(Bucket=bucket, Key=k, Body=b"x")
    s3.delete_object(Bucket=bucket, Key="k2")
    assert [o["Key"] for o in s3.list_objects_v2(Bucket=bucket)["Contents"]] == ["k1", "k3"]
