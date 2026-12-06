<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# Deploy OneBucket on Chrooted Environment

Chroot allows user based namespace isolation on many standard Linux deployments.

## 1. Prerequisites

- Familiarity with [chroot](http://man7.org/linux/man-pages/man2/chroot.2.html)
- Chroot installed on your machine.

## 2. Install OneBucket in Chroot

> **Note:** OneBucket is distributed as source code only. There are no pre-compiled binaries.

Build OneBucket from a clone of this repository and install it in the chroot directory:

```sh
# Build OneBucket from source, in the root of the repository
CGO_ENABLED=0 go build -o onebucket .

# Create the bin directory in your chroot
mkdir -p /mnt/export/${USER}/bin

# Copy the built binary to the chroot directory
cp onebucket /mnt/export/${USER}/bin/onebucket
chmod +x /mnt/export/${USER}/bin/onebucket
```

`CGO_ENABLED=0` produces a statically linked binary, which does not need any shared libraries inside the chroot.

Bind your `proc` mount to the target chroot directory

```
sudo mount --bind /proc /mnt/export/${USER}/proc
```

## 3. Run Standalone OneBucket in Chroot

### GNU/Linux

```sh
sudo chroot --userspec username:group /mnt/export/${USER} /bin/onebucket --config-dir=/.minio server /data

Endpoint:  http://192.168.1.92:9000  http://65.19.167.92:9000
AccessKey: MVPSPBW4NP2CMV1W3TXD
SecretKey: X3RKxEeFOI8InuNWoPsbG+XEVoaJVCqbvxe+PTOa
...
...
```

Instance is now accessible on the host at port 9000, proceed to access the Web browser at <http://127.0.0.1:9000/>

## Explore Further

- [OneBucket Erasure Code Overview](../erasure/README.md)
- [Use `mc` with OneBucket Server](../../modules/mc/README.md)
- [Use `minio-go` SDK with OneBucket Server](../../modules/minio-go/README.md)
