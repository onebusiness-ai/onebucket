<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# How to enable the 'onebucket' performance profile with tuned?

## Prerequisites

Please make sure the following packages are already installed via `dnf` or `apt`: 

- `tuned`
- `curl`

### Install `tuned.conf` performance profile

#### Step 1 - copy [`tuned.conf`](tuned.conf) from this directory of the repository to every node

#### Step 2 - install tuned.conf as supported performance profile on all nodes
```
sudo mkdir -p /usr/lib/tuned/onebucket/
sudo mv tuned.conf /usr/lib/tuned/onebucket
```

#### Step 3 - to enable the onebucket performance profile on all the nodes
```
sudo tuned-adm profile onebucket
```
