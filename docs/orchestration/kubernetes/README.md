<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# Deploy OneBucket on Kubernetes

OneBucket is a distributed object storage server. Each server pod needs stable network identity and persistent volumes, which Kubernetes provides through StatefulSets.

## OneBucket Deployment on Kubernetes

This repository contains a Helm chart for deploying OneBucket in standalone or distributed mode. Refer to the [OneBucket Helm chart documentation](../../../helm/onebucket/README.md) for details.

OneBucket has no chart repository, and until the first release its images (`onebusinessai/onebucket` and `onebusinessai/mc` on Docker Hub) are not published yet. Build the image from this repository (`docker build -t onebucket .`), push it to a registry your cluster can pull from, and install the chart from the `helm/onebucket` directory of your clone.

There is no OneBucket operator. The MinIO Operator is a separate upstream product that deploys upstream MinIO images; it is not part of OneBucket.

## Monitoring OneBucket in Kubernetes

OneBucket server exposes un-authenticated liveness endpoints so Kubernetes can natively identify unhealthy OneBucket containers; see the [healthcheck guide](../../metrics/healthcheck/README.md). OneBucket also exposes Prometheus compatible data on a different endpoint to enable Prometheus users to natively monitor their OneBucket deployments; see the [Prometheus guide](../../metrics/prometheus/README.md).

## Explore Further

- [OneBucket Erasure Code QuickStart Guide](../../erasure/README.md)
- [Kubernetes Documentation](https://kubernetes.io/docs/home/)
- [Helm package manager for kubernetes](https://helm.sh/)
