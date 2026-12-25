# Kafka Connect Image Optimization

The baseline and optimized images were built on the same Docker engine with `--no-cache`.

| Metric | Value |
|---|---:|
| Baseline size | 3779849677 bytes (3604.75 MiB) |
| Optimized size | 3758197919 bytes (3584.1 MiB) |
| Reduction | 21651758 bytes (20.65 MiB) |
| Reduction percentage | 0.57% |

The optimized image installs the S3 connector in a builder stage and copies only the plugin directory into the pinned Kafka Connect runtime stage.

See `kafka_connect_plugin_smoke.json` and `kafka_connect_bronze_sink_response.json` for runtime proof.
