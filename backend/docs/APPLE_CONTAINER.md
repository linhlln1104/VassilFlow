# Apple Container and Docker sandbox runtimes

The AIO sandbox provider can use a local container runtime or a remote provisioner. This guide describes the current local runtime selection, not a performance comparison or an installation guide for an external container product.

## Selection

Starting with this version, VassilFlow automatically detects and uses Apple Container on macOS when available, falling back to Docker when:
- Apple Container is not installed
- Running on non-macOS platforms
- A restricted sandbox network mode is configured
- Managed Docker sandboxes need startup reconciliation

This is startup-time selection. A successful version check does not prove that the daemon, image, networking, or mounts are ready. Runtime command failures do not imply an automatic retry through a different provider. If `sandbox.provisioner_url` is set, the provider selects its remote backend instead of this local path.

## Benefits

### On Apple Silicon Macs with Apple Container:
- **Better Performance**: Native ARM64 execution without Rosetta 2 translation
- **Lower Resource Usage**: Lighter weight than Docker Desktop
- **Native Integration**: Uses macOS Virtualization.framework

### Fallback to Docker:
- Full backward compatibility
- Works on all platforms (macOS, Linux, Windows)
- No configuration changes needed

## Requirements

### For Apple Container (macOS only):
- macOS 15.0 or later
- Apple Silicon (M1/M2/M3/M4)
- Apple Container CLI installed

### Installation:
```bash
# Download from GitHub releases
# https://github.com/apple/container/releases

# Verify installation
container --version

# Start the service
container system start
```

### For Docker (all platforms):
- Docker Desktop or Docker Engine

## How It Works

### Automatic Detection

The `LocalContainerBackend` automatically detects the available container runtime:

1. On macOS with open sandbox networking: Try `container --version`
   - Success and no managed Docker sandboxes → Use Apple Container
   - Managed Docker sandboxes found → Keep Docker so they remain visible to startup reconciliation
   - Failure → Fall back to Docker

2. With restricted sandbox networking or on other platforms: Use Docker directly

### Runtime Differences

Both runtimes use nearly identical command syntax:

**Container Startup:**
```bash
# Apple Container
container run --rm -d -p 8080:8080 -v /host:/container -e KEY=value image

# Docker
docker run --rm -d -p 8080:8080 -v /host:/container -e KEY=value image
```

**Container Cleanup:**
```bash
# Apple Container (with --rm flag)
container stop <id>  # Auto-removes due to --rm

# Docker (with --rm flag)
docker stop <id>     # Auto-removes due to --rm
```

### Implementation Details

The implementation is in `backend/packages/harness/vassilflow/community/aio_sandbox/local_backend.py`:

- `_detect_runtime()`: Detects available runtime at startup
- `_start_container()`: Uses detected runtime, skips Docker-specific options for Apple Container
- `_stop_container()`: Uses appropriate stop command for the runtime

## Configuration

No configuration changes are needed! The system works automatically.

However, you can verify the runtime in use by checking the logs:

```
INFO:vassilflow.community.aio_sandbox.local_backend:Detected Apple Container: container version 0.1.0
INFO:vassilflow.community.aio_sandbox.local_backend:Starting container using container: ...
```

Or for Docker:
```
INFO:vassilflow.community.aio_sandbox.local_backend:Apple Container not available, falling back to Docker
INFO:vassilflow.community.aio_sandbox.local_backend:Starting container using docker: ...
```

## Container Images

Both runtimes use OCI-compatible images. The default image works with both:

```yaml
sandbox:
  use: vassilflow.community.aio_sandbox:AioSandboxProvider
```

Use the image and optional settings documented in [config.example.yaml](../../config.example.yaml) and the [provider source](../packages/harness/vassilflow/community/aio_sandbox/aio_sandbox_provider.py). Ensure the chosen image supports the host architecture. Do not infer universal image compatibility or better performance merely from the selected runtime.

From the repository root:

```bash
make setup-sandbox
```

The [setup script](../../scripts/setup-sandbox.sh) pulls the configured/default image using available tooling. A successful pre-pull is useful preparation but does not validate a complete agent workload. Start the chosen container service separately and check its availability before running Gateway.

## Paths and networking

Thread workspace, uploads, and outputs are mounted under `/mnt/user-data`. Docker-outside-of-Docker requires a host-visible mount source and a reachable sandbox address. See [path mapping](PATH_EXAMPLES.md) and [configuration](CONFIGURATION.md) for `VASSILFLOW_HOST_BASE_DIR` and `VASSILFLOW_SANDBOX_BIND_HOST`.

Docker mount arguments are constructed separately from Apple Container arguments, including Windows drive handling. Do not assume the two CLIs accept every flag identically.

## Lifecycle and troubleshooting

The provider tracks active sandboxes, a warm pool, capacity, idle cleanup, and orphan reconciliation. Acquire/reuse verifies cached containers; confirmed dead entries are dropped so a replacement can be provisioned. A transient runtime inspection failure is not proof that a container is dead. Discovery does not adopt a container it cannot verify.

If provisioning fails, check the selected runtime, service availability, image architecture, port allocation, host mount paths, and Gateway reachability in that order. Inspect the provider logs without exposing container environment secrets. Do not rename or move an installed system CLI to force runtime selection.

All cleanup commands in `Makefile` automatically handle both runtimes:
```bash
make stop   # Stops all services and cleans up containers
make clean  # Also deletes local runtime data (backend/.vassilflow) and logs
```

## Validation

Test the macOS runtime selection logic:

```bash
cd backend
uv run python -m pytest \
  tests/test_aio_sandbox_local_backend.py::test_darwin_open_keeps_docker_to_reconcile_restricted_sandbox \
  tests/test_aio_sandbox_local_backend.py::test_darwin_open_uses_apple_container_without_managed_docker_sandboxes \
  -q
```

These tests mock the runtime commands and require neither Docker nor the Apple Container service.

## Troubleshooting

### Apple Container not detected on macOS

1. Check if installed:
   ```bash
   which container
   container --version
   ```

2. Check if service is running:
   ```bash
   container system start
   ```

3. Check logs for detection:
   ```bash
   # Look for detection message in application logs
   grep "container runtime" logs/*.log
   ```

### Containers not cleaning up

1. Manually check running containers:
   ```bash
   # Apple Container
   container list

   # Docker
   docker ps
   ```

2. Run cleanup script manually:
   ```bash
   ./scripts/cleanup-containers.sh vassilflow-sandbox
   ```

### Performance issues

- Apple Container should be faster on Apple Silicon
- If experiencing issues, you can force Docker by temporarily renaming the `container` command:
   ```bash
   # Temporary workaround - not recommended for permanent use
   sudo mv /opt/homebrew/bin/container /opt/homebrew/bin/container.bak
   ```

## References

- [Apple Container GitHub](https://github.com/apple/container)
- [Apple Container Documentation](https://github.com/apple/container/blob/main/docs/)
- [OCI Image Spec](https://github.com/opencontainers/image-spec)
