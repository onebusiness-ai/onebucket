<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# KMS Guide

OneBucket uses a key-management-system (KMS) to support SSE-S3. If a client requests SSE-S3, or auto-encryption is enabled, the OneBucket server encrypts each object with a unique object key which is protected by a master key managed by the KMS.

## Quick Start

OneBucket supports multiple KMS implementations via [KES](https://github.com/minio/kes#kes), a separate key-management server published by MinIO, Inc. To run OneBucket with a KMS you need a running KES server and a client identity (a private key and certificate) that the KES server authorizes. Then set the following environment variables and start your OneBucket server. If you haven't installed OneBucket yet, follow the [build instructions](../../README.md) first.

### 1. Set up KES and a client identity

Follow the [KES Getting Started guide](https://github.com/minio/kes/wiki/Getting-Started) to run a KES server and to create a private key (`client.key`) and certificate (`client.crt`) for the identity OneBucket will use. There is no public KES test instance for OneBucket; run your own, including for experiments.

### 2. Set the KES configuration

```sh
export ONEBUCKET_KMS_KES_ENDPOINT=https://127.0.0.1:7373
export ONEBUCKET_KMS_KES_KEY_FILE=client.key
export ONEBUCKET_KMS_KES_CERT_FILE=client.crt
export ONEBUCKET_KMS_KES_KEY_NAME=my-onebucket-key
```

If the KES server uses a certificate that is not signed by a CA your system trusts (for example a self-signed one), also point `ONEBUCKET_KMS_KES_CAPATH` at the CA certificate.

### 3. Start the OneBucket Server

```sh
export ONEBUCKET_ROOT_USER=admin
export ONEBUCKET_ROOT_PASSWORD=change-me-to-a-long-secret
onebucket server ~/export
```

## Configuration Guides

A typical OneBucket deployment that uses a KMS for SSE-S3 looks like this:

```
    ┌────────────┐
    │ ┌──────────┴─┬─────╮          ┌────────────┐
    └─┤ ┌──────────┴─┬───┴──────────┤ ┌──────────┴─┬─────────────────╮
      └─┤ ┌──────────┴─┬─────┬──────┴─┤ KES Server ├─────────────────┤
        └─┤ OneBucket  ├─────╯        └────────────┘            ┌────┴────┐
          └────────────┘                                        │   KMS   │
                                                                └─────────┘
```

In a given setup, there are `n` OneBucket instances talking to `m` KES servers but only `1` central KMS. The most simple setup consists of `1` OneBucket server or cluster talking to `1` KMS via `1` KES server.

The main difference between various OneBucket-KMS deployments is the KMS implementation. The following table helps you select the right option for your use case:

| KMS                                                                                          | Purpose                                                           |
|:---------------------------------------------------------------------------------------------|:------------------------------------------------------------------|
| [Hashicorp Vault](https://github.com/minio/kes/wiki/Hashicorp-Vault-Keystore)                | Local KMS. OneBucket and KMS on-prem (**Recommended**)                |
| [AWS-KMS + SecretsManager](https://github.com/minio/kes/wiki/AWS-SecretsManager)             | Cloud KMS. OneBucket in combination with a managed KMS installation   |
| [Gemalto KeySecure /Thales CipherTrust](https://github.com/minio/kes/wiki/Gemalto-KeySecure) | Local KMS. OneBucket and KMS On-Premises.                             |
| [Google Cloud Platform SecretManager](https://github.com/minio/kes/wiki/GCP-SecretManager)   | Cloud KMS. OneBucket in combination with a managed KMS installation   |
| [FS](https://github.com/minio/kes/wiki/Filesystem-Keystore)                                  | Local testing or development (**Not recommended for production**) |

The KES configuration on the OneBucket side is always the same - regardless of the underlying KMS implementation. See the KES [configuration example](https://github.com/minio/kes/wiki/MinIO-Object-Storage).

### Further references

- [Run OneBucket with TLS / HTTPS](../tls/README.md)
- [Tweak the KES server configuration](https://github.com/minio/kes/wiki/Configuration)
- [Run a load balancer in front of KES](https://github.com/minio/kes/wiki/TLS-Proxy)
- [Understand the KES server concepts](https://github.com/minio/kes/wiki/Concepts)

## Auto Encryption

Auto-Encryption is useful when OneBucket administrator wants to ensure that all data stored on OneBucket is encrypted at rest.

### Using `mc encrypt` (recommended)

OneBucket automatically encrypts all objects on buckets if KMS is successfully configured and bucket encryption configuration is enabled for each bucket as shown below:

```
mc encrypt set sse-s3 myminio/bucket/
```

Verify if OneBucket has `sse-s3` enabled

```
mc encrypt info myminio/bucket/
Auto encryption 'sse-s3' is enabled
```

### Using environment (not-recommended)

OneBucket automatically encrypts all objects on buckets if KMS is successfully configured and following ENV is enabled:

```
export ONEBUCKET_KMS_AUTO_ENCRYPTION=on
```

### Verify auto-encryption

> Note that auto-encryption only affects requests without S3 encryption headers. So, if a S3 client sends
> e.g. SSE-C headers, OneBucket will encrypt the object with the key sent by the client and won't reach out to
> the configured KMS.

To verify auto-encryption, use the following `mc` command:

```
mc cp test.file myminio/bucket/
test.file:              5 B / 5 B  ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓  100.00% 337 B/s 0s
```

```
mc stat myminio/bucket/test.file
Name      : test.file
...
Encrypted :
  X-Amz-Server-Side-Encryption: AES256
```

## Encrypted Private Key

OneBucket supports encrypted KES client private keys. Therefore, you can use
an password-protected private keys for `ONEBUCKET_KMS_KES_KEY_FILE`.

When using password-protected private keys for accessing KES you need to
provide the password via:

```
export ONEBUCKET_KMS_KES_KEY_PASSWORD=<your-password>
```

Note that OneBucket only supports encrypted private keys - not encrypted certificates.
Certificates are no secrets and sent in plaintext as part of the TLS handshake.

## Explore Further

- [Use `mc` with OneBucket Server](../../modules/mc/README.md)
- [Use `minio-go` SDK with OneBucket Server](../../modules/minio-go/README.md)
