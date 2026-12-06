<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# OneBucket Helm Chart

This chart deploys [OneBucket](../../README.md), an S3-compatible object storage server released under the GNU Affero General Public License v3.0, on [Kubernetes](http://kubernetes.io) using the [Helm](https://helm.sh) package manager.

| IMPORTANT |
| -------------------------- |
| This chart is inherited from the upstream community chart and has been renamed for OneBucket. It is provided without any support commitment. There is no published chart repository: you install the chart from a clone of the source repository. Until the first OneBucket release the default images are not on Docker Hub yet, so build them yourself as described below. |

## Prerequisites

- Helm cli with Kubernetes cluster configured.
- PV provisioner support in the underlying infrastructure.
- Use Kubernetes version v1.19 and later for best experience.
- The OneBucket server and `mc` images in a registry your cluster can pull from (see [Images](#images)).

## Images

### OneBucket server image

The chart defaults to `docker.io/onebusinessai/onebucket`, the image published under the OneBusiness Docker Hub account. To use your own build, run this at the root of the source repository and push the result to your registry:

```bash
docker build -t registry.example.com/onebucket:mytag .
docker push registry.example.com/onebucket:mytag
```

`registry.example.com` is a placeholder for your registry. Pass the result to the chart with `--set image.repository=registry.example.com/onebucket,image.tag=mytag`.

### `mc` image for the post-install job

When any of `buckets`, `users`, `policies`, `svcaccts` or `customCommands` is set, the chart creates a post-install job that runs `mc` (the MinIO Client) against the new deployment. **`users` is not empty by default**, so the job is created unless you change it. The job is a Helm post-install/post-upgrade hook, so `helm install` waits for it and fails if its image cannot be pulled.

The job needs an image that provides `/usr/bin/mc` and `/bin/sh`. The chart defaults to `docker.io/onebusinessai/mc`, which is built from the same source tree as the server. To use your own build:

```bash
docker build --target mc -t registry.example.com/mc:mytag .
docker push registry.example.com/mc:mytag
```

and pass `--set mcImage.repository=registry.example.com/mc,mcImage.tag=mytag`. To skip the job altogether, empty those lists, for example `--set users=null`, and create users and buckets yourself afterwards.

## Installing the Chart

There is no OneBucket chart repository. Install the chart from the `helm/onebucket` directory of your clone. The commands below are run from the root of the repository.

```bash
helm install --namespace onebucket --create-namespace \
  --set image.repository=registry.example.com/onebucket,image.tag=mytag \
  --set rootUser=rootuser,rootPassword=rootpass123 \
  --generate-name ./helm/onebucket
```

The command deploys OneBucket on the Kubernetes cluster in the default configuration, which is a distributed deployment of 16 pods, each requesting 16Gi of memory and a 500Gi volume. The [configuration](#configuration) section lists the parameters that can be configured during installation. The remaining examples omit the `image.*` settings for brevity.

### Installing the Chart (toy-setup)

Minimal toy setup for testing purposes can be deployed using:

```bash
helm install --set resources.requests.memory=512Mi --set replicas=1 --set persistence.enabled=false --set mode=standalone --set users=null --set rootUser=rootuser,rootPassword=rootpass123 --generate-name ./helm/onebucket
```

### Upgrading the Chart

You can use Helm to update OneBucket version in a live release. Assuming your release is named as `my-release`, get the values using the command:

```bash
helm get values my-release > old_values.yaml
```

Then change the field `image.tag` in `old_values.yaml` file with OneBucket image tag you want to use. Now update the chart using

```bash
helm upgrade -f old_values.yaml my-release ./helm/onebucket
```

Default upgrade strategies are specified in the `values.yaml` file. Update these fields if you'd like to use a different strategy.

### Migrating from the upstream `minio` chart

This chart is not a drop-in upgrade for a release installed from the upstream `minio` chart:

- The chart is named `onebucket`, so the default resource names and the `app` label change (for example `<release>-onebucket` instead of `<release>-minio`). Set `nameOverride` or `fullnameOverride` if you need the previous names. Label selectors of Deployments and StatefulSets are immutable, so an in-place `helm upgrade` of an existing release may be rejected.
- The default service account name is `onebucket-sa`, the PodDisruptionBudget is named `onebucket`, and the default `certsPath` and `configPathmc` are under `/etc/onebucket/`.
- The image defaults no longer point at upstream images (see [Images](#images)).
- The server is configured through `ONEBUCKET_*` environment variables. `MINIO_*` variables passed through `environment` or `extraSecret` keep working as legacy aliases.
- Values keys are unchanged, including `minioAPIPort` and `minioConsolePort`, so existing values files keep working.

### Configuration

Refer the [Values file](./values.yaml) for all the possible config fields.

You can specify each parameter using the `--set key=value[,key=value]` argument to `helm install`. For example,

```bash
helm install my-release --set persistence.size=1Ti ./helm/onebucket
```

The above command deploys OneBucket server with a 1Ti backing persistent volume.

Alternately, you can provide a YAML file that specifies parameter values while installing the chart. For example,

```bash
helm install my-release -f values.yaml ./helm/onebucket
```

### Persistence

This chart provisions a PersistentVolumeClaim and mounts corresponding persistent volume to default location `/export`. You'll need physical storage available in the Kubernetes cluster for this to work. If you'd rather use `emptyDir`, disable PersistentVolumeClaim by:

```bash
helm install --set persistence.enabled=false --generate-name ./helm/onebucket
```

> *"An emptyDir volume is first created when a Pod is assigned to a Node, and exists as long as that Pod is running on that node. When a Pod is removed from a node for any reason, the data in the emptyDir is deleted forever."*

### Existing PersistentVolumeClaim

If a Persistent Volume Claim already exists, specify it during installation.

1. Create the PersistentVolume
2. Create the PersistentVolumeClaim
3. Install the chart

```bash
helm install --set persistence.existingClaim=PVC_NAME --generate-name ./helm/onebucket
```

### NetworkPolicy

To enable network policy for OneBucket,
install [a networking plugin that implements the Kubernetes
NetworkPolicy spec](https://kubernetes.io/docs/tasks/administer-cluster/declare-network-policy#before-you-begin),
and set `networkPolicy.enabled` to `true`.

For Kubernetes v1.5 & v1.6, you must also turn on NetworkPolicy by setting
the DefaultDeny namespace annotation. Note: this will enforce policy for *all* pods in the namespace:

```
kubectl annotate namespace default "net.beta.kubernetes.io/network-policy={\"ingress\":{\"isolation\":\"DefaultDeny\"}}"
```

When using `Cilium` as a CNI in your cluster, please edit the `flavor` field to `cilium`.

With NetworkPolicy enabled, traffic will be limited to the API and console ports (9000 and 9001 by default).

For more precise policy, set `networkPolicy.allowExternal=false`. This will
only allow pods with the generated client label to connect to OneBucket.
This label will be displayed in the output of a successful install.

### Existing secret

Instead of having this chart create the secret for you, you can supply a preexisting secret, much
like an existing PersistentVolumeClaim.

First, create the secret:

```bash
kubectl create secret generic my-onebucket-secret --from-literal=rootUser=foobarbaz --from-literal=rootPassword=foobarbazqux
```

Then install the chart, specifying that you want to use an existing secret:

```bash
helm install --set existingSecret=my-onebucket-secret --generate-name ./helm/onebucket
```

The following fields are expected in the secret:

| .data.\<key\> in Secret | Corresponding variable | Description    | Required |
|:------------------------|:-----------------------|:---------------|:---------|
| `rootUser`              | `rootUser`             | Root user.     | yes      |
| `rootPassword`          | `rootPassword`         | Root password. | yes      |

All corresponding variables will be ignored in values file.

### Configure TLS

To enable TLS for OneBucket containers, acquire TLS certificates from a CA or create self-signed certificates. While creating / acquiring certificates ensure the corresponding domain names are set as per the standard [DNS naming conventions](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/#pod-identity) in a Kubernetes StatefulSet (for a distributed OneBucket setup). Then create a secret using

```bash
kubectl create secret generic tls-ssl-onebucket --from-file=path/to/private.key --from-file=path/to/public.crt
```

Then install the chart, specifying that you want to use the TLS secret:

```bash
helm install --set tls.enabled=true,tls.certSecret=tls-ssl-onebucket --generate-name ./helm/onebucket
```

### Installing certificates from third party CAs

OneBucket can connect to other servers, including OneBucket nodes or other server types such as NATs and Redis. If these servers use certificates that were not registered with a known CA, add trust for these certificates to OneBucket Server by bundling these certificates into a Kubernetes secret and providing it to Helm via the `trustedCertsSecret` value. If `.Values.tls.enabled` is `true` and you're installing certificates for third party CAs, remember to include OneBucket's own certificate with key `public.crt`, if it also needs to be trusted.

For instance, given that TLS is enabled and you need to add trust for OneBucket's own CA and for the CA of a Keycloak server, a Kubernetes secret can be created from the certificate files using `kubectl`:

```
kubectl -n onebucket create secret generic onebucket-trusted-certs --from-file=public.crt --from-file=keycloak.crt
```

If TLS is not enabled, you would need only the third party CA:

```
kubectl -n onebucket create secret generic onebucket-trusted-certs --from-file=keycloak.crt
```

The name of the generated secret can then be passed to Helm using a values file or the `--set` parameter:

```
trustedCertsSecret: "onebucket-trusted-certs"

or

--set trustedCertsSecret=onebucket-trusted-certs
```

### Create buckets after install

Install the chart, specifying the buckets you want to create after install:

```bash
helm install --set buckets[0].name=bucket1,buckets[0].policy=none,buckets[0].purge=false --generate-name ./helm/onebucket
```

Description of the configuration parameters used above -

- `buckets[].name` - name of the bucket to create, must be a string with length > 0
- `buckets[].policy` - can be one of none|download|upload|public
- `buckets[].purge` - purge if bucket exists already

### Create policies after install

Install the chart, specifying the policies you want to create after install:

```bash
helm install --set policies[0].name=mypolicy,policies[0].statements[0].resources[0]='arn:aws:s3:::bucket1',policies[0].statements[0].actions[0]='s3:ListBucket',policies[0].statements[0].actions[1]='s3:GetObject' --generate-name ./helm/onebucket
```

Description of the configuration parameters used above -

- `policies[].name` - name of the policy to create, must be a string with length > 0
- `policies[].statements[]` - list of statements, includes actions and resources
- `policies[].statements[].resources[]` - list of resources that applies the statement
- `policies[].statements[].actions[]` - list of actions granted

### Create user after install

Install the chart, specifying the users you want to create after install:

```bash
helm install --set users[0].accessKey=accessKey,users[0].secretKey=secretKey,users[0].policy=none,users[1].accessKey=accessKey2,users[1].existingSecret=existingSecret,users[1].existingSecretKey=password,users[1].policy=none --generate-name ./helm/onebucket
```

Description of the configuration parameters used above -

- `users[].accessKey` - accessKey of user
- `users[].secretKey` - secretKey of user
- `users[].existingSecret` - secret name that contains the secretKey of user
- `users[].existingSecretKey` - data key in existingSecret secret containing the secretKey
- `users[].policy` - name of the policy to assign to user

### Create service account after install

Install the chart, specifying the service accounts you want to create after install:

```bash
helm install --set svcaccts[0].accessKey=accessKey,svcaccts[0].secretKey=secretKey,svcaccts[0].user=parentUser,svcaccts[1].accessKey=accessKey2,svcaccts[1].existingSecret=existingSecret,svcaccts[1].existingSecretKey=password,svcaccts[1].user=parentUser2 --generate-name ./helm/onebucket
```

Description of the configuration parameters used above -

- `svcaccts[].accessKey` - accessKey of service account
- `svcaccts[].secretKey` - secretKey of service account
- `svcaccts[].existingSecret` - secret name that contains the secretKey of service account
- `svcaccts[].existingSecretKey` - data key in existingSecret secret containing the secretKey
- `svcaccts[].user` - name of the parent user to assign to service account

## Uninstalling the Chart

Assuming your release is named as `my-release`, delete it using the command:

```bash
helm uninstall my-release
```

The command removes all the Kubernetes components associated with the chart and deletes the release.
