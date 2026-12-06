<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# Deploy OneBucket on Docker Compose

Docker Compose allows defining and running single host, multi-container Docker applications.

With Compose, you use a Compose file to configure OneBucket services. Then, using a single command, you can create and launch all the Distributed OneBucket instances from your configuration. Distributed OneBucket instances will be deployed in multiple containers on the same host. This is a great way to set up development, testing, and staging environments, based on Distributed OneBucket.

## 1. Prerequisites

* Familiarity with [Docker Compose](https://docs.docker.com/compose/overview/).
* Docker installed on your machine. Download the relevant installer from [here](https://www.docker.com/community-edition#/download).
* A clone of this repository. Until the first release the OneBucket image (`onebusinessai/onebucket` on Docker Hub) is not published yet, so the Compose file builds the image from the source tree.

## 2. Run Distributed OneBucket on Docker Compose

The example consists of [docker-compose.yaml](docker-compose.yaml) and [nginx.conf](nginx.conf) in this directory. The Compose file builds the `onebucket` image from the repository root, so run the commands from this directory of your clone:

```sh
docker compose up --build
```

`docker stack deploy` cannot build images. To use the same file with Docker Swarm, build the image first from the repository root and make it available to every node, then deploy the stack:

```sh
docker build -t onebucket .
docker stack deploy --compose-file docs/orchestration/docker-compose/docker-compose.yaml onebucket
```

The distributed instances are now accessible on the host: the S3 API on port 9000 and the web console on port 9001. Open <http://127.0.0.1:9001/> in a browser. Here 4 OneBucket server instances are reverse proxied through Nginx load balancing.

### Notes

* The Compose file does not set root credentials, so the servers start with the well-known default credentials `minioadmin:minioadmin`. Uncomment and edit the `environment` section for anything beyond a local test.

* There are 4 distributed OneBucket instances created by default. You can add more OneBucket services (up to total 16) to your OneBucket Compose deployment. To add a service
  * Replicate a service definition and change the name of the new service appropriately.
  * Update the command section in each service.
  * Add a new OneBucket server instance to the upstream directive in the Nginx configuration file.

  Read more about distributed OneBucket [here](../../distributed/README.md).

### Explore Further

* [Overview of Docker Compose](https://docs.docker.com/compose/overview/)
* [OneBucket Docker Quickstart Guide](../../docker/README.md)
* [OneBucket Erasure Code QuickStart Guide](../../erasure/README.md)
