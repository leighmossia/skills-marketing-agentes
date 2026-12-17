# Silero VAD model

`silero_vad.onnx` is the official CPU ONNX graph from Silero VAD `v6.2`.
It is vendored so editing works offline and never downloads code at runtime.

- Source: https://github.com/snakers4/silero-vad/tree/v6.2
- Model: https://raw.githubusercontent.com/snakers4/silero-vad/v6.2/src/silero_vad/data/silero_vad.onnx
- License: MIT, Copyright (c) 2020-present Silero Team. Full text in `LICENSE-silero-vad.txt`.
- Size: 2,327,524 bytes (2.2 MiB)
- SHA-256: `1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3`

Runtime inference uses `onnxruntime` directly. PyTorch and torchaudio are not
dependencies.
