<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# OneBucket Server Throttling Guide

OneBucket server allows to throttle incoming requests:

- limit the number of active requests allowed across the cluster
- limit the wait duration for each request in the queue

These values are enabled using server's configuration or environment variables.

## Examples

### Configuring connection limit

If you have traditional spinning (hdd) drives, some applications with high concurrency might require OneBucket cluster to be tuned such that to avoid random I/O on the drives. The way to convert high concurrent I/O into a sequential I/O is by reducing the number of concurrent operations allowed per cluster. This allows OneBucket cluster to be operationally resilient to such workloads, while also making sure the drives are at optimal efficiency and responsive.

Example: Limit a OneBucket cluster to accept at max 1600 simultaneous S3 API requests across all nodes of the cluster.

```sh
export ONEBUCKET_API_REQUESTS_MAX=1600
export ONEBUCKET_ROOT_USER=your-access-key
export ONEBUCKET_ROOT_PASSWORD=your-secret-key
onebucket server http://server{1...8}/mnt/hdd{1...16}
```

or

```sh
mc admin config set myminio/ api requests_max=1600
mc admin service restart myminio/
```

> NOTE: A zero value of `requests_max` means OneBucket will automatically calculate requests based on available RAM size and that is the default behavior.

