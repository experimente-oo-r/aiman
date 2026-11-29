# aiman find vs Qwen2.5-Coder-0.5B (Q4_K_M)

Machine: x86_64, 8 CPUs, 8 threads for llama.cpp. Cold runs: 3. Latency is per intent.

| Metric | aiman | Qwen 0.5B Q4 |
|---|---|---|
| Size on disk | 5.3 MB | 491.4 MB |
| Cold start + answer, median | 1722 ms | 1208 ms |
| Warm answer, median | 22.1 ms | 528.0 ms |
| Warm answer, p95 | 24.7 ms | 907.3 ms |
| Accuracy, val (templated), in-schema | 97.1% (202/208) | 17.3% (36/208) |
| Accuracy, val (templated), all items | 86.7% (202/233) | 15.5% (36/233) |

Model: `qwen2.5-coder-0.5b-instruct-q4_k_m.gguf` sha256 `1d9614638d18024d…`. Prompt: system line + 2 shots, greedy decoding.
