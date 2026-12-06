<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../../assets/logo/onebucket-logo-dark.svg">
    <img src="../../assets/logo/onebucket-logo.svg" alt="OneBucket" width="220">
  </picture>
</p>

# `auditlog-echo`: A tool to view OneBucket Audit logs on the console

1. Run the tool with:

```
go run docs/auditlog/auditlog-echo.go
```

The listen port has a default value (8080), but can be set with the `-port` flag.

2. Configure audit logging in OneBucket with for example:

```
mc admin config set myminio audit_webhook enable=on endpoint=http://localhost:8080
```

3. Make any requests to OneBucket and see audit logs printed to the tool's console.
