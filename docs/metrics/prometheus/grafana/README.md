<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# How to monitor OneBucket server with Grafana

[Grafana](https://grafana.com/) allows you to query, visualize, alert on and understand your metrics no matter where they are stored. Create, explore, and share dashboards with your team and foster a data driven culture.

## Prerequisites

- Prometheus and OneBucket configured as explained in [document here](../README.md).
- Grafana installed as explained [here](https://grafana.com/grafana/download).

## OneBucket Grafana Dashboard

Visualize OneBucket metrics with our official Grafana dashboard available on the [Grafana dashboard portal](https://grafana.com/grafana/dashboards/13502).

Refer to the dashboard [json file here](minio-dashboard.json).


Node level Replication metrics can be viewed in the Grafana dashboard using [json file here](replication/minio-replication-node.json)


Cluster level Replication metrics can be viewed in the Grafana dashboard using [json file here](replication/minio-replication-cluster.json)


Bucket metrics can be viewed in the Grafana dashboard using [json file here](bucket/minio-bucket.json)


Node metrics can be viewed in the Grafana dashboard using [json file here](node/minio-node.json)


Note: All these dashboards are provided as an example and need basis they should be customized as well as new graphs should be added.
