<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# OneBucket Docker Quickstart Guide

The OneBucket image is published on Docker Hub as `onebusinessai/onebucket`. The examples below use an image named `onebucket` that you build yourself from this repository; to use the published image instead, replace `onebucket` with `onebusinessai/onebucket:1.0.0`.

## Prerequisites

Docker installed on your machine. Download the relevant installer from [here](https://www.docker.com/community-edition#/download).

## Build the image

From the root of this repository:

```sh
docker build -t onebucket .
```

This compiles the `onebucket` binary from the source tree and produces a local image tagged `onebucket`. The image contains the server only; it does not include the `mc` client. The image entrypoint accepts both `onebucket server ...` and, for compatibility with existing compose files, `minio server ...`.

## Run Standalone OneBucket on Docker

*Note*: Standalone OneBucket is intended for early development and evaluation. For production clusters, deploy a [distributed](../distributed/README.md) OneBucket deployment.

OneBucket needs a persistent volume to store configuration and application data. For testing purposes, you can launch OneBucket by simply passing a directory (`/data` in the example below). This directory gets created in the container filesystem at the time of container start. But all the data is lost after container exits.

```sh
docker run \
  -p 9000:9000 \
  -p 9001:9001 \
  -e "ONEBUCKET_ROOT_USER=AKIAIOSFODNN7EXAMPLE" \
  -e "ONEBUCKET_ROOT_PASSWORD=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" \
  onebucket server /data --console-address ":9001"
```

To create a OneBucket container with persistent storage, you need to map local persistent directories from the host OS to virtual config. To do this, run the below commands

### GNU/Linux and macOS

```sh
mkdir -p ~/onebucket/data

docker run \
  -p 9000:9000 \
  -p 9001:9001 \
  --name onebucket1 \
  -v ~/onebucket/data:/data \
  -e "ONEBUCKET_ROOT_USER=AKIAIOSFODNN7EXAMPLE" \
  -e "ONEBUCKET_ROOT_PASSWORD=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" \
  onebucket server /data --console-address ":9001"
```

The command creates a new local directory `~/onebucket/data` in your user home directory. It then starts the OneBucket container with the `-v` argument to map the local path (`~/onebucket/data`) to the specified virtual container directory (`/data`). When OneBucket writes data to `/data`, that data is actually written to the local path `~/onebucket/data` where it can persist between container restarts.

### Windows

```sh
docker run \
  -p 9000:9000 \
  -p 9001:9001 \
  --name onebucket1 \
  -v D:\data:/data \
  -e "ONEBUCKET_ROOT_USER=AKIAIOSFODNN7EXAMPLE" \
  -e "ONEBUCKET_ROOT_PASSWORD=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" \
  onebucket server /data --console-address ":9001"
```

## Run Distributed OneBucket on Containers

To run a distributed deployment in containers on a single host, see the [Docker Compose example](../orchestration/docker-compose/README.md). For Kubernetes, see the [Kubernetes documentation](../orchestration/kubernetes/README.md).

## OneBucket Docker Tips

### OneBucket Custom Access and Secret Keys

If no credentials are set, the server starts with the well-known default credentials `minioadmin:minioadmin`. Always set your own root user and password as environment variables. OneBucket server also allows regular strings as access and secret keys.

#### GNU/Linux and macOS (custom access and secret keys)

```sh
docker run \
  -p 9000:9000 \
  -p 9001:9001 \
  --name onebucket1 \
  -e "ONEBUCKET_ROOT_USER=AKIAIOSFODNN7EXAMPLE" \
  -e "ONEBUCKET_ROOT_PASSWORD=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" \
  -v /mnt/data:/data \
  onebucket server /data --console-address ":9001"
```

#### Windows (custom access and secret keys)

```powershell
docker run \
  -p 9000:9000 \
  -p 9001:9001 \
  --name onebucket1 \
  -e "ONEBUCKET_ROOT_USER=AKIAIOSFODNN7EXAMPLE" \
  -e "ONEBUCKET_ROOT_PASSWORD=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" \
  -v D:\data:/data \
  onebucket server /data --console-address ":9001"
```

### Run OneBucket Docker as a regular user

Docker provides standardized mechanisms to run docker containers as non-root users.

#### GNU/Linux and macOS (regular user)

On Linux and macOS you can use `--user` to run the container as regular user.

> NOTE: make sure --user has write permission to *${HOME}/data* prior to using `--user`.

```sh
mkdir -p ${HOME}/data
docker run \
  -p 9000:9000 \
  -p 9001:9001 \
  --user $(id -u):$(id -g) \
  --name onebucket1 \
  -e "ONEBUCKET_ROOT_USER=AKIAIOSFODNN7EXAMPLE" \
  -e "ONEBUCKET_ROOT_PASSWORD=wJalrXUtnFEMIK7MDENGbPxRfiCYEXAMPLEKEY" \
  -v ${HOME}/data:/data \
  onebucket server /data --console-address ":9001"
```

#### Windows (regular user)

On windows you would need to use [Docker integrated windows authentication](https://success.docker.com/article/modernizing-traditional-dot-net-applications#integratedwindowsauthentication) and [Create a container with Active Directory Support](https://blogs.msdn.microsoft.com/containerstuff/2017/01/30/create-a-container-with-active-directory-support/)

> NOTE: make sure your AD/Windows user has write permissions to *D:\data* prior to using `credentialspec=`.

```powershell
docker run \
  -p 9000:9000 \
  -p 9001:9001 \
  --name onebucket1 \
  --security-opt "credentialspec=file://myuser.json"
  -e "ONEBUCKET_ROOT_USER=AKIAIOSFODNN7EXAMPLE" \
  -e "ONEBUCKET_ROOT_PASSWORD=wJalrXUtnFEMIK7MDENGbPxRfiCYEXAMPLEKEY" \
  -v D:\data:/data \
  onebucket server /data --console-address ":9001"
```

### OneBucket Custom Access and Secret Keys using Docker secrets

Instead of environment variables, you may pass the root user and password by creating them as [Docker secrets](https://docs.docker.com/engine/swarm/secrets/). OneBucket server also allows regular strings as access and secret keys.

```
echo "AKIAIOSFODNN7EXAMPLE" | docker secret create access_key -
echo "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" | docker secret create secret_key -
```

Create a OneBucket service using `docker service` to read from Docker secrets.

```
docker service create --name="onebucket-service" --secret="access_key" --secret="secret_key" onebucket server /data
```

Read more about `docker service` [here](https://docs.docker.com/engine/swarm/how-swarm-mode-works/services/)

#### OneBucket Custom Access and Secret Key files

To use other secret names follow the instructions above and replace `access_key` and `secret_key` with your custom names (e.g. `my_secret_key`,`my_custom_key`). Run your service with

```
docker service create --name="onebucket-service" \
  --secret="my_access_key" \
  --secret="my_secret_key" \
  --env="ONEBUCKET_ROOT_USER_FILE=my_access_key" \
  --env="ONEBUCKET_ROOT_PASSWORD_FILE=my_secret_key" \
  onebucket server /data
```

`ONEBUCKET_ROOT_USER_FILE` and `ONEBUCKET_ROOT_PASSWORD_FILE` also support custom absolute paths, in case Docker secrets are mounted to custom locations or other tools are used to mount secrets into the container. For example, HashiCorp Vault injects secrets to `/vault/secrets`. With the custom names above, set the environment variables to

```
ONEBUCKET_ROOT_USER_FILE=/vault/secrets/my_access_key
ONEBUCKET_ROOT_PASSWORD_FILE=/vault/secrets/my_secret_key
```

### Retrieving Container ID

To use Docker commands on a specific container, you need to know the `Container ID` for that container. To get the `Container ID`, run

```sh
docker ps -a
```

`-a` flag makes sure you get all the containers (Created, Running, Exited). Then identify the `Container ID` from the output.

### Starting and Stopping Containers

To start a stopped container, you can use the [`docker start`](https://docs.docker.com/engine/reference/commandline/start/) command.

```sh
docker start <container_id>
```

To stop a running container, you can use the [`docker stop`](https://docs.docker.com/engine/reference/commandline/stop/) command.

```sh
docker stop <container_id>
```

### OneBucket container logs

To access OneBucket logs, you can use the [`docker logs`](https://docs.docker.com/engine/reference/commandline/logs/) command.

```sh
docker logs <container_id>
```

### Monitor OneBucket Docker Container

To monitor the resources used by OneBucket container, you can use the [`docker stats`](https://docs.docker.com/engine/reference/commandline/stats/) command.

```sh
docker stats <container_id>
```

## Explore Further

* [OneBucket Erasure Code QuickStart Guide](../erasure/README.md)
