<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# Bucket Quota Configuration Quickstart Guide


Buckets can be configured to have `Hard` quota - it disallows writes to the bucket after configured quota limit is reached.

## Prerequisites

- Install OneBucket - [OneBucket Quickstart Guide](../../../README.md).
- [Use `mc` with OneBucket Server](../../../modules/mc/README.md)

## Set bucket quota configuration

### Set a hard quota of 1GB for a bucket `mybucket` on OneBucket object storage

```sh
mc admin bucket quota myminio/mybucket --hard 1gb
```

### Verify the quota configured on `mybucket` on OneBucket

```sh
mc admin bucket quota myminio/mybucket
```

### Clear bucket quota configuration for `mybucket` on OneBucket

```sh
mc admin bucket quota myminio/mybucket --clear
```
